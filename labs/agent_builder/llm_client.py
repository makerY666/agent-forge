# -*- coding: utf-8 -*-
"""OpenAI-compatible LLM client (DeepSeek preset) built on Python 3.8+ stdlib.

Key engineering features taught in Chapters 02-03:
- Zero external dependencies (uses urllib.request)
- Keeps environment credentials paired with their configured endpoint
- Exponential backoff with Full Jitter on transient 429 / 5xx / network errors
- Does NOT retry non-retryable 400 / 401 / 403 / 404 client errors
- Incremental UTF-8 byte buffering for SSE (Server-Sent Events) streaming
- Tracks prompt_tokens, completion_tokens, prompt_cache_hit_tokens, and latency_ms
- Provides ScriptedReplayClient for deterministic --offline CI regression checks
"""

import codecs
import copy
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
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
DEFAULT_MODEL = "deepseek-flash"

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
    """统一文本和工具调用视图，同时保留原始消息或 Responses 项供下一轮使用。"""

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
        if override.get("base_url") and str(override["base_url"]).rstrip("/") != base_url.rstrip("/"):
            raise ValueError("使用本机环境密钥时不能临时更换端点。")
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


def parse_retry_after(value: Optional[str], now: Optional[float] = None) -> Optional[float]:
    """RFC 9110 §10.2.3 规定两种形式：整秒数或 HTTP 日期。"""
    if not value:
        return None
    value = value.strip()
    if value.isascii() and value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
        if when.tzinfo is not None:
            return max(0.0, when.timestamp() - (time.time() if now is None else now))
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    return None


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
            if retry_after is not None:
                if retry_after > 15:
                    raise TimeoutError("服务要求等待超过 15 秒，已延期，不提前重试。") from exc
                delay = retry_after
            else:
                cap = base_delay_s * (2 ** attempt)
                delay = local_rng.uniform(0.0, cap)
            time.sleep(delay)
    raise RuntimeError("unreachable retry state")


def parse_sse_byte_chunks(chunks: Iterator[bytes]) -> Iterator[Dict[str, Any]]:
    """本练习消费 JSON 或 [DONE]。先拼 UTF-8，再拼行，最后以空行提交整个事件。"""
    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
    line = []  # type: List[str]
    data = []  # type: List[str]
    after_cr = False
    for chunk in chunks:
        for char in decoder.decode(chunk, final=False):
            if after_cr and char == "\n":
                after_cr = False  # CRLF 跨两个网络包也只算一次换行
                continue
            after_cr = char == "\r"
            if char not in "\r\n":
                line.append(char)
                continue
            record = "".join(line)
            line.clear()
            if record:
                field, _, value = record.partition(":")
                if field == "data":
                    data.append(value[1:] if value.startswith(" ") else value)
                continue  # 忽略注释及本实验不需要的 event、id 等字段
            if not data:
                continue
            payload = "\n".join(data)
            data.clear()
            if payload.strip() == "[DONE]":
                yield {"done": True}
                return
            try:
                event = json.loads(payload)
            except json.JSONDecodeError:
                yield {"error": "invalid_sse_json"}
                continue
            yield event if isinstance(event, dict) else {"error": "expected_json_object"}
    decoder.decode(b"", final=True)
    if line or data:
        yield {"error": "incomplete_sse_event"}


def _normalize_tool_calls(raw_calls: Optional[List[Dict[str, Any]]]) -> List[ToolCall]:
    parsed = []  # type: List[ToolCall]
    seen = set()
    for item in raw_calls or []:
        call_id = item.get("id")
        if not isinstance(call_id, str) or not call_id or call_id in seen:
            raise ValueError("同一回复中工具调用 ID 为空或重复，不能绑定收据。")
        seen.add(call_id)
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
                call_id=call_id,
                name=str(fn.get("name") or ""),
                arguments=args_dict,
                raw_arguments=raw_str,
            )
        )
    return parsed


