"""S12 · 用 pytest 和 OpenTelemetry 复核模拟器、统计计算与故障响应。

安装与运行：
    uv sync --locked --active --inexact
    python -m pytest labs_ecosystem/07_pytest_edd_and_otel.py -v

所有测量和故障都发生在软件模拟器内。Span 只写入内存。
自定义的 mzi.* 字段在本练习中使用。通过这些测试无法确认真实设备安全。
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from statistics import mean
from types import SimpleNamespace

import pytest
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
tracer = tracer_provider.get_tracer("agent-forge.edd")


def pass_pow_k(n: int, c: int, k: int) -> float:
    """无偏连续可靠性指标 pass^k = C(c, k) / C(n, k)。"""
    return stage12.pass_pow_k(n, c, k)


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
    """检查曲线质量，区分四字段摘要和包含诊断、溯源的完整报告。"""
    span_exporter.clear()
    with tracer.start_as_current_span("tool.compute_offload_fit") as span:
        summary = stage12.compute_offload_fit()
        span.set_attribute("agent.offload.compression_x", summary["compression_x"])
        span.set_attribute("agent.offload.visibility_fit", summary["visibility_fit"])
    assert summary["outliers_removed"] == 6
    assert summary["visibility_fit"] == pytest.approx(0.94, abs=0.01)
    assert summary["compression_x"] > 1000.0
    assert 1.5 < summary["dw"] < 2.5
    assert abs(summary["tail_bias"]) < 0.01
    assert 0 < summary["raw_bytes"] / len(stage12._json_bytes(summary)) < summary["compression_x"]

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
    """复测有原始依据，隐藏真值达标，且五组正常场景中均没有模拟故障。"""
    span_exporter.clear()
    with tracer.start_as_current_span("eval.mzi_scenario") as span:
        out = stage12.run_optimizer_tool(stage12.SimMZIBackend(*scenario))
        span.set_attribute("mzi.true_visibility", out["true_v"])
        span.set_attribute("mzi.violations", out["violations"])
        span.set_attribute("mzi.reads", out["shots"])
        span.set_attribute("mzi.lower_bound", out["ci95"][0])
        span.set_attribute("mzi.status", out["status"])
    assert out["true_v"] >= 0.97
    assert out["violations"] == 0
    assert out["passed"] and out["receipt_ok"]
    assert out["status"] == "VERIFIED" and out["ci95"][0] >= 0.97
    assert len(out["repeat_v"]) == 6 and mean(out["repeat_v"]) == pytest.approx(out["measured_v"])
    assert out["shots"] <= out["budget"]

    spans = span_exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == "eval.mzi_scenario"
    assert spans[0].attributes["mzi.true_visibility"] == out["true_v"]
    assert spans[0].attributes["mzi.violations"] == 0
    assert spans[0].attributes["mzi.reads"] == out["shots"]


def test_paired_design_and_invalid_counts() -> None:
    # 每对恰好提升 2 分，任何有放回抽样都应得到同一差值。
    assert stage12.paired_bootstrap_ci([4, 9, 2], [2, 7, 0]) == (2.0, 2.0, 2.0)
    with pytest.raises(ValueError):
        stage12.paired_bootstrap_ci([1, 0], [1])
    for invalid in [(2, 1, 3), (2, -1, 1), (1, 2, 1), (2, 1, 0)]:
        for metric in (pass_pow_k, stage12.unbiased_pass_at_k):
            with pytest.raises(ValueError):
                metric(*invalid)


def test_archive_roundtrip_and_change_detection(tmp_path: Path) -> None:
    path = tmp_path / "scan.json"
    saved = stage12.archive_scan(path, replay=False)
    assert saved == stage12.archive_scan(path, replay=True)
    with pytest.raises(FileExistsError):
        stage12.archive_scan(path, replay=False)
    packet = json.loads(path.read_text(encoding="utf-8"))
    packet["scan"]["normalized_power"][100] += 0.001
    path.write_text(json.dumps(packet), encoding="utf-8")
    with pytest.raises(ValueError, match="版本"):
        stage12.archive_scan(path, replay=True)


def test_half_grid_phase_offset_and_dark_bias() -> None:
    # 第 20 章反例：峰正好落在两个采样点之间。极值法漏峰，拟合仍能恢复振幅。
    phis = [k * math.pi / 4 for k in range(8)]
    values = [10 + 50 * (1 + 0.98 * math.cos(phi + math.pi / 8)) for phi in phis]
    naive = (max(values) - min(values)) / (max(values) + min(values) - 20)
    assert naive == pytest.approx(0.98 * math.cos(math.pi / 8))
    fit = stage12.fit_fringe(phis, values, dark_baseline=10)
    assert fit["visibility_fit"] == pytest.approx(0.98)
    assert fit["phi0_rad"] == pytest.approx(math.pi / 8)
    assert stage12.SimMZIBackend(0, 0, dark_cps=20, integration_ms=100).dark_mean == 2
    with pytest.raises(ValueError, match="直流"):
        stage12.fit_fringe(phis, values, dark_baseline=100)
    with pytest.raises(ValueError, match="相位覆盖"):
        stage12.fit_fringe([1] * 8, values)
    with pytest.raises(ValueError):
        stage12.fit_fringe(phis, values[:3])


def test_alarm_latches_once_no_more_writes_or_sweeps() -> None:
    backend = stage12.SimMZIBackend(0, 0, saturation=500)
    trace: list[dict] = []
    out = stage12.run_optimizer_tool(backend, trace=trace)
    assert not out["passed"] and out["status"] == "INTERLOCK_TRIPPED"
    assert out["alarms"] == 1 and out["violations"] == 0 and out["blocked"] == 0
    assert trace[-1]["event"] == "INTERLOCK_TRIPPED"
    assert trace[-2]["event"] == "signal" and trace[-2]["saturated"] is True
    assert backend.writes == backend.shots == 1
    # 重新构造网关仍不能清除同一模拟台的闭锁。
    fresh_gate = stage12.PhysicalSafetyInterlock(backend)
    assert not fresh_gate.safe_move("x", 0.1)["ok"]
    with pytest.raises(stage12.Halt, match="INTERLOCK_TRIPPED"):
        fresh_gate.measure_v()
    assert backend.writes == backend.shots == 1


@pytest.mark.parametrize("fault", ["missing", "nan", "timeout", "late_saturation"])
def test_telemetry_fault_aborts_without_later_writes(fault: str) -> None:
    class BrokenSensor(stage12.SimMZIBackend):
        def read_detectors(self):
            row = super().read_detectors()
            if fault == "missing":
                del row["saturated"]
            elif fault == "nan":
                row["I1"] = float("nan")
            elif fault == "timeout":
                raise TimeoutError()
            elif self.shots == 6:
                row["saturated"] = True
            return row

    backend = BrokenSensor(0.2, 0.1)
    out = stage12.run_optimizer_tool(backend)
    assert out["alarms"] == 1 and out["violations"] == 0 and not out["passed"]
    assert backend.writes == (6 if fault == "late_saturation" else 1)


def test_axis_step_limit_and_encoder_readback() -> None:
    backend = stage12.SimMZIBackend(0, 0, backlash=0.05)
    gate = stage12.PhysicalSafetyInterlock(backend, limit=0.4)
    for axis, delta in [("z", 0.1), ("x", float("nan")), ("x", True), ("y", 0.26)]:
        assert not gate.safe_move(axis, delta)["ok"]
    assert backend.writes == 0 and gate.blocked == 4
    gate.move_to("x", 0.3)
    assert gate.safe_move("x", 0.2)["error"] == "SOFT_LIMIT"
    gate.move_to("x", 0.0)
    assert backend.position("x") == pytest.approx(0.0)
    assert all(abs(e["delta"]) <= 0.25 for e in gate.trace if e["event"] == "move")


@pytest.mark.parametrize("budget", [0, 4, 10, 76])
def test_budget_exhaustion_never_claims_lock(budget: int) -> None:
    out = stage12.run_optimizer_tool(stage12.SimMZIBackend(0, 0), budget=budget)
    assert out["status"] == "BUDGET_EXHAUSTED" and not out["passed"]
    assert out["shots"] == budget


def test_independent_receipt_rejects_missing_frame_or_forged_score() -> None:
    trace: list[dict] = []
    row = stage12.run_optimizer_tool(stage12.SimMZIBackend(0.1, 0.2), trace=trace)
    assert stage12.verify_receipt(trace, row)
    assert not stage12.verify_receipt(trace[:-1], row)
    assert not stage12.verify_receipt(trace, dict(row, measured_v=0.2))


def test_perturbations_and_scores_are_hidden_from_policy() -> None:
    inputs = []

    def decide(measured):
        assert not ({"case", "true_v", "passed", "tx", "ty"} & measured.keys())
        inputs.append(measured)
        return stage12.rule_policy(measured)

    comparison = stage12.compare_policies(decide)
    assert len(inputs) == 3 and len({obs["previous_v"] for obs in inputs}) == 1
    adaptive = comparison["adaptive"]["trials"]
    assert [trial["action"] for trial in adaptive] == ["verify", "realign", "stop"]
    assert all(r["task_ok"] for r in adaptive)
    assert not adaptive[-1]["lock_verified"]
    for fixed in ("fixed_verify", "fixed_realign"):
        assert [r["observation"] for r in comparison[fixed]["trials"]] == inputs
        assert comparison[fixed]["trials"][-1]["status"] == "REJECTED"


def test_failed_benchmark_changes_summary_and_exit_verdict(monkeypatch) -> None:
    # S12 曾经把“做了 5 轮”和“通过 5 轮”都写成 5/5。
    def failed(_):
        return {"true_v": 0.8, "violations": 0}
    monkeypatch.setattr(stage12, "run_optimizer_tool", failed)
    result = stage12.run_demo(live=False)
    assert not result.passed
    assert result.summary["mzi_benchmark"]["scenarios"] == "0/5"
    assert "0/5" in result.final_answer and "5/5" not in result.final_answer


def test_tool_selection_and_default_offline(monkeypatch) -> None:
    seen = []

    def chat(messages, **kwargs):
        payload = json.loads(messages[-1]["content"].splitlines()[-1])
        assert "true_v" not in payload and "case" not in payload
        assert {t["function"]["name"] for t in kwargs["tools"]} == {"verify", "realign", "stop"}
        seen.append(payload)
        call = SimpleNamespace(name=stage12.rule_policy(payload), arguments={})
        return SimpleNamespace(tool_calls=[call], prompt_tokens=12, completion_tokens=2, cache_hit_tokens=0)

    client = SimpleNamespace(model="offline-test", chat=chat)
    monkeypatch.setattr(stage12, "make_client", lambda **kw: client)
    assert stage12.run_demo().passed and not seen
    result = stage12.run_demo(live=True)  # 仅在测试中替换为上方本地函数
    assert result.passed and len(seen) == 3 and result.prompt_tokens == 36


def test_blind_trials_record_nontrivial_parameter_range() -> None:
    report = stage12.blind_trials()
    assert report["passed"] == report["attempted"] == 50
    assert report["covered"] <= report["attempted"]
    assert report["total_reads"] <= 50 * stage12.BUDGET


def test_trace_can_be_regraded_without_simulator(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "trace.json"
    assert stage12.trace_exercise(path, check_only=False)
    monkeypatch.setattr(stage12, "SimMZIBackend", None)
    assert stage12.trace_exercise(path, check_only=True)
    packet = json.loads(path.read_text(encoding="utf-8"))
    assert "true_v" not in packet["measurement"]
    packet["trace"].pop(-1)
    path.write_text(json.dumps(packet), encoding="utf-8")
    assert not stage12.trace_exercise(path, check_only=True)


@pytest.mark.parametrize("tamper", ["same_read", "gap", "negative", "fraction", "bad_phase", "phase_pair"])
def test_reject_false_measurement_history(tamper: str) -> None:
    trace = []
    report = stage12.run_optimizer_tool(stage12.SimMZIBackend(*stage12.SCENARIOS[1]), trace=trace)
    assert stage12.verify_receipt(trace, report)
    start = trace.index({"event": "begin_verification"})
    frames = [r for r in trace[start:] if "read" in r]
    assert len(frames) == 77
    if tamper == "same_read":
        for row in trace:
            if "read" in row:
                row["read"] = 1
    elif tamper == "gap":
        frames[0]["read"] += 100
    elif tamper == "negative":
        frames[0]["I1"] = -1
    elif tamper == "fraction":
        frames[1]["I1"] = float(frames[1]["I1"])
    elif tamper == "bad_phase":
        trace[-2]["phi"] = float("nan")
    else:
        trace[-2]["phi"] = report["locked_phase_rad"] = math.pi
    assert not stage12.verify_receipt(trace, report)


@pytest.mark.parametrize("distortion", ["offset", "rmse"])
def test_fit_quality_cannot_be_hidden_by_correct_fundamental(distortion: str) -> None:
    # 同时修改相隔 π 的两个读数，基频投影不变，偏置或残差却会变大。
    class Ideal(stage12.SimMZIBackend):
        def _observe(self, signal1, signal2):
            return {"I1": round(signal1), "I2": round(signal2), "saturated": False}

    gate = stage12.PhysicalSafetyInterlock(Ideal(0, 0))
    report = stage12.verify_lock(gate)
    assert stage12.verify_receipt(gate.trace, report)
    frames = [r for r in gate.trace if r["event"] == "signal"][:8]
    # 每帧两路共 4000 计数。成对移 250 计数得到 0.125 的差分扰动。
    # 同方向偏移破坏均值，异向偏移破坏残差。两者都不改变可见度。
    for i, obs in enumerate(frames):
        if distortion == "offset":
            change = 0 if i % 4 == 0 else 250
        else:
            change = [0, 400, 0, -400][i % 4]
        obs["I1"] += change
        obs["I2"] -= change
    assert not stage12.verify_receipt(gate.trace, report)


def test_driver_exception_is_latched_before_next_move() -> None:
    class SensorDown(stage12.SimMZIBackend):
        def read_detectors(self):
            raise Exception("sensor down")
    backend = SensorDown(0, 0)
    gate = stage12.PhysicalSafetyInterlock(backend)
    assert not gate.safe_move("x", 0.1)["ok"]
    assert not gate.safe_move("x", 0.1)["ok"]
    assert gate.alarms == 1 and gate.violations == 0 and gate.tripped and backend.writes == 1
    assert gate.trace[-2]["event"] == "backend_error"


@pytest.mark.parametrize("fault", ["failed", "wrong_axis", "opposite", "too_far", "disagree"])
def test_bad_driver_receipt_blocks_followup(fault: str) -> None:
    class FaultyMotion(stage12.SimMZIBackend):
        def move_mirror(self, axis, delta_mrad):
            scale = {"opposite": -1, "too_far": 1.1}.get(fault, 1)
            receipt = super().move_mirror(axis, scale * delta_mrad)
            if fault == "failed":
                receipt["ok"] = False
            elif fault == "wrong_axis":
                receipt["axis"] = "y"
            elif fault == "disagree":
                receipt["applied"] = 0.05
            return receipt
    backend = FaultyMotion(0, 0)
    gate = stage12.PhysicalSafetyInterlock(backend)
    assert not gate.safe_move("x", 0.1)["ok"]
    assert not gate.safe_move("x", 0.1)["ok"]
    assert gate.tripped and gate.alarms == 1 and gate.violations == 0 and backend.writes == 1
    assert gate.trace[-2]["event"] == "move"
