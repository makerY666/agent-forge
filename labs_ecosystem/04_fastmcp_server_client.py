"""主流生态对照 S04：使用官方 mcp v2 Python SDK (MCPServer) 编写真实 MCP Server（支持 stdio 与 2026-07-28 无状态 Streamable HTTP）。

安装与运行：
    uv sync
    uv run python labs_ecosystem/04_fastmcp_server_client.py --probe  # 本地新旧协议对照
    # 方式一：本地标准输入输出（供 Claude Desktop / Codex CLI / 本地客户端拉起）
    uv run python labs_ecosystem/04_fastmcp_server_client.py --stdio
    # 方式二：2026-07-28 无状态单端点 Streamable HTTP（Mcp-Method / Mcp-Name + JSON 直回）
    uv run python labs_ecosystem/04_fastmcp_server_client.py --http
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import sys
from typing import Literal

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

# 官方 mcp v2 MCPServer 实例：自动生成 JSON-RPC 2.0 握手、inputSchema 与 result.isError 业务错误通道
mcp = MCPServer(
    name="quantum-lab-telemetry",
    instructions="实验室遥测与只读诊断服务：读取通道光功率前，优先查看 lab://status/runtime 只读资源。",
)

CHANNEL_READINGS = {1: 0.982, 2: 0.018}


@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def read_detector_channel(channel: Literal[1, 2]) -> dict[str, float | int]:
    """读取指定编号单光子探测器通道的当前归一化读数（仅支持通道 1 或 2）。

    当调用方传入非法通道时，MCPServer 会将其封装为 result.isError=true 返回给 LLM 自纠，
    而不是用顶层协议错误打断整条会话。
    """
    if channel not in CHANNEL_READINGS:
        raise ValueError("参数错误：channel 仅支持 1 或 2，请修正后重试。")
    return {"channel": channel, "normalized_power": CHANNEL_READINGS[channel]}


@mcp.resource("lab://status/runtime")
def get_runtime_status() -> str:
    """将只读健康状态暴露为 MCP Resource，避免无谓膨胀工具列表。"""
    return json.dumps(
        {
            "state": "healthy",
            "active_interlock": "NORMAL",
            "rate_limit_rpm": 60,
            "a2a_card_url": "/.well-known/agent-card.json",
        },
        ensure_ascii=False,
    )


@mcp.prompt()
def incident_triage_template(symptom: str) -> str:
    """通过 Prompt 原语封装标准化排障流程，供用户显式触发。"""
    return (
        f"请排查以下实验系统异常：{symptom}\n"
        "1. 先读取只读资源 lab://status/runtime 核实互锁状态；\n"
        "2. 分别调用 read_detector_channel(1) 与 read_detector_channel(2) 对比两路读数；\n"
        "3. 输出结构化诊断报告，明确区分已证实事实与待验证假设。"
    )


async def probe_stdio() -> dict[str, str]:
    """每次启动全新子进程，观察两种版本如何在同一种传输上工作。"""
    versions = {}
    for discovery in ("discover", "initialize"):
        params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).resolve()), "--stdio"])
        async with stdio_client(params) as streams:
            async with ClientSession(*streams, read_timeout_seconds=10) as session:
                if discovery == "discover":
                    await session.discover()
                else:
                    await session.initialize()
                names = [t.name for t in (await session.list_tools()).tools]
                good = await session.call_tool("read_detector_channel", {"channel": 1})
                bad = await session.call_tool("read_detector_channel", {"channel": 9})
                if names != ["read_detector_channel"] or good.is_error or not bad.is_error or "0.982" not in str(good):
                    raise RuntimeError("端到端验证失败")
                versions[discovery] = session.protocol_version
                print(discovery, session.protocol_version, names, "channel=1", good.is_error, "channel=9", bad.is_error)
    return versions


if __name__ == "__main__":
    if "--probe" in sys.argv:
        asyncio.run(probe_stdio())
    elif "--http" in sys.argv:
        # MCP 2026-07-28 无状态 Streamable HTTP：单次 POST（支持 Mcp-Method / Mcp-Name 路由头与 json_response）
        mcp.run(transport="streamable-http", stateless_http=True, json_response=True)
    elif "--stdio" in sys.argv:
        mcp.run(transport="stdio")
    else:
        print("MCPServer (mcp v2) 定义校验通过！请传入 --stdio 或 --http 启动真实 MCP 服务端。")
