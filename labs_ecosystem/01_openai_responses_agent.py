"""主流生态对照 S01：使用官方 openai SDK（2026 Responses API + Pydantic 结构化契约）构建最小闭环 Agent。

安装与运行（推荐 uv）：
    uv sync
    uv run python labs_ecosystem/01_openai_responses_agent.py

对比 labs/01_minimal_agent_loop.py（纯标准库）：
- 用官方 openai.OpenAI 替代手写 urllib HTTP 拼接
- 优先示范 2026 OpenAI Responses API（/v1/responses + previous_response_id）
- 默认用本地回放，显式传 --live 才会使用 OpenAI API。
"""

from __future__ import annotations

import inspect
import hashlib
import json
import os
import sys
from types import SimpleNamespace
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, ValidationError


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs"))
from agent_builder.candidates import CONTRAST, check_contrast


class WriteCandidateArgs(BaseModel):
    """使用 Pydantic v2 声明强类型工具契约，自动导出标准 JSON Schema。"""

    model_config = ConfigDict(extra="forbid")
    candidate_id: Literal["raw", "guarded"]


@dataclass
class HarnessState:
    candidate_id: str = ""
    candidate_hash: str = ""
    verify_status: str = "unknown"  # 仅允许由确定性验证器写入 passed / failed
    steps_used: int = 0
    max_steps: int = 6
    status: str = "RUNNING"


def sha256_full(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_deterministic_verifier(candidate_id: str) -> dict[str, Any]:
    return check_contrast(candidate_id)


def build_responses_tools() -> list[dict[str, Any]]:
    """OpenAI Responses API 工具声明（开启 strict=True 激活服务端受限解码，本地仍逐个校验工具参数）。"""
    schema = WriteCandidateArgs.model_json_schema()
    return [
        {
            "type": "function",
            "name": "write_candidate",
            "description": "选择内置候选 raw（直接计算）或 guarded（检查输入与零分母）；每次提交会自动清空旧测试状态。",
            "strict": True,
            "parameters": schema,
        },
        {
            "type": "function",
            "name": "run_unit_tests",
            "description": "对当前候选代码运行确定性单元测试并返回客观收据。",
            "strict": True,
            "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
        },
    ]


class RecordedResponses:
    """用 SDK 的三种数据形状演示续接。每轮都检查上一轮工具回包对应的 call_id。"""

    def __init__(self):
        self.turn = 0

    def create(self, *, input, previous_response_id, **_):
        plan = [("write_candidate", {"candidate_id": "raw"}), ("run_unit_tests", {}),
                ("write_candidate", {"candidate_id": "guarded"}), ("run_unit_tests", {})]
        if 0 < self.turn <= len(plan) and (previous_response_id != f"r{self.turn}" or input[0]["call_id"] != f"c{self.turn}"):
            raise ValueError("回包没有对应到上一轮的工具请求")
        self.turn += 1
        output = []
        if self.turn <= len(plan):
            name, args = plan[self.turn - 1]
            output.append(SimpleNamespace(type="function_call", name=name, arguments=json.dumps(args),
                                          call_id=f"c{self.turn}"))
        return SimpleNamespace(id=f"r{self.turn}", status="completed", output=output)


def run_responses_agent(task_goal: str, *, live: bool = False) -> HarnessState:
    """每次调用带上相同的 instructions。previous_response_id 负责续接历史。"""
    if live:
        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                        base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
        responses = client.responses
    else:
        responses = RecordedResponses()
    model = os.environ.get("OPENAI_MODEL", "gpt-6.2-sol")
    state = HarnessState()
    tools = build_responses_tools()

    next_input: Any = task_goal
    prev_id: str | None = None

    while state.steps_used < state.max_steps:
        state.steps_used += 1
        resp = responses.create(
            model=model,
            instructions="你是严谨的 Python 工程智能体。必须先 write_candidate 再 run_unit_tests 拿到 passed 后才能结束。",
            input=next_input,
            previous_response_id=prev_id,
            tools=tools,
        )
        # 有状态模式（默认 store=True）：服务端自动续接 reasoning 块与历史状态；
        # 若切换为无状态 ZDR（store=False），须将完整 resp.output（含 encrypted_content 的 reasoning 项）原样拼回下轮 input！
        if resp.status != "completed":
            state.status = "INCOMPLETE"
            return state
        prev_id = resp.id
        fn_calls = [item for item in resp.output if item.type == "function_call"]

        if not fn_calls:
            if state.verify_status == "passed":
                state.status = "DELIVERED"
                print(f"[DELIVERED] steps={state.steps_used}, hash={state.candidate_hash[:19]}")
                return state
            next_input = "拒绝结束：当前代码尚未通过 run_unit_tests 客观验收，请先运行测试。"
            continue

        tool_outputs: list[dict[str, Any]] = []
        for call in fn_calls:
            try:
                raw_args = json.loads(call.arguments)
                if call.name == "write_candidate":
                    parsed = WriteCandidateArgs.model_validate(raw_args)
                    state.candidate_id = parsed.candidate_id
                    state.candidate_hash = sha256_full(inspect.getsource(CONTRAST[parsed.candidate_id]))
                    state.verify_status = "unknown"
                    result = {"ok": True, "artifact_hash": state.candidate_hash, "verify_status": "unknown"}
                elif call.name == "run_unit_tests" and raw_args == {}:
                    receipt = run_deterministic_verifier(state.candidate_id)
                    state.verify_status = "passed" if receipt["passed"] else "failed"
                    result = {**receipt, "artifact_hash": state.candidate_hash}
                else:
                    result = {"ok": False, "error": "未知工具或参数非法"}
            except (json.JSONDecodeError, ValidationError):
                result = {"ok": False, "error": "请按工具契约传参"}
            print(f"{call.name}: {result}")
            tool_outputs.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": json.dumps(result, ensure_ascii=False),
            })
        next_input = tool_outputs

    state.status = "ABORTED_BUDGET"
    return state


if __name__ == "__main__":
    live = "--live" in sys.argv and "--offline" not in sys.argv
    if live and not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("请先设置 OPENAI_API_KEY，或者去掉 --live 离线练习。")
    final = run_responses_agent("为 normalized_contrast(hi, lo) 选择能处理全零和非法输入的版本。", live=live)
    if final.status != "DELIVERED":
        raise SystemExit(f"未交付：{final.status}")
