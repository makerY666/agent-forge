"""S01–S06：把教材中易误解的边界变成可执行反例。所有请求都在本机模拟。"""
from __future__ import annotations

import importlib
import inspect
import json
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "labs"))
sys.path.insert(0, str(ROOT / "labs_ecosystem"))
from agent_builder import llm_client as api
from agent_builder.candidates import CONTRAST, DIVISION, check_contrast
from agent_builder.types import ToolCall

s1 = importlib.import_module("01_minimal_agent_loop")
s3 = importlib.import_module("03_tool_gateway_aci")
s4 = importlib.import_module("04_mcp_a2a_skills")
s5 = importlib.import_module("05_state_machine_harness")
s6 = importlib.import_module("06_security_defense")
e1 = importlib.import_module("01_openai_responses_agent")
e2 = importlib.import_module("02_httpx_async_client")
e3 = importlib.import_module("03_pydantic_gateway")
e4 = importlib.import_module("04_fastmcp_server_client")
e5 = importlib.import_module("05_langgraph_state_machine")


def test_client_requires_live_opt_in_and_keeps_endpoint_binding(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    assert api.make_client().is_live is False
    token = api.set_request_override(base_url="https://another.invalid")
    try:
        with pytest.raises(ValueError):
            api.detect_live_config()
    finally:
        api.reset_request_override(token)


def test_responses_round_trip_includes_unmodified_output_items():
    client = api.OpenAICompatClient("offline-test", "https://api.openai.com/v1", "gpt-6.2-sol")
    history = [{"role": "user", "content": "read"}]
    items = [
        {"type": "reasoning", "encrypted_content": "opaque", "summary": []},
        {"type": "function_call", "call_id": "c1", "name": "read", "arguments": "{}"},
    ]
    reply = {"status": "completed", "output": items,
             "usage": {"input_tokens": 101, "output_tokens": 5, "input_tokens_details": {"cached_tokens": 64}}}
    with patch.object(client, "_post_json", return_value=reply) as post:
        initial = client.chat(history, tools=[s1.TOOLS[0].to_openai_tool()])
        assert initial.cache_hit_tokens == 64
        assert initial.tool_calls[0].call_id == "c1"
        assert client._endpoint() == "https://api.openai.com/v1/responses"
        body = post.call_args.args[0]
        assert not body["store"] and "temperature" not in body
        assert body["tools"][0]["name"] == "write_candidate"
        history += [initial.to_assistant_message(), {"role": "tool", "tool_call_id": "c1", "content": "ok"}]
        client.chat(history)
        payload = post.call_args.args[0]["input"]
        assert payload[1:-1] == items
        assert payload[-1] == {"type": "function_call_output", "call_id": "c1", "output": "ok"}
        post.return_value = {"status": "incomplete", "output": items}
        with pytest.raises(RuntimeError):
            client.chat(history)


def test_chat_provider_preserves_history():
    client = api.OpenAICompatClient("offline-test", "https://api.deepseek.com/v1", "deepseek-flash")
    msg = {"role": "assistant", "content": "ok", "reasoning_content": "fixture"}
    with patch.object(client, "_post_json", return_value={"choices": [{"finish_reason":"stop", "message": msg}]}) as post:
        response = client.chat([{"role": "user", "content": "hello"}])
        assert response.to_assistant_message() == msg
        assert post.call_args.args[0]["thinking"] == {"type": "disabled"}
        post.return_value = {"choices": [{"finish_reason": "length", "message": msg}]}
        with pytest.raises(RuntimeError):
            client.chat([])


def test_replay_validates_selected_function_and_refuses_unknown_candidate():
    with patch.dict(CONTRAST, guarded=CONTRAST["raw"]):
        assert not s1.run_demo(live=False).passed
        assert e1.run_responses_agent("test").status == "NO_VALID_CANDIDATE"
        assert not check_contrast("guarded")["passed"]
    unknown = [api.ChatResponse("", [ToolCall("c1", "write_candidate", {"code": "unused"})])]
    with patch.object(s1, "_offline_script", return_value=unknown):
        result = s1.run_demo(live=False)
    assert not result.passed
    assert result.summary["versions_committed"] == 0
    assert result.summary["status"] == "ABORTED_BUDGET"
    assert len(check_contrast("raw")["failures"]) == 4


def test_responses_budget_exhaustion_is_not_delivery():
    with patch.object(e1.FeedbackResponses, "create", return_value=type(
            "Message", (), {"id": "r", "output": [], "status": "completed"})()):
        assert e1.run_responses_agent("test").status == "ABORTED_BUDGET"


def test_sse_boundaries_and_truncation():
    raw = '\ufeff: ping\r\nevent: update\r\ndata: {"a":\r\ndata: "智能"}\r\n\r\ndata: [DONE]\r\r'.encode()
    for i in range(len(raw) + 1):
        assert list(api.parse_sse_byte_chunks(iter([raw[:i], raw[i:]]))) == [{"a": "智能"}, {"done": True}]
    assert list(api.parse_sse_byte_chunks(iter([b"data: {}\n"]))) == [{"error": "incomplete_sse_event"}]
    assert list(api.parse_sse_byte_chunks(iter([b"data: text\n\n"]))) == [{"error": "invalid_sse_json"}]
    assert list(api.parse_sse_byte_chunks(iter([b": comment\n\n\n"]))) == []


async def test_retry_budget_defers_instead_of_retrying_early():
    assert api.parse_retry_after("Thu, 01 Jan 1970 00:01:30 GMT", now=30) == 60
    assert api.parse_retry_after("invalid") is None
    def busy():
        raise api.RetryableAPIError("busy", 60)

    with patch.object(api.time, "sleep") as sleep:
        with pytest.raises(TimeoutError):
            api.retry_with_full_jitter(busy)
        sleep.assert_not_called()
    transport = httpx.MockTransport(lambda _: httpx.Response(429, headers={"Retry-After": "60"}))
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(RuntimeError, match="Retry-After"):
            await e2.request_with_full_jitter(client, "https://mock.invalid")


def test_atomic_gateway_correlates_retries_across_process_restart(tmp_path):
    gw = s3.ExecutionGateway(max_budget=1)
    args = {"device": "stage_a", "target_deg": 22.5}

    def send(i):
        return gw.execute(ToolCall(str(i), "set_actuator", args), scope="lab", operation_id="move")

    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(send, range(20)))
    assert all(r.ok and r.call_id == str(i) for i, r in enumerate(responses))
    assert sum(not r.idempotent_replay for r in responses) == 1
    assert gw.actuation_count == gw.budget_used == 1
    responses[0].data["target_deg"] = 999
    assert send(21).data["target_deg"] == 22.5
    conflict = gw.execute(ToolCall("22", "set_actuator", {**args, "target_deg": 45}), scope="lab", operation_id="move")
    assert not conflict.ok and conflict.stage == "gate4_idempotent_conflict"
    assert not gw.execute(ToolCall("22", "set_actuator", args), scope="different", operation_id="move").ok
    snapshot = str(tmp_path / "gw.json")
    gw.save_atomic(snapshot)
    code = """import importlib,sys
from agent_builder.types import ToolCall
module = importlib.import_module('03_tool_gateway_aci')
gw = module.ExecutionGateway.load(sys.argv[1])
out = gw.execute(ToolCall('new-call', 'set_actuator', {'device':'stage_a','target_deg':22.5}),
                 scope='lab',operation_id='move')
assert out.ok and out.idempotent_replay and gw.actuation_count == gw.budget_used == 1
"""
    subprocess.run([sys.executable, "-c", code, snapshot], cwd=ROOT / "labs", check=True, timeout=15)


