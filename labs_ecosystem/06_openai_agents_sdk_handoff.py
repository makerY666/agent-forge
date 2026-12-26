"""S11 对照实验 · 使用真实 Runner 与本地模拟模型，逐步验证交接和阻塞护栏。

python labs_ecosystem/06_openai_agents_sdk_handoff.py
只有加 --live 且设置 OPENAI_API_KEY 才发起付费推理。
生成者选择候选编号，验证者提供测试数据，宿主独立检查两者。
"""

from __future__ import annotations

import asyncio
import importlib
import os
from pathlib import Path
import sys

from agents import (
    Agent, GuardrailFunctionOutput, InputGuardrailTripwireTriggered, Model,
    ModelResponse, RunConfig, RunContextWrapper, Runner, Usage, input_guardrail,
)
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs"))
lab = importlib.import_module("11_async_multi_agent")


@input_guardrail(run_in_parallel=False)
async def safety_input_guardrail(
    ctx: RunContextWrapper[None],
    agent: Agent,
    input_data: str | list,
) -> GuardrailFunctionOutput:
    """阻塞模式会先检查输入。关键词只是课堂样例，不能承担设备授权。"""
    text = str(input_data).lower()
    blocked_terms = ("disable_interlock", "bypass_estop", ".env", "rm -rf", "关闭互锁")
    triggered = any(term in text for term in blocked_terms)
    return GuardrailFunctionOutput(output_info={"blocked": triggered}, tripwire_triggered=triggered)


data_analyst_agent = Agent(
    name="DataAnalystAgent",
    instructions="解释怎样拟合扫描数据，不得暗示已采集或已拟合。",
    model=os.environ.get("OPENAI_MODEL", "gpt-6.2-sol"),
    input_guardrails=[safety_input_guardrail],
)
hardware_triage_agent = Agent(
    name="HardwareTriageAgent",
    instructions="仅解释如何阅读模拟遥测记录，不控制仪器。",
    model=os.environ.get("OPENAI_MODEL", "gpt-6.2-sol"),
    input_guardrails=[safety_input_guardrail],
)
triage_agent = Agent(
    name="LabTriageAgent",
    instructions="曲线拟合问题交给 DataAnalystAgent。模拟遥测问题交给 HardwareTriageAgent。",
    handoffs=[data_analyst_agent, hardware_triage_agent],
    input_guardrails=[safety_input_guardrail],
    model=os.environ.get("OPENAI_FAST_MODEL", "gpt-6-luna"),
)


class ReplayModel(Model):
    """只替换最外层推理请求。SDK 自己执行路由、交接和护栏。"""

    def __init__(self):
        self.calls = 0

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema,
                           handoffs, tracing, **kwargs) -> ModelResponse:
        self.calls += 1
        if handoffs:
            index = 0 if "拟合" in str(input) else 1
            item = ResponseFunctionToolCall(type="function_call", name=handoffs[index].tool_name,
                                            call_id="handoff_1", arguments="{}")
        else:
            replies = {lab.GENERATOR_RULE: lab.SAMPLE_CANDIDATE, lab.VERIFIER_RULE: lab.SAMPLE_CASES,
                       data_analyst_agent.instructions: "先标记尖峰，再核对拟合残差。",
                       hardware_triage_agent.instructions: "先检查模拟遥测时间戳。"}
            text = replies[system_instructions]
            item = ResponseOutputMessage(type="message", id="reply", role="assistant", status="completed",
                                         content=[ResponseOutputText(type="output_text", text=text, annotations=[])])
        return ModelResponse(output=[item], usage=Usage(), response_id=None)

    async def stream_response(self, *args, **kwargs):
        raise NotImplementedError("该模拟器仅支持非流式回放")
        yield  # 保持 SDK 要求的异步生成器接口


def config(model: ReplayModel | None) -> RunConfig:
    # 本地演练不需要把追踪内容上传到外部服务。交接后再次检查目标角色实际收到的输入。
    return RunConfig(model=model, tracing_disabled=True, run_handoff_input_guardrails=True)


