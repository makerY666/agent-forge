"""主流生态对照 S01：使用官方 openai SDK（2026 Responses API + Pydantic 结构化契约）构建最小闭环 Agent。

安装与运行（推荐 uv）：
    uv sync
    uv run python labs_ecosystem/01_openai_responses_agent.py

对比 labs/01_minimal_agent_loop.py（纯标准库）：
- 用官方 openai.OpenAI 替代手写 urllib HTTP 拼接
- 优先示范 2026 OpenAI Responses API（/v1/responses + previous_response_id）
- 同时兼容 DeepSeek 等 /v1/chat/completions 端点
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field


_UNSUPPORTED_STRICT_KEYS = (
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "multipleOf",
    "pattern",
    "format",
    "minItems",
    "maxItems",
)


def sanitize_strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """剥离 OpenAI strict=True 不支持的范围/长度关键字，并将约束写入 description，同时保留局部 Pydantic 校验。"""
    cleaned = copy.deepcopy(schema)

    def _walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                _walk(item)
            return
        if not isinstance(node, dict):
            return

        extracted: list[str] = []
        for key in _UNSUPPORTED_STRICT_KEYS:
            if key in node:
                val = node.pop(key)
                extracted.append(f"{key}={val}")
        if extracted:
            hint = ", ".join(extracted)
            desc = str(node.get("description") or "").strip()
            node["description"] = f"{desc}（约束：{hint}）" if desc else f"约束：{hint}"

        if node.get("type") == "object" or "properties" in node:
            props = node.get("properties")
            if isinstance(props, dict):
                node["additionalProperties"] = False
                node["required"] = list(props.keys())
                for prop_schema in props.values():
                    _walk(prop_schema)
            else:
                node.setdefault("additionalProperties", False)

        for compound_key in ("items", "prefixItems", "anyOf", "allOf", "oneOf"):
            if compound_key in node:
                _walk(node[compound_key])
        for defs_key in ("$defs", "definitions"):
            defs = node.get(defs_key)
            if isinstance(defs, dict):
                for def_schema in defs.values():
                    _walk(def_schema)

    _walk(cleaned)
    return cleaned


class WriteCandidateArgs(BaseModel):
    """使用 Pydantic v2 声明强类型工具契约，自动导出标准 JSON Schema。"""

    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=10, description="完整的 normalized_contrast(hi, lo) Python 函数源码")


@dataclass
class HarnessState:
    candidate_code: str = ""
    candidate_hash: str = ""
    verify_status: str = "unknown"  # 仅允许由确定性验证器写入 passed / failed
    steps_used: int = 0
    max_steps: int = 6


def sha256_full(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_deterministic_verifier(code: str) -> dict[str, Any]:
    """确定性验证器：在独立子进程中测试常规、全零边界与非法输入（生产环境应进一步放入容器/OS 沙箱运行 pytest）。"""
    harness = (
        code
        + "\n\n"
        + "assert abs(normalized_contrast(10.0, 2.0) - (8.0 / 12.0)) < 1e-9\n"
        + "assert normalized_contrast(0.0, 0.0) == 0.0\n"
        + "for bad in [(-1.0, 0.0), (2.0, 5.0)]:\n"
        + "    try:\n"
        + "        normalized_contrast(*bad)\n"
        + "    except ValueError:\n"
        + "        continue\n"
        + "    raise AssertionError(f'非法输入 {bad} 未抛出 ValueError')\n"
    )
    try:
        with tempfile.TemporaryDirectory() as td:
            script = Path(td) / "verify_candidate.py"
            script.write_text(harness, encoding="utf-8")
            proc = subprocess.run([sys.executable, "-I", str(script)], capture_output=True, text=True, timeout=5)
        if proc.returncode == 0:
            return {"passed": True, "checked_cases": 4}
        err_tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["VerificationFailed"]
        return {"passed": False, "error": err_tail[0][:240]}
    except Exception as exc:
        return {"passed": False, "error": f"{type(exc).__name__}: {exc}"}


def build_responses_tools() -> list[dict[str, Any]]:
    """OpenAI Responses API 工具声明（开启 strict=True 激活服务端受限解码，并先做 Schema 清洗）。"""
    schema = sanitize_strict_schema(WriteCandidateArgs.model_json_schema())
    return [
        {
            "type": "function",
            "name": "write_candidate",
            "description": "提交候选函数源码；每次提交会自动清空旧测试状态。",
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


def run_responses_agent(task_goal: str) -> HarnessState:
    """使用 2026 OpenAI Responses API 驱动最小闭环（支持 previous_response_id 增量续航）。"""
    client = OpenAI(
        api_key=os.environ["OPENAI_API_KEY"],
        base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    )
    model = os.environ.get("OPENAI_MODEL", "gpt-6.2-sol")
    state = HarnessState()
    tools = build_responses_tools()

    next_input: Any = task_goal
    prev_id: str | None = None

    while state.steps_used < state.max_steps:
        state.steps_used += 1
        resp = client.responses.create(
            model=model,
            instructions="你是严谨的 Python 工程智能体。必须先 write_candidate 再 run_unit_tests 拿到 passed 后才能结束。",
            input=next_input,
            previous_response_id=prev_id,
            tools=tools,
        )
        # 有状态模式（默认 store=True）：服务端自动续接 reasoning 块与历史状态；
        # 若切换为无状态 ZDR（store=False），须将完整 resp.output（含 encrypted_content 的 reasoning 项）原样拼回下轮 input！
        prev_id = resp.id
        fn_calls = [item for item in resp.output if item.type == "function_call"]

        if not fn_calls:
            if state.verify_status == "passed":
                print(f"[DELIVERED] steps={state.steps_used}, hash={state.candidate_hash[:19]}")
                return state
            next_input = "拒绝结束：当前代码尚未通过 run_unit_tests 客观验收，请先运行测试。"
            continue

        tool_outputs: list[dict[str, Any]] = []
        for call in fn_calls:
            raw_args = json.loads(call.arguments or "{}")
            if call.name == "write_candidate":
                parsed = WriteCandidateArgs.model_validate(raw_args)
                state.candidate_code = parsed.code
                state.candidate_hash = sha256_full(parsed.code)
                state.verify_status = "unknown"  # 核心不变量：修改代码即作废旧验收
                result = {"ok": True, "artifact_hash": state.candidate_hash, "verify_status": "unknown"}
            elif call.name == "run_unit_tests":
                receipt = run_deterministic_verifier(state.candidate_code)
                state.verify_status = "passed" if receipt["passed"] else "failed"
                result = {**receipt, "artifact_hash": state.candidate_hash}
            else:
                result = {"ok": False, "error": f"未知工具：{call.name}"}
            tool_outputs.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": json.dumps(result, ensure_ascii=False),
            })
        next_input = tool_outputs

    return state


if __name__ == "__main__":
    if not os.environ.get("OPENAI_API_KEY"):
        print("请先设置 OPENAI_API_KEY（或参考 labs/01_minimal_agent_loop.py --offline 进行零成本离线验证）。")
    else:
        run_responses_agent("编写 normalized_contrast(hi, lo) 并处理全零与非法负值/越界边界，直至单测通过。")
