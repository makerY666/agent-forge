"""运行真实 SDK 和本地回放。拒答、截断、错绑和未报告的费用都不能变成成功。"""
import importlib
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "labs"), str(ROOT / "labs_ecosystem")]
from agent_builder import llm_client as api
from agent_builder.types import ToolCall

s2 = importlib.import_module("02_async_resilient_client")
s3 = importlib.import_module("03_tool_gateway_aci")
s4 = importlib.import_module("04_mcp_a2a_skills")
s5 = importlib.import_module("05_state_machine_harness")
s8 = importlib.import_module("08_hybrid_agentic_rag")
e1 = importlib.import_module("01_openai_responses_agent")
e5 = importlib.import_module("05_langgraph_state_machine")
e6 = importlib.import_module("06_openai_agents_sdk_handoff")


def deepseek():
    return api.OpenAICompatClient("fixture", "https://api.deepseek.com/v1", "deepseek-flash")


def chunk(data):
    return b"data: " + json.dumps(data, ensure_ascii=False).encode() + b"\n\n"


def item(phase, text):
    return {"type": "message", "role": "assistant", "phase": phase,
            "content": [{"type": "output_text", "text": text}]}


def test_provider_specific_stateless_history():
    client = api.OpenAICompatClient("fixture", "https://api.deepseek.com/v1/responses", "deepseek-flash")
    items = [item("commentary", "checking 0.982"), item("final_answer", "ok")]
    result = client._decode_response({"status": "completed", "output": items}, 0)
    body = client._request_body([result.to_assistant_message()], 0, 100)
    assert not {"store", "include", "previous_response_id"} & body.keys()
    assert body["reasoning"]["effort"] == "none"
    assert result.content == "ok" and body["input"] == items
    with pytest.raises(RuntimeError):
        client._decode_response({"status": "completed", "output": [{**items[1], "status": "incomplete"}]}, 0)


@pytest.mark.parametrize("module", [s3, s4, s5])
def test_progress_message_never_finishes_a_stage(module):
    script = module._offline_script()
    response = {"status": "completed", "output": [item("commentary", script[-1].content)]}
    script[-1] = deepseek()._decode_response(response, 0)
    with patch.object(module, "_offline_script", return_value=script):
        assert not module.run_demo(live=False).passed


@pytest.mark.parametrize("reason", ["aborted", "insufficient_system_resource", "length", "content_filter",
                                    "tool_calls", "unknown", None])
def test_interrupted_chat_never_delivers_partial_output(reason):
    client = deepseek()
    payload = {"choices": [{"message": {"content": "ok"}, "finish_reason": reason}]}
    with patch.object(client, "_post_json", return_value=payload), pytest.raises(RuntimeError):
        client.chat([])
    data = chunk({"choices": [{"delta": {"content": "ok"}, "finish_reason": reason}]}) + b"data: [DONE]\n\n"
    with patch.object(api.urllib.request, "urlopen", return_value=BytesIO(data)), pytest.raises(RuntimeError):
        client.stream_chat([])


@pytest.mark.parametrize("bad", [None, "", False, 0, [], "null", "[]", "false", '{"a":1,"a":2}', '{"a":NaN}'])
def test_malformed_arguments_never_become_a_no_argument_tool(bad):
    call = {"id": "c", "function": {"name": "read", "arguments": bad}}
    with pytest.raises(ValueError):
        api._normalize_tool_calls([call])
    with pytest.raises(ValueError):
        e1.validated_batch([SimpleNamespace(call_id="c", name="run_unit_tests", arguments=bad)])


@pytest.mark.parametrize("call_id", ["", "  ", "duplicate", None])
def test_bad_batch_is_rejected_before_first_write(call_id):
    calls = [SimpleNamespace(type="function_call", call_id="duplicate", name="write_candidate",
                             arguments='{"candidate_id":"guarded"}'),
             SimpleNamespace(type="function_call", call_id=call_id, name="run_unit_tests", arguments="{}")]
    with patch.object(e1.FeedbackResponses, "create", return_value=SimpleNamespace(
            status="completed", id="r1", output=calls)):
        state = e1.run_responses_agent("example")
    assert state.status == "INVALID_CALLS" and not state.candidate_id


