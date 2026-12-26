# -*- coding: utf-8 -*-
"""Stage 04 (Ch 05): MCP (JSON-RPC 2.0), A2A AgentCard/Task & SKILL.md Loader.

Implements the three complementary open interoperability layers:
- MCP Server/Client (initialize, tools/list, tools/call w/ isError, resources/read)
- A2A AgentCard discovery & async Task state machine (submitted -> working -> completed)
- Progressive-disclosure Agent Skills (SKILL.md metadata index -> on-demand load)
"""

import json
import sys
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import StageResult, ToolCall, ToolSpec


SKILL_REGISTRY = {
    "diagnose-timeout": {
        "name": "diagnose-timeout",
        "description": "当外部工具反复超时或返回 429 时，按标准步骤排查并降级。",
        "instructions": "1) 读取资源 lab://status/runtime；2) 检查并发队列长度；3) 对可重试错误退避，对 4xx 停止重试。",
    },
    "data-summary": {
        "name": "data-summary",
        "description": "当需要总结大规模采样文件时，采用指针卸载而非直灌全文。",
        "instructions": "1) 仅请求元数据 URI；2) 调用向量化脚本计算统计量；3) 回传小于 150 Token 的摘要。",
    },
}


class MiniMCPServer:
    """In-process JSON-RPC 2.0 server mirroring MCP 2026-07-28 stateless Streamable HTTP."""

    def handle(self, req: Dict[str, Any], headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}

        if headers:
            norm = {str(k).lower(): str(v) for k, v in headers.items()}
            hdr_method = norm.get("mcp-method")
            if hdr_method and hdr_method != method:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32600, "message": "Mcp-Method header mismatch"}}
            hdr_name = norm.get("mcp-name")
            if method == "tools/call" and hdr_name and hdr_name != params.get("name"):
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32600, "message": "Mcp-Name header mismatch"}}

        if method == "initialize":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"protocolVersion": "2026-07-28", "capabilities": {"tools": {}, "resources": {}}}}
        if method == "tools/list":
            return {
                "jsonrpc": "2.0", "id": req_id,
                "result": {
                    "tools": [{
                        "name": "read_channel",
                        "description": "读取指定编号通道的当前读数（仅支持通道 1 或 2）。",
                        "annotations": {"readOnlyHint": True, "destructiveHint": False},
                        "inputSchema": {"type": "object", "properties": {"channel": {"type": "integer", "enum": [1, 2]}}, "required": ["channel"]},
                    }]
                },
            }
        if method == "resources/read":
            uri = params.get("uri")
            if uri == "lab://status/runtime":
                return {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [{"uri": uri, "text": '{"queue_depth": 1, "rate_limit_rpm": 60, "state": "healthy"}'}]}}
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": "Resource not found"}}
        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            if name != "read_channel":
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Unknown tool"}}
            ch = args.get("channel")
            if ch not in (1, 2):
                # Business error goes in result.isError=true so LLM can self-correct!
                return {"jsonrpc": "2.0", "id": req_id, "result": {"isError": True, "content": [{"type": "text", "text": "参数错误：channel={} 不合法，仅支持 1 或 2。".format(ch)}]}}
            val = 0.982 if ch == 1 else 0.018
            return {"jsonrpc": "2.0", "id": req_id, "result": {"isError": False, "content": [{"type": "text", "text": '{"channel": %d, "reading": %.3f}' % (ch, val)}]}}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Method not found"}}


