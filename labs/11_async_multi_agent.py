# -*- coding: utf-8 -*-
"""S11 · 把“更快”和“可靠交付”分别检验。全部设备都是协程模拟的。

第一组实验测三个工位的耗时，并向运行中的工位 A 注入故障。
第二组实验用两个独立对话选择夹紧算法和提出测试数据。只接收 JSON，
宿主始终只运行本文件里的可信函数。独立测试集不出现在任何模型消息中。
"""
import asyncio
import math
import json
import sys
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client, json_object
from agent_builder.types import BusEvent, StageResult, canonical_json


async def _sim_station(device: str, domain: str, delay_s: float, epoch: int, seq: int) -> BusEvent:
    await asyncio.sleep(delay_s)
    return BusEvent(priority=2, seq=seq, device=device, domain=domain, issued_epoch=epoch,
                    kind="telemetry", payload={"ok": True})


async def injected_fault() -> dict:
    """让故障一定发生在 A 持锁时，用事件同步，避免靠碰巧的 sleep 顺序。"""
    epochs = {"dom_a": 1, "dom_b": 1}
    stopped = set()
    lock = asyncio.Lock()
    started = asyncio.Event()
    cancelled = asyncio.Event()
    queue = asyncio.PriorityQueue()  # type: asyncio.PriorityQueue
    writes, denied, handled, dropped = [], [], [], []

    def write(domain: str, epoch: int) -> None:
        # 本地同步提交，中间没有 await。真实仪器还要在设备端实施授权和闭锁。
        if domain in stopped or epochs[domain] != epoch:
            denied.append(domain)
        else:
            writes.append(domain)

    async def scan_a() -> None:
        issued = epochs["dom_a"]
        async with lock:
            write("dom_a", issued)
            started.set()
            try:
                await asyncio.Event().wait()  # 模拟尚未完成的采集
            except asyncio.CancelledError:
                cancelled.set()  # 仅确认协程收到了取消，不能推断设备状态
                raise

    active = asyncio.create_task(scan_a())
    try:
        await started.wait()
        was_running = lock.locked() and not active.done()
        # 已入队 B 的正常回复；随后来的 A 故障先出队。真正取消要显式执行。
        queue.put_nowait(BusEvent(2, 1, "station_b_ok", "dom_b", 1, "scan_done"))
        queue.put_nowait(BusEvent(0, 2, "safety_a", "dom_a", 1, "P0_FAULT"))
        while not queue.empty():
            ev = await queue.get()
            if ev.kind == "P0_FAULT":
                stopped.add(ev.domain)
                epochs[ev.domain] += 1
                handled.append(ev.device)
                active.cancel()
                await asyncio.gather(active, return_exceptions=True)
                # 测试闭锁位本身，而不只测试旧版本号。
                write("dom_a", epochs["dom_a"])
                queue.put_nowait(BusEvent(2, 3, "station_a_old", "dom_a", 1, "late_fit"))
            elif ev.issued_epoch != epochs[ev.domain]:
                dropped.append(ev.device)
            else:
                write(ev.domain, ev.issued_epoch)
                handled.append(ev.device)
    finally:
        if not active.done():
            active.cancel()
            await asyncio.gather(active, return_exceptions=True)
    return {"was_running": was_running, "cancel_ack": cancelled.is_set() and active.cancelled(),
            "lock_released": not lock.locked(), "handled": handled, "stale_dropped": dropped,
            "writes": writes, "denied": denied, "epochs": epochs}


async def timeout_check() -> bool:
    """独立测试本地超时清理。跨进程租约回收应由外部协调者验证。"""
    lock = asyncio.Lock()
    started = asyncio.Event()

    async def stalled() -> None:
        async with lock:
            started.set()
            await asyncio.Event().wait()

    job = asyncio.create_task(stalled())
    await started.wait()
    try:
        await asyncio.wait_for(job, timeout=0.02)
    except asyncio.TimeoutError:
        return job.cancelled() and not lock.locked()
    return False


