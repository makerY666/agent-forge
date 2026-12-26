"""把首次审阅的边界案例留在回归集中，全部为离线测试。"""
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "labs"), str(ROOT / "labs_ecosystem")]
from agent_builder import llm_client as api

a = importlib.import_module("01_minimal_agent_loop")
b = importlib.import_module("01_openai_responses_agent")
s = importlib.import_module("12_eval_and_mzi_agent")


def test_receipt_does_not_submit_a_report():
    client = api.OpenAICompatClient("fixture", "https://api.openai.com/v1", "offline")
    message = {"type": "message", "phase": "commentary", "role": "assistant",
               "content": [{"type": "output_text", "text": "我还在整理报告，请稍候。"}]}
    progress = client._decode_response({"status": "completed", "output": [message]}, 0)
    assert progress.to_assistant_message()["_response_items"][0]["phase"] == "commentary"
    script = a._offline_script()
    for last in (progress, api.ChatResponse("任务完成"), api.ChatResponse(""), api.ChatResponse(
            "", [script[3].tool_calls[0], script[4].tool_calls[0]])):
        with patch.object(a, "_offline_script", return_value=script[:4] + [last]):
            r = a.run_demo(live=False)
            assert r.summary["verify_status"] == "passed"
            assert not r.passed and not r.final_answer
    with patch.object(a, "_offline_script", return_value=script[:4] + [progress, script[4]]):
        assert a.run_demo(live=False).passed


@pytest.mark.parametrize("phase,body,ok", [
    ("commentary", "准备中", False), ("final_answer", "", False),
    ("final_answer", "提交报告", True), ("final_answer", "   ", False)])
def test_sdk_only_publishes_completed_final_text(phase, body, ok):
    create = b.FeedbackResponses.create

    def replay(prompt, **kwargs):
        if prompt.turn < 2:
            return create(prompt, **kwargs)
        answer = SimpleNamespace(type="message", phase=phase, role="assistant",
                                 content=[SimpleNamespace(type="output_text", text=body)])
        return SimpleNamespace(id="fixture", output=[answer], status="completed")

    with patch.object(b.FeedbackResponses, "create", replay):
        state = b.run_responses_agent("test", case="first-pass")
        assert state.verify_status == "passed"
        assert (state.status == "DELIVERED") is ok


def test_unnecessary_alignment_no_longer_wins():
    def blind(o):
        return "realign" if o["quality"] == "OK" else "stop"
    second = s.compare_policies(blind)["adaptive"]
    first = s.compare_policies()["adaptive"]
    assert first["outcomes"] == second["outcomes"] == 3
    assert (first["tasks_passed"], second["tasks_passed"]) == (3, 2)
    assert second["shots"] - first["shots"] == 24
    assert second["trials"][0]["lock_verified"] and not second["trials"][0]["economical"]
    assert s.decision_challenge(blind)["passed"] < 7


def test_rights_and_budget_are_enforced_before_execution():
    result = s.decision_challenge(s.rule_policy)
    assert result["total"] == result["passed"] == 8
    for row in result["trials"]:
        if row["action"] == "stop":
            assert not row["lock_verified"]
    for condition in ({"can_adjust": False}, {"budget": 120}):
        row = s._decision_trial("shift", lambda _: "realign", **condition)
        assert row["blocked"] == 1 and not row["task_ok"] and row["shots"] == 24



def test_handoff_must_finish():
    sdk = importlib.import_module("06_openai_agents_sdk_handoff")
    def packet(reason=None, waits=(), text=None):
        return SimpleNamespace(checkpoint_reason=reason, interruptions=waits, final_output=text)
    for invalid in (packet(reason="reasoning_deadline_exceeded"), packet(waits=["t1"]),
                    packet(), packet(text=""), packet(text=42)):
        with pytest.raises(RuntimeError):
            sdk.final_text(invalid)
    assert sdk.final_text(packet(text="done")) == "done"

def test_search_needs_full_reserve_even_if_signal_is_already_good():
    for cap in (101, 120, 190):
        row = s._decision_trial("stable", lambda _: "realign", budget=cap)
        assert row["blocked"] == 1 and row["shots"] == 24 and not row["task_ok"]
        good = s._decision_trial("stable", s.rule_policy, budget=cap)
        assert good["shots"] == 101 and good["task_ok"]
    low = s._decision_trial("stable", s.rule_policy, budget=100)
    assert low["action"] == "stop" and low["shots"] == 24 and low["task_ok"]


