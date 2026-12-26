# -*- coding: utf-8 -*-
"""Stage 02 (Ch 02-03): Resilient Async Client, SSE Framing & KV Prefix Cache Probe.

Demonstrates:
- Incremental UTF-8 SSE byte-stream parsing (handles split multibyte Chinese chars)
- Bounded async concurrency with asyncio.Semaphore + wait_for + return_exceptions=True
- Real LLM streaming call (when live) plus KV Prefix Cache hit comparison
"""

import asyncio
import sys
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import STREAM_END, ChatResponse, make_client, parse_sse_byte_chunks
from agent_builder.types import StageResult


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(content="已收到稳定前缀，返回精简确认。", prompt_tokens=920, completion_tokens=16, cache_hit_tokens=0, latency_ms=11.0),
        ChatResponse(content="格式合规之后，仍须检查任务授权。", prompt_tokens=926, completion_tokens=18, cache_hit_tokens=0, latency_ms=9.0),
    ]


def _verify_split_utf8_sse() -> str:
    """Deliberately slice a 3-byte UTF-8 Chinese character across two TCP chunks."""
    full = b'data: {"choices":[{"delta":{"content":"\xe6\x99\xba\xe8\x83\xbd\xe4\xbd\x93"}}]}\n\ndata: [DONE]\n\n'
    mid = full.index(b"\xe8\x83\xbd") + 1  # cut right inside the UTF-8 sequence of '能'
    parts = []  # type: List[str]
    for ev in parse_sse_byte_chunks(iter([full[:mid], full[mid:]])):
        if ev is STREAM_END:
            break
        parts.append(ev["choices"][0]["delta"]["content"])
    return "".join(parts)


async def _bounded_probe(task_id: str, delay_s: float, sem: asyncio.Semaphore, fail: bool = False) -> Dict[str, Any]:
    async with sem:
        try:
            async def _work() -> str:
                await asyncio.sleep(delay_s)
                if fail:
                    raise ConnectionResetError("模拟网络瞬断")
                return "ok"

            status = await asyncio.wait_for(_work(), timeout=0.25)
            return {"task_id": task_id, "ok": True, "status": status}
        except asyncio.TimeoutError:
            return {"task_id": task_id, "ok": False, "status": "timeout"}
        except ConnectionResetError as exc:
            return {"task_id": task_id, "ok": False, "status": str(exc)}


