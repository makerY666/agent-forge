# -*- coding: utf-8 -*-
"""Stage 04 (Ch 05): MCP (JSON-RPC 2.0), A2A AgentCard/Task & SKILL.md Loader.

Implements the three complementary open interoperability layers:
- MCP Server/Client (server/discover or legacy initialize, tools/list, tools/call w/ isError, resources/read)
- A2A AgentCard discovery & async Task state machine (submitted -> working -> completed)
- Progressive-disclosure Agent Skills (SKILL.md metadata index -> on-demand load)
"""

import json
import sys
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client, json_object
from agent_builder.types import StageResult, ToolCall, ToolSpec


SKILL_REGISTRY = {
    "diagnose-timeout": {
        "name": "diagnose-timeout",
        "description": "当外部工具反复超时或返回 429 时，按标准步骤排查并降级。",
        "instructions": "1) 读取 lab://status/runtime。2) 仅在 state 为 healthy 且 0 ≤ queue_depth < 5 时读通道。3) 遇到 429 遵守 Retry-After，参数错误先修参数。",
    },
    "data-summary": {
        "name": "data-summary",
        "description": "当需要总结大规模采样文件时，采用指针卸载而非直灌全文。",
        "instructions": "1) 仅请求元数据 URI；2) 调用向量化脚本计算统计量；3) 回传小于 150 Token 的摘要。",
    },
}


MODERN = "2026-07-28"
LEGACY = "2025-11-25"
VERSION = "io.modelcontextprotocol/protocolVersion"
CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
INFO = "io.modelcontextprotocol/clientInfo"


def modern_request(req_id: int, method: str, **params: Any) -> Dict[str, Any]:
    """每条请求自带版本和客户端能力。身份另有传输层认证，不能从 clientInfo 推断。"""
    params["_meta"] = {VERSION: MODERN, CAPABILITIES: {}, INFO: {"name": "student", "version": "1.0"}}
    return {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}