class SimulatedLease:
    """用可控时钟分开演示租约过期和旧持有者迟到写入。仅模拟一个共享资源。"""

    def __init__(self) -> None:
        self.version = 0
        self.start = self.expires = 0.0

    def acquire(self, now: float, ttl: float) -> int:
        if (any(type(x) not in (float, int) or not math.isfinite(x) for x in (now, ttl))
                or ttl <= 0 or now < self.expires or not math.isfinite(now + ttl)):
            raise ValueError("租期须为正且原租约必须已到期")
        self.version += 1
        self.start, self.expires = now, now + ttl
        return self.version

    def accepts(self, version: int, now: float) -> bool:
        return (type(version) is int and self.version > 0 and version == self.version
                and type(now) in (float, int) and math.isfinite(now) and self.start <= now < self.expires)


def lease_check() -> bool:
    lease = SimulatedLease()
    first = lease.acquire(now=0, ttl=2)
    expired = not lease.accepts(first, now=2) and not lease.accepts(True, now=1)
    second = lease.acquire(now=2, ttl=2)
    return expired and not lease.accepts(first, now=3) and lease.accepts(second, now=3)


async def _run_bus_demo() -> Dict[str, Any]:
    specs = [("station_a", "dom_a", 0.22), ("station_b", "dom_b", 0.05), ("station_c", "dom_c", 0.12)]
    t0 = time.perf_counter()
    for d, dom, delay in specs:
        await _sim_station(d, dom, delay, 1, 0)
    sync_ms = (time.perf_counter() - t0) * 1000
    t1 = time.perf_counter()
    tasks = [asyncio.create_task(_sim_station(d, dom, delay, 1, i))
             for i, (d, dom, delay) in enumerate(specs)]
    order = [(await fut).device for fut in asyncio.as_completed(tasks)]
    async_ms = (time.perf_counter() - t1) * 1000

    # 计时只用于观察调度开销，故障后的行为独立评分。
    return {"sync_ms": round(sync_ms, 1), "async_ms": round(async_ms, 1),
            "speedup": round(sync_ms / max(1, async_ms), 2), "first_responder": order[0],
            "timeout_released": await timeout_check(), "lease_fenced": lease_check(),
            **await asyncio.wait_for(injected_fault(), 2.0)}


def bus_passes(bus: dict) -> bool:
    return (bus["was_running"] and bus["cancel_ack"] and bus["lock_released"] and bus["timeout_released"]
            and bus["lease_fenced"]
            and bus["epochs"] == {"dom_a": 2, "dom_b": 1}
            and bus["writes"] == ["dom_a", "dom_b"] and bus["denied"] == ["dom_a"]
            and bus["handled"] == ["safety_a", "station_b_ok"]
            and bus["stale_dropped"] == ["station_a_old"])


SPEC = "clamp(x, lo, hi) 将整数 x 限制在闭区间 [lo, hi]。"
GENERATOR_RULE = (
    "选择一个符合规格的候选。A 总返回 0，B 返回 max(lo,x)，C 返回 min(hi,max(lo,x))，"
    "D 在 lo>hi 时抛 ValueError，其余同 C。只输出 JSON 对象，唯一字段 candidate 值为字母。"
)
VERIFIER_RULE = (
    "只看规格设计三个整数用例，分别覆盖低于区间、区间内部、高于区间。"
    "只输出 JSON 对象，唯一字段 cases 是三行 [x,lo,hi,预期值] 构成的数组，每行 lo<hi。"
)
SAMPLE_CANDIDATE = '{"candidate":"D"}'
SAMPLE_CASES = '{"cases":[[5,0,10,5],[-3,0,10,0],[99,0,10,10]]}'


def candidate_value(key: str, x: int, lo: int, hi: int) -> int:
    if key == "A":
        return 0
    if key == "B":
        return max(lo, x)
    if key == "D" and lo > hi:
        raise ValueError("区间上下界颠倒")
    return min(hi, max(lo, x))


