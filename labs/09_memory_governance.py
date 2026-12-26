# -*- coding: utf-8 -*-
"""S09 · 用事件、结论、流程三个层次观察一条失效证据的影响。

候选补丁必须绑定当前事件，写入 review 范围。复核和投产由外部流程负责。
这里用内存列表演示，不跨进程持久化。
"""
import json
import math
import sys
import time
from typing import Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client, json_object
from agent_builder.types import MemoryRecord, StageResult, canonical_json


def retention(rec: MemoryRecord, now_day: float) -> float:
    """估算是否值得放入近期检索。访问得再频繁，也不会把候选改成已核实。"""
    return math.exp(-max(0.0, now_day - rec.last_verified_day) / max(0.1, rec.stability_days))


def propagate(records: List[MemoryRecord], changed_id: str, withdrawn: bool) -> List[str]:
    """按依赖顺序遍历，支持多父节点。历史记录保留在调用者的只追加日志中。"""
    by_id = {r.mem_id: r for r in records}
    if len(by_id) != len(records):
        raise ValueError("记录编号重复")
    processed, path, ordered = set(), set(), []

    def visit(key: str) -> None:
        if key in path:
            raise ValueError("血缘中出现循环依赖")
        if key in processed or key not in by_id:
            return  # 叶子是已登记的原始事件或已处理记录
        path.add(key)
        for source in by_id[key].derived_from:
            visit(source)
        path.remove(key)
        processed.add(key)
        ordered.append(by_id[key])

    for key in by_id:
        visit(key)

    # 影响向下传递；有其他来源时先暂停引用，等外部重新计算。
    changed = {changed_id}
    lost = {changed_id} if withdrawn else set()
    affected = []
    for record in ordered:
        if not changed.intersection(record.derived_from):
            continue
        changed.add(record.mem_id)
        affected.append(record.mem_id)
        record.derived_from = [s for s in record.derived_from if s not in lost]
        if not record.derived_from or record.confidence == "retracted":
            record.confidence = "retracted"
            lost.add(record.mem_id)
        elif record.mem_id.startswith("proc_"):
            record.confidence = "paused"
        else:
            record.confidence = "needs_reverification"
    return affected


def retract_episode(records: List[MemoryRecord], bad_episode_id: str) -> List[str]:
    return propagate(records, bad_episode_id, withdrawn=True)


def apply_patch(records: List[MemoryRecord], patch: dict, evidence: Dict[str, str], log: list) -> str:
    """模型只提议。只允许改动 review 中的候选，不能直接编辑已核实的记录。"""
    keys = {"op", "topic", "claim", "derived_from"}
    if not isinstance(patch, dict) or set(patch) != keys:
        raise ValueError("补丁须完整给出 op、topic、claim、derived_from")
    op, topic = patch["op"], patch["topic"]
    claim, sources = patch["claim"], patch["derived_from"]
    if op not in ("ADD", "UPDATE", "PRUNE") or topic not in ("retry_policy", "cache_order"):
        raise ValueError("不支持的操作或主题")
    if not isinstance(sources, list) or len(sources) != 1 or not isinstance(sources[0], str):
        raise ValueError("本例每条候选只绑定一个来源")
    if sources[0] not in evidence or not isinstance(claim, str) or not claim.strip():
        raise ValueError("无有效来源或内容")
    if claim != evidence[sources[0]]:
        raise ValueError("摘录与实验事件原文不同，请重新核对")
    active = [r for r in records if r.topic == topic and r.confidence != "retracted"]
    if op == "ADD":
        if active:
            raise ValueError("已有候选，请使用 UPDATE")
        key = "draft_{}".format(len(records) + 1)
        if any(r.mem_id == key for r in records):
            raise ValueError("记录 ID 冲突")
        records.append(MemoryRecord(key, topic, claim, confidence="hypothesis",
                                    scope="review", derived_from=list(sources)))
    else:
        if len(active) != 1 or active[0].scope != "review" or active[0].confidence != "hypothesis":
            raise ValueError("只能操作一条尚未核实的候选")
        rec = active[0]
        key = rec.mem_id
        if op == "PRUNE" and (rec.derived_from != sources or rec.claim != claim):
            raise ValueError("撤回对象与当前候选不匹配")
        propagate(records, key, withdrawn=op == "PRUNE")
        if op == "UPDATE":
            rec.claim, rec.derived_from = claim, list(sources)
        else:
            rec.confidence = "retracted"
    log.append(canonical_json({"record": key, "patch": patch}))
    return key