class MiniMCPServer:
    """进程内的教学子集。只模拟 HTTP 必需路由头与 JSON 体，旧握手只作对照。"""

    def handle(self, req: Dict[str, Any], headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        base = {"jsonrpc": "2.0", "id": req.get("id")}
        method = req.get("method")
        params = req.get("params", {})
        caps = {"tools": {}, "resources": {}}

        def fail(code: int, message: str) -> Dict[str, Any]:
            return {**base, "error": {"code": code, "message": message}}

        def complete(**fields: Any) -> Dict[str, Any]:
            return {**base, "result": {"resultType": "complete", **fields}}

        if req.get("jsonrpc") != "2.0" or type(base["id"]) not in (int, str) or not isinstance(method, str):
            return fail(-32600, "Invalid request")
        if not isinstance(params, dict):
            return fail(-32602, "Invalid params")
        if method == "initialize":
            # 旧会话的后续 initialized 通知与状态由 MCP SDK 的进程探针演示。
            if not all(k in params for k in ("protocolVersion", "clientInfo", "capabilities")):
                return fail(-32602, "Missing legacy initialization parameters")
            return {**base, "result": {"protocolVersion": LEGACY, "capabilities": caps,
                                       "serverInfo": {"name": "lab", "version": "1.0"}}}

        meta = params.get("_meta")
        if (not isinstance(meta, dict) or not isinstance(meta.get(VERSION), str)
                or not isinstance(meta.get(CAPABILITIES), dict)):
            return fail(-32602, "Missing or invalid request metadata")
        if headers is not None:
            norm = {k.lower(): v for k, v in headers.items()}
            expected = {"mcp-method": method, "mcp-protocol-version": meta[VERSION]}
            if method in ("tools/call", "resources/read", "prompts/get"):
                expected["mcp-name"] = params.get("uri" if method == "resources/read" else "name")
            if any(not value or norm.get(k) != value for k, value in expected.items()):
                return fail(-32020, "Header mismatch")  # 真正的 HTTP 服务还应返回 400
        if meta[VERSION] != MODERN:
            err = fail(-32022, "Unsupported protocol version")
            err["error"]["data"] = {"requested": meta[VERSION], "supported": [MODERN, LEGACY]}
            return err
        if method == "server/discover":
            return complete(supportedVersions=[MODERN, LEGACY], capabilities=caps)
        if method == "tools/list":
            return complete(tools=[{
                "name": "read_channel",
                "description": "读取通道 1 或 2 的归一化功率。",
                "annotations": {"readOnlyHint": True, "destructiveHint": False},
                "inputSchema": {"type": "object", "additionalProperties": False, "required": ["channel"],
                                "properties": {"channel": {"type": "integer", "enum": [1, 2]}}},
            }])
        if method == "resources/list":
            return complete(resources=[{"uri": "lab://status/runtime", "name": "runtime",
                                        "description": "实验队列状态", "mimeType": "application/json"}])
        if method == "resources/read":
            uri = params.get("uri")
            if uri == "lab://status/runtime":
                return complete(contents=[{"uri": uri, "text": '{"queue_depth": 1, "state": "healthy"}'}])
            return fail(-32602, "Resource not found")
        if method == "tools/call":
            if params.get("name") != "read_channel":
                return fail(-32602, "Unknown tool")
            args = params.get("arguments", {})  # 可省略，显式给值时必须是对象。
            if not isinstance(args, dict):
                return fail(-32602, "Expected an arguments object")
            channel = args.get("channel")
            if set(args) != {"channel"} or type(channel) is not int or channel not in (1, 2):
                return complete(isError=True, content=[{"type": "text", "text": "channel 只接受整数 1 或 2。"}])
            reading = {"channel": channel, "reading": 0.982 if channel == 1 else 0.018}
            return complete(isError=False, content=[{"type": "text", "text": json.dumps(reading)}])
        return fail(-32601, "Method not found")


class MiniA2AService:
    """本地模拟 A2A 1.0 的 JSON-RPC 绑定。外层跟踪事件不放入标准 Task。"""

    def __init__(self) -> None:
        self.history: dict[str, list[str]] = {}
        self.contexts: dict[str, str] = {}
        self.message_ids: set[str] = set()

    def agent_card(self) -> Dict[str, Any]:
        return {
            "name": "Curve Analyzer", "description": "汇总已取得的通道读数。", "version": "1.0.0",
            "supportedInterfaces": [{"url": "https://example.invalid/a2a", "protocolBinding": "JSONRPC",
                                     "protocolVersion": "1.0"}],
            "capabilities": {"streaming": False, "pushNotifications": False},
            "defaultInputModes": ["text/plain"], "defaultOutputModes": ["text/plain"],
            "skills": [{"id": "summary", "name": "数据摘要", "description": "汇总测量结果", "tags": ["optics"]}],
        }

    def send_message(self, req: Dict[str, Any]) -> Dict[str, Any]:
        base = {"jsonrpc": "2.0", "id": req.get("id")}

        def error(message, code=-32602):
            return {**base, "error": {"code": code, "message": message}}

        params = req.get("params")
        msg = params.get("message") if isinstance(params, dict) else None
        if req.get("jsonrpc") != "2.0" or type(req.get("id")) not in (str, int) or not isinstance(req.get("method"), str):
            return error("InvalidRequestError", -32600)
        if req["method"] == "SendStreamingMessage":
            return error("UnsupportedOperationError", -32004)
        if req["method"] != "SendMessage":
            return error("MethodNotFoundError", -32601)
        if not isinstance(msg, dict):
            return error("请在 params 中传入 message。")
        mid = msg.get("messageId")
        if (msg.get("role") != "ROLE_USER" or not isinstance(mid, str)
                or not mid.strip() or mid in self.message_ids):
            return error("请使用 ROLE_USER 与唯一的 messageId。")
        parts = msg.get("parts")
        if not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], dict):
            return error("本示例只接收一条文本。")
        if set(parts[0]).intersection({"text", "raw", "url", "data"}) != {"text"}:
            return error("每个 Part 只能有一种内容，本例要求 text。")
        text = parts[0].get("text")
        if not isinstance(text, str) or not text.strip():
            return error("缺少委派目标。")
        for field in ("taskId", "contextId"):
            if field in msg and (not isinstance(msg[field], str) or not msg[field].strip()):
                return error(field + " 必须是非空字符串。")
        if "taskId" in msg:
            task_id = msg["taskId"]
            if task_id not in self.history:
                return error("TaskNotFoundError", -32001)
            context = self.contexts[task_id]
            if msg.get("contextId", context) != context:
                return error("contextId 与任务不符。")
            if self.history[task_id][-1] != "TASK_STATE_INPUT_REQUIRED":
                return error("UnsupportedOperationError", -32004)
        else:
            context = msg.get("contextId", "context-" + mid)
            if text == "支持哪些任务？":
                self.message_ids.add(mid)
                reply = {"messageId": "reply-" + mid, "role": "ROLE_AGENT",
                         "contextId": context, "parts": [{"text": "读数摘要"}]}
                return {**base, "result": {"message": reply}}
            task_id = "task-" + mid
            self.contexts[task_id] = context
            self.history[task_id] = ["TASK_STATE_SUBMITTED"]
        self.message_ids.add(mid)
        events = self.history[task_id]
        events.append("TASK_STATE_WORKING")
        task = {"id": task_id, "contextId": context}  # type: Dict[str, Any]
        # 首次委派只发目标，第二条消息的文本是带 reading 键的 JSON。
        try:
            data = json_object(text)
        except ValueError:
            data = None
        if (not isinstance(data, dict) or type(data.get("reading")) not in (float, int)
                or not 0 <= data["reading"] <= 1 or type(data.get("channel")) is not int or data["channel"] != 1):
            events.append("TASK_STATE_INPUT_REQUIRED")
            prompt = {"role": "ROLE_AGENT", "messageId": task_id + "-ask-" + str(len(events)),
                      "taskId": task_id, "contextId": context,
                      "parts": [{"text": "请补充通道 1 的读数。"}]}
            task["status"] = {"state": events[-1], "message": prompt}
        else:
            events.append("TASK_STATE_COMPLETED")
            task["status"] = {"state": events[-1]}
            task["artifacts"] = [{"artifactId": task_id + "-report", "name": "summary.txt",
                                  "parts": [{"text": "模拟报告：通道 1 的归一化功率为 " + str(data["reading"])}]}]
        return {**base, "result": {"task": task}}


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(
            content="先加载 diagnose-timeout 的详细步骤。",
            tool_calls=[ToolCall("c1", "load_skill", {"skill_name": "diagnose-timeout"})],
            finish_reason="tool_calls", prompt_tokens=360, completion_tokens=19, latency_ms=10.0,
        ),
        ChatResponse(
            content="根据技能说明查看运行状态。",
            tool_calls=[ToolCall("runtime", "mcp_read_runtime_resource", {})],
            finish_reason="tool_calls", prompt_tokens=390, completion_tokens=18, latency_ms=9.0,
        ),
        ChatResponse(
            content="队列状态正常，读取通道 1。",
            tool_calls=[ToolCall("c2", "mcp_read_channel", {"channel": 1})],
            finish_reason="tool_calls", prompt_tokens=435, completion_tokens=23, latency_ms=9.0,
        ),
        ChatResponse(
            content="接下来通过 A2A 委托远端分析专家智能体生成报告。",
            tool_calls=[ToolCall("c3", "a2a_delegate", {"goal": "汇总通道 1 读数"})],
            finish_reason="tool_calls", prompt_tokens=480, completion_tokens=30, cache_hit_tokens=340, latency_ms=9.0,
        ),
        ChatResponse(
            content='{"channel":1,"reading":0.982,"artifactId":"task-c3-report"}',
            finish_reason="stop", prompt_tokens=560, completion_tokens=28, cache_hit_tokens=450, latency_ms=8.0,
        ),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    mcp = MiniMCPServer()
    a2a = MiniA2AService()
    steps = []  # type: List[Dict[str, Any]]

    # 1. 对比同一服务的旧握手与现代能力发现，验证业务错误走 result.isError。
    legacy = mcp.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
        "protocolVersion": LEGACY, "clientInfo": {"name": "demo", "version": "1"}, "capabilities": {}}})
    discovery = mcp.handle(modern_request(1, "server/discover"))
    directory = mcp.handle(modern_request(3, "resources/list"))
    missing = mcp.handle(modern_request(4, "resources/read", uri="lab://missing"))
    bad_ch = mcp.handle(
        modern_request(2, "tools/call", name="read_channel", arguments={"channel": 9}),
        headers={"Mcp-Method": "tools/call", "Mcp-Name": "read_channel", "MCP-Protocol-Version": MODERN},
    )
    protocol_ok = (legacy["result"]["protocolVersion"] == LEGACY and MODERN in discovery["result"]["supportedVersions"]
                   and directory["result"]["resources"][0]["uri"] == "lab://status/runtime"
                   and missing["error"]["code"] == -32602 and bad_ch["result"]["isError"] is True)
    steps.append({"step": 0, "role": "MCP", "action": "protocol_check", "ok": protocol_ok,
                  "detail": "initialize → {}，server/discover → {}，缺失资源 -32602，错误通道 isError=true".format(LEGACY, MODERN)})

    # 2. 策略可以来自回放或模型。两种服务都仅在本地内存中模拟。
    tool_specs = [
        ToolSpec("load_skill", "按需加载指定 SKILL.md 详细步骤。可选：" + ", ".join(SKILL_REGISTRY), {"type": "object", "required": ["skill_name"], "properties": {"skill_name": {"type": "string", "enum": list(SKILL_REGISTRY)}}}),
        ToolSpec("mcp_read_channel", "调用 MCP Server 的 read_channel 工具（通道 1 或 2）。", {"type": "object", "required": ["channel"], "properties": {"channel": {"type": "integer", "enum": [1, 2]}}}),
        ToolSpec("mcp_read_runtime_resource", "读取 MCP 只读资源 lab://status/runtime。", {"type": "object", "properties": {}}),
        ToolSpec("a2a_delegate", "按 AgentCard 向远端专家智能体提交异步 Task 并获取 Artifact。", {"type": "object", "required": ["goal"], "properties": {"goal": {"type": "string"}}}),
    ]
    client = make_client(live=live, script=_offline_script())
    prompt = (custom_prompt or "加载 diagnose-timeout，按技能要求核对运行状态。若正常，读取 MCP 通道 1 的读数，委派 A2A 分析，用 JSON 汇报结果。").strip()
    messages = [
        {"role": "system", "content": "每轮只提一个工具。先加载 diagnose-timeout，按步骤读取运行状态资源并检查队列，状态正常再读通道 1，然后委派专家汇总。收到产物后只输出一个原始 JSON 对象。仅含整数 channel、数字 reading 和专家返回的完整 artifactId。不要使用 Markdown 或代码围栏。"},
        {"role": "user", "content": prompt},
    ]  # type: List[Dict[str, Any]]
    pt = ct = ch = 0
    used_tools = set()
    skill_loaded = runtime_ok = False
    reading = None
    artifact = None
    transitions = []
    final_answer = ""
    report_ok = False

    for turn in range(1, 7):
        # 已取得报告后关闭工具，只允许用 JSON 交付。宿主仍须核对每个字段。
        finishing = artifact is not None
        resp = client.chat(messages, tools=None if finishing else [s.to_openai_tool() for s in tool_specs],
                           temperature=0.0, max_tokens=280,
                           response_format={"type":"json_object"} if finishing else None)
        pt += resp.prompt_tokens
        ct += resp.completion_tokens
        ch += resp.cache_hit_tokens
        messages.append(resp.to_assistant_message())
        if not resp.tool_calls:
            final_answer = resp.content
            try:
                record = json_object(final_answer)
            except ValueError:
                record = {}
            report_ok = bool(artifact and reading and type(record.get("channel")) is int
                             and record == {**reading, "artifactId": artifact["artifactId"]})
            steps.append({"step": turn, "role": "AGENT", "action": "final", "ok": report_ok, "detail": final_answer})
            break
        for tc in resp.tool_calls:
            if len(resp.tool_calls) != 1:
                payload = {"error": "本次任务各步有依赖，每轮只申请一项，等前一步的结果返回。"}
            elif tc.name == "load_skill" and set(tc.arguments) == {"skill_name"}:
                sk = SKILL_REGISTRY.get(str(tc.arguments.get("skill_name")))
                payload = sk if sk else {"error": "未找到技能"}
                if sk and sk["name"] == "diagnose-timeout":
                    skill_loaded = True
            elif tc.name == "mcp_read_channel" and runtime_ok:
                payload = mcp.handle(modern_request(10 + turn, "tools/call", name="read_channel", arguments=tc.arguments))
                if skill_loaded and not payload.get("result", {}).get("isError", True) and tc.arguments.get("channel") == 1:
                    reading = json_object(payload["result"]["content"][0]["text"])
            elif tc.name == "mcp_read_runtime_resource" and not tc.arguments and skill_loaded:
                payload = mcp.handle(modern_request(20 + turn, "resources/read", uri="lab://status/runtime"))
                contents = payload.get("result", {}).get("contents", [])
                if len(contents) == 1 and contents[0].get("uri") == "lab://status/runtime":
                    status = json_object(contents[0]["text"])
                    depth = status.get("queue_depth")
                    runtime_ok = status.get("state") == "healthy" and type(depth) is int and 0 <= depth < 5
                if not runtime_ok:
                    payload = {"error": "尚未确认队列正常，停止读取。"}
                    reading = artifact = None
            elif (tc.name == "a2a_delegate" and reading and set(tc.arguments) == {"goal"}
                  and isinstance(tc.arguments.get("goal"), str) and tc.call_id not in a2a.message_ids
                  and tc.call_id + "-reply" not in a2a.message_ids
                  and tc.arguments["goal"].strip() and ("task-" + tc.call_id) not in a2a.history):
                card = a2a.agent_card()
                message = {"role": "ROLE_USER", "messageId": tc.call_id,
                           "parts": [{"text": "委派目标：" + tc.arguments["goal"]}]}
                wire = {"jsonrpc": "2.0", "id": 30 + turn, "method": "SendMessage", "params": {"message": message}}
                payload = a2a.send_message(wire)
                task = payload["result"]["task"]
                if task["status"]["state"] == "TASK_STATE_INPUT_REQUIRED":
                    # 新消息有自己的 messageId，仍指向同一个 taskId 与 contextId。
                    follow_up = {"role": "ROLE_USER", "messageId": tc.call_id + "-reply",
                                 "taskId": task["id"], "contextId": task["contextId"],
                                 "parts": [{"text": json.dumps(reading)}]}
                    payload = a2a.send_message({**wire, "id": 40 + turn, "params": {"message": follow_up}})
                    task = payload["result"]["task"]
                transitions = a2a.history[task["id"]]
                if card["skills"] and task["status"]["state"] == "TASK_STATE_COMPLETED":
                    artifact = task["artifacts"][0]
            else:
                payload = {"error": "先加载 diagnose-timeout，再查运行资源。队列正常才可以读通道 1 和委派。"}
            ok = "error" not in payload and not payload.get("result", {}).get("isError", False)
            if ok:
                used_tools.add(tc.name)
            text = json.dumps(payload, ensure_ascii=False)
            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": text})
            steps.append({"step": turn, "role": tc.name.upper(), "action": tc.name, "ok": ok, "detail": text})

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = (protocol_ok and runtime_ok and {"load_skill", "mcp_read_runtime_resource",
                                             "mcp_read_channel", "a2a_delegate"} <= used_tools
              and bool(artifact and artifact["artifactId"]) and reading == {"channel": 1, "reading": 0.982}
              and artifact["parts"] == [{"text": "模拟报告：通道 1 的归一化功率为 0.982"}] and report_ok)
    result = StageResult(
        client=client,
        stage_id="stage-04",
        title="MCP、A2A 与 SKILL.md 开放互操作栈",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={"used_protocols": sorted(list(used_tools)), "mcp_isError_verified": protocol_ok,
                 "transitions": transitions, "artifact": artifact["artifactId"] if artifact else None},
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=pt,
        completion_tokens=ct,
        cache_hit_tokens=ch,
        final_answer=final_answer,
    )
    print("[Stage 04 {}]".format("PASS" if passed else "FAIL"), result.summary)
    print("最终报告", final_answer or "没有报告")
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
