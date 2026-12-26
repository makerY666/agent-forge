# -*- coding: utf-8 -*-
"""Core strongly typed contracts shared across all 12 progressive agent stages.

Python 3.11+ standard library only.
"""

from dataclasses import InitVar, dataclass, field
import hashlib
import json
import time
from typing import Any, Dict, List, Optional


def sha256_short(text: str, length: int = 12) -> str:
    """Return a prefixed SHA-256 fingerprint for versioned receipts and artifacts."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]
    return "sha256:" + digest


def canonical_json(obj: Any) -> str:
    """Serialize deterministically so KV Prefix Cache keys and hashes stay stable."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass
class ToolSpec:
    """OpenAI-compatible function tool specification plus governance metadata."""

    name: str
    description: str
    parameters: Dict[str, Any]
    read_only: bool = True
    risk_level: str = "L0"  # L0=auto read, L1=guarded write, L2=human approval required

    def to_openai_tool(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def fingerprint(self) -> str:
        """Hash name, description, and schema to detect MCP Rug-Pull tampering."""
        return sha256_short(canonical_json(self.to_openai_tool()), 64)


@dataclass
class ToolCall:
    """Structured action proposal emitted by an LLM strategy layer."""

    call_id: str
    name: str
    arguments: Dict[str, Any]
    raw_arguments: str = ""


@dataclass
class ToolReceipt:
    """Objective result returned by deterministic execution layer after executing a tool."""

    ok: bool
    call_id: str
    tool: str
    data: Any = None
    error: str = ""
    stage: str = "executed"
    mutated_artifact: bool = False
    artifact_hash: str = ""
    kind: str = "action"  # "action" | "verification" | "observation"
    verdict: str = ""  # "", "passed", "failed"
    idempotent_replay: bool = False

    def to_message_content(self) -> str:
        payload = {
            "ok": self.ok,
            "tool": self.tool,
            "stage": self.stage,
            "idempotent_replay": self.idempotent_replay,
        }
        if self.ok:
            payload["data"] = self.data
            if self.artifact_hash:
                payload["artifact_hash"] = self.artifact_hash
            if self.verdict:
                payload["verdict"] = self.verdict
        else:
            payload["error"] = self.error
        return canonical_json(payload)


@dataclass
class AgentState:
    """Single source of truth for an agent run, separate from natural-language history."""

    goal: str
    status: str = "RUNNING"
    candidate_version: int = 0
    candidate_hash: str = ""
    test_suite_hash: str = ""
    verify_status: str = "unknown"  # "unknown" | "failed" | "passed"
    steps_used: int = 0
    max_steps: int = 8
    deadline_epoch_s: float = field(default_factory=lambda: time.time() + 120.0)
    last_error: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    epoch: int = 1
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_snapshot(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "candidate_version": self.candidate_version,
            "candidate_hash": self.candidate_hash,
            "verify_status": self.verify_status,
            "steps_used": self.steps_used,
            "max_steps": self.max_steps,
            "epoch": self.epoch,
            "last_error": self.last_error,
        }


@dataclass
class TraceSpan:
    """OpenTelemetry-inspired structured observability event."""

    span_id: str
    op: str
    ok: bool
    latency_ms: float
    step: int
    detail: Dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "span_id": self.span_id,
            "ts": round(self.ts, 3),
            "step": self.step,
            "op": self.op,
            "ok": self.ok,
            "latency_ms": round(self.latency_ms, 2),
            "detail": self.detail,
        }


@dataclass
class MemoryRecord:
    """Governable long-term semantic memory entry with provenance lineage."""

    mem_id: str
    topic: str
    claim: str
    confidence: str = "verified"  # "verified" | "hypothesis" | "needs_reverification"
    scope: str = "prod"
    derived_from: List[str] = field(default_factory=list)
    stability_days: float = 8.0
    last_verified_day: float = 0.0
    helpful_count: int = 0
    harmful_count: int = 0
    superseded_by: Optional[str] = None


@dataclass(order=True)
class BusEvent:
    """Priority-ordered asynchronous apparatus event with domain epoch guard."""

    priority: int  # 0=P0 safety fault, 1=P1 warning, 2=P2 routine telemetry, 3=P3 archival
    seq: int
    device: str = field(compare=False)
    domain: str = field(compare=False)
    issued_epoch: int = field(compare=False)
    kind: str = field(compare=False)
    payload: Dict[str, Any] = field(compare=False, default_factory=dict)


@dataclass
class StageResult:
    """Standardized return payload consumed by run_all.py and server.py /api/lab/run."""

    stage_id: str
    title: str
    mode: str  # "live" | "offline"
    model: str
    passed: bool
    summary: Dict[str, Any]
    steps: List[Dict[str, Any]]
    total_latency_ms: float
    prompt_tokens: int | None = 0
    completion_tokens: int | None = 0
    cache_hit_tokens: int | None = 0
    final_answer: str = ""
    client: InitVar[Any] = None
    usage_complete: bool | None = None
    usage_known: dict = field(default_factory=dict)
    usage_attempts: int = 0
    cache_write_tokens: int | None = None

    def __post_init__(self, client):
        meter = getattr(client, "meter", None)
        if self.mode == "live" and meter is not None:
            # 一次实验可能既有普通请求，也有流式请求和没收到用量的重试。
            for key, value in meter.snapshot().items():
                setattr(self, key, value)
            print("已返回的用量（未报告项为 None）", meter.snapshot())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage_id": self.stage_id,
            "title": self.title,
            "mode": self.mode,
            "model": self.model,
            "passed": self.passed,
            "summary": self.summary,
            "steps": self.steps,
            "total_latency_ms": round(self.total_latency_ms, 1),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cache_hit_tokens": self.cache_hit_tokens,
            "final_answer": self.final_answer,
            "usage_complete": self.usage_complete,
            "usage_attempts": self.usage_attempts,
            "usage_known": self.usage_known,
            "cache_write_tokens": self.cache_write_tokens,
        }
