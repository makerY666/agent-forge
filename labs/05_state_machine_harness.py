# -*- coding: utf-8 -*-
"""Stage 05 (Ch 06): Explicit Versioned State Machine, Dual-Hash Receipts & Atomic Checkpointing.

Demonstrates LangGraph-style checkpointing + OpenHands-style EventStream:
- Dual-hash receipt binding (artifact_hash AND test_suite_hash)
- Mutation auto-resets verification state to unknown
- Atomic checkpoint save (tmp + flush + fsync + os.replace) and crash recovery
"""

import inspect
import json
import os
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.candidates import DIVISION, DIVISION_TESTS, check_division
from agent_builder.types import AgentState, StageResult, ToolCall, ToolSpec, sha256_short


TEST_SOURCE = json.dumps(DIVISION_TESTS) + inspect.getsource(check_division)


def digest(content: str) -> str:
    return sha256_short(content, 64)


class VersionedHarness:
    """Single-writer state machine that keeps task truth outside chat history."""

    def __init__(self, goal: str, test_suite_source: str) -> None:
        self.state = AgentState(goal=goal, test_suite_hash=digest(test_suite_source))
        self.events = []  # type: List[Dict[str, Any]]
        self.source = ""

    def _emit(self, kind: str, detail: Dict[str, Any]) -> None:
        self.events.append({"seq": len(self.events) + 1, "ts": round(time.time(), 3), "kind": kind, "detail": detail})

    def commit(self, code: str) -> Dict[str, Any]:
        if self.state.status != "RUNNING":
            raise ValueError("交付后不能再改写，需重新开启任务。")
        if not isinstance(code, str) or not code.strip():
            raise ValueError("候选不能为空。")
        self.source = code
        self.state.candidate_version += 1
        self.state.candidate_hash = digest(code)
        self.state.verify_status = "unknown"  # mandatory invalidation
        self._emit("commit_candidate", {"v": self.state.candidate_version, "hash": self.state.candidate_hash})
        return self.state.to_snapshot()

    def apply_receipt(self, receipt: Dict[str, Any]) -> bool:
        # 只有宿主验证器可调用本方法，source 字段本身不能证明来源。
        if self.state.status != "RUNNING":
            return False
        if not self.source or digest(self.source) != self.state.candidate_hash:
            return False
        if receipt.get("verdict") not in ("passed", "failed"):
            return False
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

    def try_deliver(self) -> bool:
        if (self.state.status != "RUNNING" or self.state.verify_status != "passed"
                or not self.source or digest(self.source) != self.state.candidate_hash):
            return False
        self.state.status = "DELIVERED"
        self._emit("delivered", {"version": self.state.candidate_version})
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
    def load(cls, path: str, test_suite_source: str = TEST_SOURCE) -> "VersionedHarness":
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        h = cls(payload["state"]["goal"], test_suite_source)
        h.state = AgentState(**payload["state"])
        h.events = payload["events"]
        h.source = payload["source"]
        # 校验内容一致性；快照来自本地可信目录，摘要无法为不可信来源作身份认证。
        if h.state.test_suite_hash != digest(test_suite_source):
            raise ValueError("测试已更改，不能沿用检查点。")
        if h.state.candidate_hash != (digest(h.source) if h.source else ""):
            raise ValueError("候选与检查点不一致。")
        if h.state.status == "RUNNING":
            h.state.verify_status = "unknown"  # 恢复后重新测试
        return h


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(content="先提交候选函数并触发状态机哈希更新。", tool_calls=[ToolCall("t1", "commit_patch", {"candidate_id": "guarded"})], finish_reason="tool_calls", prompt_tokens=290, completion_tokens=30, latency_ms=9.0),
        ChatResponse(content="运行外部测试工具获取双哈希绑定收据。", tool_calls=[ToolCall("t2", "verify_current", {})], finish_reason="tool_calls", prompt_tokens=340, completion_tokens=20, cache_hit_tokens=270, latency_ms=7.0),
        ChatResponse(content="双哈希匹配且验证通过，状态机已可安全交付。", finish_reason="stop", prompt_tokens=390, completion_tokens=24, cache_hit_tokens=320, latency_ms=6.0),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    test_src = TEST_SOURCE
    harness = VersionedHarness(goal=(custom_prompt or "修复 safe_div 防止除零崩溃并完成双哈希验收").strip(), test_suite_source=test_src)
    steps = []  # type: List[Dict[str, Any]]

    # 1. Pre-flight invariant checks: oral claim & stale hash & tampered test hash MUST be rejected
    harness.commit(inspect.getsource(DIVISION["raw"]))
    v1_hash = harness.state.candidate_hash
    claim = {"source": "llm_claim", "artifact_hash": v1_hash, "test_suite_hash": digest(test_src), "verdict": "passed"}
    tamper = {**claim, "source": "deterministic_tool", "test_suite_hash": "sha256:tampered"}
    if harness.apply_receipt(claim) or harness.apply_receipt(tamper):
        raise RuntimeError("收据预检未通过")
    steps.append({"step": 0, "role": "HARNESS", "action": "dual_hash_guard", "ok": True, "detail": "成功拦截口头自称通过与 test_suite_hash 篡改收据。"})

    # 2. Live LLM commits fix -> checkpoint save/reload -> verify -> deliver
    tools = [
        ToolSpec("commit_patch", "选择内置 safe_div 实现 raw（直接相除）或 guarded（先检查分母）。", {"type": "object", "additionalProperties": False, "required": ["candidate_id"], "properties": {"candidate_id": {"type": "string", "enum": ["raw", "guarded"]}}}, read_only=False, risk_level="L1"),
        ToolSpec("verify_current", "运行只读测试套件并回写绑定双哈希的收据。", {"type": "object", "properties": {}}),
    ]
    client = make_client(live=live, script=_offline_script())
    messages = [
        {"role": "system", "content": "请先调用 commit_patch 提交能安全处理 b==0 返回 0.0 的函数 safe_div(a, b)，再调用 verify_current 验证，最后给出简短总结。"},
        {"role": "user", "content": harness.state.goal},
    ]  # type: List[Dict[str, Any]]
    pt = ct = ch = 0
    final_answer = ""
    stale_blocked = False

    with tempfile.TemporaryDirectory() as td:
        ckpt_file = os.path.join(td, "state.json")
        for turn in range(1, 7):
            resp = client.chat(messages, tools=[s.to_openai_tool() for s in tools], temperature=0.0, max_tokens=260)
            pt += resp.prompt_tokens
            ct += resp.completion_tokens
            ch += resp.cache_hit_tokens
            messages.append(resp.to_assistant_message())
            if not resp.tool_calls:
                final_answer = resp.content
                break
            for tc in resp.tool_calls:
                payload = {"error": "请使用 commit_patch(candidate_id) 选择 raw 或 guarded，再调用 verify_current()。"}  # type: Dict[str, Any]
                key = tc.arguments.get("candidate_id")
                if tc.name == "commit_patch" and set(tc.arguments) == {"candidate_id"} and isinstance(key, str) and key in DIVISION:
                    snap = harness.commit(inspect.getsource(DIVISION[key]))
                    harness.save_atomic(ckpt_file)
                    # Simulate crash recovery reload from atomic snapshot!
                    harness = VersionedHarness.load(ckpt_file, test_src)
                    assert harness.state.verify_status == "unknown"
                    if harness.state.candidate_hash != v1_hash:
                        # 在仍可写入的 RUNNING 态送回过期收据，确保由哈希检查拒绝。
                        stale_blocked = not harness.apply_receipt({
                            "source": "deterministic_tool", "artifact_hash": v1_hash,
                            "test_suite_hash": digest(test_src), "verdict": "passed",
                        })
                    payload = {"committed": snap, "reloaded_from_checkpoint": True}
                    steps.append({"step": turn, "role": "CHECKPOINT", "action": "commit_and_reload", "ok": True, "detail": json.dumps(payload, ensure_ascii=False)})
                elif tc.name == "verify_current" and not tc.arguments:
                    ok = check_division(harness.source)
                    receipt = {
                        "source": "deterministic_tool",
                        "artifact_hash": digest(harness.source),
                        "test_suite_hash": digest(test_src),
                        "verdict": "passed" if ok else "failed",
                    }
                    accepted = harness.apply_receipt(receipt)
                    ok = accepted and ok
                    payload = {"verdict": receipt["verdict"], "artifact_hash": receipt["artifact_hash"], "status": harness.state.status}
                    if not ok:
                        payload["error"] = "检查分母为零时的结果及候选版本。"
                    steps.append({"step": turn, "role": "VERIFY", "action": "apply_dual_hash_receipt", "ok": ok, "detail": json.dumps(payload, ensure_ascii=False)})
                if "error" in payload and tc.name != "verify_current":
                    steps.append({"step": turn, "role": "GATE", "action": tc.name, "ok": False, "detail": payload["error"]})
                messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": json.dumps(payload, ensure_ascii=False)})

        delivered = bool(final_answer.strip()) and stale_blocked and harness.try_deliver()
        harness.save_atomic(ckpt_file)
        restored = VersionedHarness.load(ckpt_file, test_src)
        passed = delivered and restored.state.status == "DELIVERED" and restored.state.verify_status == "passed"
        steps.append({"step": turn + 1, "role": "HARNESS", "action": "restore_terminal", "ok": passed,
                      "detail": "恢复后的状态：" + restored.state.status})

    total_ms = (time.perf_counter() - t0) * 1000.0
    result = StageResult(
        client=client,
        stage_id="stage-05",
        title="显式状态机、双哈希收据与原子快照",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={
            "status": restored.state.status,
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