class OpenAICompatClient:
    """官方 OpenAI 端点走 Responses，其余默认走 Chat；明确给出完整端点可覆盖。"""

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
        if api_key is None and self.base_url != env_base.rstrip("/"):
            raise ValueError("使用环境密钥时必须使用配置的端点。")
        self.model = model or env_model or DEFAULT_MODEL
        endpoint = urlsplit(self.base_url)
        self.host = endpoint.hostname
        local = endpoint.scheme == "http" and self.host in ("127.0.0.1", "::1", "localhost")
        if (not self.host or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment
                or (not local and endpoint.scheme != "https")):
            raise ValueError("远程端点须用 HTTPS，本机回环地址可用 HTTP。")
        self.responses = self.base_url.endswith("/responses") or (
            self.host == "api.openai.com" and not self.base_url.endswith("/chat/completions")
        )
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.is_live = True

        if not self.api_key:
            raise ValueError(
                "未检测到 API Key。请设置环境变量 DEEPSEEK_API_KEY 或 OPENAI_API_KEY，或在实例化时传入 api_key。"
            )

    def _endpoint(self) -> str:
        suffix = "/responses" if self.responses else "/chat/completions"
        return self.base_url if self.base_url.endswith(suffix) else self.base_url + suffix

    def _request_body(self, messages: List[Dict[str, Any]], temperature: float,
                      max_tokens: int) -> Dict[str, Any]:
        """只适配本课程的文本与函数调用。能力取决于端点，模型名前缀仅作兼容提示。"""
        body = {"model": self.model}  # type: Dict[str, Any]
        if self.responses:
            items = []  # type: List[Dict[str, Any]]
            for msg in messages:
                if "_response_items" in msg:
                    # 无状态续接需要保留原顺序，包括调用前的推理项。
                    items.extend(msg["_response_items"])
                elif msg["role"] == "tool":
                    items.append({"type": "function_call_output", "call_id": msg["tool_call_id"],
                                  "output": msg["content"]})
                else:
                    items.append({"role": msg["role"], "content": msg["content"]})
            body.update(input=items, store=False, max_output_tokens=max(2048, max_tokens))
        else:
            body["messages"] = messages
            if self.host == "api.deepseek.com":
                # 明确选择非思考模式，课程中的短输出预算才能用于最终回答。
                body.update(thinking={"type": "disabled"}, max_tokens=max_tokens, temperature=temperature)
            elif _is_reasoning_model(self.model):
                body["max_completion_tokens"] = max(max_tokens, 2048)
            else:
                body.update(temperature=temperature, max_tokens=max_tokens)
        return body

    def _decode_response(self, payload: Dict[str, Any], latency_ms: float) -> ChatResponse:
        if payload.get("status") != "completed":
            raise RuntimeError("Responses 请求未完成，请检查输出预算和服务状态。")
        items = payload["output"]
        calls = [{"id": item["call_id"], "function": item} for item in items
                 if item["type"] == "function_call"]
        parts = [part["text"] for item in items if item["type"] == "message"
                 for part in item["content"] if part["type"] == "output_text"]
        usage = payload.get("usage") or {}
        return ChatResponse(
            content="".join(parts), tool_calls=_normalize_tool_calls(calls),
            finish_reason="tool_calls" if calls else "stop",
            prompt_tokens=usage.get("input_tokens", 0), completion_tokens=usage.get("output_tokens", 0),
            cache_hit_tokens=(usage.get("input_tokens_details") or {}).get("cached_tokens", 0),
            latency_ms=latency_ms, model=payload.get("model", self.model),
            raw_message={"role": "assistant", "content": "".join(parts), "_response_items": items},
        )

    def _post_json(self, body: Dict[str, Any]) -> Dict[str, Any]:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self._endpoint(),
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "User-Agent": "AgentForge/2.0",
            },
        )
        req.add_unredirected_header("Authorization", "Bearer " + self.api_key)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise NonRetryableAPIError("HTTP {}，请核对端点、模型、权限和参数。".format(exc.code)) from exc
            retry_after = parse_retry_after(exc.headers.get("Retry-After") if exc.headers else None)
            raise RetryableAPIError("HTTP {}".format(exc.code), retry_after_s=retry_after) from exc

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.1,
        max_tokens: int = 800,
        tool_choice: Optional[Any] = None,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> ChatResponse:
        body = self._request_body(messages, temperature, max_tokens)
        if tools:
            body["tools"] = ([{"type": "function", "strict": False, **tool["function"]}
                              for tool in tools] if self.responses else tools)
            if tool_choice is not None:
                body["tool_choice"] = tool_choice
        if response_format is not None:
            if self.responses:
                body["text"] = {"format": response_format}
            else:
                body["response_format"] = response_format

        t0 = time.perf_counter()
        payload = retry_with_full_jitter(
            lambda: self._post_json(body),
            max_retries=self.max_retries,
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0

        if self.responses:
            return self._decode_response(payload, latency_ms)
        choices = payload.get("choices") or []
        if not choices:
            raise RuntimeError("API 响应缺少 choices 字段。")
        choice = choices[0]
        if choice.get("finish_reason") in ("length", "content_filter"):
            raise RuntimeError("Chat 返回被截断或拦截，拒绝执行不完整动作。")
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
        body = self._request_body(messages, temperature, max_tokens)
        body["stream"] = True
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self._endpoint(),
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "User-Agent": "AgentForge/2.0",
            },
        )
        req.add_unredirected_header("Authorization", "Bearer " + self.api_key)
        t0 = time.perf_counter()
        text_parts = []  # type: List[str]
        frame_count = 0
        finished = False
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            def _iter_bytes() -> Iterator[bytes]:
                while True:
                    chunk = resp.read1(1024)
                    if not chunk:
                        break
                    yield chunk

            for event in parse_sse_byte_chunks(_iter_bytes()):
                if event.get("error") or event.get("type") in ("response.failed", "response.incomplete"):
                    raise RuntimeError("流式事件出错，不使用部分结果。")
                if (not self.responses and event.get("done")) or event.get("type") == "response.completed":
                    finished = True
                    break
                if event.get("type") == "response.output_text.delta":
                    text_parts.append(event["delta"])
                frame_count += 1
                choices = event.get("choices") or []
                if choices:
                    if choices[0].get("finish_reason") in ("length", "content_filter"):
                        raise RuntimeError("流式回答被截断，停止处理。")
                    delta = choices[0].get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        text_parts.append(str(piece))
        latency_ms = (time.perf_counter() - t0) * 1000.0
        if not finished:
            raise RuntimeError("流在完成事件之前中断。")
        return "".join(text_parts), frame_count, latency_ms


class ScriptedReplayClient:
    """离线模式按固定顺序回放策略输出，并保留每轮请求的独立副本。"""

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
            copy.deepcopy({"messages": messages, "tools": tools, "temperature": temperature})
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
    """默认离线。即使终端已有密钥，也需要显式传入 live=True。"""
    if live is not True:
        return ScriptedReplayClient(script or [])
    return OpenAICompatClient()
