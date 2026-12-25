# -*- coding: utf-8 -*-
"""Stage 07 (Ch 08): 4-Layer Context Engineering, Pointer Offload & Honest Compaction.

Demonstrates:
- 4-layer ordering (static rules -> sorted tool schemas -> compacted summary -> dynamic tail)
- Pointer-over-Payload offloading for large raw data logs
- Watermark hysteresis structured compaction preserving [VERIFIED] / [FAILED] / [HYPOTHESIS]
- Ephemeral subagent spatial quarantine returning concise evidence-referenced handoff
"""

import json
import sys
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import StageResult, ToolSpec, sha256_short


def build_four_layer_messages(
    static_rules: str,
    tools: List[ToolSpec],
    compacted_memory: str,
    state_snapshot: Dict[str, Any],
    recent_turns: List[Dict[str, str]],
    current_question: str,
) -> List[Dict[str, str]]:
    """Order tokens from least-frequently changed to most-frequently changed for Prefix Cache."""
    # Sort tools deterministically to avoid PYTHONHASHSEED cache invalidation!
    sorted_names = sorted(t.name for t in tools)
    layer1 = static_rules
    layer2 = "TOOLS_REGISTRY:" + ",".join(sorted_names)
    layer3 = compacted_memory
    layer4 = json.dumps({"state": state_snapshot, "recent": recent_turns, "query": current_question}, ensure_ascii=False, sort_keys=True)
    return [
        {"role": "system", "content": layer1 + "\n" + layer2},
        {"role": "user", "content": "[LAYER 3 CONTEXT]\n" + layer3 + "\n[LAYER 4 DYNAMIC]\n" + layer4},
    ]


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(
            content=(
                "[VERIFIED FACTS]\n- 5000 行采样已落盘至 uri://runs/scan07.json (mean=0.501, outliers=4)。\n"
                "[FAILED ATTEMPTS]\n- 直接重试旧接口返回 400 参数格式错误。\n"
                "[OPEN HYPOTHESES]\n- 周期抖动可能来自外部供电干扰（尚未复测）。\n"
                "[KEY FILE POINTERS]\n- uri://runs/scan07.json#L1-L5000"
            ),
            finish_reason="stop", prompt_tokens=420, completion_tokens=88, latency_ms=11.0,
        ),
        ChatResponse(
            content="基于已核实摘要，scan07 均值为 0.501 且含 4 个异常值；供电干扰仅为待验假设，建议先做对照复测而非直接改配置。",
            finish_reason="stop", prompt_tokens=310, completion_tokens=38, cache_hit_tokens=180, latency_ms=8.0,
        ),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    steps = []  # type: List[Dict[str, Any]]

    # 1. Simulate Pointer-over-Payload offloading of a 5,000-row dataset (real computed stats!)
    raw_nums = [0.5 + (i % 7) * 0.001 for i in range(5000)]
    for spike_idx in (412, 1280, 2755, 4190):
        raw_nums[spike_idx] = 2.5000  # 4 genuine sensor spikes
    raw_rows = ["{:.4f}".format(v) for v in raw_nums]
    raw_payload = ",".join(raw_rows)
    mean_val = round(sum(raw_nums) / float(len(raw_nums)), 3)
    outliers_cnt = sum(1 for v in raw_nums if abs(v - 0.503) > 0.5)
    pointer_envelope = {
        "uri": "uri://runs/scan07.json",
        "sha256": sha256_short(raw_payload),
        "rows": len(raw_nums),
        "summary_stats": {"mean": mean_val, "min": round(min(raw_nums), 4), "max": round(max(raw_nums), 4), "outliers": outliers_cnt},
        "raw_bytes_kept_off_context": len(raw_payload),
    }
    ratio = round(len(raw_payload) / float(len(json.dumps(pointer_envelope))), 1)
    steps.append({"step": 1, "role": "OFFLOAD", "action": "pointer_over_payload", "ok": True, "detail": "原始 {} 字节 -> 指针信封 {} 字节（压缩 {:.1f}×）".format(len(raw_payload), len(json.dumps(pointer_envelope)), ratio)})

    # 2. Honest structured compaction separating VERIFIED / FAILED / HYPOTHESIS
    client = make_client(live=live, script=_offline_script())
    noisy_history = (
        "第1轮：执行旧接口参数错报错 400。\n"
        "第2轮：已通过确定性脚本分析 uri://runs/scan07.json，实测均值 0.501、异常值 4 个。\n"
        "第3轮：工程师猜测周期抖动可能源于外部供电干扰，但尚未关闭干扰源复测。\n"
    )
    comp_resp = client.chat(
        [
            {"role": "system", "content": "请把历史日志严格按四个标签折叠压缩，严禁把未核实猜测写成既定事实：[VERIFIED FACTS] [FAILED ATTEMPTS] [OPEN HYPOTHESES] [KEY FILE POINTERS]。"},
            {"role": "user", "content": noisy_history},
        ],
        temperature=0.0, max_tokens=220,
    )
    compacted = comp_resp.content
    has_sections = ("VERIFIED" in compacted) and ("HYPOTHES" in compacted) and ("FAILED" in compacted)
    steps.append({"step": 2, "role": "COMPACT", "action": "structured_compaction", "ok": has_sections, "detail": compacted[:260]})

    # 3. Assemble 4-layer cache-friendly context for final reasoning
    tools = [ToolSpec("read_pointer", "读取指针元数据", {"type": "object"}), ToolSpec("analyze_uri", "卸载分析脚本", {"type": "object"})]
    msgs = build_four_layer_messages(
        static_rules="你是遵循诚实压缩规范的工程智能体。严格区分已证实事实与待验证假设。",
        tools=tools,
        compacted_memory=compacted,
        state_snapshot={"status": "RUNNING", "pointer": pointer_envelope["uri"]},
        recent_turns=[],
        current_question=(custom_prompt or "总结当前最可靠的结论与下一步最小验证动作。").strip(),
    )
    ans_resp = client.chat(msgs, temperature=0.1, max_tokens=160)
    steps.append({"step": 3, "role": "AGENT", "action": "four_layer_answer", "ok": True, "detail": ans_resp.content})

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = ratio > 100.0 and has_sections and bool(ans_resp.content)
    result = StageResult(
        stage_id="stage-07",
        title="四层上下文编排、指针卸载与诚实压缩",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={"compression_ratio_x": ratio, "preserves_epistemic_tags": has_sections, "layers": 4},
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=comp_resp.prompt_tokens + ans_resp.prompt_tokens,
        completion_tokens=comp_resp.completion_tokens + ans_resp.completion_tokens,
        cache_hit_tokens=comp_resp.cache_hit_tokens + ans_resp.cache_hit_tokens,
        final_answer=ans_resp.content,
    )
    print("[Stage 07 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
