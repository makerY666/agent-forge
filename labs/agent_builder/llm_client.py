# -*- coding: utf-8 -*-
"""OpenAI-compatible LLM client (DeepSeek preset) built on Python 3.8+ stdlib.

Key engineering features taught in Chapters 02-03:
- Zero external dependencies (uses urllib.request)
- Never logs or leaks API keys
- Exponential backoff with Full Jitter on transient 429 / 5xx / network errors
- Does NOT retry non-retryable 400 / 401 / 403 / 404 client errors
- Incremental UTF-8 byte buffering for SSE (Server-Sent Events) streaming
- Tracks prompt_tokens, completion_tokens, prompt_cache_hit_tokens, and latency_ms
- Provides ScriptedReplayClient for deterministic --offline CI regression checks
"""

import codecs
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
import json
import os
import random
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
import urllib.error
import urllib.request

from .types import ToolCall


DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"

_REQUEST_OVERRIDE = ContextVar("_af_request_override", default=None)  # type: ContextVar[Optional[Dict[str, Optional[str]]]]


def set_request_override(
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: Optional[str] = None,
) -> Token:
    """Bind per-request LLM overrides via ContextVar without mutating os.environ."""
    return _REQUEST_OVERRIDE.set(
        {
            "api_key": (api_key.strip() if api_key else None),
            "base_url": (base_url.strip().rstrip("/") if base_url else None),
            "model": (model.strip() if model else None),
        }
    )


def reset_request_override(token: Token) -> None:
    """Restore previous ContextVar state after a request completes."""
    _REQUEST_OVERRIDE.reset(token)


@dataclass
class ChatResponse:
    """Normalized assistant reply from /chat/completions."""

    content: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    latency_ms: float = 0.0
    model: str = ""
    reasoning_content: str = ""
    raw_message: Dict[str, Any] = field(default_factory=dict)

    def to_assistant_message(self) -> Dict[str, Any]:
        """Build the exact OpenAI-compatible assistant message for the next turn."""
        if self.raw_message:
            msg = dict(self.raw_message)
            if "role" not in msg:
                msg["role"] = "assistant"
            return msg
        msg = {"role": "assistant", "content": self.content or None}  # type: Dict[str, Any]
        if self.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc.call_id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": tc.raw_arguments or json.dumps(tc.arguments, ensure_ascii=False),
                    },
                }
                for tc in self.tool_calls
            ]
        return msg


def detect_live_config() -> Tuple[Optional[str], str, str]:
    """Read OpenAI-compatible credentials from ContextVar override or env without exposing them."""
    override = _REQUEST_OVERRIDE.get()
    if override and override.get("api_key"):
        return (
            override["api_key"],
            (override.get("base_url") or DEFAULT_BASE_URL).rstrip("/"),
            override.get("model") or DEFAULT_MODEL,
        )

    api_key = (
        os.environ.get("OPENAI_API_KEY")
        or os.environ.get("DEEPSEEK_API_KEY")
        or ""
    ).strip()
    if os.environ.get("OPENAI_API_KEY"):
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
        model = os.environ.get("OPENAI_MODEL", "gpt-6.2-sol").strip()
    else:
        base_url = os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL).strip()
        model = os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL).strip()

    if override:
        if override.get("base_url"):
            base_url = str(override["base_url"])
        if override.get("model"):
            model = str(override["model"])
    return (api_key if api_key else None), base_url.rstrip("/"), model


class NonRetryableAPIError(RuntimeError):
    """Raised on 400/401/403/404/422 where blind retries cannot help."""


class RetryableAPIError(ConnectionError):
    """Raised on 429/5xx transient failures, optionally carrying Retry-After seconds."""

    def __init__(self, message: str, retry_after_s: Optional[float] = None) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s


def _is_reasoning_model(model_name: str) -> bool:
    low = (model_name or "").lower()
    return low.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6")) or "reasoner" in low or "thinking" in low


