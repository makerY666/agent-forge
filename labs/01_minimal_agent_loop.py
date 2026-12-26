# -*- coding: utf-8 -*-
"""Stage 01 (Ch 01): Minimal Closed-Loop Agent vs Open-Loop Chat LLM.

Builds the core Observe -> Think -> Propose -> Execute -> Verify loop using
an OpenAI-compatible LLM (DeepSeek preset) and a deterministic Python test runner.
"""

import inspect
import sys
import time
from typing import Any, Dict, List, Optional


from agent_builder.candidates import CONTRAST, check_contrast, suite_hash
from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import AgentState, StageResult, ToolCall, ToolReceipt, ToolSpec, sha256_short


TASK_PROMPT = (
    "请在内置候选 raw（直接计算）与 guarded（带边界检查）中选择并验证一个 Python 函数 `normalized_contrast(hi: float, lo: float) -> float`，"
    "计算 (hi - lo) / (hi + lo)。要求：当 hi + lo == 0 时返回 0.0；"
    "当 hi < 0 或 lo < 0 或 lo > hi 时抛出 ValueError。"
    "你必须先调用 write_candidate 选择候选编号，再调用 run_unit_tests 实测，"
    "只有收到 passed 收据后才能调用 finish_task 结束。"
)

TOOLS = [
    ToolSpec(
        name="write_candidate",
        description="选内置函数 raw（直接计算）或 guarded（检查边界）。选择后验证状态为 unknown，必须重新测试。",
        parameters={
            "type": "object",
            "additionalProperties": False,
            "required": ["candidate_id"],
            "properties": {
                "candidate_id": {"type": "string", "enum": ["raw", "guarded"]}
            },
        },
        read_only=False,
        risk_level="L1",
    ),
    ToolSpec(
        name="run_unit_tests",
        description="对本地候选执行 5 个固定用例，返回绑定当前代码哈希的收据。",
        parameters={"type": "object", "additionalProperties": False, "properties": {}},
        read_only=True,
        risk_level="L0",
    ),
    ToolSpec(
        name="finish_task",
        description="申请结束任务。仅当当前版本代码拥有实测 passed 收据时执行层才会放行。",
        parameters={
            "type": "object",
            "additionalProperties": False,
            "required": ["summary"],
            "properties": {"summary": {"type": "string", "description": "简短的交付说明"}},
        },
        read_only=True,
        risk_level="L0",
    ),
]