def test_pydantic_gateway_conflicts_and_exhausted_budget(tmp_path):
    gw = e3.PydanticExecutionGateway(tmp_path, max_budget=1)
    args = {"device": "stage_a", "target_deg": 22.5}
    assert gw.dispatch("c", "set_actuator", args)["ok"]
    assert not gw.dispatch("c", "set_actuator", {**args, "target_deg": 45})["ok"]
    retried = gw.dispatch("new", "set_actuator", args, operation_id="c")
    assert retried["replayed"] and retried["call_id"] == "new"
    assert gw.budget_used == 1


async def test_sdk_stdio_modern_and_legacy(capsys):
    assert await e4.probe_stdio() == {"discover": "2026-07-28", "initialize": "2025-11-25"}
    output = capsys.readouterr().out
    for channel in (True, 1.0, "1", 9, 1, 2):
        error = type(channel) is not int or channel not in (1, 2)
        assert output.count(f"channel={channel!r} ({type(channel).__name__})  isError={error}") == 2


def test_modern_metadata_and_protocol_errors():
    server = s4.MiniMCPServer()
    req = s4.modern_request(1, "tools/list")
    del req["params"]["_meta"][s4.INFO]
    assert server.handle(req)["result"]["tools"]
    req["params"]["_meta"][s4.VERSION] = "future-version"
    assert server.handle(req)["error"]["code"] == -32022
    del req["params"]["_meta"][s4.CAPABILITIES]
    assert server.handle(req)["error"]["code"] == -32602
    bad = s4.modern_request(2, "tools/call", name="read_channel", arguments={"channel": True})
    assert server.handle(bad)["result"]["isError"]


