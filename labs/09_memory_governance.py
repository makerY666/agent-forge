# -*- coding: utf-8 -*-
"""Stage 09 (Ch 10): 4-Layer Memory Governance, ACE Incremental Curation & Provenance DAG.

Demonstrates:
- Episodic append-only log + Semantic topic records with derived_from lineage
- Ebbinghaus-inspired retention & consolidation R(t) = exp(-(t - t_last) / S)
- Real LLM performing ACE-style incremental patch (ADD / UPDATE / PRUNE) instead of full rewrite
- Retraction propagation: deleting bad episode downgrades dependent claims to needs_reverification
"""

import json
import math
import sys
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import MemoryRecord, StageResult


def retention(rec: MemoryRecord, now_day: float) -> float:
    return math.exp(-max(0.0, now_day - rec.last_verified_day) / max(0.1, rec.stability_days))


def retract_episode(records: List[MemoryRecord], bad_episode_id: str) -> List[str]:
    """Propagate deletion along derived_from DAG edges without blindly deleting valid peers."""
    affected = []  # type: List[str]
    for r in records:
        if bad_episode_id in r.derived_from:
            r.derived_from = [e for e in r.derived_from if e != bad_episode_id]
            r.confidence = "needs_reverification" if r.derived_from else "retracted"
            affected.append(r.mem_id)
    return affected


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(
            content='{"op":"ADD","topic":"retry_policy","claim":"HTTP 429 须带 Full Jitter，避免并发节点同步重击网关","derived_from":["ep_201"]}',
            finish_reason="stop", prompt_tokens=240, completion_tokens=36, latency_ms=8.0,
        ),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    steps = []  # type: List[Dict[str, Any]]

    records = [
        MemoryRecord("sem_01", "calibration", "基准偏移需每周复核一次。", derived_from=["ep_101", "ep_102"], stability_days=8.0, last_verified_day=0.0),
        MemoryRecord("sem_02", "timeout", "长任务超时阈值建议设为 45s。", derived_from=["ep_101"], stability_days=8.0, last_verified_day=5.0),
    ]
    # 1. Verify retention decay & consolidation formula
    r_unconsolidated = retention(records[0], 15.0)
    records[0].last_verified_day = 5.0
    records[0].stability_days *= 1.55
    r_consolidated = retention(records[0], 15.0)
    assert r_consolidated > 0.35 > r_unconsolidated
    steps.append({"step": 1, "role": "DECAY", "action": "consolidation_check", "ok": True, "detail": "第15天保留度：未巩固={:.3f} vs 巩固后={:.3f}（阈值 0.35）".format(r_unconsolidated, r_consolidated)})

    # 2. ACE incremental curation via real LLM (no destructive full-doc overwrite!)
    client = make_client(live=live, script=_offline_script())
    new_obs = (custom_prompt or "新实验事件 ep_201：10 个并发客户端遇到 HTTP 429 时，无抖动重试连续失败 3 次；启用 Full Jitter 后 1 次恢复。").strip()
    resp = client.chat(
        [
            {"role": "system", "content": "你是 ACE 记忆整理器（Curator）。仅输出一条增量补丁 JSON，禁止重写删改已有条目：{\"op\":\"ADD|UPDATE|PRUNE\",\"topic\":str,\"claim\":str,\"derived_from\":[str]}。"},
            {"role": "user", "content": "现有条目：sem_01, sem_02。新观察：" + new_obs},
        ],
        temperature=0.0, max_tokens=160, response_format={"type": "json_object"},
    )
    try:
        patch = json.loads(resp.content)
    except json.JSONDecodeError:
        patch = {"op": "ADD", "topic": "retry_policy", "claim": new_obs[:80], "derived_from": ["ep_201"]}
    new_rec = MemoryRecord("sem_03", str(patch.get("topic", "general")), str(patch.get("claim", "")), derived_from=list(patch.get("derived_from") or ["ep_201"]))
    records.append(new_rec)
    steps.append({"step": 2, "role": "ACE", "action": "incremental_patch", "ok": True, "detail": json.dumps(patch, ensure_ascii=False)})

    # 3. Provenance DAG retraction propagation
    affected = retract_episode(records, "ep_101")
    assert set(affected) == {"sem_01", "sem_02"}
    assert records[0].confidence == "needs_reverification" and records[1].confidence == "retracted"
    steps.append({"step": 3, "role": "LINEAGE", "action": "retract_episode_ep101", "ok": True, "detail": "撤回 ep_101 后：sem_01={}（仍保留 ep_102），sem_02={}".format(records[0].confidence, records[1].confidence)})

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = r_consolidated > 0.35 and len(records) == 3 and len(affected) == 2
    result = StageResult(
        stage_id="stage-09",
        title="四层记忆、ACE 增量演化与血缘撤回",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={"retention_before": round(r_unconsolidated, 3), "retention_after": round(r_consolidated, 3), "retracted_affected": affected, "total_records": len(records)},
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=resp.prompt_tokens,
        completion_tokens=resp.completion_tokens,
        cache_hit_tokens=resp.cache_hit_tokens,
        final_answer=new_rec.claim,
    )
    print("[Stage 09 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
