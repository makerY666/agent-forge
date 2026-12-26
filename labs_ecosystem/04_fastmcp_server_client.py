"""S04 · 连接进程：使用官方 mcp v2 Python SDK (MCPServer) 编写真实 MCP Server（支持 stdio 与 2026-07-28 无状态 Streamable HTTP）。

安装与运行：
    uv sync --locked --active --inexact
    python labs_ecosystem/04_fastmcp_server_client.py --probe  # 本地新旧协议对照
    # 方式一：本地标准输入输出（供 Claude Desktop / Codex CLI / 本地客户端拉起）
    python labs_ecosystem/04_fastmcp_server_client.py --stdio
    # 方式二：2026-07-28 无状态单端点 Streamable HTTP（Mcp-Method / Mcp-Name + JSON 直回）
    python labs_ecosystem/04_fastmcp_server_client.py --http
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Annotated

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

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
def read_detector_channel(channel: Annotated[int, Field(strict=True, ge=1, le=2)]) -> dict[str, float | int]:
    """读取模拟通道的归一化功率。通道编号只接受整数 1 或 2。

    当调用方传入非法通道时，MCPServer 会将其封装为 result.isError=true 返回给 LLM 自纠，
    而不是用顶层协议错误打断整条会话。
    """
    # MCP 入口用 strict=True 防止参数被自动转换。直接在 Python 中调用这个函数
    # 不会自动检查注解，仍需检验原始类型。True == 1 == 1.0，单查字典键不够。
    if type(channel) is not int or channel not in CHANNEL_READINGS:
        raise ValueError("参数错误：channel 只接受整数 1 或 2。")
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


async def probe_stdio(server_file: Path | None = None) -> dict[str, str]:
    """每次启动全新子进程，观察两种版本如何在同一种传输上工作。"""
    versions = {}
    args = [str(server_file.resolve())] if server_file else [str(Path(__file__).resolve()), "--stdio"]
    print("启动本地服务文件", args[0])
    for discovery in ("discover", "initialize"):
        params = StdioServerParameters(command=sys.executable, args=args)
        async with stdio_client(params) as streams:
            async with ClientSession(*streams, read_timeout_seconds=10) as session:
                if discovery == "discover":
                    await session.discover()
                else:
                    await session.initialize()
                names = [t.name for t in (await session.list_tools()).tools]
                if names != ["read_detector_channel"]:
                    raise RuntimeError(f"工具清单与预期不符：{names}")
                versions[discovery] = session.protocol_version
                print(discovery, session.protocol_version, names)
                # 先试四个应被拒绝的输入，再读两个合法通道，确认会话仍可用。
                for channel in (True, 1.0, "1", 9, 1, 2):
                    reply = await session.call_tool("read_detector_channel", {"channel": channel})
                    print(f"  channel={channel!r} ({type(channel).__name__})  isError={reply.is_error}")
                    if type(channel) is int and channel in (1, 2):
                        expected = {"channel": channel, "normalized_power": CHANNEL_READINGS[channel]}
                        if reply.is_error or reply.structured_content != expected:
                            raise RuntimeError(f"通道 {channel} 的读数有误：{reply.structured_content}")
                    elif not reply.is_error:
                        raise RuntimeError(f"错误放行了 {channel!r}")
    return versions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本机 MCP 教学服务和双版本探针")
    mode = parser.add_mutually_exclusive_group()
    for option in ("probe", "http", "stdio"):
        mode.add_argument("--" + option, action="store_true")
    parser.add_argument("--server", type=Path, help="由探针启动自己编写的 stdio 服务脚本")
    opts = parser.parse_args()
    if opts.server and (not opts.probe or not opts.server.is_file()):
        parser.error("--server 需要与 --probe 一起使用，并指向你写好的服务文件。")
    if opts.probe:
        asyncio.run(probe_stdio(opts.server))
    elif opts.http:
        # MCP 2026-07-28 无状态 Streamable HTTP：单次 POST（支持 Mcp-Method / Mcp-Name 路由头与 json_response）
        mcp.run(transport="streamable-http", stateless_http=True, json_response=True)
    elif opts.stdio:
        mcp.run(transport="stdio")
    else:
        print("MCPServer (mcp v2) 定义校验通过！请传入 --stdio 或 --http 启动真实 MCP 服务端。")