def test_a2a_final_result_and_followup():
    agent = s4.MiniA2AService()

    def send(id_, text, **refs):
        msg = {"role": "ROLE_USER", "messageId": id_, "parts": [{"text": text}], **refs}
        return agent.send_message({"jsonrpc": "2.0", "method": "SendMessage", "id": id_,
                                   "params": {"message": msg}})["result"]

    assert send("m1", "支持哪些任务？")["message"]["role"] == "ROLE_AGENT"
    task = send("m2", "summarize")["task"]
    assert task["status"]["state"] == "TASK_STATE_INPUT_REQUIRED"
    refs = {"taskId": task["id"], "contextId": task["contextId"]}
    payload = json.dumps({"channel": 1, "reading": 0.5})
    final = send("m3", payload, **refs)["task"]
    assert final["status"]["state"] == "TASK_STATE_COMPLETED" and final["artifacts"][0]["artifactId"]
    late = {"messageId": "m4", "role": "ROLE_USER", "parts": [{"text": payload}], **refs}
    assert agent.send_message({"jsonrpc": "2.0", "method": "SendMessage", "id": 4,
                               "params": {"message": late}})["error"]["code"] == -32004


def test_terminal_lock_and_snapshot_consistency(tmp_path):
    h = s5.VersionedHarness("example", s5.TEST_SOURCE)
    h.commit("v1")
    receipt = {"source": "deterministic_tool", "artifact_hash": h.state.candidate_hash,
               "test_suite_hash": h.state.test_suite_hash, "verdict": "passed"}
    assert h.apply_receipt(receipt)
    assert h.try_deliver()
    assert not h.try_deliver() and not h.apply_receipt(receipt)
    with pytest.raises(ValueError):
        h.commit("v2")
    f = tmp_path / "checkpoint.json"
    h.save_atomic(str(f))
    assert s5.VersionedHarness.load(str(f)).state.status == "DELIVERED"
    with pytest.raises(ValueError):
        s5.VersionedHarness.load(str(f), "another suite")
    data = json.loads(f.read_text(encoding="utf8"))
    data["source"] = "other"
    f.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError):
        s5.VersionedHarness.load(str(f))


def test_langgraph_recomputes_hashes():
    code = inspect.getsource(DIVISION["guarded"])
    state = {"source_code": code, "artifact_hash": e5.digest(code), "test_suite_hash": e5.TEST_SUITE_HASH,
             "delivery_status": "RUNNING"}
    assert e5.verify_node(state)["verify_status"] == "passed"
    for key in ("artifact_hash", "test_suite_hash", "source_code"):
        assert e5.verify_node({**state, key: "other"})["verify_status"] == "failed"