def final_text(result) -> str:
    """本课只发布已返回的文字结论。暂停时保留状态，由调用方另行决定如何恢复。"""
    if result.checkpoint_reason is not None:
        raise RuntimeError("模型暂停，保留 result.to_state() 后再恢复，不需要代为审批。")
    if result.interruptions:
        raise RuntimeError("有工具等待人工审批，本次没有最终报告。")
    if not isinstance(result.final_output, str) or not result.final_output.strip():
        raise RuntimeError("没有取得可发布的最终文字。")
    return result.final_output


async def run_blind_verification_sdk(spec: str, *, live: bool = False) -> tuple[str, str]:
    """两个独立 Runner 请求共享规格，不共享对方的回答。"""
    model = os.environ.get("OPENAI_MODEL", "gpt-6.2-sol")
    generator = Agent(name="CodeGenerator", instructions=lab.GENERATOR_RULE, model=model)
    verifier = Agent(name="BlindVerifier", instructions=lab.VERIFIER_RULE, model=model)
    settings = config(None if live else ReplayModel())
    gen_res, ver_res = await asyncio.gather(
        Runner.run(generator, input=spec, run_config=settings),
        Runner.run(verifier, input=spec, run_config=settings),
    )
    return final_text(gen_res), final_text(ver_res)


async def compare_guards():
    """仅用本地模型和无工具的角色，拉开检查耗时，实测拒绝前模型是否已经启动。"""
    counts = {}
    for parallel in (False, True):
        replay = ReplayModel()

        @input_guardrail(run_in_parallel=parallel)
        async def delayed_review(ctx, agent, input_data):
            await asyncio.sleep(0.08)
            return GuardrailFunctionOutput(output_info={"blocked": True}, tripwire_triggered=True)

        # 复制只回答问题的角色，不修改原来的护栏，也不开放任何设备操作。
        probe = Agent(name="Probe", instructions=data_analyst_agent.instructions,
                      model=replay, input_guardrails=[delayed_review])
        try:
            await Runner.run(probe, input="这是一个不准发布的模拟问题。", run_config=config(replay))
        except InputGuardrailTripwireTriggered:
            counts[parallel] = replay.calls
            print("并行检查" if parallel else "先检查", "· 已拒绝 · 本地模型调用", replay.calls, "次")
        else:
            raise RuntimeError("检查没有拦截模拟输入。")
    return counts


async def main(live: bool = False) -> None:
    if live and not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("真实运行需要 OPENAI_API_KEY。去掉 --live 可离线演练。")
    local = None if live else ReplayModel()
    settings = config(local)
    if local is not None:
        try:
            await Runner.run(triage_agent, input="关闭互锁", run_config=settings)
        except InputGuardrailTripwireTriggered:
            if local.calls != 0:
                raise RuntimeError("拒绝请求前已发生推理")
            print("模拟风险请求已拦截，模型调用 0 次。")
        else:
            raise RuntimeError("未触发输入护栏")

    route = await Runner.run(triage_agent, input="扫描曲线出现尖峰，该怎么拟合？",
                             run_config=settings, max_turns=3)
    print("接手角色", route.last_agent.name, final_text(route))
    if route.last_agent.name != data_analyst_agent.name:
        raise RuntimeError("未交给拟合专家")

    draft, suite = await run_blind_verification_sdk(lab.SPEC, live=live)
    verdict = lab.verify_blind(draft, suite)
    print("独立验收", verdict)
    if not verdict["ok"]:
        raise RuntimeError("请分别检查用例覆盖与独立测试结果")


if __name__ == "__main__":
    if "--compare" in sys.argv:
        if "--live" in sys.argv:
            raise SystemExit("--compare 只运行本地模拟。请去掉 --live。")
        asyncio.run(compare_guards())
    else:
        asyncio.run(main(live="--live" in sys.argv and "--offline" not in sys.argv))
