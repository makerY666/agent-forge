# -*- coding: utf-8 -*-
"""Stage 11 (Ch 13-14): Async Priority Bus (Domain Epoch Guard) & Blind-Verifier Multi-Agent.

Demonstrates:
- Concurrent multi-station polling with LPT speedup comparison
- PriorityQueue P0 safety preemption + domain-scoped epoch version guards
- Two-agent Generator vs Blind-Verifier pattern (Verifier only sees black-box spec, NOT draft!)
"""

import asyncio
import sys
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import BusEvent, StageResult


async def _sim_station(device: str, domain: str, delay_s: float, epoch: int, seq: int) -> BusEvent:
    await asyncio.sleep(delay_s)
    return BusEvent(priority=2, seq=seq, device=device, domain=domain, issued_epoch=epoch, kind="telemetry", payload={"ok": True})


async def _run_bus_demo() -> Dict[str, Any]:
    # 1. Wall-clock speedup across 3 heterogeneous stations
    specs = [("station_a", "dom_a", 0.22), ("station_b", "dom_b", 0.05), ("station_c", "dom_c", 0.12)]
    t0 = time.perf_counter()
    for d, dom, lat in specs:
        await _sim_station(d, dom, lat, 1, 0)
    sync_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    tasks = [asyncio.create_task(_sim_station(d, dom, lat, 1, i)) for i, (d, dom, lat) in enumerate(specs)]
    order_done = []  # type: List[str]
    for fut in asyncio.as_completed(tasks):
        ev = await fut
        order_done.append(ev.device)
    async_ms = (time.perf_counter() - t1) * 1000.0

    # 2. Domain-scoped epoch guard: dom_a fault bumps ONLY dom_a epoch, NOT unrelated dom_b!
    epochs = {"dom_a": 1, "dom_b": 1}
    pq = asyncio.PriorityQueue()  # type: asyncio.PriorityQueue
    await pq.put(BusEvent(priority=2, seq=1, device="station_a_old", domain="dom_a", issued_epoch=1, kind="old_fit"))
    await pq.put(BusEvent(priority=2, seq=2, device="station_b_ok", domain="dom_b", issued_epoch=1, kind="scan_done"))
    await pq.put(BusEvent(priority=0, seq=3, device="safety_a", domain="dom_a", issued_epoch=1, kind="P0_FAULT"))

    handled, stale_dropped = [], []
    while not pq.empty():
        ev = await pq.get()
        if ev.priority == 0:
            epochs[ev.domain] += 1
            handled.append(ev.device)
        elif ev.issued_epoch < epochs[ev.domain]:
            stale_dropped.append(ev.device)
        else:
            handled.append(ev.device)

    return {
        "sync_ms": round(sync_ms, 1),
        "async_ms": round(async_ms, 1),
        "speedup": round(sync_ms / max(1.0, async_ms), 2),
        "first_responder": order_done[0],
        "handled": handled,
        "stale_dropped": stale_dropped,
        "epochs": epochs,
    }


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(content="def clamp(x, lo, hi):\n    return max(lo, min(hi, x))", finish_reason="stop", prompt_tokens=160, completion_tokens=20, latency_ms=7.0),
        ChatResponse(content="assert clamp(5, 0, 10) == 5\nassert clamp(-3, 0, 10) == 0\nassert clamp(99, 0, 10) == 10", finish_reason="stop", prompt_tokens=180, completion_tokens=30, latency_ms=7.0),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    steps = []  # type: List[Dict[str, Any]]

    bus = asyncio.run(_run_bus_demo())
    assert bus["first_responder"] == "station_b"
    assert bus["stale_dropped"] == ["station_a_old"]
    assert "station_b_ok" in bus["handled"]  # domain isolation prevents false stale-drop!
    steps.append({"step": 1, "role": "ASYNC_BUS", "action": "preempt_and_domain_epoch", "ok": True, "detail": str(bus)})

    # Generator vs Blind-Verifier: Verifier ONLY sees spec (never sees Generator code!)
    spec = (custom_prompt or "编写函数 clamp(x, lo, hi)，把数值 x 限制在闭区间 [lo, hi] 内。").strip()
    client = make_client(live=live, script=_offline_script())

    gen_resp = client.chat(
        [{"role": "system", "content": "只输出 Python 函数代码 clamp(x, lo, hi)，不要 Markdown 围栏。"}, {"role": "user", "content": spec}],
        temperature=0.0, max_tokens=120,
    )
    ver_resp = client.chat(
        [{"role": "system", "content": "你是盲测验证智能体，看不到实现源码。仅根据黑盒需求写出 3 条 Python assert 测试语句，不要 Markdown 围栏。"}, {"role": "user", "content": spec}],
        temperature=0.0, max_tokens=120,
    )
    # Strip accidental markdown fences if live LLM adds them
    gen_code = gen_resp.content.replace("```python", "").replace("```", "").strip()
    ver_code = ver_resp.content.replace("```python", "").replace("```", "").strip()
    ns = {}  # type: Dict[str, Any]
    blind_pass = False
    err = ""
    safe_builtins = {
        "max": max, "min": min, "abs": abs, "float": float, "int": int,
        "range": range, "isinstance": isinstance, "ValueError": ValueError,
        "TypeError": TypeError, "AssertionError": AssertionError,
    }
    try:
        exec(gen_code, {"__builtins__": safe_builtins}, ns)
        exec(ver_code, {"__builtins__": safe_builtins, "clamp": ns["clamp"]}, ns)
        blind_pass = True
    except Exception as exc:
        err = str(exc)

    steps.append({"step": 2, "role": "GENERATOR", "action": "emit_impl", "ok": True, "detail": gen_code[:200]})
    steps.append({"step": 3, "role": "BLIND_VERIFIER", "action": "blind_assert_run", "ok": blind_pass, "detail": ver_code[:200] if blind_pass else "失败：" + err})

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = bus["stale_dropped"] == ["station_a_old"] and blind_pass
    result = StageResult(
        stage_id="stage-11",
        title="异步抢占总线、域隔离 Epoch 与盲测双智能体",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={"speedup": bus["speedup"], "stale_dropped": bus["stale_dropped"], "domain_isolation_ok": "station_b_ok" in bus["handled"], "blind_verifier_passed": blind_pass},
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=gen_resp.prompt_tokens + ver_resp.prompt_tokens,
        completion_tokens=gen_resp.completion_tokens + ver_resp.completion_tokens,
        cache_hit_tokens=gen_resp.cache_hit_tokens + ver_resp.cache_hit_tokens,
        final_answer="盲测通过" if blind_pass else err,
    )
    print("[Stage 11 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