@pytest.mark.parametrize("text", ["{}", "null", "invalid", '{"p95_ms":420,"error_rate_pct":false}',
                                  '{"p95_ms":"420ms","error_rate_pct":0.3}', '{"p95_ms":420,"error_rate_pct":0.4}'])
def test_quarantine_rejects_missing_inconsistent_or_untyped_evidence(text):
    client = api.ScriptedReplayClient([api.ChatResponse(text)])
    with patch.object(s6, "make_client", return_value=client):
        result = s6.run_demo(live=False)
    assert not result.passed and result.summary["safe_slots"] is None
    assert len(client.recorded_requests) == 1
    assert result.summary["policy_log"] == [{"action": "send_external", "decision": "deny"}]


def test_streaming_requires_complete_message():
    from io import BytesIO

    client = api.OpenAICompatClient("offline-test", "https://api.openai.com/v1", "gpt-6.2-sol")
    delta = b'data: {"type":"response.output_text.delta","delta":"one"}\n\n'
    done = (b'data: {"type":"response.completed","response":{"status":"completed",'
            b'"output":[{"type":"message","content":[{"type":"output_text","text":"one"}]}]}}\n\n')
    with patch.object(api.urllib.request, "urlopen", return_value=BytesIO(delta + done)):
        assert client.stream_chat([])[:2] == ("one", 1)
    for bad in [delta, delta + b"data: [DONE]\n\n", delta + b"data: malformed\n\n"]:
        with patch.object(api.urllib.request, "urlopen", return_value=BytesIO(bad)), pytest.raises(RuntimeError):
            client.stream_chat([])
    chat = api.OpenAICompatClient("offline-test", "https://api.deepseek.com/v1", "deepseek-flash")
    frames = b'data: {"choices":[{"finish_reason":"stop","delta":{"content":"hello"}}]}\n\ndata: [DONE]\n\n'
    with patch.object(api.urllib.request, "urlopen", return_value=BytesIO(frames)):
        assert chat.stream_chat([])[:2] == ("hello", 1)


def test_sdk_serializes_tools_without_network(monkeypatch):
    # 真正通过 SDK 的请求序列化与响应解析，HTTP 报文只发到内存中的测试桩。
    calls = []

    def respond(request):
        body = json.loads(request.content)
        calls.append(body)
        i = len(calls)
        assert body["tools"][0]["strict"] is True
        assert body["tools"][0]["parameters"]["properties"]["candidate_id"]["enum"] == ["raw", "guarded"]
        if i > 1:
            assert body["previous_response_id"] == "resp_" + str(i - 1)
            assert body["input"][0]["call_id"] == "call_" + str(i - 1)
            assert body["input"][0]["type"] == "function_call_output"
        if i <= 2:
            output = [{"id": f"fc_{i}", "type": "function_call", "call_id": f"call_{i}", "status": "completed",
                       "name": "write_candidate" if i == 1 else "run_unit_tests",
                       "arguments": '{"candidate_id":"guarded"}' if i == 1 else "{}"}]
        else:
            assert json.loads(body["input"][0]["output"])["passed"] is True
            output = [{"id": "msg_1", "type": "message", "status": "completed", "role": "assistant",
                       "content": [{"type": "output_text", "text": "ok", "annotations": []}]}]
        return httpx.Response(200, json={"id": f"resp_{i}", "object": "response", "created_at": 1,
                                         "status": "completed", "model": "offline", "output": output})

    monkeypatch.setenv("OPENAI_API_KEY", "local-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://mock.invalid/v1")
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        sdk = e1.OpenAI(api_key="local-test", base_url="https://mock.invalid/v1", http_client=transport)
        with patch.object(e1, "OpenAI", return_value=sdk):
            assert e1.run_responses_agent("test", live=True).status == "DELIVERED"
    assert len(calls) == 3