class MiniA2AService:
    """Models A2A /.well-known/agent-card.json discovery and async Task lifecycle."""

    def agent_card(self) -> Dict[str, Any]:
        return {
            "name": "Curve Analyzer Specialist",
            "version": "1.0.0",
            "supportedInterfaces": [
                {
                    "url": "https://analyzer.internal/a2a",
                    "protocolBinding": "JSONRPC",
                    "protocolVersion": "1.0",
                }
            ],
            "capabilities": {"streaming": True, "pushNotifications": False},
            "skills": [{"id": "fit-summary", "name": "拟合残差与漂移诊断"}],
        }

    def run_task(self, task_id: str, instruction: str) -> Dict[str, Any]:
        transitions = ["submitted", "working", "completed"]
        return {
            "task_id": task_id,
            "state": transitions[-1],
            "transitions": transitions,
            "artifact": {"name": "analysis_report.json", "summary": "已按黑盒契约完成分析：{}".format(instruction[:60])},
        }


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(
            content="先按渐进披露加载 diagnose-timeout 技能说明，同时读取通道 1 读数。",
            tool_calls=[
                ToolCall("c1", "load_skill", {"skill_name": "diagnose-timeout"}),
                ToolCall("c2", "mcp_read_channel", {"channel": 1}),
            ],
            finish_reason="tool_calls", prompt_tokens=360, completion_tokens=42, latency_ms=10.0,
        ),
        ChatResponse(
            content="接下来通过 A2A 委托远端分析专家智能体生成报告。",
            tool_calls=[ToolCall("c3", "a2a_delegate", {"goal": "汇总通道 1 读数 0.982 与队列状态 healthy"})],
            finish_reason="tool_calls", prompt_tokens=480, completion_tokens=30, cache_hit_tokens=340, latency_ms=9.0,
        ),
        ChatResponse(
            content="已完成技能加载、MCP 通道读取（0.982）及 A2A 专家任务委派，返回结构化报告。",
            finish_reason="stop", prompt_tokens=560, completion_tokens=28, cache_hit_tokens=450, latency_ms=8.0,
        ),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    mcp = MiniMCPServer()
    a2a = MiniA2AService()
    steps = []  # type: List[Dict[str, Any]]

    # 1. Protocol handshake + 2026-07-28 stateless HTTP headers + business-level isError check
    init_res = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    bad_ch = mcp.handle(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "read_channel", "arguments": {"channel": 9}}},
        headers={"Mcp-Method": "tools/call", "Mcp-Name": "read_channel", "MCP-Protocol-Version": "2026-07-28"},
    )
    assert bad_ch["result"]["isError"] is True
    steps.append({"step": 0, "role": "MCP", "action": "handshake_and_isError", "ok": True, "detail": "protocol={}；业务错误通过 isError=true 返回供模型自纠。".format(init_res["result"]["protocolVersion"])})

    # 2. Live LLM orchestrating MCP + Skill + A2A
    tool_specs = [
        ToolSpec("load_skill", "按需加载指定 SKILL.md 详细步骤。可选：" + ", ".join(SKILL_REGISTRY), {"type": "object", "required": ["skill_name"], "properties": {"skill_name": {"type": "string", "enum": list(SKILL_REGISTRY)}}}),
        ToolSpec("mcp_read_channel", "调用 MCP Server 的 read_channel 工具（通道 1 或 2）。", {"type": "object", "required": ["channel"], "properties": {"channel": {"type": "integer", "enum": [1, 2]}}}),
        ToolSpec("mcp_read_runtime_resource", "读取 MCP 只读资源 lab://status/runtime。", {"type": "object", "properties": {}}),
        ToolSpec("a2a_delegate", "按 AgentCard 向远端专家智能体提交异步 Task 并获取 Artifact。", {"type": "object", "required": ["goal"], "properties": {"goal": {"type": "string"}}}),
    ]
    client = make_client(live=live, script=_offline_script())
    prompt = (custom_prompt or "请先加载 diagnose-timeout 技能，再读取 MCP 通道 1 的读数，最后通过 A2A 委派分析任务并给出结论。").strip()
    messages = [
        {"role": "system", "content": "你遵循 AAIF 三层开放标准：纵向用 MCP 调工具与读资源，横向用 A2A 委派任务，用 load_skill 按需加载 SKILL.md 过程知识。"},
        {"role": "user", "content": prompt},
    ]  # type: List[Dict[str, Any]]
    pt = ct = ch = 0
    used_tools = set()
    final_answer = ""

    for turn in range(1, 5):
        resp = client.chat(messages, tools=[s.to_openai_tool() for s in tool_specs], temperature=0.0, max_tokens=280)
        pt += resp.prompt_tokens
        ct += resp.completion_tokens
        ch += resp.cache_hit_tokens
        messages.append(resp.to_assistant_message())
        if not resp.tool_calls:
            final_answer = resp.content
            steps.append({"step": turn, "role": "AGENT", "action": "final", "ok": True, "detail": final_answer})
            break
        for tc in resp.tool_calls:
            used_tools.add(tc.name)
            if tc.name == "load_skill":
                sk = SKILL_REGISTRY.get(str(tc.arguments.get("skill_name")))
                payload = sk if sk else {"error": "未找到技能"}
            elif tc.name == "mcp_read_channel":
                payload = mcp.handle({"jsonrpc": "2.0", "id": 10 + turn, "method": "tools/call", "params": {"name": "read_channel", "arguments": tc.arguments}})
            elif tc.name == "mcp_read_runtime_resource":
                payload = mcp.handle({"jsonrpc": "2.0", "id": 20 + turn, "method": "resources/read", "params": {"uri": "lab://status/runtime"}})
            elif tc.name == "a2a_delegate":
                card = a2a.agent_card()
                payload = {"agent_card": card["name"], "task": a2a.run_task("task-001", str(tc.arguments.get("goal", "")))}
            else:
                payload = {"error": "unknown tool"}
            text = json.dumps(payload, ensure_ascii=False)
            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": text})
            steps.append({"step": turn, "role": tc.name.upper(), "action": tc.name, "ok": True, "detail": text[:240]})

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = "mcp_read_channel" in used_tools and "a2a_delegate" in used_tools
    result = StageResult(
        stage_id="stage-04",
        title="MCP、A2A 与 SKILL.md 开放互操作栈",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={"used_protocols": sorted(list(used_tools)), "mcp_isError_verified": True, "a2a_lifecycle": "submitted->working->completed"},
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=pt,
        completion_tokens=ct,
        cache_hit_tokens=ch,
        final_answer=final_answer,
    )
    print("[Stage 04 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
