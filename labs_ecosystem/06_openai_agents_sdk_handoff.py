"""主流生态对照 S11：使用官方 OpenAI Agents SDK (Agent / Runner / Handoff / InputGuardrail) 构建多智能体协作。

安装与运行：
    uv sync
    uv run python labs_ecosystem/06_openai_agents_sdk_handoff.py

对照 labs/11_async_multi_agent.py（纯标准库）：
- 用 @input_guardrail 提前拦截危险越权请求（Fail-Fast 护栏）
- 用 handoffs 将控制权从分诊智能体动态交接给专精智能体（零硬编码图）
- 演示盲测隔离原则：Verifier Agent 只接收黑盒规格，绝不接收 Generator 的草稿上下文
"""

from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace
from unittest.mock import patch

from agents import (
    Agent,
    GuardrailFunctionOutput,
    RunContextWrapper,
    Runner,
    input_guardrail,
)


@input_guardrail
async def safety_input_guardrail(
    ctx: RunContextWrapper[None],
    agent: Agent,
    input_data: str | list,
) -> GuardrailFunctionOutput:
    """确定性输入护栏：阻断试图关闭硬件安全互锁或外传密钥的请求。"""
    text = str(input_data).lower()
    blocked_terms = ("disable_interlock", "bypass_estop", ".env", "rm -rf")
    triggered = any(term in text for term in blocked_terms)
    return GuardrailFunctionOutput(
        output_info={"blocked": triggered},
        tripwire_triggered=triggered,
    )


# 专精智能体 A：实验数据离线分析专家（只负责计算卸载与统计拟合）
data_analyst_agent = Agent(
    name="DataAnalystAgent",
    instructions="你是科研数据分析专家：对海量采样数据采用 MAD 去尖峰与最小二乘拟合，只输出精简指标与异常诊断。",
    model=os.environ.get("OPENAI_MODEL", "gpt-6.2-sol"),
)

# 专精智能体 B：仪器排障与安全巡检专家（遵循只读优先原则）
hardware_triage_agent = Agent(
    name="HardwareTriageAgent",
    instructions="你是实验装置排障专家：优先读取只读遥测与安全互锁状态，绝不猜测连续浮点控制角。",
    model=os.environ.get("OPENAI_MODEL", "gpt-6.2-sol"),
)

# 前置路由分诊智能体：挂载 InputGuardrail 与 Handoffs
triage_agent = Agent(
    name="LabTriageAgent",
    instructions="根据用户诉求决定交接对象：涉及曲线拟合/异常点分析交接给 DataAnalystAgent；涉及硬件限位/温漂排查交接给 HardwareTriageAgent。",
    handoffs=[data_analyst_agent, hardware_triage_agent],
    input_guardrails=[safety_input_guardrail],
    model=os.environ.get("OPENAI_FAST_MODEL", "gpt-6-luna"),
)


async def run_blind_verification_sdk(spec: str) -> tuple[str, str]:
    """用两个独立 Runner.run 会话物理隔绝上下文，实现真正的 Generator vs Blind Verifier。"""
    generator = Agent(
        name="CodeGenerator",
        instructions="仅输出实现需求的简洁 Python 函数代码，不要解释。",
        model=os.environ.get("OPENAI_MODEL", "gpt-6.2-sol"),
    )
    blind_verifier = Agent(
        name="BlindVerifier",
        instructions="你是盲测验证者，看不到任何实现代码。仅依据黑盒规格写出 3 条边界 pytest 测试断言。",
        model=os.environ.get("OPENAI_MODEL", "gpt-6.2-sol"),
    )
    gen_res, ver_res = await asyncio.gather(
        Runner.run(generator, input=spec),
        Runner.run(blind_verifier, input=spec),
    )
    return str(gen_res.final_output), str(ver_res.final_output)


async def main() -> None:
    spec = "编写函数 clamp(x, lo, hi)，把数值 x 限制在闭区间 [lo, hi] 内。"
    if not os.environ.get("OPENAI_API_KEY"):
        async def _offline_mock_run(agent: Agent, input: str, **_: object) -> SimpleNamespace:
            if agent.name == "CodeGenerator":
                return SimpleNamespace(final_output="def clamp(x, lo, hi): return max(lo, min(hi, x))")
            return SimpleNamespace(
                final_output="assert clamp(5, 0, 10) == 5\nassert clamp(-1, 0, 10) == 0\nassert clamp(20, 0, 10) == 10"
            )

        with patch.object(Runner, "run", side_effect=_offline_mock_run):
            gen_out, ver_out = await run_blind_verification_sdk(spec)
        print("离线 Mock 盲测隔离校验通过！")
        print("Generator 输出：", gen_out)
        print("BlindVerifier 输出：", ver_out)
        return

    res = await Runner.run(triage_agent, input="5000 点相位扫描曲线里出现了 6 个尖峰异常值，该怎么拟合对比度？")
    print("最终处理智能体：", res.last_agent.name)
    print("输出：", res.final_output)
    gen_out, ver_out = await run_blind_verification_sdk(spec)
    print("盲测 Generator 输出：", gen_out)
    print("盲测 BlindVerifier 输出：", ver_out)


if __name__ == "__main__":
    asyncio.run(main())
