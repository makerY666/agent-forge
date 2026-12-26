"""接入真实 Pydantic、MCP stdio、LangGraph 和内存追踪，不访问模型端点。"""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from station import handoff as sdk
from station.journal import digest, encode
from station.runner import BASE, trial
from station.service import CASES


@pytest.fixture(scope="module")
def outcomes():
    runs = [trial(BASE / "reference.py", name, 8592) for name in CASES]
    assert not any(row["errors"] for row in runs)
    return runs


@pytest.fixture
def packet(outcomes, tmp_path):
    path = tmp_path / "同一个班次 有空格.json"
    path.write_text(encode({"digest": digest(outcomes), "runs": outcomes}), encoding="utf-8")
    return path


def test_recompute_from_real_mcp_and_apply_decision(packet, tmp_path, capsys):
    review = sdk.review_packet(packet)
    assert review.cases == review.passed == len(CASES)
    assert review.reports + review.holds == 2 * len(CASES)
    target = tmp_path / "signed.json"
    assert sdk.handoff(packet, sdk.gate, "preview") == "pending"
    assert sdk.handoff(packet, sdk.gate, "decline") == "reject"
    assert not target.exists()
    assert sdk.handoff(packet, sdk.gate, "approve", review.fingerprint, target) == "accept"
    stamp = target.stat().st_mtime_ns
    assert json.loads(target.read_text("utf8"))["review"] == review.model_dump()
    assert sdk.save_once(target, review) == "已有相同归档"
    assert stamp == target.stat().st_mtime_ns
    existing = tmp_path / "different.json"
    existing.write_text("preserve", encoding="utf8")
    with pytest.raises(ValueError):
        sdk.save_once(existing, review)
    assert existing.read_text("utf8") == "preserve"
    printed = capsys.readouterr().out
    assert all(k in printed for k in ("mcp.review", "graph.approval", "verify_and_save", "handoff"))


def test_reject_mismatched_digest_or_changed_source(packet, tmp_path):
    review = sdk.review_packet(packet)
    target = tmp_path / "out.json"
    with patch.object(sdk, "fetch_review", return_value=review):
        with pytest.raises(ValueError):
            sdk.handoff(packet, sdk.gate, "approve", "wrong", target)
        data = json.loads(packet.read_text("utf8"))
        data["runs"][0]["answer"]["A"]["rate_cps"] += 1
        data["digest"] = digest(data["runs"])
        packet.write_text(encode(data), encoding="utf8")
        with pytest.raises(ValueError):
            sdk.handoff(packet, sdk.gate, "approve", review.fingerprint, target)
    assert not target.exists()


def test_no_approval_for_partial_or_repeated_cases(packet, outcomes):
    for incomplete in (outcomes[:-1], [outcomes[0]] * len(outcomes)):
        packet.write_text(encode({"digest": digest(incomplete), "runs": incomplete}), encoding="utf8")
        with pytest.raises(ValueError):
            sdk.review_packet(packet)
    mixed = copy.deepcopy(outcomes)
    mixed[1]["seed"] += 1
    packet.write_text(encode({"digest": digest(mixed), "runs": mixed}), encoding="utf8")
    with pytest.raises(ValueError):
        sdk.review_packet(packet)


def test_approval_requires_real_pause(packet):
    review = sdk.review_packet(packet)
    sdk.check_gate(sdk.gate)
    with pytest.raises(ValueError):
        sdk.approval(lambda s: {"decision": "accept"}, review, "approve")

    def wrong_vote(state):
        sdk.gate(state)
        return {"decision": "accept"}
    with pytest.raises(ValueError):
        sdk.approval(wrong_vote, review, "decline")


def test_post_publication_withdrawal_is_scoped_and_stops_reapproval(packet):
    def verify(*args):
        return subprocess.run([sys.executable, "-X", "utf8", "-m", "station", "verify", str(packet), *args],
                              cwd=ROOT, text=True, encoding="utf8", capture_output=True, timeout=20)
    original = packet.read_bytes()
    preview = verify("--withdraw", "night:r1")
    assert preview.returncode == 0 and "未写入文件" in preview.stdout
    assert not list(packet.parent.glob("withdrawal-*.json"))
    assert verify("--withdraw", "night:r1", "--record").returncode == 0
    assert verify().returncode != 0 and original == packet.read_bytes()
    changed = json.loads(next(packet.parent.glob("withdrawal-*.json")).read_text("utf8"))
    assert len(changed["affected"]) == 1 and changed["case"] == "night"
    alias = packet.with_name("other.json")
    alias.write_bytes(original)
    with pytest.raises(ValueError, match="撤回"):
        sdk.review_packet(alias)
