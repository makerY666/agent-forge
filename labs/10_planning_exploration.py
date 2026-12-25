# -*- coding: utf-8 -*-
"""Stage 10 (Ch 11-12): Planning, UCT Selection, Explore-then-Act & Drift Circuit Breaker.

Demonstrates:
- UCT branch scoring with isolated state snapshots
- DriftCircuitBreaker using substantive progress hash (EXCLUDING step counter/timestamps!)
- Real LLM producing structured Reflexion ([EVIDENCE] / [CAUSE_HYPOTHESIS] / [NEXT_EXPERIMENT])
  and a concise Explore-then-Act environment map note K
"""

import hashlib
import json
import math
import sys
import time
from collections import Counter
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import StageResult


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
        self.last_goal_key = None  # type: Optional[str]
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
        self.actions[a_key] += 1

        if goal_progress_key is not None:
            if goal_progress_key != self.last_goal_key:
                self.last_goal_key = goal_progress_key
                self.goal_stall = 0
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
        if self.actions[a_key] >= self.warn_repeat:
            return "WARN"
        return None


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(
            content=(
                "[EVIDENCE] 连续 3 次调用 retry_same_endpoint 均返回 HTTP 400 且状态哈希未变。\n"
                "[CAUSE_HYPOTHESIS] 请求参数字段与当前接口版本契约不匹配（待核查 Schema）。\n"
                "[NEXT_EXPERIMENT] 停止重复重试，改调 inspect_schema 获取字段定义并构造单次验证请求。"
            ),
            finish_reason="stop", prompt_tokens=260, completion_tokens=62, latency_ms=9.0,
        ),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    steps = []  # type: List[Dict[str, Any]]

    # 1. UCT branch selection verification (mirrors Ch 11 worked example)
    nodes = [
        {"id": "A", "wins": 4.2, "n": 6},
        {"id": "C", "wins": 0.7, "n": 1},
    ]
    picked = uct_select(nodes, c=1.4)
    assert picked["id"] == "C"
    steps.append({"step": 1, "role": "UCT", "action": "select_branch", "ok": True, "detail": "在 N=7 且均分同为 0.70 时，优先探索访问数更少的分支 {}。".format(picked["id"])})

    # 2. DriftCircuitBreaker catches stalled loop
    cb = DriftCircuitBreaker(warn_repeat=2, trip_no_progress=3)
    signals = [
        cb.observe("call_api", {"v": 1}, {"resolved": False, "err": "HTTP400"}),
        cb.observe("call_api", {"v": 1}, {"resolved": False, "err": "HTTP400"}),
        cb.observe("call_api", {"v": 1}, {"resolved": False, "err": "HTTP400"}),
        cb.observe("call_api", {"v": 1}, {"resolved": False, "err": "HTTP400"}),
    ]
    assert signals[1] == "WARN" and signals[3] == "TRIP"
    steps.append({"step": 2, "role": "BREAKER", "action": "detect_stall_loop", "ok": True, "detail": "连续空转信号序列：{}".format(signals)})

    # 3. Real LLM generates structured 3-part Reflexion memo after TRIP
    client = make_client(live=live, script=_offline_script())
    incident = (custom_prompt or "熔断触发：连续 3 步调用 retry_same_endpoint 均返回 HTTP 400，状态哈希始终未变化。").strip()
    resp = client.chat(
        [
            {"role": "system", "content": "请写出工程级 Reflexion 复盘，输出必须逐字包含以下三个英文方括号标签：[EVIDENCE]（客观证据）、[CAUSE_HYPOTHESIS]（待验假设）、[NEXT_EXPERIMENT]（下一步最小可验证动作）。每个标签独占一段，禁止空话。"},
            {"role": "user", "content": incident},
        ],
        temperature=0.0, max_tokens=280,
    )
    valid_memo = all(tag in resp.content for tag in ("[EVIDENCE]", "[CAUSE_HYPOTHESIS]", "[NEXT_EXPERIMENT]"))
    steps.append({"step": 3, "role": "REFLEXION", "action": "structured_postmortem", "ok": valid_memo, "detail": resp.content})

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = picked["id"] == "C" and signals[3] == "TRIP" and valid_memo
    result = StageResult(
        stage_id="stage-10",
        title="UCT 分叉、空转熔断与结构化 Reflexion",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={"uct_picked": picked["id"], "breaker_signals": signals, "valid_reflexion_format": valid_memo},
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=resp.prompt_tokens,
        completion_tokens=resp.completion_tokens,
        cache_hit_tokens=resp.cache_hit_tokens,
        final_answer=resp.content,
    )
    print("[Stage 10 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