def retry_with_full_jitter(
    fn: Callable[[], Any],
    max_retries: int = 3,
    base_delay_s: float = 0.6,
    rng: Optional[random.Random] = None,
) -> Any:
    """Retry transient failures honoring Retry-After or exponential backoff + Full Jitter."""
    local_rng = rng or random.Random()
    for attempt in range(max_retries):
        try:
            return fn()
        except NonRetryableAPIError:
            raise
        except (RetryableAPIError, urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            if attempt == max_retries - 1:
                raise
            retry_after = getattr(exc, "retry_after_s", None)
            if retry_after is not None and retry_after > 0:
                delay = min(15.0, float(retry_after))
            else:
                cap = base_delay_s * (2 ** attempt)
                delay = local_rng.uniform(0.0, cap)
            time.sleep(delay)
    raise RuntimeError("unreachable retry state")


def parse_sse_byte_chunks(chunks: Iterator[bytes]) -> Iterator[Dict[str, Any]]:
    """Incrementally decode UTF-8 bytes and buffer until full '\\n\\n' SSE event frames arrive."""
    decoder = codecs.getincrementaldecoder("utf-8")("replace")
    buf = ""
    for chunk in chunks:
        if not chunk:
            continue
        buf += decoder.decode(chunk, final=False)
        buf = buf.replace("\r\n", "\n")
        while "\n\n" in buf:
            frame, buf = buf.split("\n\n", 1)
            for line in frame.split("\n"):
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if not payload:
                    continue
                if payload == "[DONE]":
                    yield {"done": True}
                    return
                try:
                    yield json.loads(payload)
                except json.JSONDecodeError:
                    yield {"error": "invalid_sse_json", "raw": payload[:120]}
    buf += decoder.decode(b"", final=True)
    for line in buf.split("\n"):
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload == "[DONE]":
                yield {"done": True}
                return
            if payload:
                try:
                    yield json.loads(payload)
                except json.JSONDecodeError:
                    pass


def _normalize_tool_calls(raw_calls: Optional[List[Dict[str, Any]]]) -> List[ToolCall]:
    parsed = []  # type: List[ToolCall]
    for idx, item in enumerate(raw_calls or []):
        fn = item.get("function") or {}
        raw_args = fn.get("arguments", "{}")
        if isinstance(raw_args, dict):
            args_dict = raw_args
            raw_str = json.dumps(raw_args, ensure_ascii=False)
        else:
            raw_str = str(raw_args or "{}")
            try:
                loaded = json.loads(raw_str)
                args_dict = loaded if isinstance(loaded, dict) else {"_raw": loaded}
            except json.JSONDecodeError:
                args_dict = {"_json_parse_error": raw_str[:160]}
        parsed.append(
            ToolCall(
                call_id=str(item.get("id") or "call_{}".format(idx + 1)),
                name=str(fn.get("name") or ""),
                arguments=args_dict,
                raw_arguments=raw_str,
            )
        )
    return parsed


class OpenAICompatClient:
    """Standard-library client for any OpenAI-compatible /chat/completions endpoint."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_s: float = 45.0,
        max_retries: int = 3,
    ) -> None:
        env_key, env_base, env_model = detect_live_config()
        self.api_key = (api_key if api_key is not None else env_key) or ""
        self.base_url = (base_url or env_base or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or env_model or DEFAULT_MODEL
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.is_live = True

        if not self.api_key:
            raise ValueError(
                "未检测到 API Key。请设置环境变量 DEEPSEEK_API_KEY 或 OPENAI_API_KEY，或在实例化时传入 api_key。"
            )

    def _endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"

    def _post_json(self, body: Dict[str, Any]) -> Dict[str, Any]:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self._endpoint(),
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
                "User-Agent": "AgentForge/2.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", "replace")[:320]
            except Exception:
                pass
            if exc.code in (400, 401, 403, 404, 422):
                raise NonRetryableAPIError(
                    "HTTP {}（不可重试错误）：{}".format(exc.code, err_body)
                ) from exc
            retry_after_s = None  # type: Optional[float]
            if exc.headers:
                ra = exc.headers.get("Retry-After")
                if ra:
                    try:
                        retry_after_s = float(ra)
                    except ValueError:
                        retry_after_s = None
            raise RetryableAPIError(
                "HTTP {}（可重试瞬时错误）：{}".format(exc.code, err_body),
                retry_after_s=retry_after_s,
            ) from exc

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.1,
        max_tokens: int = 800,
        tool_choice: Optional[Any] = None,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> ChatResponse:
        body = {
            "model": self.model,
            "messages": messages,
        }  # type: Dict[str, Any]
        if _is_reasoning_model(self.model):
            body["max_completion_tokens"] = max(max_tokens, 2048)
        else:
            body["temperature"] = temperature
            body["max_tokens"] = max_tokens
        if tools:
            body["tools"] = tools
            if tool_choice is not None:
                body["tool_choice"] = tool_choice
        if response_format is not None:
            body["response_format"] = response_format

        t0 = time.perf_counter()
        payload = retry_with_full_jitter(
            lambda: self._post_json(body),
            max_retries=self.max_retries,
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0

        choices = payload.get("choices") or []
        if not choices:
            raise RuntimeError("API 响应缺少 choices 字段。")
        choice = choices[0]
        msg = choice.get("message") or {}
        usage = payload.get("usage") or {}
        prompt_details = usage.get("prompt_tokens_details") or {}
        cache_hits = int(
            usage.get("prompt_cache_hit_tokens")
            or prompt_details.get("cached_tokens")
            or 0
        )

        return ChatResponse(
            content=str(msg.get("content") or ""),
            tool_calls=_normalize_tool_calls(msg.get("tool_calls")),
            finish_reason=str(choice.get("finish_reason") or "stop"),
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            cache_hit_tokens=cache_hits,
            latency_ms=latency_ms,
            model=str(payload.get("model") or self.model),
            reasoning_content=str(msg.get("reasoning_content") or ""),
            raw_message=msg,
        )

    def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0.1,
        max_tokens: int = 300,
    ) -> Tuple[str, int, float]:
        """Execute a real SSE streaming request using incremental UTF-8 buffering."""
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
        }  # type: Dict[str, Any]
        if _is_reasoning_model(self.model):
            body["max_completion_tokens"] = max(max_tokens, 2048)
        else:
            body["temperature"] = temperature
            body["max_tokens"] = max_tokens
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self._endpoint(),
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
                "User-Agent": "AgentForge/2.0",
            },
        )
        t0 = time.perf_counter()
        text_parts = []  # type: List[str]
        frame_count = 0
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            def _iter_bytes() -> Iterator[bytes]:
                while True:
                    chunk = resp.read(256)
                    if not chunk:
                        break
                    yield chunk

            for event in parse_sse_byte_chunks(_iter_bytes()):
                if event.get("done"):
                    break
                if event.get("error"):
                    continue
                frame_count += 1
                choices = event.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        text_parts.append(str(piece))
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return "".join(text_parts), frame_count, latency_ms


class ScriptedReplayClient:
    """Deterministic replay double used ONLY when --offline is explicitly requested."""

    def __init__(self, script: List[ChatResponse], model: str = "offline-replay") -> None:
        self._script = list(script)
        self._idx = 0
        self.model = model
        self.is_live = False
        self.recorded_requests = []  # type: List[Dict[str, Any]]

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.1,
        max_tokens: int = 800,
        tool_choice: Optional[Any] = None,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> ChatResponse:
        self.recorded_requests.append(
            {"messages": messages, "tools": tools, "temperature": temperature}
        )
        if self._idx >= len(self._script):
            return ChatResponse(
                content="离线回放脚本已完成。",
                finish_reason="stop",
                prompt_tokens=180,
                completion_tokens=24,
                cache_hit_tokens=96,
                latency_ms=4.0,
                model=self.model,
            )
        resp = self._script[self._idx]
        self._idx += 1
        return resp

    def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0.1,
        max_tokens: int = 300,
    ) -> Tuple[str, int, float]:
        chunks = [
            b'data: {"choices":[{"delta":{"content":"\xe6\xb5\x81"}}]}\n\n',
            b'data: {"choices":[{"delta":{"content":"\xe5\xbc\x8f\xe5\x93\x8d"}}]}\n\n',
            b'data: {"choices":[{"delta":{"content":"\xe5\xba\x94\xe5\xb0\xb1\xe7\xbb\xaa"}}]}\n\n',
            b"data: [DONE]\n\n",
        ]
        parts = []  # type: List[str]
        frames = 0
        for ev in parse_sse_byte_chunks(iter(chunks)):
            if ev.get("done"):
                break
            frames += 1
            parts.append(ev["choices"][0]["delta"]["content"])
        return "".join(parts), frames, 2.5


def make_client(live: Optional[bool] = None, script: Optional[List[ChatResponse]] = None) -> Any:
    """Create a live OpenAICompatClient when credentials exist (unless live=False)."""
    if live is False:
        return ScriptedReplayClient(script or [])
    env_key, env_base, env_model = detect_live_config()
    if env_key:
        return OpenAICompatClient(api_key=env_key, base_url=env_base, model=env_model)
    if live is True:
        raise ValueError(
            "当前要求 --live 模式，但未检测到 DEEPSEEK_API_KEY 或 OPENAI_API_KEY。"
        )
    return ScriptedReplayClient(script or [])
