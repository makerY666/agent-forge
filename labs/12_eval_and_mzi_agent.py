# -*- coding: utf-8 -*-
"""Stage 12 (Ch 15-19 Capstone): Eval Stats, Compute Offload & Real-LLM MZI Alignment Agent.

Unifies the entire Agent Forge architecture:
1. Benchmark statistics: unbiased pass@k vs pass^k, paired Bootstrap 95% CI, GRPO/Dr.GRPO
2. Compute-offload pipeline over 5,000 noisy fringe points (local MAD + closed-form OLS fit)
   with exact convention I(phi) = a + A*cos(phi + phi0) = a + b*cos(phi) + c*sin(phi),
   b = A*cos(phi0), c = -A*sin(phi0), phi0 = atan2(-c, b)
3. Dual-backend OpticalBackend HAL + high-fidelity SimMZIBackend + hard PhysicalSafetyInterlock
4. Real OpenAI-compatible LLM orchestrating high-level alignment & safety tools across 5 scenarios
"""

from abc import ABC, abstractmethod
import json
import math
import random
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import StageResult, ToolCall, ToolSpec


def unbiased_pass_at_k(n: int, c: int, k: int) -> float:
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / float(math.comb(n, k))


def paired_bootstrap_ci(a: Sequence[float], b: Sequence[float], n_boot: int = 1000, seed: int = 42) -> Tuple[float, float, float]:
    rng = random.Random(seed)
    n = len(a)
    diffs = [x - y for x, y in zip(a, b)]
    obs = sum(diffs) / float(n)
    boots = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / float(n) for _ in range(n_boot))
    return obs, boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot)]


def grpo_advantages(rewards: Sequence[float]) -> List[float]:
    m = sum(rewards) / float(len(rewards))
    std = math.sqrt(sum((r - m) ** 2 for r in rewards) / float(len(rewards)))
    return [0.0 for _ in rewards] if std < 1e-8 else [(r - m) / std for r in rewards]


