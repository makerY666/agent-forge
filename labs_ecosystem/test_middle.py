"""S07–11 的反例实验。只替换预录回复，不访问付费 API。"""

import asyncio
from importlib import import_module
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "labs"))
sys.path.insert(0, str(ROOT / "labs_ecosystem"))
from agent_builder.llm_client import ChatResponse
from agent_builder.types import MemoryRecord

context = import_module("07_context_engineering")
rag = import_module("08_hybrid_agentic_rag")
memory = import_module("09_memory_governance")
planning = import_module("10_planning_exploration")
multi = import_module("11_async_multi_agent")
sdk = import_module("06_openai_agents_sdk_handoff")


@pytest.mark.parametrize("module", [context, rag, memory, planning, multi])
def test_all_presets_offline(module, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    stages = json.loads((ROOT / "labs/workbench_meta.json").read_text("utf-8"))["stages"]
    stage = next(row for row in stages if row["file"] == Path(module.__file__).name)
    for preset in stage["presets"]:
        result = module.run_demo(custom_prompt=preset["prompt"])
        assert result.mode == "offline"
        assert result.passed, result.steps


def test_context_exact_facts_and_three_restores(tmp_path):
    report = context.run_demo(live=False).summary
    assert report["facts"] == {"mean": 0.504595, "unit": "V", "outliers": 4, "rows": 5000}
    folds = context.exercise_window(tmp_path, context.expected_summary(report["facts"]))
    assert len(folds) == 3
    assert all(f["before"] >= 8400 and f["after"] <= 3600 for f in folds)
    assert all(f["first_failure"] == "HTTP 400: missing channel" for f in folds)
    assert folds[0]["restored"] < folds[1]["restored"] < folds[2]["restored"]


def test_context_giant_turn_digest_and_overfull_summary(tmp_path):
    w = context.ContextWindow(tmp_path, {}, 2000)
    turn = {"call": 1, "result": "x" * 2200}
    assert w.append(turn)["kept"] == 0
    assert w.unfold() == [turn]
    (tmp_path / "history-1.json").write_text("[]")
    with pytest.raises(ValueError, match="变更"):
        w.unfold()
    tiny = context.ContextWindow(tmp_path, {"fact": "x" * 2500}, 2000)
    with pytest.raises(ValueError, match="低水位"):
        tiny.append({"call": 2})


def test_context_rejects_wrong_mean_and_false_certainty():
    script = context._offline_script()
    script[0].content = script[0].content.replace("0.504595", "0.501")
    with patch.object(context, "_offline_script", return_value=script):
        assert not context.run_demo(live=False).passed
    script = context._offline_script()
    script[1].content = script[1].content.replace("false", "true")
    with patch.object(context, "_offline_script", return_value=script):
        assert not context.run_demo(live=False).passed


def test_rag_requires_search_even_with_right_answer():
    with patch.object(rag, "_offline_script", return_value=rag._offline_script()[1:]):
        assert not rag.run_demo(live=False).passed
    with patch.object(rag, "_offline_script", return_value=[ChatResponse(content="[chk_not_retrieved]")]):
        assert not rag.run_demo(live=False).passed


def test_rag_requires_source_text_and_version():
    correct, stale = "chk_time_v2", "chk_time_v1"
    hits = {correct: rag.BY_ID[correct], stale: rag.BY_ID[stale]}
    for key, quote_from in ((stale, stale), (correct, stale)):
        text = f"[{key}] {hits[quote_from]['text']}"
        assert not rag.verify_grounded_citations(text, hits, correct)["ok"]
    assert not rag.verify_grounded_citations("insufficient_evidence", hits, correct)["ok"]
    assert rag.run_demo(live=False, custom_prompt="积分时间用什么单位？").summary["verdict"]["abstained"]
    assert rag.run_demo(live=False, custom_prompt="V2 积分时间单位？").passed
    assert rag.run_demo(live=False, custom_prompt="V1 积分时间单位？").passed


def test_archived_measurement_version_changes_interpretation():
    header = {"integration": 100, "counts": 20}
    assert not rag.read_archived_measurement(header)["ok"]
    assert rag.read_archived_measurement(dict(header, software="V1"))["counts_per_second"] == 200
    assert rag.read_archived_measurement(dict(header, software="V2"))["counts_per_second"] == 0.2
    for version in ("v1", "v2"):
        out = rag.run_demo(live=False, custom_prompt=version + " 累计光子的时长用什么单位？")
        assert out.passed and out.final_answer.startswith("[chk_time_" + version + "]")


def test_retraction_cascades_in_arbitrary_order_and_preserves_independent_support():
    records = [
        MemoryRecord("proc_1", "p", "process", derived_from=["a"]),
        MemoryRecord("a", "a", "first", derived_from=["ep", "ep2"]),
        MemoryRecord("b", "b", "second", derived_from=["ep"]),
        MemoryRecord("c", "c", "third", derived_from=["b"]),
        MemoryRecord("d", "d", "unrelated", derived_from=["ep2"]),
    ]
    assert set(memory.retract_episode(records, "ep")) == {"proc_1", "a", "b", "c"}
    assert [row.confidence for row in records] == [
        "paused", "needs_reverification", "retracted", "retracted", "verified"
    ]
    assert set(memory.retract_episode(records, "ep2")) == {"proc_1", "a", "d"}
    assert all(row.confidence == "retracted" for row in records)


def test_reject_cycle_before_any_mutation():
    records = [MemoryRecord("a", "a", "a", derived_from=["ep", "b"]),
               MemoryRecord("b", "b", "b", derived_from=["a"])]
    with pytest.raises(ValueError, match="循环"):
        memory.retract_episode(records, "ep")
    assert records[0].derived_from == ["ep", "b"]


def test_candidate_lifecycle_and_untrusted_patch():
    records, log = [], []
    event_log = {"ep1": "raw one", "ep2": "raw two"}
    one = {"op": "ADD", "topic": "retry_policy", "claim": "raw one", "derived_from": ["ep1"]}
    for bad in ({"claim": "fabricated"}, {"derived_from": ["ep3"]}, {"scope": "prod"}, {"op": "DELETE"}):
        with pytest.raises(ValueError):
            memory.apply_patch(records, {**one, **bad}, event_log, log)
    assert records == [] and log == []
    key = memory.apply_patch(records, one, event_log, log)
    assert records[0].confidence == "hypothesis" and records[0].scope == "review"
    two = {**one, "op": "UPDATE", "claim": "raw two", "derived_from": ["ep2"]}
    assert memory.apply_patch(records, two, event_log, log) == key
    assert records[0].claim == "raw two"
    assert memory.apply_patch(records, {**two, "op": "PRUNE"}, event_log, log) == key
    assert records[0].confidence == "retracted"
    assert len(log) == 3 and "raw one" in log[0]


def test_uct_backpropagates_once_and_alternating_keys_do_not_fake_progress():
    tree = planning.tree_round()
    assert tree["choice"] == tree["next_choice"] == "C"
    assert tree["branch_n"] == 2 and tree["branch_mean"] == 0.45
    assert tree["parent_n"] == 13 and tree["child_n"] == 1
    breaker = planning.DriftCircuitBreaker(trip_goal_stall=3)
    signals = [breaker.observe("read", {}, {"file": i}, k) for i, k in enumerate("ababa")]
    assert signals[-1] == "TRIP"


def test_repeat_counter_is_scoped_to_the_same_action_and_state():
    b = planning.DriftCircuitBreaker()
    assert b.observe("read", {}, {"page": "A"}) is None
    assert b.observe("query", {}, {"page": "B"}) is None
    assert b.observe("query", {}, {"page": "A"}) is None
    assert b.observe("query", {}, {"page": "A"}) == "WARN"


def test_reflection_requires_grounded_action():
    for malformed in ("[EVIDENCE]\n[CAUSE_HYPOTHESIS]\n[NEXT_EXPERIMENT]", "{}",
                      json.dumps(planning.INCIDENTS["search"])):
        assert not planning.run_probe(malformed, "api")["ok"]
    assert planning.run_probe(json.dumps(planning.INCIDENTS["api"]), "api")["missing"] == ["channel"]


def test_lease_expiry_and_old_version():
    lease = multi.SimulatedLease()
    version = lease.acquire(0, 5)
    assert lease.accepts(version, 4.99)
    with pytest.raises(ValueError):
        lease.acquire(4.99, 1)
    assert not lease.accepts(version, 5)
    fresh = lease.acquire(5, 5)
    assert lease.accepts(fresh, 7) and not lease.accepts(version, 7)


async def test_domain_isolation_is_required():
    report = await asyncio.wait_for(multi._run_bus_demo(), timeout=5)
    assert multi.bus_passes(report)
    report["handled"].remove("station_b_ok")
    assert not multi.bus_passes(report)


def test_hidden_cases_detect_three_weak_assertions():
    weak = '{"cases":[[-1,0,10,0],[0,-1,1,0],[1,-10,0,0]]}'
    result = multi.verify_blind('{"candidate":"A"}', weak)
    assert result["coverage_ok"] and result["blind_match"]
    assert not result["independent_ok"] and not result["ok"]
    assert not multi.verify_blind('{"candidate":"C"}', multi.SAMPLE_CASES, strict=True)["ok"]
    assert multi.verify_blind('{"candidate":"D"}', multi.SAMPLE_CASES, strict=True)["ok"]
    assert not multi.verify_blind("def clamp(x, lo, hi): return 0", "assert True")["ok"]


async def test_sdk_offline_runner_and_blocking_guardrail():
    assert not sdk.safety_input_guardrail.run_in_parallel
    await sdk.main(live=False)
    local = sdk.ReplayModel()
    route = await sdk.Runner.run(sdk.triage_agent, input="模拟遥测", run_config=sdk.config(local))
    assert route.last_agent.name == sdk.hardware_triage_agent.name
    assert local.calls == 2
