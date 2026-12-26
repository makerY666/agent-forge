# -*- coding: utf-8 -*-
"""Agent Forge progressive pure-Python autonomous agent builder package (Python 3.11+)."""

import sys

if sys.version_info < (3, 11):
    raise SystemExit("本课程使用 Python 3.11 及以上。请按第 00 章激活项目根目录的 .venv。")

from .types import (
    AgentState,
    BusEvent,
    MemoryRecord,
    StageResult,
    ToolCall,
    ToolReceipt,
    ToolSpec,
    TraceSpan,
)
from .llm_client import (
    ChatResponse,
    OpenAICompatClient,
    ScriptedReplayClient,
    detect_live_config,
    reset_request_override,
    set_request_override,
)
from .sandbox import run_isolated_python, validate_safe_python_ast

__all__ = [
    "AgentState",
    "BusEvent",
    "ChatResponse",
    "MemoryRecord",
    "OpenAICompatClient",
    "ScriptedReplayClient",
    "StageResult",
    "ToolCall",
    "ToolReceipt",
    "ToolSpec",
    "TraceSpan",
    "detect_live_config",
    "reset_request_override",
    "run_isolated_python",
    "set_request_override",
    "validate_safe_python_ast",
]
