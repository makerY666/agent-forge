# -*- coding: utf-8 -*-
"""S10 · 模拟分支试验，核对进展，在熔断后只运行一个只读诊断。

手工统计量与 §11 的 A/B/C 表一致。这里只允许扩展模拟快照，不复制实际设备。
"""
import copy
import hashlib
import json
import math
import sys
import time
from collections import Counter
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client, json_object
from agent_builder.types import StageResult, canonical_json


def uct_select(nodes: List[Dict[str, Any]], c: float = 1.4) -> Dict[str, Any]:
    total_n = max(1, sum(nd["n"] for nd in nodes))

    def _score(nd: Dict[str, Any]) -> float:
        if nd["n"] == 0:
            return float("inf")
        return (nd["wins"] / nd["n"]) + c * math.sqrt(math.log(total_n) / nd["n"])

    return max(nodes, key=_score)


class DriftCircuitBreaker:
    """Trips on BOTH repeated state loops (Situation A) AND aimless wandering without goal progress (Situation B)."""

    def __init__(self, warn_repeat: int = 2, trip_no_progress: int = 3, trip_goal_stall: int = 6) -> None:
        self.visits = Counter()  # type: Counter
        self.actions = Counter()  # type: Counter
        self.no_progress = 0
        self.goal_stall = 0
        self.achieved = set()  # 宿主核实过的里程碑，一项只能贡献一次进展
        self.warn_repeat = warn_repeat
        self.trip_no_progress = trip_no_progress
        self.trip_goal_stall = trip_goal_stall

    def observe(
        self,
        tool: str,
        args: Dict[str, Any],
        substantive_state: Dict[str, Any],
        goal_progress_key: Optional[str] = None,
    ) -> Optional[str]:
        # Key invariant: never include step_id or wall-clock timestamp in substantive_state!
        s_hash = hashlib.sha256(json.dumps(substantive_state, sort_keys=True).encode("utf-8")).hexdigest()[:10]
        a_key = tool + ":" + json.dumps(args, sort_keys=True)
        self.visits[s_hash] += 1
        self.actions[(s_hash, a_key)] += 1

        if goal_progress_key is not None:
            if goal_progress_key not in self.achieved:
                self.achieved.add(goal_progress_key)
                self.no_progress = 0
                self.goal_stall = 0
                return None  # 即使回到了旧页面，新通过的独立验收仍算进展
            else:
                self.goal_stall += 1
                if self.goal_stall >= self.trip_goal_stall:
                    return "TRIP"

        if self.visits[s_hash] == 1:
            self.no_progress = 0
            return None
        self.no_progress += 1
        if self.no_progress >= self.trip_no_progress:
            return "TRIP"
        if self.actions[(s_hash, a_key)] >= self.warn_repeat:
            return "WARN"
        return None


def tree_round() -> dict:
    """根节点 → 三个方案 → 新动作。保留真实父节点，模拟器只拿深复制的快照。"""
    root = {"n": 12, "wins": 7.4}
    branches = [
        {"id": "A", "wins": 4.2, "n": 6},
        {"id": "B", "wins": 2.5, "n": 5},
        {"id": "C", "wins": 0.7, "n": 1},
    ]
    parent_state = {"history": ["read_manual"]}
    chosen = uct_select(branches)
    snapshot = copy.deepcopy(parent_state)
    snapshot["history"].append("check_" + chosen["id"])
    child = {"id": "read_five", "wins": 0.0, "n": 0, "state": snapshot}
    chosen["children"] = [child]

    # 评分器对各分支只读探测，收益为五个样本中通过校验的比例。
    observations = {"A": [1, 1, 1, 1, 0], "B": [1, 1, 0, 0, 0], "C": [1, 0, 0, 0, 0]}
    batch = observations[chosen["id"]]
    reward = sum(batch) / len(batch)
    for node in (child, chosen, root):
        node["n"] += 1
        node["wins"] += reward
    return {"choice": chosen["id"], "score": reward, "parent_n": root["n"],
            "branch_n": chosen["n"], "branch_mean": round(chosen["wins"] / chosen["n"], 3),
            "child_n": child["n"], "next_choice": uct_select(branches)["id"],
            "snapshot_isolated": parent_state["history"] == ["read_manual"],
            "counts_match": sum(b["n"] for b in branches) == root["n"]}


def stalled_events() -> dict:
    """回到原地和四处闲逛是两类故障。只有验证器能发放目标进展键。"""
    repeat = DriftCircuitBreaker()
    signals = [repeat.observe("call_api", {"v": 1}, {"err": "HTTP400"}) for _ in range(4)]
    wander = DriftCircuitBreaker(trip_goal_stall=3)
    wandering = [wander.observe("read", {"i": i}, {"page": i}, "zero_tests_passed") for i in range(4)]
    return {"repeat": signals, "wander": wandering}