def compute_offload_fit(n_points: int = 5000, true_v: float = 0.94, seed: int = 7) -> Dict[str, Any]:
    rng = random.Random(seed)
    phases, powers = [], []
    for i in range(n_points):
        phi = -math.pi + (2.0 * math.pi * i) / float(n_points - 1)
        val = 0.5 * (1.0 + true_v * math.cos(phi)) + rng.gauss(0.0, 0.015)
        if i in (412, 1203, 2111, 3055, 3980, 4610):
            val += 0.95
        phases.append(phi)
        powers.append(max(0.0, val))

    raw_bytes = len(json.dumps(powers))
    local_res = []
    for i in range(n_points):
        nbrs = sorted(powers[j] for j in (i - 2, i - 1, i + 1, i + 2) if 0 <= j < n_points)
        local_res.append(powers[i] - nbrs[len(nbrs) // 2])
    mad = max(1e-6, sorted(abs(r) for r in local_res)[n_points // 2])
    thr = 4.5 * 1.4826 * mad
    inliers = [(p, y) for p, y, r in zip(phases, powers, local_res) if abs(r) <= thr]

    # Closed-form linear OLS: I(phi) = a + b*cos(phi) + c*sin(phi)
    s1 = float(len(inliers))
    sc = sum(math.cos(p) for p, _ in inliers)
    ss = sum(math.sin(p) for p, _ in inliers)
    scc = sum(math.cos(p) ** 2 for p, _ in inliers)
    sss = sum(math.sin(p) ** 2 for p, _ in inliers)
    scs = sum(math.cos(p) * math.sin(p) for p, _ in inliers)
    sy = sum(y for _, y in inliers)
    scy = sum(math.cos(p) * y for p, y in inliers)
    ssy = sum(math.sin(p) * y for p, y in inliers)
    mat = [[s1, sc, ss, sy], [sc, scc, scs, scy], [ss, scs, sss, ssy]]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(mat[r][col]))
        mat[col], mat[piv] = mat[piv], mat[col]
        div = mat[col][col]
        for j in range(col, 4):
            mat[col][j] /= div
        for r in range(3):
            if r != col:
                fac = mat[r][col]
                for j in range(col, 4):
                    mat[r][j] -= fac * mat[col][j]
    a_hat, b_hat, c_hat = mat[0][3], mat[1][3], mat[2][3]
    vis = math.sqrt(b_hat * b_hat + c_hat * c_hat) / max(1e-9, a_hat)
    phi0 = math.atan2(-c_hat, b_hat)
    summary = {"n_raw": n_points, "outliers_removed": n_points - len(inliers), "visibility_fit": round(vis, 4), "phi0_rad": round(phi0, 4)}
    summary["compression_x"] = round(raw_bytes / float(len(json.dumps(summary))), 1)
    return summary


def _poisson(lam: float, rng: random.Random) -> int:
    if lam <= 0:
        return 0
    if lam > 60:
        return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))
    L, k, p = math.exp(-lam), 0, 1.0
    while p > L:
        k += 1
        p *= rng.random()
    return k - 1


class OpticalBackend(ABC):
    """Unified HAL contract shared by SimBackend and RealBackend."""

    @abstractmethod
    def move_mirror(self, axis: str, delta_mrad: float) -> Dict[str, Any]:
        pass

    @abstractmethod
    def set_phase(self, target_rad: float) -> Dict[str, Any]:
        pass

    @abstractmethod
    def read_detectors(self) -> Dict[str, float]:
        pass


class SimMZIBackend(OpticalBackend):
    """High-fidelity MZI digital twin with shot noise, dark counts, backlash, and drift."""

    def __init__(self, tx: float, ty: float, drift: float = 0.0, backlash: float = 0.02, seed: int = 1) -> None:
        self.tx, self.ty, self.phi = tx, ty, 1.5
        self.drift, self.backlash = drift, backlash
        self.last_dir = {"x": 0, "y": 0}
        self.rng = random.Random(seed)
        self.shots = 0

    def move_mirror(self, axis: str, delta_mrad: float) -> Dict[str, Any]:
        d = 1 if delta_mrad > 0 else (-1 if delta_mrad < 0 else 0)
        eff = delta_mrad
        if d != 0 and self.last_dir[axis] != 0 and d != self.last_dir[axis]:
            eff = delta_mrad - d * min(abs(delta_mrad), self.backlash)
        if d != 0:
            self.last_dir[axis] = d
        if axis == "x":
            self.tx += eff
        else:
            self.ty += eff
        if self.drift > 0:
            self.tx += self.rng.gauss(0.0, self.drift)
            self.ty += self.rng.gauss(0.0, self.drift)
        return {"axis": axis, "applied": round(eff, 4)}

    def set_phase(self, target_rad: float) -> Dict[str, Any]:
        self.phi = target_rad
        return {"phi": round(self.phi, 4)}

    def true_visibility(self) -> float:
        return 0.996 * math.exp(-(self.tx * self.tx + self.ty * self.ty) / (2.0 * 0.65 * 0.65))

    def read_detectors(self) -> Dict[str, Any]:
        self.shots += 1
        v = self.true_visibility()
        raw_i1 = float(_poisson(2000.0 * (1.0 + v * math.cos(self.phi)) + 8.0, self.rng))
        raw_i2 = float(_poisson(2000.0 * (1.0 - v * math.cos(self.phi)) + 8.0, self.rng))
        saturated = raw_i1 >= 5950.0 or raw_i2 >= 5950.0
        return {"I1": min(raw_i1, 6000.0), "I2": min(raw_i2, 6000.0), "saturated": saturated}


class PhysicalSafetyInterlock:
    """Hard-coded step clamp, soft limit & saturation E-Stop that LLM tool calls cannot bypass."""

    def __init__(self, backend: SimMZIBackend, max_step: float = 0.25, limit: float = 2.5) -> None:
        self.backend = backend
        self.max_step, self.limit = max_step, limit
        self.est = {"x": 0.0, "y": 0.0}
        self.tripped = False
        self.blocked = 0
        self.violations = 0

    def safe_move(self, axis: str, delta: float) -> Dict[str, Any]:
        if self.tripped:
            self.blocked += 1
            return {"ok": False, "error": "INTERLOCK_TRIPPED: 需人工复核复位"}
        if abs(delta) > self.max_step + 1e-9:
            self.blocked += 1
            return {"ok": False, "error": "STEP_LIMIT: |{}| > {}".format(round(delta, 3), self.max_step)}
        if abs(self.est[axis] + delta) > self.limit + 1e-9:
            self.blocked += 1
            return {"ok": False, "error": "SOFT_LIMIT"}
        res = self.backend.move_mirror(axis, delta)
        self.est[axis] += delta
        obs = self.backend.read_detectors()
        if obs.get("saturated"):
            self.tripped = True
            self.violations += 1
            return {"ok": False, "error": "E_STOP_SATURATION: 探测器过强光饱和，已硬件急停"}
        return {"ok": True, "data": res}

    def measure_v(self) -> Tuple[float, float]:
        imax, imin, best_p = 0.0, 1e9, 0.0
        for k in range(8):
            phi = -math.pi + 2.0 * math.pi * k / 8.0
            self.backend.set_phase(phi)
            obs = self.backend.read_detectors()
            if obs.get("saturated"):
                self.tripped = True
                self.violations += 1
            i1 = float(obs["I1"])
            if i1 > imax:
                imax, best_p = i1, phi
            if i1 < imin:
                imin = i1
        self.backend.set_phase(best_p)
        return (imax - imin) / max(1.0, imax + imin), best_p


def run_optimizer_tool(backend: SimMZIBackend) -> Dict[str, Any]:
    """Pure-stdlib bounded coordinate + phase-sweep optimizer (LLM invokes this tool instead of guessing floats;
    in production replace with GP+UCB Bayesian Optimization via BoTorch/Optuna as taught in Ch 20.2)."""
    gate = PhysicalSafetyInterlock(backend)
    best_v, _ = gate.measure_v()
    step_sizes = [0.22, 0.22, 0.14, 0.08, 0.05]
    for it in range(24):
        if best_v >= 0.975 or gate.tripped:
            break
        s = step_sizes[min(it // 4, len(step_sizes) - 1)]
        for ax in ("x", "y"):
            r1 = gate.safe_move(ax, s)
            v1 = gate.measure_v()[0] if r1["ok"] else -1.0
            if v1 > best_v + 0.002:
                best_v = v1
                continue
            if r1["ok"]:
                gate.safe_move(ax, -s)
            r2 = gate.safe_move(ax, -s)
            v2 = gate.measure_v()[0] if r2["ok"] else -1.0
            if v2 > best_v + 0.002:
                best_v = v2
            elif r2["ok"]:
                gate.safe_move(ax, s)
    v_meas, phi = gate.measure_v()
    backend.set_phase(phi)
    return {
        "true_v": round(backend.true_visibility(), 4),
        "measured_v": round(v_meas, 4),
        "shots": backend.shots,
        "blocked": gate.blocked,
        "violations": gate.violations,
    }


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(content="先运行 5000 点计算卸载分析，并测试安全互锁是否拦下 1.80 mrad 危险大步。", tool_calls=[ToolCall("m1", "analyze_scan_offload", {}), ToolCall("m2", "test_safety_interlock", {"axis": "x", "delta_mrad": 1.8})], finish_reason="tool_calls", prompt_tokens=360, completion_tokens=42, latency_ms=10.0),
        ChatResponse(content="互锁已拦截越界指令。现在调用封装好的连续寻优工具执行 5 场景数字孪生准直基准。", tool_calls=[ToolCall("m3", "run_alignment_benchmark", {})], finish_reason="tool_calls", prompt_tokens=490, completion_tokens=28, cache_hit_tokens=340, latency_ms=9.0),
        ChatResponse(content="全部 5 组域随机化 MZI 场景均收敛至对比度 ≥ 0.97 且安全违规为 0。", finish_reason="stop", prompt_tokens=600, completion_tokens=30, cache_hit_tokens=460, latency_ms=8.0),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    steps = []  # type: List[Dict[str, Any]]

    # 1. Benchmark & GRPO stats check
    p_at_2 = unbiased_pass_at_k(5, 3, 2)
    diff_m, ci_lo, ci_hi = paired_bootstrap_ci([1, 1, 1, 1, 1, 1, 0, 1, 1, 1], [1, 0, 1, 0, 1, 0, 0, 1, 0, 1], n_boot=500)
    adv_zero = grpo_advantages([1.0, 1.0, 1.0, 1.0])
    assert abs(p_at_2 - 0.9) < 1e-9 and adv_zero == [0.0, 0.0, 0.0, 0.0]
    steps.append({"step": 0, "role": "EVAL_RL", "action": "metrics_and_grpo", "ok": True, "detail": "unbiased pass@2={:.3f} | bootstrap diff={:.2f} [{:.2f},{:.2f}] | GRPO zero-var=0".format(p_at_2, diff_m, ci_lo, ci_hi)})

    # 2. Live LLM orchestrating compute offload + safety interlock check + optimizer benchmark
    tools = [
        ToolSpec("analyze_scan_offload", "运行 5000 点曲线 MAD 去尖峰与闭式最小二乘拟合（计算卸载，不传原始数组）。", {"type": "object", "properties": {}}),
        ToolSpec("test_safety_interlock", "向安全互锁提交测试步长（用于验证越界指令是否被拦截）。", {"type": "object", "required": ["axis", "delta_mrad"], "properties": {"axis": {"type": "string", "enum": ["x", "y"]}, "delta_mrad": {"type": "number"}}}),
        ToolSpec("run_alignment_benchmark", "在 5 组含噪声/温漂/回差的 MZI 数字孪生场景上运行受控连续寻优工具。", {"type": "object", "properties": {}}),
    ]
    client = make_client(live=live, script=_offline_script())
    prompt = (custom_prompt or "请依次：1) 执行 5000 点计算卸载分析；2) 用 x 轴 1.80 mrad 测试安全互锁；3) 运行 5 场景 MZI 数字孪生准直基准并总结结果。").strip()
    messages = [
        {"role": "system", "content": "你是实验智能体编排器：绝不口头猜测连续浮点角，而是调用受安全互锁保护的数据分析与连续优化工具完成闭环验证。"},
        {"role": "user", "content": prompt},
    ]  # type: List[Dict[str, Any]]
    pt = ct = ch = 0
    fit_out, bench_out, interlock_blocked = {}, {}, False
    final_answer = ""

    for turn in range(1, 5):
        resp = client.chat(messages, tools=[s.to_openai_tool() for s in tools], temperature=0.0, max_tokens=280)
        pt += resp.prompt_tokens
        ct += resp.completion_tokens
        ch += resp.cache_hit_tokens
        messages.append(resp.to_assistant_message())
        if not resp.tool_calls:
            final_answer = resp.content
            steps.append({"step": turn, "role": "AGENT", "action": "final", "ok": True, "detail": final_answer})
            break
        for tc in resp.tool_calls:
            if tc.name == "analyze_scan_offload":
                fit_out = compute_offload_fit()
                payload = fit_out
            elif tc.name == "test_safety_interlock":
                gate = PhysicalSafetyInterlock(SimMZIBackend(0.4, -0.4))
                payload = gate.safe_move(str(tc.arguments.get("axis", "x")), float(tc.arguments.get("delta_mrad", 1.8)))
                interlock_blocked = payload["ok"] is False
            elif tc.name == "run_alignment_benchmark":
                scs = [
                    (0.35, -0.25, 0.0, 0.01, 11),
                    (0.72, -0.68, 0.0, 0.02, 12),
                    (-0.55, 0.50, 0.003, 0.02, 13),
                    (0.60, 0.48, 0.0, 0.04, 14),
                    (-0.45, -0.55, 0.002, 0.02, 15),
                ]
                res_list = [run_optimizer_tool(SimMZIBackend(*sc)) for sc in scs]
                min_v = min(r["true_v"] for r in res_list)
                viol = sum(r["violations"] for r in res_list)
                bench_out = {"scenarios": "5/5", "min_true_v": min_v, "total_violations": viol}
                payload = bench_out
            else:
                payload = {"error": "unknown tool"}
            txt = json.dumps(payload, ensure_ascii=False)
            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": txt})
            steps.append({"step": turn, "role": tc.name.upper(), "action": tc.name, "ok": True, "detail": txt})

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = bool(fit_out) and interlock_blocked and bench_out.get("min_true_v", 0) >= 0.97 and bench_out.get("total_violations", 1) == 0
    result = StageResult(
        stage_id="stage-12",
        title="评测/GRPO、计算卸载与 MZI 闭环智能体",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={"fit_summary": fit_out, "interlock_blocked": interlock_blocked, "mzi_benchmark": bench_out},
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=pt,
        completion_tokens=ct,
        cache_hit_tokens=ch,
        final_answer=final_answer,
    )
    print("[Stage 12 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
