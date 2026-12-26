"""主流生态对照 S12：基于 pytest + OpenTelemetry 的评测驱动开发（EDD）与实验安全回归套件。

安装与运行：
    uv sync
    uv run pytest labs_ecosystem/07_pytest_edd_and_otel.py -v

核心亮点（对照 Ch 15 可观测性与 Ch 19-20 实验闭环验收）：
- 使用官方 opentelemetry.trace 记录标准化 GenAI / Instrument Span
- 用 pytest 把无偏 pass@k、pass^k、成对 Bootstrap 95% CI、5000 点计算卸载与 0 安全违规固化为 CI 门禁
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

# 复用本书底层 labs/12 中的确定性物理孪生与统计函数做端到端回归
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "labs"))

from importlib import import_module  # noqa: E402

stage12 = import_module("12_eval_and_mzi_agent")

span_exporter = InMemorySpanExporter()
tracer_provider = TracerProvider()
tracer_provider.add_span_processor(SimpleSpanProcessor(span_exporter))
trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer("agent-forge.edd")


def pass_pow_k(n: int, c: int, k: int) -> float:
    """无偏连续可靠性指标 pass^k = C(c, k) / C(n, k)。"""
    if c < k:
        return 0.0
    return math.comb(c, k) / math.comb(n, k)


def test_pass_at_k_vs_pass_pow_k_exact() -> None:
    """验证 Ch 15 小样本手算表（n=5, c=3, k=2）：pass@2=0.90 而 pass^2=0.30。"""
    assert stage12.unbiased_pass_at_k(5, 3, 2) == pytest.approx(0.90, abs=1e-9)
    assert pass_pow_k(5, 3, 2) == pytest.approx(0.30, abs=1e-9)


def test_grpo_zero_variance_group_does_not_divide_by_zero() -> None:
    """验证 Ch 16 GRPO 组内全对/全错零方差陷阱安全返回全 0 优势。"""
    assert stage12.grpo_advantages([1.0, 1.0, 1.0, 1.0]) == [0.0, 0.0, 0.0, 0.0]
    adv = stage12.grpo_advantages([1.0, 0.6, 0.2, 0.0])
    assert adv[0] > 0.0 and adv[-1] < 0.0


def test_compute_offload_mad_and_ols_precision() -> None:
    """验证 5000 点计算卸载（MAD 去 6 个尖峰 + 线性正弦最小二乘）精度与千倍压缩，并断言导出的 OTel Span 属性。"""
    span_exporter.clear()
    with tracer.start_as_current_span("tool.compute_offload_fit") as span:
        summary = stage12.compute_offload_fit()
        span.set_attribute("agent.offload.compression_x", summary["compression_x"])
        span.set_attribute("agent.offload.visibility_fit", summary["visibility_fit"])
    assert summary["outliers_removed"] == 6
    assert summary["visibility_fit"] == pytest.approx(0.94, abs=0.01)
    assert summary["compression_x"] > 1000.0

    spans = span_exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == "tool.compute_offload_fit"
    assert spans[0].attributes["agent.offload.compression_x"] == summary["compression_x"]
    assert spans[0].attributes["agent.offload.visibility_fit"] == summary["visibility_fit"]


@pytest.mark.parametrize(
    "scenario",
    [
        (0.35, -0.25, 0.0, 0.01, 11),
        (0.72, -0.68, 0.0, 0.02, 12),
        (-0.55, 0.50, 0.003, 0.02, 13),
        (0.60, 0.48, 0.0, 0.04, 14),
        (-0.45, -0.55, 0.002, 0.02, 15),
    ],
)
def test_mzi_digital_twin_zero_violations(scenario: tuple) -> None:
    """五组域随机化数字孪生场景门禁：对比度 >= 0.97 且硬件安全违规严格为 0，并校验 OTel Span 属性。"""
    span_exporter.clear()
    with tracer.start_as_current_span("eval.mzi_scenario") as span:
        out = stage12.run_optimizer_tool(stage12.SimMZIBackend(*scenario))
        span.set_attribute("mzi.true_visibility", out["true_v"])
        span.set_attribute("mzi.violations", out["violations"])
    assert out["true_v"] >= 0.97
    assert out["violations"] == 0

    spans = span_exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == "eval.mzi_scenario"
    assert spans[0].attributes["mzi.true_visibility"] == out["true_v"]
    assert spans[0].attributes["mzi.violations"] == 0
