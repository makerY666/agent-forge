"""主流生态对照 S04：使用官方 mcp v2 Python SDK (MCPServer) 编写真实 MCP Server（支持 stdio 与 2026-07-28 无状态 Streamable HTTP）。

安装与运行：
    uv sync
    # 方式一：本地标准输入输出（供 Claude Desktop / Codex CLI / 本地客户端拉起）
    uv run python labs_ecosystem/04_fastmcp_server_client.py --stdio
    # 方式二：2026-07-28 无状态单端点 Streamable HTTP（Mcp-Method / Mcp-Name + JSON 直回）
    uv run python labs_ecosystem/04_fastmcp_server_client.py --http
"""

from __future__ import annotations

import json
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


if __name__ == "__main__":
    if "--http" in sys.argv:
        # MCP 2026-07-28 无状态 Streamable HTTP：单次 POST（支持 Mcp-Method / Mcp-Name 路由头与 json_response）
        mcp.run(transport="streamable-http", stateless_http=True, json_response=True)
    elif "--stdio" in sys.argv:
        mcp.run(transport="stdio")
    else:
        print("MCPServer (mcp v2) 定义校验通过！请传入 --stdio 或 --http 启动真实 MCP 服务端。")