EVENTS = {
    "ep_201": ("retry_policy", "10 个并发客户端遇到 HTTP 429 时，无抖动重试连续失败 3 次；启用 Full Jitter 后 1 次恢复。"),
    "ep_202": ("cache_order", "工具列表改按字母排序后，KV Prefix Cache 命中率从 18% 提升到 79%。"),
}


def _offline_script(key: str = "ep_201") -> List[ChatResponse]:
    topic, claim = EVENTS[key]
    patch = {"op": "ADD", "topic": topic, "claim": claim, "derived_from": [key]}
    return [ChatResponse(content=canonical_json(patch), prompt_tokens=240, completion_tokens=70)]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    records = [
        MemoryRecord("sem_01", "calibration", "每周复核基准偏移", derived_from=["ep_101", "ep_102"]),
        MemoryRecord("sem_02", "timeout", "超时阈值暂定 45 s", derived_from=["ep_101"]),
        MemoryRecord("proc_01", "procedure", "每周生成校准任务", derived_from=["sem_01"]),
    ]
    before = retention(records[0], 15.0)
    records[0].last_verified_day = 5.0
    records[0].stability_days *= 1.55
    after = retention(records[0], 15.0)
    steps = [{"step": 1, "role": "DECAY", "action": "consolidation_check", "ok": after > 0.35 > before,
              "detail": "第 15 天，复核前后保留度 {:.3f} → {:.3f}。".format(before, after)}]

    # 预设之外的提示只能补充提问，不能自行注册新证据。
    key = "ep_202" if "ep_202" in (custom_prompt or "") else "ep_201"
    topic, claim = EVENTS[key]
    client = make_client(live=live, script=_offline_script(key))
    response = client.chat([
        {"role": "system", "content": "为本次事件提议一条 JSON 补丁。op=ADD，topic 使用事件指定的主题，"
         "claim 逐字摘录原文，derived_from 是只含事件编号的列表。仅返回这四个键。"},
        {"role": "user", "content": canonical_json({"id": key, "topic": topic, "text": claim,
                                                    "question": custom_prompt or ""})},
    ], temperature=0.0, max_tokens=320, response_format={"type": "json_object"})

    log = []
    accepted = False
    try:
        patch = json_object(response.content)
        if not isinstance(patch, dict) or patch.get("topic") != topic or patch.get("op") != "ADD":
            raise ValueError("本题仅允许对本次事件新增候选")
        apply_patch(records, patch, {key: claim}, log)
        accepted = records[-1].confidence == "hypothesis" and records[-1].scope == "review"
        detail = log[-1]
    except (ValueError, RecursionError) as exc:
        detail = "补丁未写入：" + str(exc)
    steps.append({"step": 2, "role": "ACE", "action": "incremental_patch", "ok": accepted, "detail": detail})

    log.append(canonical_json({"event": "invalidate", "source": "ep_101",
                               "before": {r.mem_id: r.derived_from for r in records}}))
    affected = retract_episode(records, "ep_101")
    states = {r.mem_id: r.confidence for r in records}
    lineage_ok = (states["sem_01"] == "needs_reverification" and records[0].derived_from == ["ep_102"]
                  and states["sem_02"] == "retracted" and states["proc_01"] == "paused")
    steps.append({"step": 3, "role": "LINEAGE", "action": "retract_episode_ep101", "ok": lineage_ok,
                  "detail": log[-1] + " → " + canonical_json(states)})

    result = StageResult(
        client=client,
        stage_id="stage-09", title="四层记忆、ACE 增量演化与血缘撤回",
        mode="live" if client.is_live else "offline", model=client.model,
        passed=accepted and lineage_ok and after > 0.35 > before,
        summary={"retention_before": round(before, 3), "retention_after": round(after, 3),
                 "retracted_affected": affected, "states": states, "total_records": len(records)},
        steps=steps, total_latency_ms=(time.perf_counter() - t0) * 1000,
        prompt_tokens=response.prompt_tokens, completion_tokens=response.completion_tokens,
        cache_hit_tokens=response.cache_hit_tokens,
        final_answer=("候选已暂存，等待独立复核：" + claim) if accepted else detail)
    print("[Stage 09 {}]".format("PASS" if result.passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    sys.exit(0 if run_demo(live="--live" in sys.argv and "--offline" not in sys.argv).passed else 1)