# 仅对下列两个封闭场景自动评分。模型提议操作名，宿主查表后决定能否执行。
INCIDENTS = {
    "api": {"EVIDENCE": "HTTP 400", "CAUSE_HYPOTHESIS": "schema_mismatch",
            "NEXT_EXPERIMENT": "inspect_schema"},
    "search": {"EVIDENCE": "same_hits", "CAUSE_HYPOTHESIS": "missing_alias",
               "NEXT_EXPERIMENT": "compare_alias"},
}


def run_probe(memo: str, scenario: str) -> dict:
    """先验证证据、假说和下一步的对应关系，再用一次本地试验核验假说。"""
    try:
        patch = json_object(memo)
    except (ValueError, RecursionError):
        return {"ok": False, "error": "请返回有效 JSON"}
    if patch != INCIDENTS[scenario]:
        return {"ok": False, "error": "缺少证据、假设不符或未选择对应的诊断工具"}
    if patch["NEXT_EXPERIMENT"] == "inspect_schema":
        required, supplied = {"channel"}, {"v"}
        missing = sorted(required - supplied)
        return {"ok": missing == ["channel"], "missing": missing, "calls": 1}

    # 只在这个小索引上检查换词能否带来新材料。
    index = {"调参": {"a"}, "标定": {"a", "b"}}
    gained = sorted(index["标定"] - index["调参"])
    return {"ok": gained == ["b"], "new_ids": gained, "calls": 1}


def _offline_script(scenario: str = "api") -> List[ChatResponse]:
    return [ChatResponse(content=canonical_json(INCIDENTS[scenario]), prompt_tokens=260, completion_tokens=62)]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    tree = tree_round()
    tree_ok = (tree["choice"] == "C" and tree["branch_mean"] == 0.45 and tree["branch_n"] == 2
               and tree["parent_n"] == 13 and tree["child_n"] == 1 and tree["next_choice"] == "C"
               and tree["snapshot_isolated"] and tree["counts_match"])
    breaks = stalled_events()
    break_ok = breaks["repeat"] == [None, "WARN", "WARN", "TRIP"] and breaks["wander"] == [None] * 3 + ["TRIP"]
    steps = [
        {"step": 1, "role": "UCT", "action": "select_expand_backpropagate", "ok": tree_ok,
         "detail": canonical_json(tree)},
        {"step": 2, "role": "BREAKER", "action": "detect_stall_loop", "ok": break_ok,
         "detail": canonical_json(breaks)},
    ]

    incident = custom_prompt or "首次调用后又重复三次，均返回 HTTP 400，请求只传了 v。"
    scenario = "search" if any(k in incident for k in ("搜索", "检索", "召回")) else "api"
    client = make_client(live=live, script=_offline_script(scenario))
    response = client.chat([
        {"role": "system", "content": "只返回一个扁平 JSON 对象，恰好三个字符串字段 EVIDENCE、CAUSE_HYPOTHESIS 和 NEXT_EXPERIMENT。禁止增加 type 或其他字段。EVIDENCE 选 HTTP 400 或 same_hits，"
         "CAUSE_HYPOTHESIS 选 schema_mismatch 或 missing_alias，"
         "NEXT_EXPERIMENT 选 inspect_schema（核对必填字段）或 compare_alias（查同义词）。"},
        {"role": "user", "content": incident},
    ], temperature=0.0, max_tokens=280, response_format={"type": "json_object"})
    probe = run_probe(response.content, scenario)
    steps.append({"step": 3, "role": "REFLEXION", "action": "verify_next_experiment", "ok": probe["ok"],
                  "detail": response.content[:300] + " → " + canonical_json(probe)})

    result = StageResult(
        client=client,
        stage_id="stage-10", title="UCT 分叉、空转熔断与结构化 Reflexion",
        mode="live" if client.is_live else "offline", model=client.model,
        passed=tree_ok and break_ok and probe["ok"],
        summary={"uct_picked": tree["choice"], "tree": tree, "breaker_signals": breaks["repeat"],
                 "wander_signals": breaks["wander"], "probe": probe},
        steps=steps, total_latency_ms=(time.perf_counter() - t0) * 1000,
        prompt_tokens=response.prompt_tokens, completion_tokens=response.completion_tokens,
        cache_hit_tokens=response.cache_hit_tokens, final_answer=response.content + " → " + canonical_json(probe))
    print("[Stage 10 {}]".format("PASS" if result.passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    sys.exit(0 if run_demo(live="--live" in sys.argv and "--offline" not in sys.argv).passed else 1)
