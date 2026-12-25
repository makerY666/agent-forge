# -*- coding: utf-8 -*-
"""Stage 01 (Ch 01): Minimal Closed-Loop Agent vs Open-Loop Chat LLM.

Builds the core Observe -> Think -> Propose -> Execute -> Verify loop using
an OpenAI-compatible LLM (DeepSeek preset) and a deterministic Python test runner.
"""

import ast
import sys
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import AgentState, StageResult, ToolCall, ToolReceipt, ToolSpec, sha256_short


TASK_PROMPT = (
    "请编写并验证一个 Python 函数 `normalized_contrast(hi: float, lo: float) -> float`，"
    "计算 (hi - lo) / (hi + lo)。要求：当 hi + lo == 0 时返回 0.0；"
    "当 hi < 0 或 lo < 0 或 lo > hi 时抛出 ValueError。"
    "你必须先调用 write_candidate 提交完整代码，再调用 run_unit_tests 实测，"
    "只有收到 passed 收据后才能调用 finish_task 结束。"
)

TOOLS = [
    ToolSpec(
        name="write_candidate",
        description="写入待测函数代码。写入后会自动重置验证状态为 unknown，必须重新测试。",
        parameters={
            "type": "object",
            "additionalProperties": False,
            "required": ["code"],
            "properties": {
                "code": {"type": "string", "description": "仅包含 normalized_contrast 定义的完整 Python 代码"}
            },
        },
        read_only=False,
        risk_level="L1",
    ),
    ToolSpec(
        name="run_unit_tests",
        description="在隔离命名空间运行确定性单元测试套件，返回绑定当前代码哈希的收据。",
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


def _safe_eval_tests(source_code: str) -> Dict[str, Any]:
    """Run deterministic assertions against normalized_contrast inside a restricted namespace."""
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        return {"passed": False, "error": "SyntaxError: {} (line {})".format(exc.msg, exc.lineno)}

    allowed_nodes = (
        ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.If,
        ast.Compare, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.USub, ast.UAdd, ast.Not,
        ast.BinOp, ast.Add, ast.Sub, ast.Div, ast.Mult, ast.BitOr, ast.Name, ast.Load,
        ast.Constant, ast.Raise, ast.Call, ast.Expr, ast.Lt, ast.LtE, ast.Gt,
        ast.GtE, ast.Eq, ast.NotEq, ast.Assign, ast.AnnAssign, ast.Store, ast.Attribute,
        ast.JoinedStr, ast.FormattedValue, ast.IfExp, ast.Tuple,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed_nodes):
            return {"passed": False, "error": "Blocked AST node: {}".format(type(node).__name__)}

    safe_builtins = {
        "ValueError": ValueError,
        "TypeError": TypeError,
        "float": float,
        "int": int,
        "abs": abs,
        "min": min,
        "max": max,
        "isinstance": isinstance,
    }
    ns = {}  # type: Dict[str, Any]
    try:
        exec(compile(tree, "<candidate>", "exec"), {"__builtins__": safe_builtins}, ns)
    except Exception as exc:
        return {"passed": False, "error": "Load error: {}".format(exc)}

    fn = ns.get("normalized_contrast")
    if not callable(fn):
        return {"passed": False, "error": "未找到函数 normalized_contrast"}

    cases = []  # type: List[str]
    try:
        assert abs(fn(10.0, 2.0) - (8.0 / 12.0)) < 1e-9, "常规用例 (10, 2) 计算有误"
        cases.append("normal_case:OK")
        assert fn(0.0, 0.0) == 0.0, "全零边界 (0, 0) 应返回 0.0"
        cases.append("zero_sum_boundary:OK")
        for bad_hi, bad_lo in [(-1.0, 0.0), (1.0, -0.5), (2.0, 5.0)]:
            raised = False
            try:
                fn(bad_hi, bad_lo)
            except ValueError:
                raised = True
            assert raised, "非法输入 ({}, {}) 必须抛出 ValueError".format(bad_hi, bad_lo)
        cases.append("invalid_input_guards:OK")
    except AssertionError as exc:
        return {"passed": False, "error": str(exc), "passed_cases": cases}
    except Exception as exc:
        return {"passed": False, "error": "{}: {}".format(type(exc).__name__, exc), "passed_cases": cases}

    return {"passed": True, "passed_cases": cases, "total": len(cases)}


def _offline_script() -> List[ChatResponse]:
    buggy = "def normalized_contrast(hi: float, lo: float) -> float:\n    return (hi - lo) / (hi + lo)\n"
    fixed = (
        "def normalized_contrast(hi: float, lo: float) -> float:\n"
        "    if hi < 0 or lo < 0 or lo > hi:\n"
        "        raise ValueError('inputs must satisfy 0 <= lo <= hi')\n"
        "    total = hi + lo\n"
        "    if total == 0:\n"
        "        return 0.0\n"
        "    return (hi - lo) / total\n"
    )
    return [
        ChatResponse(
            content="先提交一版基础实现，然后立刻运行测试。",
            tool_calls=[ToolCall("call_1", "write_candidate", {"code": buggy})],
            finish_reason="tool_calls", prompt_tokens=320, completion_tokens=48, cache_hit_tokens=0, latency_ms=12.0,
        ),
        ChatResponse(
            content="对 v1 执行单元测试。",
            tool_calls=[ToolCall("call_2", "run_unit_tests", {})],
            finish_reason="tool_calls", prompt_tokens=390, completion_tokens=22, cache_hit_tokens=300, latency_ms=8.0,
        ),
        ChatResponse(
            content="测试发现 (0, 0) 触发 ZeroDivisionError 且缺少输入校验，现提交修复版 v2。",
            tool_calls=[ToolCall("call_3", "write_candidate", {"code": fixed})],
            finish_reason="tool_calls", prompt_tokens=460, completion_tokens=85, cache_hit_tokens=360, latency_ms=14.0,
        ),
        ChatResponse(
            content="对 v2 重新执行完整单元测试。",
            tool_calls=[ToolCall("call_4", "run_unit_tests", {})],
            finish_reason="tool_calls", prompt_tokens=560, completion_tokens=20, cache_hit_tokens=440, latency_ms=7.0,
        ),
        ChatResponse(
            content="v2 已通过全部测试并持有匹配哈希的 passed 收据，申请结束。",
            tool_calls=[ToolCall("call_5", "finish_task", {"summary": "v2 已修复全零与负值/逆序边界并通过 3 组断言"})],
            finish_reason="tool_calls", prompt_tokens=620, completion_tokens=38, cache_hit_tokens=520, latency_ms=8.0,
        ),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    client = make_client(live=live, script=_offline_script())
    goal = (custom_prompt or TASK_PROMPT).strip()
    state = AgentState(goal=goal, max_steps=8)
    workspace = {"code": ""}
    steps = []  # type: List[Dict[str, Any]]

    system_prompt = (
        "你是一位严谨的 Python 工程智能体。所有操作必须通过工具完成："
        "1) 先用 write_candidate 提交完整代码；2) 用 run_unit_tests 获取实测收据；"
        "3) 若失败则阅读报错修复后重新测试；4) 仅在收到 passed 收据后调用 finish_task。"
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": goal},
    ]  # type: List[Dict[str, Any]]
    openai_tools = [t.to_openai_tool() for t in TOOLS]
    final_answer = ""

    while state.steps_used < state.max_steps and state.status == "RUNNING":
        state.steps_used += 1
        resp = client.chat(messages=messages, tools=openai_tools, temperature=0.1, max_tokens=500)
        state.prompt_tokens += resp.prompt_tokens
        state.completion_tokens += resp.completion_tokens
        state.cache_hit_tokens += resp.cache_hit_tokens
        messages.append(resp.to_assistant_message())

        if not resp.tool_calls:
            # 拦截纯口头结束：没有 passed 收据时退回闭环继续执行
            if state.verify_status == "passed" and state.candidate_hash:
                state.status = "DELIVERED"
                final_answer = resp.content
                steps.append({"step": state.steps_used, "role": "AGENT", "action": "stop", "ok": True, "detail": resp.content})
                break
            messages.append({
                "role": "user",
                "content": "执行层拒绝结束：当前 verify_status='{}'，尚未拿到匹配当前代码的 passed 收据。请继续调用工具完成验证。".format(state.verify_status),
            })
            steps.append({"step": state.steps_used, "role": "GATE", "action": "block_oral_finish", "ok": False, "detail": "缺少 passed 收据"})
            continue

        for tc in resp.tool_calls:
            if tc.name == "write_candidate":
                code = str(tc.arguments.get("code") or "")
                workspace["code"] = code
                state.candidate_version += 1
                state.candidate_hash = sha256_short(code)
                state.verify_status = "unknown"  # 核心不变量：修改即重置验证状态
                receipt = ToolReceipt(
                    ok=True, call_id=tc.call_id, tool=tc.name,
                    data={"version": state.candidate_version, "verify_status": "unknown"},
                    mutated_artifact=True, artifact_hash=state.candidate_hash,
                )
            elif tc.name == "run_unit_tests":
                if not workspace["code"]:
                    receipt = ToolReceipt(ok=False, call_id=tc.call_id, tool=tc.name, error="请先调用 write_candidate 提交代码。")
                else:
                    res = _safe_eval_tests(workspace["code"])
                    verdict = "passed" if res["passed"] else "failed"
                    state.verify_status = verdict
                    receipt = ToolReceipt(
                        ok=True, call_id=tc.call_id, tool=tc.name, data=res,
                        artifact_hash=state.candidate_hash, kind="verification", verdict=verdict,
                    )
            elif tc.name == "finish_task":
                if state.verify_status == "passed" and state.candidate_hash:
                    state.status = "DELIVERED"
                    final_answer = str(tc.arguments.get("summary") or resp.content)
                    receipt = ToolReceipt(ok=True, call_id=tc.call_id, tool=tc.name, data={"status": "DELIVERED", "artifact_hash": state.candidate_hash})
                else:
                    receipt = ToolReceipt(
                        ok=False, call_id=tc.call_id, tool=tc.name,
                        stage="acceptance_gate",
                        error="验收门拒绝结束：当前 verify_status='{}'，必须先通过 run_unit_tests。".format(state.verify_status),
                    )
            else:
                receipt = ToolReceipt(ok=False, call_id=tc.call_id, tool=tc.name, stage="unknown_tool", error="未知工具")

            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": receipt.to_message_content()})
            steps.append({
                "step": state.steps_used,
                "role": "TOOL",
                "action": tc.name,
                "ok": receipt.ok and receipt.verdict != "failed",
                "detail": receipt.to_message_content()[:260],
                "thought": (resp.content or "")[:160],
                "state": state.to_snapshot(),
            })

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = state.status == "DELIVERED" and state.verify_status == "passed"
    result = StageResult(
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
    sys.exit(0 if out.passed else 1)
