"""主流生态对照 S02：使用 httpx.AsyncClient + asyncio.TaskGroup + Full Jitter + 官方 AsyncOpenAI 流式客户端。

安装与运行：
    uv sync
    uv run python labs_ecosystem/02_httpx_async_client.py

对比 labs/02_async_resilient_client.py（纯标准库 urllib 阻塞请求）：
- 用 httpx.AsyncClient 和本机 MockTransport 演练可重复的 HTTP 响应
- Python 3.11+ asyncio.TaskGroup 结构化并发 + asyncio.Semaphore + asyncio.timeout
- 有 Retry-After 时遵守等待时间，超预算则延期。否则采用 Full Jitter 退避
"""

from __future__ import annotations

import asyncio
import random
import sys
from pathlib import Path
from typing import Any

import httpx
from openai import AsyncOpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs"))
from agent_builder.llm_client import detect_live_config, parse_retry_after


async def request_with_full_jitter(
    client: httpx.AsyncClient,
    url: str,
    *,
    max_retries: int = 3,
    base_delay_s: float = 0.5,
) -> httpx.Response:
    """真正异步的 429/5xx 抗抖动重试：严格区分不可重试 4xx 与瞬时故障。"""
    for attempt in range(max_retries):
        try:
            resp = await client.get(url)
            if resp.status_code in (400, 401, 403, 404, 422):
                resp.raise_for_status()
            if resp.status_code in (429, 500, 502, 503, 504):
                if attempt == max_retries - 1:
                    resp.raise_for_status()
                retry_after = parse_retry_after(resp.headers.get("Retry-After"))
                if retry_after is not None and retry_after > 15:
                    raise RuntimeError("预算内无法遵守 Retry-After，请稍后重新发起。")
                delay = (retry_after if retry_after is not None
                         else random.uniform(0.0, min(15.0, base_delay_s * (2 ** attempt))))
                await asyncio.sleep(delay)
                continue
            resp.raise_for_status()
            return resp
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(random.uniform(0.0, min(15.0, base_delay_s * (2 ** attempt))))
    raise RuntimeError("unreachable")


async def poll_instruments_concurrently(endpoints: list[tuple[str, float]]) -> list[dict[str, Any]]:
    """使用 Semaphore + asyncio.timeout 并发轮询多台实验仪器网关，单节点故障不拖死整组。"""
    sem = asyncio.Semaphore(2)
    results: list[dict[str, Any]] = []

    async def _probe_one(name: str, simulated_latency: float) -> None:
        async with sem:
            try:
                async with asyncio.timeout(0.25):
                    await asyncio.sleep(simulated_latency)
                results.append({"instrument": name, "ok": True, "latency_s": simulated_latency})
            except TimeoutError:
                results.append({"instrument": name, "ok": False, "error": "timeout"})

    async with asyncio.TaskGroup() as tg:
        for name, lat in endpoints:
            tg.create_task(_probe_one(name, lat))
    return results


async def stream_llm_with_usage() -> None:
    """使用官方 AsyncOpenAI 异步流式读取，并启用 stream_options 获取精确 Token 与缓存命中统计。"""
    api_key, base_url, model = detect_live_config()
    if not api_key:
        raise SystemExit("没有配置密钥。请去掉 --live 后继续离线练习。")
    async with AsyncOpenAI(api_key=api_key, base_url=base_url) as client:
        # 这里演示不含工具的单次文本流，明确使用 Chat Completions。
        stream = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "用一句话解释异步事件循环中 time.sleep() 的影响。"}],
            stream=True,
            stream_options={"include_usage": True},
        )
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                print(chunk.choices[0].delta.content, end="", flush=True)
            if chunk.usage:
                print(f"\n[usage] prompt={chunk.usage.prompt_tokens}, completion={chunk.usage.completion_tokens}")


async def demo_full_jitter_mock() -> dict[str, Any]:
    """用 httpx.MockTransport 实测 request_with_full_jitter：429->503->200 自动恢复，400 立即快速失败。"""
    attempts = {"retry_path": 0, "bad_request": 0}

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/telemetry":
            attempts["retry_path"] += 1
            if attempts["retry_path"] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": "rate_limited"})
            if attempts["retry_path"] == 2:
                return httpx.Response(503, json={"error": "upstream_busy"})
            return httpx.Response(200, json={"status": "ok", "power_mw": 1.24})
        attempts["bad_request"] += 1
        return httpx.Response(400, json={"error": "invalid_axis"})

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://mock.lab.local") as client:
        ok_resp = await request_with_full_jitter(client, "/telemetry", max_retries=3, base_delay_s=0.02)
        bad_failed_fast = False
        try:
            await request_with_full_jitter(client, "/bad", max_retries=3, base_delay_s=0.02)
        except httpx.HTTPStatusError as exc:
            bad_failed_fast = exc.response.status_code == 400 and attempts["bad_request"] == 1

    return {
        "ok_status": ok_resp.status_code,
        "retry_attempts": attempts["retry_path"],
        "bad_400_failed_fast": bad_failed_fast,
    }


async def main() -> None:
    jitter_summary = await demo_full_jitter_mock()
    print("Full Jitter 抗抖动重试验证：", jitter_summary)
    res = await poll_instruments_concurrently([
        ("power_meter_1", 0.05),
        ("piezo_stage_a", 0.08),
        ("stalled_camera", 0.45),  # 超时被独立熔断
        ("shutter_ctrl", 0.04),
    ])
    print("并发仪器轮询结果：", res)
    if "--live" in sys.argv and "--offline" not in sys.argv:
        await stream_llm_with_usage()


if __name__ == "__main__":
    asyncio.run(main())