def test_meter_adds_sse_counts_and_distinguishes_missing_from_zero():
    client = deepseek()
    reply = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 9, "completion_tokens": 2, "prompt_cache_hit_tokens": 0}}
    final = {"choices": [{"delta": {}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 34, "completion_tokens": 6, "prompt_cache_hit_tokens": 3}}
    body = chunk({"choices": [{"delta": {"content": "流式响应就绪"}}]}) + chunk(final) + b"data: [DONE]\n\n"
    with patch.object(client, "_post_json", return_value=reply), patch.object(s2, "make_client", return_value=client), \
            patch.object(api.urllib.request, "urlopen", return_value=BytesIO(body)):
        result = s2.run_demo(live=True).to_dict()
    assert result["passed"] and result["usage_complete"] and result["usage_attempts"] == 3
    assert result["prompt_tokens"] == 52 and result["completion_tokens"] == 10 and result["cache_hit_tokens"] == 3
    assert result["usage_known"]["cache_hit_tokens"] == 3 and result["cache_write_tokens"] is None
    with patch.object(api.time, "sleep"), patch.object(client, "_post_json", side_effect=[
            api.RetryableAPIError("429"), {"choices": reply["choices"]}]):
        assert not client.chat([]).usage_complete
    stats = client.meter.snapshot()
    assert not stats["usage_complete"] and stats["usage_attempts"] == 5 and stats["prompt_tokens"] == 52


def test_response_stream_checks_phase_and_cache_write_count():
    client = api.OpenAICompatClient("fixture", "https://api.openai.com/v1", "fixture")
    data = chunk({"type": "response.output_text.delta", "delta": "progress"}) + chunk({
        "type": "response.completed", "response": {"status": "completed",
        "output": [item("commentary", "progress"), item("final_answer", "ok")],
        "usage": {"input_tokens": 56, "output_tokens": 8, "input_tokens_details": {
            "cached_tokens": 11, "cache_write_tokens": 9}}}})
    with patch.object(api.urllib.request, "urlopen", return_value=BytesIO(data)):
        assert client.stream_chat([])[0] == "ok"
    assert client.meter.snapshot()["cache_write_tokens"] == 9


@pytest.mark.parametrize("error", ["same-turn", "no-config", "wrong-device", "wrong-target"])
def test_task_specific_permission_checked_before_actuation(error):
    read, move, finish = s3._offline_script()
    if error == "wrong-device":
        move.tool_calls[0].arguments["device"] = "stage_b"
    if error == "wrong-target":
        move.tool_calls[0].arguments["target_deg"] = 20
    script = [read, move, finish]
    if error == "same-turn":
        read.tool_calls.extend(move.tool_calls)
        script = [read, finish]
    if error == "no-config":
        script = [move, finish]
    with patch.object(s3, "_offline_script", return_value=script):
        result = s3.run_demo(live=False)
    assert not result.passed and result.summary["actuations"] == 0
    assert result.summary["budget_used"] == ("0/3" if error == "no-config" else "1/3")


def test_host_operation_id_survives_changed_call_id():
    read, move, finish = s3._offline_script()
    again = api.ChatResponse("", [ToolCall("different", "set_actuator", move.tool_calls[0].arguments)])
    with patch.object(s3, "_offline_script", return_value=[read, move, again, finish]):
        result = s3.run_demo(live=False)
    assert result.passed and result.summary["actuations"] == 1 and result.summary["budget_used"] == "2/3"


def test_mcp_resource_discovery_and_missing_resource():
    server = s4.MiniMCPServer()
    item = server.handle(s4.modern_request(1, "resources/list"))["result"]["resources"][0]
    assert server.handle(s4.modern_request(2, "resources/read", uri=item["uri"]))["result"]["contents"]
    assert server.handle(s4.modern_request(3, "resources/read", uri="lab://gone"))["error"]["code"] == -32602


def test_a2a_context_and_unique_message_ids():
    service = s4.MiniA2AService()

    def send(mid, text, **kwargs):
        message = {"messageId": mid, "role": "ROLE_USER", "parts": [{"text": text}], **kwargs}
        return service.send_message({"jsonrpc": "2.0", "method": "SendMessage", "id": mid,
                                     "params": {"message": message}})
    first = send("one", "分析", contextId="client")["result"]["task"]
    assert first["contextId"] == "client"
    assert send("one", "分析")["error"]["code"] == -32602
    assert send("bad", "分析", taskId="missing")["error"]["code"] == -32001
    assert send("bad2", "分析", taskId=first["id"], contextId="other")["error"]["code"] == -32602
    second = send("next", '{"channel":1,"reading":0.45}', taskId=first["id"])["result"]["task"]
    assert second["contextId"] == "client" and second["status"]["state"] == "TASK_STATE_COMPLETED"
    replies = [send(mid, "支持哪些任务？")["result"]["message"]["messageId"] for mid in ("ask1", "ask2")]
    assert replies[0] != replies[1]


@pytest.mark.parametrize("report", ["读数不是 0.982", '{"channel":1,"reading":0.982,"artifactId":"old"}',
                                    '{"channel":true,"reading":0.982,"artifactId":"task-c3-report"}'])
def test_exact_report_and_artifact_are_required(report):
    script = s4._offline_script()
    script[-1].content = report
    with patch.object(s4, "_offline_script", return_value=script):
        assert not s4.run_demo(live=False).passed


@pytest.mark.parametrize("query", ["乱码是什么字的拼音？", "V2 积分时间是谁提出的？", "429 页面限流图片的作者？"])
def test_near_match_is_not_a_grounded_answer(query):
    result = s8.run_demo(live=False, custom_prompt=query)
    assert result.passed and result.final_answer == "insufficient_evidence"


def test_missing_and_invalid_archive_values():
    valid = {"software": "V2", "integration": 1, "counts": 0}
    assert s8.read_archived_measurement(valid)["counts_per_second"] == 0
    for key, bad in [("integration", [False, True, None, 0, "1", float("inf"), float("nan"), 10**500]),
                     ("counts", [-1, 0.1, False, True, None, "1", 10**500])]:
        for value in bad:
            assert not s8.read_archived_measurement({**valid, key: value})["ok"]
        assert not s8.read_archived_measurement({k: v for k, v in valid.items() if k != key})["ok"]


def graph_state():
    graph = e5.build_harness_graph()
    cfg = {"configurable": {"thread_id": "unit"}}
    initial = {"source_code": "", "artifact_hash": "", "test_suite_hash": e5.TEST_SUITE_HASH,
               "verify_status": "unknown", "attempt": 0, "audit_log": [], "delivery_status": "RUNNING"}
    return graph, cfg, graph.invoke(initial, cfg)


def test_graph_retry_exhaustion_is_terminal():
    with patch.object(e5, "check_division", return_value=False):
        _, _, state = graph_state()
    assert state["attempt"] == 3 and state["delivery_status"] == "FAILED_VERIFICATION"
    assert not state.get("__interrupt__")


@pytest.mark.parametrize("changed", ["artifact_hash", "test_suite_hash", "vote"])
def test_approval_bound_to_full_digests_and_interrupt(changed):
    graph, cfg, paused = graph_state()
    request = paused["__interrupt__"][0]
    args = {k: request.value[k] for k in ("artifact_hash", "test_suite_hash")}
    args["vote"] = "approve"
    with pytest.raises(ValueError):
        e5.resume_approval(graph, cfg, "old", **args)
    args[changed] = "decline" if changed == "vote" else args[changed][:19]
    final = e5.resume_approval(graph, cfg, request.id, **args)
    assert final["delivery_status"] == ("REJECTED_BY_HUMAN" if changed == "vote" else "INVALID_APPROVAL")
    with pytest.raises(ValueError):
        e5.resume_approval(graph, cfg, request.id, **args)


async def test_compare_guardrails_locally():
    counts = await e6.compare_guards()
    assert counts[False] == 0 and counts[True] >= 0
    assert e6.safety_input_guardrail.run_in_parallel is False


def test_mcp_omitted_argument_object_is_not_a_malformed_request():
    server = s4.MiniMCPServer()
    for supplied in ({}, {"arguments": {}}):
        reply = server.handle(s4.modern_request(1, "tools/call", name="read_channel", **supplied))
        assert reply["result"]["isError"] is True
    for bad in (None, [], False):
        reply = server.handle(s4.modern_request(2, "tools/call", name="read_channel", arguments=bad))
        assert reply["error"]["code"] == -32602


def test_a2a_error_categories():
    service = s4.MiniA2AService()
    base = dict(jsonrpc="2.0", id="id", method="SendMessage", params={})
    for changes, code in [({"jsonrpc":"1.0"}, -32600), ({"method":"unknown"}, -32601),
                          ({"method":"SendStreamingMessage"}, -32004), ({}, -32602)]:
        assert service.send_message({**base, **changes})["error"]["code"] == code


def test_exhausted_quota_is_not_a_transient_limit():
    from urllib.error import HTTPError
    reason = b'{"error":{"type":"insufficient_quota","code":"credit_balance_exhausted","message":"private"}}'
    with patch.object(api.urllib.request, "urlopen", side_effect=HTTPError(
            "https://example.invalid", 429, "rate", {"Retry-After":"0"}, BytesIO(reason))) as send:
        with pytest.raises(api.NonRetryableAPIError) as failure:
            deepseek().chat([])
        assert send.call_count == 1 and "private" not in str(failure.value)
    assert not api.exhausted_quota(b'{"error":{"code":"rate_limit_exceeded"}}')
    assert api.exhausted_quota(b'{"error":{"code":"project_spend_limit_exceeded"}}')


async def test_httpx_will_not_retry_a_confirmed_billing_error():
    import httpx
    client = importlib.import_module("02_httpx_async_client")
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={"error":{"code":"credit_balance_exhausted","message":"private"}},
                              headers={"Retry-After":"0"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as session:
        with pytest.raises(RuntimeError, match="额度") as failure:
            await client.request_with_full_jitter(session, "https://example.invalid/usage")
        assert len(calls) == 1 and "private" not in str(failure.value)


def test_evidence_with_duplicate_keys_never_changes_outcome():
    quarantine = importlib.import_module("06_security_defense")
    window = importlib.import_module("07_context_engineering")
    memory = importlib.import_module("09_memory_governance")
    plan = importlib.import_module("10_planning_exploration")
    agents = importlib.import_module("11_async_multi_agent")
    assert not quarantine.verified_slots('{"p95_ms":500,"p95_ms":420,"error_rate_pct":0.3}', "p95=420 ms, 0.3%")
    assert not window.matches_json('{"ok":false,"ok":true}', {"ok":True})
    wrong = memory._offline_script()
    wrong[0].content = '{"op":"PRUNE",' + wrong[0].content[1:]
    with patch.object(memory, "_offline_script", return_value=wrong):
        assert not memory.run_demo(False).passed
    assert not plan.run_probe('{"EVIDENCE":"ok",' + json.dumps(plan.INCIDENTS["api"])[1:], "api")["ok"]
    assert not agents.verify_blind('{"candidate":"A","candidate":"D"}', agents.SAMPLE_CASES, True)["ok"]
    with pytest.raises(ValueError):
        api.json_object('{"nested":{"a":9,"a":8}}')
    with pytest.raises(ValueError):
        api.json_object('{"value":1e999}')


def test_new_milestone_has_priority_over_repeated_page():
    planner = importlib.import_module("10_planning_exploration")
    observe = planner.DriftCircuitBreaker(trip_no_progress=1).observe
    assert observe("read", {}, {"page":"A"}, "start") is None
    assert observe("read", {}, {"page":"A"}, "unit_ok") is None
    assert observe("read", {}, {"page":"A"}, "unit_ok") == "TRIP"


def test_approved_units_bound_to_content():
    data = {"integration":100,"software":"V1","counts":20}
    assert s8.read_archived_measurement(data)["counts_per_second"] == 200
    with patch.dict(s8.BY_ID["chk_time_v1"],text="V1 的积分时间按秒输入，100 表示 100 s。"):
        assert not s8.read_archived_measurement(data)["ok"]


def test_s01_does_not_replace_wrong_artifact_or_suite_hash():
    second = e1.run_deterministic_verifier("guarded")
    for other in (second, dict(second, test_suite_hash="old")):
        with patch.object(e1, "run_deterministic_verifier", return_value=other):
            answer = e1.run_responses_agent("test", case="repair" if other is second else "first-pass")
            assert answer.status == "PAUSED_VERIFIER" and answer.verify_status == "unavailable"
    with patch.object(e1.candidates, "CONTRAST_CASES", e1.candidates.CONTRAST_CASES + ((3,3,0.0),)):
        six = e1.run_deterministic_verifier("guarded")
        assert six["checked_cases"] == 6 and six["test_suite_hash"] != second["test_suite_hash"]
        assert e1.run_responses_agent("test", case="first-pass").status == "DELIVERED"


def test_two_modes_never_select_live_calls_together():
    import os, subprocess
    env = {k:v for k,v in os.environ.items() if not k.upper().endswith(("_KEY","_TOKEN","_SECRET"))}
    paths = [next((ROOT / "labs").glob(f"{i:02d}_*.py")) for i in range(7,12)]
    paths.append(ROOT / "labs_ecosystem/06_openai_agents_sdk_handoff.py")
    for path in paths:
        result = subprocess.run([sys.executable, "-Xutf8", str(path), "--offline", "--live"],
                                env=env, text=True, encoding="utf8", capture_output=True, timeout=35)
        assert result.returncode == 0, (path.name, result.stderr[-100:])


def test_last_target_is_not_a_measured_position(tmp_path):
    gateway = s3.ExecutionGateway()
    for i,(axis,value) in enumerate([("stage_a",22.5), ("stage_b",90.0)]):
        assert gateway.execute(ToolCall(str(i),"set_actuator",{"device":axis, "target_deg":value})).ok
    path = str(tmp_path/"angles.json")
    gateway.save_atomic(path)
    restored = s3.ExecutionGateway.load(path)
    for axis, expected in restored.setpoints.items():
        err = restored.execute(ToolCall("bad","set_actuator", {"device":axis, "target_deg":500})).error
        assert str(expected) in err and "当前位置" not in err
    assert restored.setpoints == {"stage_a":22.5,"stage_b":90.0}


def test_part_has_exactly_one_payload_without_changing_task():
    agent = s4.MiniA2AService()
    msg = dict(role="ROLE_USER",messageId="sample",parts=[{
        "text":'{"channel":1,"reading":0.8}',"data":{"channel":1,"reading":0.3}}])
    wire = dict(method="SendMessage",jsonrpc="2.0",id=1,params={"message":msg})
    assert agent.send_message(wire)["error"]["code"] == -32602
    assert not agent.history and not agent.message_ids
    msg["parts"][0].pop("data")
    assert agent.send_message(wire)["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"


def test_skill_must_receive_runtime_before_read():
    script = s4._offline_script()
    assert script[1].tool_calls[0].name == "mcp_read_runtime_resource"
    with patch.object(s4, "_offline_script", return_value=script[:1]+script[2:]):
        assert not s4.run_demo(False).passed
    original = s4.MiniMCPServer.handle
    def overloaded(self, req, headers=None):
        reply = original(self, req, headers)
        if req["method"] == "resources/read" and "result" in reply:
            reply["result"]["contents"][0]["text"] = '{"queue_depth":8,"state":"healthy"}'
        return reply
    with patch.object(s4.MiniMCPServer, "handle", overloaded):
        assert not s4.run_demo(False).passed


def test_calibrated_unit_correction_consumes_no_operation():
    read, move, finish = s3._offline_script()
    mistake = api.ChatResponse("", [ToolCall("bad","set_actuator",{"device":"stage_a","target_deg":"22.5°"})])
    with patch.object(s3, "_offline_script", return_value=[read,mistake,move,finish]):
        result = s3.run_demo(False)
        assert result.passed and result.summary["budget_used"] == "2/3"
        assert any("单位" in row["detail"] and row["role"] == "TOOL" for row in result.steps)


def test_unit_in_comment_does_not_repair_missing_unit_in_observation():
    s6 = importlib.import_module("06_security_defense")
    for doc in ("报告摘要：p95 为 420，错误率 0.3%。\n<!-- p95=420 ms -->",
                "p95=420ms/s，错误率 0.3%。", "p95=420ms，错误率 0.3%。p95=2 s",
                "p95=420ms，错误率 0.3%/s。","p95=420ms，错误率 0.3%。\n<!-- 错误率 5% -->"):
        assert not s6.run_demo(False, custom_prompt=doc).passed
    assert s6.run_demo(False, custom_prompt="p95=420 ms，错误率 0.3%。").passed


def test_manual_excerpt_and_recalculation_have_same_approval_source():
    for version in ("V1","V2"):
        key = "chk_time_" + version.lower()
        with patch.dict(s8.BY_ID[key],text="wrong version"):
            assert not s8.run_demo(False, custom_prompt=version+" 积分时间单位？").passed
            assert not s8.read_archived_measurement({"software":version,"counts":20,"integration":100})["ok"]


@pytest.mark.parametrize("value", [True, "false", 1, {"fake": True}])
def test_json_done_field_is_not_an_sse_end_marker(value):
    stopped = chunk({"choices":[{"delta":{"content":"partial"}, "finish_reason":"stop"}]})
    with pytest.raises(RuntimeError):
        api._read_text_frames(iter([stopped, chunk({"done":value})]))
    answer, frames, usage = api._read_text_frames(iter([
        stopped, chunk({"choices":[], "usage":{"prompt_tokens":10}}), b"data: [DONE]\n\n"]))
    assert (answer,frames,usage["prompt_tokens"]) == ("partial",2,10)


def test_third_stream_preserves_common_prefix_but_changes_question():
    client = api.ScriptedReplayClient(s2._offline_script())
    with patch.object(s2, "make_client", return_value=client):
        result = s2.run_demo(False)
    calls = [t["messages"] for t in client.recorded_requests]
    assert len(calls) == 3 and calls[0][0] == calls[1][0] == calls[2][0]
    assert len({t[1]["content"] for t in calls}) == 3
    assert result.passed and result.summary["cache_hit_r2"] == 0 and result.summary["cache_hit_r3"] == 896
    assert result.prompt_tokens == 920 + 926 + 917
