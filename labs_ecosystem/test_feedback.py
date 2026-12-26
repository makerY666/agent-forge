"""S01 B 轨的关键对照：改变回执，不改策略，第三轮会发生什么？"""
import importlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
lab = importlib.import_module("01_openai_responses_agent")


@pytest.mark.parametrize("case, status, rounds, candidate, verdict", [
    ("repair", "DELIVERED", 5, "guarded", "passed"),
    ("first-pass", "DELIVERED", 3, "guarded", "passed"),
    ("unavailable", "PAUSED_VERIFIER", 3, "raw", "unavailable"),
])
def test_scenarios(case, status, rounds, candidate, verdict):
    with patch.object(lab, "OpenAI", side_effect=AssertionError("离线练习不应联网")):
        state = lab.run_responses_agent("对照", case=case)
    assert (state.status, state.steps_used, state.candidate_id, state.verify_status) == (
        status, rounds, candidate, verdict)


def test_same_initial_choice_different_test_result():
    # 仍选 raw，但把其实现替换成已经修好的函数。若照旧回放五个动作，这个测试就会失败。
    with patch.dict(lab.CONTRAST, raw=lab.CONTRAST["guarded"]):
        state = lab.run_responses_agent("对照")
    assert (state.status, state.steps_used, state.candidate_id) == ("DELIVERED", 3, "raw")


@pytest.mark.parametrize("receipt", [
    {}, {"passed": True}, {"passed": "true", "checked_cases": 5, "failures": []},
    {"passed": True, "checked_cases": 5, "failures": [{"args": [0, 0]}]},
])
def test_no_delivery_from_malformed_evidence(receipt):
    with patch.object(lab, "run_deterministic_verifier", return_value=receipt):
        state = lab.run_responses_agent("故障注入")
    assert (state.status, state.steps_used, state.candidate_id) == ("PAUSED_VERIFIER", 3, "raw")


def test_reject_stale_receipt_with_matching_call_id():
    policy = lab.FeedbackResponses(first="raw")
    first = policy.create(input="试验", previous_response_id=None)

    def reply(response, payload):
        return policy.create(input=[{
            "type": "function_call_output", "call_id": response.output[0].call_id,
            "output": json.dumps(payload),
        }], previous_response_id=response.id)

    second = reply(first, {"ok": True, "artifact_hash": "current"})
    assert second.output[0].name == "run_unit_tests"
    with pytest.raises(ValueError, match="其他版本"):
        reply(second, {"artifact_hash": "old", "passed": True})