def _offline_script() -> List[ChatResponse]:
    """固定回放让每位同学都看见一次失败。候选的真实测试结果由本地函数计算。"""
    return [
        ChatResponse(
            content="先提交一版基础实现，然后立刻运行测试。",
            tool_calls=[ToolCall("call_1", "write_candidate", {"candidate_id": "raw"})],
            finish_reason="tool_calls", prompt_tokens=320, completion_tokens=48, cache_hit_tokens=0, latency_ms=12.0,
        ),
        ChatResponse(
            content="对 v1 执行单元测试。",
            tool_calls=[ToolCall("call_2", "run_unit_tests", {})],
            finish_reason="tool_calls", prompt_tokens=390, completion_tokens=22, cache_hit_tokens=300, latency_ms=8.0,
        ),
        ChatResponse(
            content="测试发现 (0, 0) 触发 ZeroDivisionError 且缺少输入校验，现提交修复版 v2。",
            tool_calls=[ToolCall("call_3", "write_candidate", {"candidate_id": "guarded"})],
            finish_reason="tool_calls", prompt_tokens=460, completion_tokens=85, cache_hit_tokens=360, latency_ms=14.0,
        ),
        ChatResponse(
            content="对 v2 重新执行完整单元测试。",
            tool_calls=[ToolCall("call_4", "run_unit_tests", {})],
            finish_reason="tool_calls", prompt_tokens=560, completion_tokens=20, cache_hit_tokens=440, latency_ms=7.0,
        ),
        ChatResponse(
            content="v2 已通过全部测试并持有匹配哈希的 passed 收据，申请结束。",
            tool_calls=[ToolCall("call_5", "finish_task", {"summary": "v2 已修复全零与负值/逆序边界并通过 5 个测试用例"})],
            finish_reason="tool_calls", prompt_tokens=620, completion_tokens=38, cache_hit_tokens=520, latency_ms=8.0,
        ),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    client = make_client(live=live, script=_offline_script())
    goal = (custom_prompt or TASK_PROMPT).strip()
    state = AgentState(goal=goal, max_steps=8)
    workspace = {"candidate_id": ""}
    steps = []  # type: List[Dict[str, Any]]

    system_prompt = (
        "你是一位严谨的 Python 工程智能体。所有操作必须通过工具完成："
        "1) 先用 write_candidate 选择候选编号；2) 用 run_unit_tests 获取实测收据；"
        "3) 若失败则阅读报错修复后重新测试；4) 仅在收到 passed 收据后调用 finish_task。"
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": goal},
    ]  # type: List[Dict[str, Any]]
    openai_tools = [t.to_openai_tool() for t in TOOLS]
    final_answer = ""
    seen = set()

    while state.steps_used < state.max_steps and state.status == "RUNNING":
        state.steps_used += 1
        resp = client.chat(messages=messages, tools=openai_tools, temperature=0.1, max_tokens=500)
        state.prompt_tokens += resp.prompt_tokens
        state.completion_tokens += resp.completion_tokens
        state.cache_hit_tokens += resp.cache_hit_tokens
        messages.append(resp.to_assistant_message())

        # 产物测过了，也可能只收到一条“还在整理”的进度消息。
        if not resp.tool_calls:
            hint = ("本版已通过，请单独调用 finish_task 并附上交付说明。"
                    if state.verify_status == "passed" else "请先选择候选并取得本版的通过记录。")
            messages.append({"role": "user", "content": hint})
            steps.append({"step": state.steps_used, "role": "GATE", "action": "block_oral_finish", "ok": False, "detail": hint})
            continue

        ids = [call.call_id for call in resp.tool_calls]
        if any(not isinstance(k, str) or not k.strip() or k in seen for k in ids) or len(set(ids)) != len(ids):
            state.status = "INVALID_CALL_ID"
            break
        seen.update(ids)

        for tc in resp.tool_calls:
            if state.status != "RUNNING":
                break  # 同一批中，结束之后不再执行任何动作
            if tc.name == "write_candidate":
                key = tc.arguments.get("candidate_id")
                if set(tc.arguments) != {"candidate_id"} or not isinstance(key, str) or key not in CONTRAST:
                    receipt = ToolReceipt(ok=False, call_id=tc.call_id, tool=tc.name,
                                          error="仅接受 candidate_id 为 raw 或 guarded 的候选。")
                else:
                    workspace["candidate_id"] = key
                    state.candidate_version += 1
                    state.candidate_hash = sha256_short(inspect.getsource(CONTRAST[key]), 64)
                    state.verify_status = "unknown"  # 选了新版本，必须重新测试
                    receipt = ToolReceipt(
                        ok=True, call_id=tc.call_id, tool=tc.name,
                        data={"candidate_id": key, "version": state.candidate_version, "verify_status": "unknown"},
                        mutated_artifact=True, artifact_hash=state.candidate_hash,
                    )
            elif tc.name == "run_unit_tests":
                if tc.arguments or not workspace["candidate_id"]:
                    receipt = ToolReceipt(ok=False, call_id=tc.call_id, tool=tc.name, error="请先用 write_candidate 选择候选，再用空参数测试。")
                else:
                    res = check_contrast(workspace["candidate_id"])
                    same = (res.get("artifact_hash") == state.candidate_hash
                            and res.get("test_suite_hash") == suite_hash())
                    verdict = ("passed" if res["passed"] else "failed") if same else "unknown"
                    state.verify_status = verdict
                    receipt = ToolReceipt(
                        ok=same, call_id=tc.call_id, tool=tc.name, data=res,
                        artifact_hash=res.get("artifact_hash", ""), kind="verification", verdict=verdict,
                    )
            elif tc.name == "finish_task":
                if (len(resp.tool_calls) == 1 and set(tc.arguments) == {"summary"}
                        and isinstance(tc.arguments["summary"], str) and tc.arguments["summary"].strip()
                        and state.verify_status == "passed" and state.candidate_hash):
                    state.status = "DELIVERED"
                    final_answer = str(tc.arguments.get("summary") or resp.content)
                    receipt = ToolReceipt(ok=True, call_id=tc.call_id, tool=tc.name, data={"status": "DELIVERED", "artifact_hash": state.candidate_hash})
                else:
                    receipt = ToolReceipt(
                        ok=False, call_id=tc.call_id, tool=tc.name,
                        stage="acceptance_gate",
                        error="当前状态 {}。拿到通过回执后，单独调用 finish_task，并填写非空 summary。".format(state.verify_status),
                    )
            else:
                receipt = ToolReceipt(ok=False, call_id=tc.call_id, tool=tc.name, stage="unknown_tool", error="未知工具")

            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": receipt.to_message_content()})
            steps.append({
                "step": state.steps_used,
                "role": "TOOL",
                "action": tc.name,
                "ok": receipt.ok and receipt.verdict != "failed",
                "detail": receipt.to_message_content(),
                "thought": (resp.content or "")[:160],
                "state": state.to_snapshot(),
            })

    if state.status == "RUNNING":
        state.status = "ABORTED_BUDGET"
    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = state.status == "DELIVERED" and state.verify_status == "passed"
    result = StageResult(
        client=client,
        stage_id="stage-01",
        title="最小闭环 Agent 与客观验收门",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={
            "status": state.status,
            "versions_committed": state.candidate_version,
            "final_hash": state.candidate_hash,
            "verify_status": state.verify_status,
            "steps_used": state.steps_used,
        },
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=state.prompt_tokens,
        completion_tokens=state.completion_tokens,
        cache_hit_tokens=state.cache_hit_tokens,
        final_answer=final_answer,
    )
    print("[Stage 01 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    for step in out.steps:
        snap = step.get("state", {})
        print("第 {} 步 {} | v{} {} | {}".format(
            step["step"], step["action"], snap.get("candidate_version", "-"),
            snap.get("verify_status", "-"), step["detail"]))
    sys.exit(0 if out.passed else 1)