async def _run_concurrent_probes() -> List[Dict[str, Any]]:
    sem = asyncio.Semaphore(2)
    jobs = [
        ("node_a", 0.05, False),
        ("node_b", 0.08, True),   # isolated error must NOT cancel peers
        ("node_c", 0.40, False),  # exceeds wait_for timeout=0.25
        ("node_d", 0.04, False),
    ]
    tasks = [asyncio.create_task(_bounded_probe(tid, d, sem, fl)) for tid, d, fl in jobs]
    raw_results = await asyncio.gather(*tasks, return_exceptions=True)
    normalized = []  # type: List[Dict[str, Any]]
    for item in raw_results:
        if isinstance(item, BaseException):
            normalized.append({"task_id": "unknown", "ok": False, "status": str(item)})
        else:
            normalized.append(item)
    return normalized


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    client = make_client(live=live, script=_offline_script())
    steps = []  # type: List[Dict[str, Any]]

    # 1. Verify incremental UTF-8 SSE framing under mid-character TCP slicing
    decoded = _verify_split_utf8_sse()
    assert decoded == "智能体", "UTF-8 分片解码失败: {}".format(decoded)
    steps.append({"step": 1, "role": "SSE", "action": "split_utf8_decode", "ok": True, "detail": "跨 chunk 截断中文仍完整还原为：{}".format(decoded)})

    # 2. Bounded asyncio concurrency with timeout & fault isolation
    probe_results = asyncio.run(_run_concurrent_probes())
    ok_count = sum(1 for r in probe_results if r["ok"])
    assert ok_count == 2
    steps.append({"step": 2, "role": "ASYNC", "action": "semaphore_gather", "ok": True, "detail": "4 路并发中 2 路成功，1 路异常隔离，1 路超时熔断，互不连坐。"})

    # 3. Static-prefix KV Cache test (three requests sharing one prefix)
    static_prefix = (
        "你是一位遵循确定性工程契约的自主智能体助手。"
        "以下为不变的系统规则与标准输出规范，请严格遵守："
        + " ".join(["规则{:02d}：所有数值结果须注明单位与适用边界，不得省略异常校验。".format(i) for i in range(1, 32)])
    )
    user_q = (custom_prompt or "请用一句话解释为什么动态时间戳不能放在 System Prompt 开头。").strip()
    r1 = client.chat([{"role": "system", "content": static_prefix}, {"role": "user", "content": user_q}], temperature=0.0, max_tokens=120)
    r2 = client.chat([{"role": "system", "content": static_prefix}, {"role": "user", "content": "请用一句话说明受限解码与业务校验的分工。"}], temperature=0.0, max_tokens=120)
    steps.append({
        "step": 3, "role": "LLM", "action": "prefix_cache_probe_1", "ok": True,
        "detail": "prompt={} tok, cache_hit={} tok | {}".format(r1.prompt_tokens if r1.usage_complete else '未知', r1.cache_hit_tokens if r1.cache_reported else '未知', r1.content[:100]),
    })
    steps.append({
        "step": 4, "role": "LLM", "action": "prefix_cache_probe_2", "ok": True,
        "detail": "prompt={} tok, cache_hit={} tok | {}".format(r2.prompt_tokens if r2.usage_complete else '未知', r2.cache_hit_tokens if r2.cache_reported else '未知', r2.content[:100]),
    })

    # 4. Real SSE stream request
    streamed_text, frame_count, stream_ms = client.stream_chat(
        [{"role": "system", "content": static_prefix},
         {"role": "user", "content": "请仅输出六个字：流式响应就绪"}], temperature=0.0, max_tokens=40
    )
    r3 = client.last_stream_usage
    third_hit = r3["cache_hit_tokens"]
    steps.append({
        "step": 5, "role": "STREAM", "action": "sse_live_stream", "ok": bool(streamed_text),
        "detail": "收到 {} 个 SSE 帧，耗时 {:.1f} ms，缓存读取 {} 词元，内容：{}".format(
            frame_count, stream_ms, third_hit if third_hit is not None else "未知", streamed_text[:60]),
    })

    total_ms = (time.perf_counter() - t0) * 1000.0
    # 相同前缀并不保证服务端命中。离线检查预录统计，在线如实记录是否命中。
    cache_ok = (all(not r.cache_reported or not r.usage_complete or 0 <= r.cache_hit_tokens <= r.prompt_tokens
                    for r in (r1, r2)) and
                (third_hit is None or r3["prompt_tokens"] is None or 0 <= third_hit <= r3["prompt_tokens"]))
    if not client.is_live:
        cache_ok = cache_ok and (r1.cache_hit_tokens, r2.cache_hit_tokens, third_hit) == (0, 0, 896)
    passed = (decoded == "智能体" and ok_count == 2 and streamed_text.strip() == "流式响应就绪"
              and cache_ok and frame_count > 0 and bool(r1.content.strip() and r2.content.strip()))
    result = StageResult(
        client=client,
        stage_id="stage-02",
        title="抗抖动异步客户端、SSE 分帧与前缀缓存",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={
            "utf8_sse_ok": decoded == "智能体",
            "async_isolated_ok": "{}/4".format(ok_count),
            "cache_observation": "实测" if client.is_live else "预录示例",
            "cache_hit_r2": r2.cache_hit_tokens if r2.cache_reported else None,
            "cache_write_r2": r2.cache_write_tokens,
            "cache_hit_r3": third_hit,
            "cache_write_r3": r3["cache_write_tokens"],
            "sse_frames": frame_count,
        },
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=r1.prompt_tokens + r2.prompt_tokens + (r3["prompt_tokens"] or 0),
        completion_tokens=r1.completion_tokens + r2.completion_tokens + (r3["completion_tokens"] or 0),
        cache_hit_tokens=r1.cache_hit_tokens + r2.cache_hit_tokens + (third_hit or 0),
        final_answer=r1.content,
    )
    print("[Stage 02 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