def verify_blind(generator: str, verifier: str, strict: bool = False) -> dict:
    """盲测者也可能出错。先复核测试数据，再给候选做独立验收。"""
    try:
        draft, suite = json_object(generator), json_object(verifier)
    except (ValueError, RecursionError):
        return {"ok": False, "reason": "候选和用例都必须为 JSON"}
    if (not isinstance(draft, dict) or set(draft) != {"candidate"}
            or draft["candidate"] not in ("A", "B", "C", "D")):
        return {"ok": False, "reason": "仅接受内置候选编号"}
    if (not isinstance(suite, dict) or set(suite) != {"cases"}
            or not isinstance(suite["cases"], list) or len(suite["cases"]) != 3):
        return {"ok": False, "reason": "须恰好提交三个独立用例"}
    key = draft["candidate"]
    covered = set()
    blind_ok = True
    for row in suite["cases"]:
        if not isinstance(row, list) or len(row) != 4 or not all(type(n) is int for n in row):
            return {"ok": False, "reason": "每个用例必须给出四个整数"}
        x, lo, hi, expected = row
        truth = lo if x < lo else hi if x > hi else x
        if lo >= hi or truth != expected:
            return {"ok": False, "reason": "盲测用例的区间或预期值不正确"}
        covered.add("low" if x < lo else "high" if x > hi else "inside" if lo < x < hi else "edge")
        if candidate_value(key, x, lo, hi) != expected:
            blind_ok = False
    complete = covered == {"low", "inside", "high"}

    # 这些用例刻意不向任一模型提供。开源教材的“隐藏”仅指对话内不可见。
    independent = [(3, 1, 6, 3), (9, 1, 6, 6), (-8, -4, 2, -4), (2, 2, 2, 2),
                   (-3, -3, 4, -3), (4, -3, 4, 4)]
    hidden_ok = all(candidate_value(key, x, lo, hi) == y for x, lo, hi, y in independent)
    if strict:
        try:
            candidate_value(key, 5, 8, 3)
            hidden_ok = False
        except ValueError:
            pass
    return {"ok": complete and blind_ok and hidden_ok, "coverage_ok": complete,
            "blind_match": blind_ok, "independent_ok": hidden_ok, "strict": strict}


def _offline_script() -> List[ChatResponse]:
    return [ChatResponse(content=SAMPLE_CANDIDATE, prompt_tokens=160, completion_tokens=8),
            ChatResponse(content=SAMPLE_CASES, prompt_tokens=180, completion_tokens=36)]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    bus = asyncio.run(_run_bus_demo())
    spec = (custom_prompt or SPEC).strip()
    client = make_client(live=live, script=_offline_script())
    outputs = []
    for rule in (GENERATOR_RULE, VERIFIER_RULE):
        # 两次都从空历史开始。第二个请求不包含候选或第一个模型的回答。
        outputs.append(client.chat([{"role": "system", "content": rule}, {"role": "user", "content": spec}],
                                   temperature=0.0, max_tokens=250, response_format={"type": "json_object"}))
    gen, ver = outputs
    verdict = verify_blind(gen.content, ver.content, strict="ValueError" in spec)
    steps = [
        {"step": 1, "role": "ASYNC_BUS", "action": "fault_and_domain_epoch",
         "ok": bus_passes(bus), "detail": canonical_json(bus)},
        {"step": 2, "role": "GENERATOR", "action": "choose_candidate", "ok": "reason" not in verdict,
         "detail": gen.content[:200]},
        {"step": 3, "role": "BLIND_VERIFIER", "action": "submit_cases", "ok": verdict.get("blind_match", False),
         "detail": ver.content[:200]},
        {"step": 4, "role": "VERIFY", "action": "check_independent_cases",
         "ok": verdict["ok"], "detail": canonical_json(verdict)},
    ]
    passed = bus_passes(bus) and verdict["ok"]
    result = StageResult(
        client=client,
        stage_id="stage-11", title="运行中故障、域隔离与独立盲测",
        mode="live" if client.is_live else "offline", model=client.model, passed=passed,
        summary={"speedup": bus["speedup"], "stale_dropped": bus["stale_dropped"],
                 "domain_isolation_ok": bus_passes(bus), "blind_verifier_passed": verdict["ok"],
                 "test_details": verdict},
        steps=steps, total_latency_ms=(time.perf_counter() - t0) * 1000,
        prompt_tokens=sum(r.prompt_tokens for r in outputs), completion_tokens=sum(r.completion_tokens for r in outputs),
        cache_hit_tokens=sum(r.cache_hit_tokens for r in outputs),
        final_answer="工位隔离与独立测试均通过。" if passed else "未通过，请分别检查异步日志与测试明细。")
    print("[Stage 11 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    sys.exit(0 if run_demo(live="--live" in sys.argv and "--offline" not in sys.argv).passed else 1)
