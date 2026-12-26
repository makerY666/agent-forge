"""S01 · 一份回执怎样改变下一步？用 Responses 接口形状和真实本地测试做对照。

在仓库根目录运行。装好依赖后，这三个实验都不需要密钥。
    uv sync --locked --active --inexact
    python labs_ecosystem/01_openai_responses_agent.py --offline
    python labs_ecosystem/01_openai_responses_agent.py --offline --case first-pass
    python labs_ecosystem/01_openai_responses_agent.py --offline --case unavailable

先遮住终端后半段，猜一猜第 3 轮会做什么。
  repair       先选 raw。用例真的失败，才换 guarded 复测。通常第 5 轮交付。
  first-pass   只改变第一次选择。先试 guarded，若通过，第 3 轮直接交付。
  unavailable  同样从 raw 开始，让测试服务超时。第 3 轮暂停，命令返回非零退出码。

比较前两条轨迹，看看什么时候可以省下一次修改。再比较第一和第三条，想想没有
测试结果为何不等于函数有错。离线时只用一条人写的反馈规则，不能评价大模型能力。
显式传 --live 才用真实 OpenAI SDK 选择动作，可能产生费用。所有模式只运行内置函数。
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, ValidationError


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs"))
from agent_builder import candidates
from agent_builder.candidates import CONTRAST, check_contrast
from agent_builder.llm_client import json_object


class WriteCandidateArgs(BaseModel):
    """使用 Pydantic v2 声明强类型工具契约，自动导出标准 JSON Schema。"""

    model_config = ConfigDict(extra="forbid")
    candidate_id: Literal["raw", "guarded"]


@dataclass
class HarnessState:
    candidate_id: str = ""
    candidate_hash: str = ""
    verify_status: str = "unknown"  # passed / failed 是实测结果，unavailable 表示缺证据
    steps_used: int = 0
    max_steps: int = 6
    status: str = "RUNNING"


def sha256_full(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_deterministic_verifier(candidate_id: str) -> dict[str, Any]:
    return check_contrast(candidate_id)


def verify_or_pause(candidate_id: str, *, simulate_timeout: bool) -> dict[str, Any]:
    """超时、缺项、版本不符和矛盾的回包都不能当作有效测试。"""
    try:
        if simulate_timeout:
            raise TimeoutError("模拟验证服务超时")
        receipt = run_deterministic_verifier(candidate_id)
    except TimeoutError as exc:
        return {"unavailable": True, "error": str(exc)}
    failures = receipt.get("failures") if isinstance(receipt, dict) else None
    total = len(candidates.CONTRAST_CASES)
    if (not isinstance(failures, list) or not total or len(failures) > total
            or type(receipt.get("checked_cases")) is not int or receipt.get("checked_cases") != total
            or receipt.get("artifact_hash") != sha256_full(inspect.getsource(CONTRAST[candidate_id]))
            or receipt.get("test_suite_hash") != candidates.suite_hash()
            or receipt.get("passed") is not (len(failures) == 0)):
        return {"unavailable": True, "error": "请核对回执中的版本、套件、用例数与失败列表"}
    return receipt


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


class FeedbackResponses:
    """模拟 Responses 的交互形状。轮次只生成关联 ID，下一步由回执决定。"""

    def __init__(self, first: str):
        self.turn = 0
        self.candidate = first
        self.tested: set[str] = set()
        self.pending = ""
        self.artifact_hash = ""

    def decide(self, result: dict[str, Any]) -> str:
        if self.pending == "write_candidate":
            if result.get("ok") is not True or not result.get("artifact_hash"):
                raise ValueError("没有拿到新版本的指纹，不能开始测试。")
            self.artifact_hash = result["artifact_hash"]
            return "run_unit_tests"

        # 回包和上一次调用能对上，还要检查测试的是不是刚才提交的版本。
        if result.get("unavailable"):
            print("没有取得测试结果，暂停并等待验证服务恢复。")
            return ""
        if result.get("artifact_hash") != self.artifact_hash:
            raise ValueError("测试回执属于其他版本。")
        if result["passed"]:
            print("当前版本已经通过，申请交付。")
            return ""
        self.tested.add(self.candidate)
        print("首个失败用例：", result["failures"][0])
        for name in CONTRAST:
            if name not in self.tested:
                self.candidate = name
                return "write_candidate"
        print("两个候选均未通过，保留失败记录。")
        return ""

    def create(self, *, input, previous_response_id, **_):
        if self.turn == 0:
            self.pending = "write_candidate"
        else:
            if (previous_response_id != f"r{self.turn}" or not isinstance(input, list) or len(input) != 1
                    or input[0].get("type") != "function_call_output" or input[0].get("call_id") != f"c{self.turn}"):
                raise ValueError("回包没有对应到上一轮的工具请求")
            self.pending = self.decide(json.loads(input[0]["output"]))
        self.turn += 1
        output = []
        if self.pending:
            args = {"candidate_id": self.candidate} if self.pending == "write_candidate" else {}
            output.append(SimpleNamespace(type="function_call", name=self.pending, arguments=json.dumps(args),
                                          call_id=f"c{self.turn}"))
        else:
            output.append(SimpleNamespace(type="message", phase="final_answer", role="assistant",
                                          content=[SimpleNamespace(type="output_text", text="本次检查结束。")]))
        return SimpleNamespace(id=f"r{self.turn}", status="completed", output=output)


def validated_batch(calls):
    """校验整批提议后再做第一次写入。参数合法与本轮是否允许执行仍是两件事。"""
    ids, parsed = set(), []
    for call in calls:
        key = getattr(call, "call_id", None)
        if not isinstance(key, str) or not key.strip() or key in ids:
            raise ValueError("缺少可唯一绑定回执的调用 ID。")
        ids.add(key)
        args = json_object(getattr(call, "arguments", None))
        if call.name == "write_candidate":
            WriteCandidateArgs.model_validate(args)
        elif call.name != "run_unit_tests" or args:
            raise ValueError("未知工具或参数非法。")
        parsed.append((call, args))
    return parsed


def run_responses_agent(task_goal: str, *, live: bool = False, case: str = "repair") -> HarnessState:
    """每次调用带上相同的 instructions。previous_response_id 负责续接历史。"""
    if case not in ("repair", "first-pass", "unavailable") or (live and case != "repair"):
        raise ValueError("请使用支持的离线场景。联网时由模型选择候选，不注入故障。")
    if live:
        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                        base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
        responses = client.responses
    else:
        responses = FeedbackResponses(first="guarded" if case == "first-pass" else "raw")
    model = os.environ.get("OPENAI_MODEL", "gpt-6.2-sol")
    state = HarnessState()
    tools = build_responses_tools()

    next_input: Any = task_goal
    prev_id: str | None = None
    failed: set[str] = set()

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
        if resp.status != "completed" or any(getattr(i, "status", None) not in (None, "completed") for i in resp.output):
            state.status = "INCOMPLETE"
            return state
        prev_id = resp.id
        fn_calls = [item for item in resp.output if item.type == "function_call"]

        if not fn_calls:
            # 此处接受最终文字。进度、空输出和拒答都没有提交报告。
            final_text = any(
                item.type == "message" and item.role == "assistant"
                and getattr(item, "phase", None) in (None, "final_answer")
                and any(part.type == "output_text" and part.text.strip() for part in item.content)
                for item in resp.output
            )
            if state.verify_status == "passed" and final_text:
                state.status = "DELIVERED"
                print(f"[DELIVERED] steps={state.steps_used}, hash={state.candidate_hash[:19]}")
                return state
            if state.verify_status == "unavailable":
                state.status = "PAUSED_VERIFIER"
                return state
            if failed == set(CONTRAST):
                state.status = "NO_VALID_CANDIDATE"
                return state
            next_input = ("请提交最终报告。" if state.verify_status == "passed"
                          else "拒绝结束：当前代码尚未通过 run_unit_tests 客观验收，请先运行测试。")
            continue

        try:
            batch = validated_batch(fn_calls)
        except ValueError:
            state.status = "INVALID_CALLS"
            return state

        tool_outputs: list[dict[str, Any]] = []
        for call, raw_args in batch:
            try:
                if call.name == "write_candidate":
                    parsed = WriteCandidateArgs.model_validate(raw_args)
                    state.candidate_id = parsed.candidate_id
                    state.candidate_hash = sha256_full(inspect.getsource(CONTRAST[parsed.candidate_id]))
                    state.verify_status = "unknown"
                    result = {"ok": True, "candidate_id": state.candidate_id,
                              "artifact_hash": state.candidate_hash, "verify_status": "unknown"}
                elif call.name == "run_unit_tests" and raw_args == {} and state.candidate_id:
                    # 只在工具边界注入超时。策略看不到场景名，也不能直接写入通过状态。
                    receipt = verify_or_pause(state.candidate_id, simulate_timeout=case == "unavailable")
                    if not receipt.get("unavailable") and receipt.get("artifact_hash") != state.candidate_hash:
                        receipt = {"unavailable": True, "error": "验收回执与提交的版本不一致。"}
                    if receipt.get("unavailable"):
                        state.verify_status = "unavailable"
                    elif receipt["passed"]:
                        state.verify_status = "passed"
                    else:
                        state.verify_status = "failed"
                        failed.add(state.candidate_id)
                    result = receipt  # 宿主只能核对，不能替验证器补填或改写指纹。
                else:
                    result = {"ok": False, "error": "未知工具或参数非法"}
            except (json.JSONDecodeError, ValidationError):
                result = {"ok": False, "error": "请按工具契约传参"}
            # 屏幕给人读，下面的完整 JSON 才是下一轮收到的证据。
            if "error" in result:
                detail = result["error"]
            elif call.name == "write_candidate":
                detail = f"选择 {state.candidate_id}，当前版本 {state.candidate_hash[:19]}，等待验证。"
            else:
                detail = f"完成 {result['checked_cases']} 个用例，失败 {len(result['failures'])} 个。"
            print(f"第 {state.steps_used} 轮 {call.name} · {detail}", flush=True)
            tool_outputs.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": json.dumps(result, ensure_ascii=False),
            })
        next_input = tool_outputs

    state.status = "ABORTED_BUDGET"
    return state


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--offline", action="store_true", help="使用本地反馈规则（默认）")
    modes.add_argument("--live", action="store_true", help="使用真实 OpenAI API，可能计费")
    cli.add_argument("--case", choices=("repair", "first-pass", "unavailable"), default="repair")
    options = cli.parse_args()
    if options.live and options.case != "repair":
        cli.error("请移除 --live 再演练离线场景。")
    if options.live and not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("请先设置 OPENAI_API_KEY，或者去掉 --live 离线练习。")
    final = run_responses_agent("为 normalized_contrast(hi, lo) 选择能处理全零和非法输入的版本。",
                                live=options.live, case=options.case)
    if final.status != "DELIVERED":
        raise SystemExit(f"未交付：{final.status}，steps={final.steps_used}")
