# -*- coding: utf-8 -*-
"""Stage 05 (Ch 06): Explicit Versioned State Machine, Dual-Hash Receipts & Atomic Checkpointing.

Demonstrates LangGraph-style checkpointing + OpenHands-style EventStream:
- Dual-hash receipt binding (artifact_hash AND test_suite_hash)
- Mutation auto-resets verification state to unknown
- Atomic checkpoint save (tmp + flush + fsync + os.replace) and crash recovery
"""

import json
import os
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import AgentState, StageResult, ToolCall, ToolSpec, sha256_short


class VersionedHarness:
    """Single-writer state machine that keeps task truth outside chat history."""

    def __init__(self, goal: str, test_suite_source: str) -> None:
        self.state = AgentState(goal=goal, test_suite_hash=sha256_short(test_suite_source))
        self.events = []  # type: List[Dict[str, Any]]
        self.source = ""

    def _emit(self, kind: str, detail: Dict[str, Any]) -> None:
        self.events.append({"seq": len(self.events) + 1, "ts": round(time.time(), 3), "kind": kind, "detail": detail})

    def commit(self, code: str) -> Dict[str, Any]:
        self.source = code
        self.state.candidate_version += 1
        self.state.candidate_hash = sha256_short(code)
        self.state.verify_status = "unknown"  # mandatory invalidation
        self._emit("commit_candidate", {"v": self.state.candidate_version, "hash": self.state.candidate_hash})
        return self.state.to_snapshot()

    def apply_receipt(self, receipt: Dict[str, Any]) -> bool:
        if receipt.get("source") != "deterministic_tool":
            self._emit("receipt_rejected", {"reason": "non_tool_source"})
            return False
        if receipt.get("artifact_hash") != self.state.candidate_hash:
            self._emit("receipt_rejected", {"reason": "stale_artifact_hash"})
            return False
        if receipt.get("test_suite_hash") != self.state.test_suite_hash:
            self._emit("receipt_rejected", {"reason": "test_suite_tampered"})
            return False
        self.state.verify_status = receipt["verdict"]
        self._emit("receipt_applied", {"verdict": receipt["verdict"]})
        return True

    def save_atomic(self, path: str) -> None:
        tmp = path + ".tmp"
        payload = {"state": self.state.__dict__, "events": self.events, "source": self.source}
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: str) -> "VersionedHarness":
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        h = cls(payload["state"]["goal"], "")
        h.state = AgentState(**payload["state"])
        h.events = payload["events"]
        h.source = payload["source"]
        return h


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(content="先提交候选函数并触发状态机哈希更新。", tool_calls=[ToolCall("t1", "commit_patch", {"code": "def safe_div(a, b): return 0.0 if b == 0 else a / b"})], finish_reason="tool_calls", prompt_tokens=290, completion_tokens=30, latency_ms=9.0),
        ChatResponse(content="运行外部测试工具获取双哈希绑定收据。", tool_calls=[ToolCall("t2", "verify_current", {})], finish_reason="tool_calls", prompt_tokens=340, completion_tokens=20, cache_hit_tokens=270, latency_ms=7.0),
        ChatResponse(content="双哈希匹配且验证通过，状态机已可安全交付。", finish_reason="stop", prompt_tokens=390, completion_tokens=24, cache_hit_tokens=320, latency_ms=6.0),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    test_src = "assert safe_div(6, 2) == 3.0; assert safe_div(5, 0) == 0.0"
    harness = VersionedHarness(goal=(custom_prompt or "修复 safe_div 防止除零崩溃并完成双哈希验收").strip(), test_suite_source=test_src)
    steps = []  # type: List[Dict[str, Any]]

    # 1. Pre-flight invariant checks: oral claim & stale hash & tampered test hash MUST be rejected
    harness.commit("def safe_div(a, b): return a / b")
    v1_hash = harness.state.candidate_hash
    assert harness.apply_receipt({"source": "llm_claim", "artifact_hash": v1_hash, "test_suite_hash": harness.state.test_suite_hash, "verdict": "passed"}) is False
    assert harness.apply_receipt({"source": "deterministic_tool", "artifact_hash": v1_hash, "test_suite_hash": "sha256:tampered", "verdict": "passed"}) is False
    steps.append({"step": 0, "role": "HARNESS", "action": "dual_hash_guard", "ok": True, "detail": "成功拦截口头自称通过与 test_suite_hash 篡改收据。"})

    # 2. Live LLM commits fix -> checkpoint save/reload -> verify -> deliver
    tools = [
        ToolSpec("commit_patch", "提交新的 safe_div 实现（提交后自动重置验证状态为 unknown）。", {"type": "object", "required": ["code"], "properties": {"code": {"type": "string"}}}, read_only=False, risk_level="L1"),
        ToolSpec("verify_current", "运行只读测试套件并回写绑定双哈希的收据。", {"type": "object", "properties": {}}),
    ]
    client = make_client(live=live, script=_offline_script())
    messages = [
        {"role": "system", "content": "请先调用 commit_patch 提交能安全处理 b==0 返回 0.0 的函数 safe_div(a, b)，再调用 verify_current 验证，最后给出简短总结。"},
        {"role": "user", "content": harness.state.goal},
    ]  # type: List[Dict[str, Any]]
    pt = ct = ch = 0
    final_answer = ""

    with tempfile.TemporaryDirectory() as td:
        ckpt_file = os.path.join(td, "state.json")
        for turn in range(1, 5):
            resp = client.chat(messages, tools=[s.to_openai_tool() for s in tools], temperature=0.0, max_tokens=260)
            pt += resp.prompt_tokens
            ct += resp.completion_tokens
            ch += resp.cache_hit_tokens
            messages.append(resp.to_assistant_message())
            if not resp.tool_calls:
                final_answer = resp.content
                break
            for tc in resp.tool_calls:
                payload = {"error": "unknown tool: {}".format(tc.name)}  # type: Dict[str, Any]
                if tc.name == "commit_patch":
                    snap = harness.commit(str(tc.arguments.get("code", "")))
                    harness.save_atomic(ckpt_file)
                    # Simulate crash recovery reload from atomic snapshot!
                    harness = VersionedHarness.load(ckpt_file)
                    assert harness.state.verify_status == "unknown"
                    payload = {"committed": snap, "reloaded_from_checkpoint": True}
                    steps.append({"step": turn, "role": "CHECKPOINT", "action": "commit_and_reload", "ok": True, "detail": json.dumps(payload, ensure_ascii=False)})
                elif tc.name == "verify_current":
                    ns = {}  # type: Dict[str, Any]
                    ok = False
                    safe_builtins = {
                        "float": float, "int": int, "abs": abs,
                        "ValueError": ValueError, "ZeroDivisionError": ZeroDivisionError,
                        "TypeError": TypeError, "isinstance": isinstance,
                    }
                    try:
                        exec(harness.source, {"__builtins__": safe_builtins}, ns)
                        fn = ns.get("safe_div")
                        ok = callable(fn) and fn(6, 2) == 3.0 and fn(5, 0) == 0.0
                    except Exception:
                        ok = False
                    receipt = {
                        "source": "deterministic_tool",
                        "artifact_hash": harness.state.candidate_hash,
                        "test_suite_hash": harness.state.test_suite_hash,
                        "verdict": "passed" if ok else "failed",
                    }
                    harness.apply_receipt(receipt)
                    if ok:
                        harness.state.status = "DELIVERED"
                    payload = {"verdict": receipt["verdict"], "artifact_hash": receipt["artifact_hash"], "status": harness.state.status}
                    steps.append({"step": turn, "role": "VERIFY", "action": "apply_dual_hash_receipt", "ok": ok, "detail": json.dumps(payload, ensure_ascii=False)})
                messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": json.dumps(payload, ensure_ascii=False)})

    # Verify stale v1 receipt cannot masquerade as v2!
    stale_blocked = not harness.apply_receipt({
        "source": "deterministic_tool", "artifact_hash": v1_hash,
        "test_suite_hash": harness.state.test_suite_hash, "verdict": "failed",
    })
    assert stale_blocked

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = harness.state.verify_status == "passed" and stale_blocked
    result = StageResult(
        stage_id="stage-05",
        title="显式状态机、双哈希收据与原子快照",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={
            "final_version": harness.state.candidate_version,
            "verify_status": harness.state.verify_status,
            "events_logged": len(harness.events),
            "stale_receipt_blocked": stale_blocked,
        },
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=pt,
        completion_tokens=ct,
        cache_hit_tokens=ch,
        final_answer=final_answer,
    )
    print("[Stage 05 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
