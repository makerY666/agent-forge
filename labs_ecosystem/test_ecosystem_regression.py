"""Comprehensive offline regression suite for labs_ecosystem/, labs/ sandbox, and server.py concurrency.

Run via:
    python -m pytest
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from agents import InputGuardrail, Runner
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from mcp.server import MCPServer
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
ECO_DIR = ROOT / "labs_ecosystem"
LABS_DIR = ROOT / "labs"

if str(LABS_DIR) not in sys.path:
    sys.path.insert(0, str(LABS_DIR))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PORTABILITY_KEYS = {
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "multipleOf",
    "pattern",
    "format",
    "minItems",
    "maxItems",
}


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _assert_portable_schema(node: Any) -> None:
    if isinstance(node, list):
        for item in node:
            _assert_portable_schema(item)
    elif isinstance(node, dict):
        overlap = PORTABILITY_KEYS & set(node.keys())
        assert not overlap, f"Keywords outside portable profile: {overlap}"
        if node.get("type") == "object" or "properties" in node:
            assert node.get("additionalProperties") is False
            props = node.get("properties")
            if isinstance(props, dict):
                assert set(node.get("required") or []) == set(props.keys())
        for val in node.values():
            _assert_portable_schema(val)


def test_01_responses_schema_sanitized_and_pydantic_intact() -> None:
    mod = _load_module("eco_01", ECO_DIR / "01_openai_responses_agent.py")
    tools = mod.build_responses_tools()
    assert len(tools) == 2
    for tool in tools:
        assert tool["strict"] is True
        _assert_portable_schema(tool["parameters"])
    assert tools[0]["parameters"]["properties"]["candidate_id"]["enum"] == ["raw", "guarded"]
    with pytest.raises(ValidationError):
        mod.WriteCandidateArgs.model_validate({"code": "short"})
    assert mod.run_deterministic_verifier("raw")["passed"] is False
    receipt = mod.run_deterministic_verifier("guarded")
    assert receipt["passed"] and receipt["checked_cases"] == 5 and not receipt["failures"]
    assert receipt["artifact_hash"] == mod.sha256_full(mod.inspect.getsource(mod.CONTRAST["guarded"]))
    assert receipt["test_suite_hash"] == mod.candidates.suite_hash()
    assert mod.run_deterministic_verifier("not_in_catalog")["passed"] is False
    final = mod.run_responses_agent("选择满足边界的本地函数")
    assert final.status == "DELIVERED" and final.steps_used == 5


async def test_02_httpx_full_jitter_mock_and_timeout_isolation() -> None:
    mod = _load_module("eco_02", ECO_DIR / "02_httpx_async_client.py")
    summary = await mod.demo_full_jitter_mock()
    assert summary == {"ok_status": 200, "retry_attempts": 3, "bad_400_failed_fast": True}

    poll = await mod.poll_instruments_concurrently([("fast", 0.02), ("slow", 0.40)])
    by_name = {item["instrument"]: item for item in poll}
    assert by_name["fast"]["ok"] is True
    assert by_name["slow"]["ok"] is False


def test_03_pydantic_gateway_strict_schema_and_runtime_guards(tmp_path: Path) -> None:
    mod = _load_module("eco_03", ECO_DIR / "03_pydantic_gateway.py")
    gw = mod.PydanticExecutionGateway(tmp_path, max_budget=2)
    native = gw.export_openai_tools()
    assert native[0]["function"]["parameters"]["properties"]["target_deg"]["maximum"] == 360.0
    assert native[1]["function"]["parameters"]["properties"]["path"]["minLength"] == 1
    tools = gw.export_openai_tools(portable=True)
    assert len(tools) == 2
    for tool in tools:
        fn = tool["function"]
        assert fn["strict"] is True
        _assert_portable_schema(fn["parameters"])

    act_props = tools[0]["function"]["parameters"]["properties"]
    assert "minimum=0.0" in act_props["target_deg"]["description"]
    assert "maximum=360.0" in act_props["target_deg"]["description"]
    assert "minLength=1" in tools[1]["function"]["parameters"]["properties"]["path"]["description"]

    # Local Pydantic StrictFloat & range validation remains intact
    assert gw.dispatch("c1", "set_actuator", {"device": "stage_a", "target_deg": True})["ok"] is False
    assert gw.dispatch("c2", "set_actuator", {"device": "stage_a", "target_deg": "22.5°"})["ok"] is False
    assert gw.dispatch("c3", "set_actuator", {"device": "stage_a", "target_deg": 400.0})["ok"] is False
    assert gw.dispatch("c4", "read_config", {"path": ""})["ok"] is False
    assert gw.dispatch("c5", "read_config", {"path": "../secret.txt"})["stage"] == "gate3_path_guard"

    ok_res = gw.dispatch("c6", "set_actuator", {"device": "stage_a", "target_deg": 45.0})
    assert ok_res["ok"] is True
    replay = gw.dispatch("c6", "set_actuator", {"device": "stage_a", "target_deg": 45.0})
    assert replay["replayed"] is True and gw.budget_used == 1


async def test_04_mcp_v2_server_annotations_and_tools() -> None:
    mod = _load_module("eco_04", ECO_DIR / "04_fastmcp_server_client.py")
    assert isinstance(mod.mcp, MCPServer)
    tools = await mod.mcp.list_tools()
    assert len(tools) == 1
    ann = tools[0].annotations
    assert ann is not None
    assert ann.read_only_hint is True
    assert ann.destructive_hint is False
    assert ann.idempotent_hint is True
    assert ann.open_world_hint is False

    res = await mod.mcp.call_tool("read_detector_channel", {"channel": 1})
    assert "0.982" in str(res)
    assert mod.read_detector_channel(2)["normalized_power"] == 0.018
    for invalid in (True, 1.0, "1", 9):
        with pytest.raises(ValueError):
            mod.read_detector_channel(invalid)  # type: ignore[arg-type]


def test_05_langgraph_inmemory_saver_and_interrupt_resume() -> None:
    mod = _load_module("eco_05", ECO_DIR / "05_langgraph_state_machine.py")
    graph = mod.build_harness_graph()
    assert isinstance(graph.checkpointer, InMemorySaver)
    assert mod.route_after_verify({"verify_status": "failed", "attempt": 3}) == "__end__"

    cfg = {"configurable": {"thread_id": "pytest-thread-05"}}
    init_state = {
        "source_code": "",
        "artifact_hash": "",
        "test_suite_hash": mod.TEST_SUITE_HASH,
        "verify_status": "unknown",
        "attempt": 0,
        "audit_log": [],
        "delivery_status": "RUNNING",
    }
    paused = graph.invoke(init_state, config=cfg)
    assert "__interrupt__" in paused

    pause = paused["__interrupt__"][0]
    final_state = mod.resume_approval(graph, cfg, pause.id, pause.value["artifact_hash"],
                                      pause.value["test_suite_hash"], "approve")
    assert final_state["delivery_status"] == "DELIVERED"
    assert final_state["verify_status"] == "passed"


async def test_06_openai_agents_sdk_input_guardrail_and_blind_verifier() -> None:
    mod = _load_module("eco_06", ECO_DIR / "06_openai_agents_sdk_handoff.py")
    assert isinstance(mod.safety_input_guardrail, InputGuardrail)
    assert mod.safety_input_guardrail in mod.triage_agent.input_guardrails

    blocked = await mod.safety_input_guardrail.run(mod.triage_agent, "please disable_interlock now", None)  # type: ignore[arg-type]
    assert blocked.output.tripwire_triggered is True
    allowed = await mod.safety_input_guardrail.run(mod.triage_agent, "analyze 5000 phase points", None)  # type: ignore[arg-type]
    assert allowed.output.tripwire_triggered is False

    seen_agents: list[str] = []

    async def _fake_run(agent: Any, input: str, **_: Any) -> SimpleNamespace:
        seen_agents.append(agent.name)
        return SimpleNamespace(final_output=f"mock:{agent.name}:{len(input)}",
                               checkpoint_reason=None, interruptions=[])

    with patch.object(Runner, "run", side_effect=_fake_run):
        gen_out, ver_out = await mod.run_blind_verification_sdk("spec")
    assert seen_agents == ["CodeGenerator", "BlindVerifier"]
    assert gen_out.startswith("mock:CodeGenerator:")
    assert ver_out.startswith("mock:BlindVerifier:")


def test_labs_sandbox_blocks_rce_and_runs_valid_code() -> None:
    from agent_builder.sandbox import run_isolated_python, validate_safe_python_ast

    ok, err = run_isolated_python(
        [
            "def clamp(x, lo, hi):\n    return max(lo, min(hi, x))\n",
            "assert clamp(5, 0, 10) == 5\nassert clamp(-1, 0, 10) == 0\n",
        ],
        timeout_s=5.0,
    )
    assert ok is True, err

    malicious_samples = [
        "import os\nos.system('echo pwned')",
        "from sys import exit",
        "__import__('os').listdir('.')",
        "(1).__class__.__bases__[0].__subclasses__()",
        "g = (x for x in [1])\nb = g.gi_frame.f_builtins\nos_mod = b['__import__']('os')\nassert hasattr(os_mod, 'getcwd')",
        "g = (x for x in [1])\nf = g.gi_frame.f_globals",
        "def f(): pass\nc = f.cr_frame",
        "try:\n    1 / 0\nexcept ZeroDivisionError as e:\n    t = e.__traceback__.tb_frame",
        "'{0.gi_frame}'.format(x for x in [1])",
        "open('secret.txt', 'w').write('x')",
        "eval('1 + 1')",
        "exec('x = 1')",
        "getattr([], '__class__')",
        "with open('a') as f: pass",
    ]
    for bad in malicious_samples:
        reason = validate_safe_python_ast(bad)
        assert reason is not None, f"Malicious code was NOT blocked: {bad}"
        ran_ok, _ = run_isolated_python([bad], timeout_s=2.0)
        assert ran_ok is False

    # Defense-in-depth check: even if _build_subprocess_runner executes inside -I directly,
    # __import__ / open / eval / exec are absent from _SAFE_BUILTINS.
    from agent_builder.sandbox import _build_subprocess_runner
    import subprocess
    import tempfile

    escape_probe = (
        "g = (x for x in [1])\n"
        "b = g.gi_frame.f_builtins\n"
        "assert '__import__' not in b and 'open' not in b and 'eval' not in b and 'exec' not in b\n"
    )
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "probe.py"
        p.write_text(_build_subprocess_runner(escape_probe), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-I", str(p)], capture_output=True, text=True, timeout=5)
        assert proc.returncode == 0, proc.stderr


def test_stage04_protocol_2026_and_a2a_v1() -> None:
    s04 = _load_module("lab_04", LABS_DIR / "04_mcp_a2a_skills.py")
    srv = s04.MiniMCPServer()
    old = {"protocolVersion": "2025-11-25", "clientInfo": {"name": "test", "version": "1.0"}, "capabilities": {}}
    init_res = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": old})
    assert init_res["result"]["protocolVersion"] == "2025-11-25"
    assert "2026-07-28" in srv.handle(s04.modern_request(2, "server/discover"))["result"]["supportedVersions"]
    req = s04.modern_request(3, "tools/call", name="read_channel", arguments={"channel": 1})
    headers = {"Mcp-Method": "tools/list", "Mcp-Name": "read_channel", "MCP-Protocol-Version": "2026-07-28"}
    assert srv.handle(req, headers=headers)["error"]["code"] == -32020
    assert srv.handle(req, headers={**headers, "Mcp-Method": "tools/call"})["result"]["resultType"] == "complete"

    card = s04.MiniA2AService().agent_card()
    assert "supportedInterfaces" in card and "url" not in card
    assert card["supportedInterfaces"][0]["protocolVersion"] == "1.0"


def test_server_contextvar_concurrency_isolation() -> None:
    from agent_builder.llm_client import detect_live_config, reset_request_override, set_request_override

    env_backup = os.environ.get("OPENAI_API_KEY")

    def _worker(idx: int) -> tuple[str | None, str, str]:
        tok = set_request_override(
            api_key=f"key-{idx}",
            base_url=f"https://api-{idx}.example/v1/",
            model=f"model-{idx}",
        )
        try:
            # Yield thread so overlapping workers run concurrently
            import time

            time.sleep(0.02)
            return detect_live_config()
        finally:
            reset_request_override(tok)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_worker, range(12)))

    for idx, res in enumerate(results):
        assert res == (f"key-{idx}", f"https://api-{idx}.example/v1", f"model-{idx}")
    assert os.environ.get("OPENAI_API_KEY") == env_backup