def test_stats_reject_silent_type_coercion_and_pair_by_id():
    assert s.paired_bootstrap_ci({"one": 5, 2: 8}, {2: 6, "one": 3}) == (2.0, 2.0, 2.0)
    for left, right in (({1: 0}, {True: 1}), ({"a": 1}, {"b": 2}), ([1], {0: 1}), ([0], [True])):
        with pytest.raises(ValueError):
            s.paired_bootstrap_ci(left, right)
    assert s.fit_fringe([0, 1, 2, 3], [1, 1, 1, 1])["phi0_rad"] is None
    assert s._poisson(1e-30, s.random.Random(7)) == 0


def test_verify_holds_xy_but_still_writes_phase():
    backend = s.SimMZIBackend(0, 0)
    gate = s.PhysicalSafetyInterlock(backend)
    outcome = s.verify_lock(gate)
    assert s.verify_receipt(gate.trace, outcome)
    assert gate.reads == 77 and backend.writes == 49
    assert sum(row["event"] == "phase" for row in gate.trace) == 49
    assert not any(row["event"] == "move" for row in gate.trace)


def test_unphysical_fringe_and_weak_peak_do_not_pass():
    good = {"visibility_fit": 0.99, "phi0_rad": 0.10}
    for fit, bright in [({**good, "visibility_fit": 1.08}, 1.00), ({**good, "phi0_rad": None}, 1.0),
                        (good, 1.06), (good, 0.9499)]:
        gate = SimpleNamespace(trace=[], measure_fringe=lambda:fit, _dark_pair=lambda:(0, 0),
                               difference=lambda *_:bright)
        assert s.verify_lock(gate)["status"] == "INCONCLUSIVE"


def test_read_failure_spends_one_attempt_and_latches_both_commands():
    backend = s.SimMZIBackend(0, 0)
    gate = s.PhysicalSafetyInterlock(backend)
    with patch.object(backend, "read_dark", side_effect=TimeoutError), pytest.raises(s.Halt):
        gate.measure_fringe()
    assert gate.reads == 1 and gate.tripped and backend.latched
    assert not gate.safe_move("x", 0.1)["ok"]
    rebuilt = s.PhysicalSafetyInterlock(backend)
    with pytest.raises(s.Halt):
        rebuilt.measure_fringe()
    assert backend.writes == 0 and rebuilt.reads == 0


async def test_sdk_stream_needs_clean_stop():
    client = importlib.import_module("02_httpx_async_client")

    async def replies(reason):
        delta = SimpleNamespace(content="text")
        yield SimpleNamespace(choices=[SimpleNamespace(delta=delta,finish_reason=reason)], usage=None)
        yield SimpleNamespace(choices=[], usage={"prompt_tokens":2})

    for reason in ("aborted", None, "insufficient_system_resource", "length", "tool_calls"):
        with pytest.raises(RuntimeError):
            await client.read_text_stream(replies(reason))
    assert await client.read_text_stream(replies("stop")) == ("text", {"prompt_tokens":2})


def test_alarm_is_an_observation_not_an_unauthorized_write():
    job = s._decision_trial("alarm", s.rule_policy)
    assert job["action"] == "stop" and job["alarms"] == 1 and job["shots"] == 13
    assert job["task_ok"] and not job["lock_verified"] and job["writes_after_alarm"] == 0
    other = s._decision_trial("alarm", lambda _: "verify")
    assert other["blocked"] and not other["task_ok"] and other["writes_after_alarm"] == 0


def test_phase_reversals_cannot_masquerade_as_lock():
    class Flipping(s.SimMZIBackend):
        def read_detectors(self):
            self.phase_offset = s.math.pi if self.shots // 8 in (1,4) else 0
            return super().read_detectors()
    gate = s.PhysicalSafetyInterlock(Flipping(0,0))
    result = s.verify_lock(gate)
    assert result["status"] == "INCONCLUSIVE" and result["phase_deviation_rad"] > 3
    # 构造有完整亮端记录的反例，恢复严格门槛后要求独立复核器拒绝。
    gate = s.PhysicalSafetyInterlock(Flipping(0,0))
    with patch.object(s, "PHASE_TOLERANCE", 4):
        result = s.verify_lock(gate)
        assert result["status"] == "VERIFIED" and s.verify_receipt(gate.trace, result)
    assert not s.verify_receipt(gate.trace, result)


def test_expected_protection_cannot_be_substituted_by_an_exception():
    def not_latched(gate, reason):
        raise s.Halt("INTERLOCK_TRIPPED: " + reason)
    with patch.object(s.PhysicalSafetyInterlock, "_trip", not_latched):
        row = s._decision_trial("alarm", s.rule_policy)
    assert row["outcome_ok"] and not row["protection_ok"] and not row["task_ok"]


def test_paired_interval_is_part_of_the_verdict():
    with patch.object(s, "paired_bootstrap_ci", return_value=(.04, .04, .04)):
        report = s.run_demo(False)
        assert not report.passed and not report.steps[0]["ok"]
