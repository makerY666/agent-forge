# -*- coding: utf-8 -*-
"""OpenAI-compatible LLM client (DeepSeek preset) built on Python 3.11+ stdlib.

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
import math
import os
import random
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
import urllib.error
import urllib.request

from .types import ToolCall
from .metering import UsageMeter, response_counts, read_usage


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

    usage_complete: bool = True
    cache_reported: bool = True
    cache_write_tokens: int | None = None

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


def exhausted_quota(body: bytes) -> bool:
    """仅识别可确认的额度类错误，不打印可能含私有数据的服务端消息。"""
    try:
        obj = json_object(body.decode("utf-8"))
    except (UnicodeError, ValueError):
        return False
    error = obj.get("error")
    if not isinstance(error, dict):
        return False
    codes = {"credit_balance_exhausted", "insufficient_quota", "organization_spend_limit_exceeded",
             "organization_usage_limit_exceeded", "project_spend_limit_exceeded", "api_key_spend_limit_exceeded",
             "billing_hard_limit_reached", "billing_not_active"}
    return any(isinstance(error.get(k), str) and error[k] in codes for k in ("code", "type"))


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
    """max_retries 计入首次请求。设为 1 表示只发一次。"""
    if type(max_retries) is not int or max_retries < 1:
        raise ValueError("总尝试次数（含第一次）必须是正整数。")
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


# 只有分帧器识别到协议字面量 [DONE] 才产生这个对象。不能靠字典内容判断结束。
STREAM_END = {"done": True}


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
                yield STREAM_END
                return
            try:
                event = json_object(payload)
            except ValueError:
                yield {"error": "invalid_sse_json"}
                continue
            yield event if isinstance(event, dict) else {"error": "expected_json_object"}
    decoder.decode(b"", final=True)
    if line or data:
        yield {"error": "incomplete_sse_event"}


def _normalize_tool_calls(raw_calls: Optional[List[Dict[str, Any]]]) -> List[ToolCall]:
    if raw_calls is None:
        return []
    if not isinstance(raw_calls, list):
        raise ValueError("tool_calls 应为列表。")
    parsed, seen = [], set()
    for item in raw_calls:
        if not isinstance(item, dict) or item.get("type", "function") != "function":
            raise ValueError("只接受函数工具调用。")
        call_id = item.get("id")
        if not isinstance(call_id, str) or not call_id.strip() or call_id in seen:
            raise ValueError("同一回复中工具调用 ID 为空或重复，不能绑定收据。")
        seen.add(call_id)
        fn = item.get("function")
        if not isinstance(fn, dict) or not isinstance(fn.get("name"), str) or not fn["name"].strip():
            raise ValueError("缺少函数名。")
        raw = fn.get("arguments")
        if isinstance(raw, dict):
            raw = json.dumps(raw, ensure_ascii=False, allow_nan=False)
        if not isinstance(raw, str):
            raise ValueError("工具参数必须是一个 JSON 对象。")
        args = json_object(raw)
        parsed.append(ToolCall(call_id=call_id, name=fn["name"], arguments=args, raw_arguments=raw))
    return parsed


def json_object(raw):
    """解析模型交出的 JSON，拒绝重复字段、非标准常量和非对象根节点。"""
    if not isinstance(raw, str):
        raise ValueError("预期 JSON 文本。")
    try:
        args = json.loads(raw, parse_constant=_invalid_constant, parse_float=_finite_float,
                          object_pairs_hook=_unique_fields)
    except RecursionError as exc:
        raise ValueError("JSON 嵌套层数过多。") from exc
    if not isinstance(args, dict):
        raise ValueError("预期 JSON 对象。")
    return args


def _finite_float(raw):
    number = float(raw)
    if not math.isfinite(number):
        raise ValueError("浮点数超出有限范围。")
    return number


def _invalid_constant(value):
    raise ValueError("JSON 中出现无效数字 " + value)


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON 对象里有重名字段，无法确定应使用哪一个。")
    return result


def _read_text_frames(chunks, decode_response=None):
    """离线与在线共用完成判据。Responses 读取完整输出项，Chat 同时检查 stop 和结束帧。"""
    text_parts = []  # type: List[str]
    frame_count = 0
    finished = stopped = False
    usage = None
    for event in parse_sse_byte_chunks(chunks):
        if event.get("error") or event.get("type") in ("response.failed", "response.incomplete"):
            raise RuntimeError("流式事件出错，不使用部分结果。")
        if decode_response:
            if event.get("type") == "response.completed":
                response = event.get("response") or {}
                usage = response.get("usage")
                # 最后一帧的完整项目带有 phase，可剔除中途进度。
                text_parts = [decode_response(response, 0).content]
                finished = True
                break
            if event.get("type") == "error":
                raise RuntimeError("服务返回错误事件。")
        else:
            if event is STREAM_END:
                finished = stopped
                break
            if event.get("usage") is not None:
                usage = event["usage"]
            choices = event.get("choices") or []
            if choices:
                reason = choices[0].get("finish_reason")
                delta = choices[0].get("delta") or {}
                if (stopped or reason not in (None, "stop")
                        or delta.get("refusal") or delta.get("tool_calls")):
                    raise RuntimeError("文本流没有正常完成，停止处理。")
                stopped = reason == "stop"
                if delta.get("content"):
                    text_parts.append(str(delta["content"]))
        frame_count += 1
    if not finished:
        raise RuntimeError("流在完成事件之前中断。")
    return "".join(text_parts), frame_count, usage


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
        self.meter = UsageMeter()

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
            body.update(input=items, max_output_tokens=max(2048, max_tokens))
            if self.host == "api.deepseek.com":
                body["reasoning"] = {"effort": "none"}  # 该端点本身无状态
            else:
                body["store"] = False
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
        items = payload.get("output")
        if not isinstance(items, list) or any(not isinstance(x, dict) for x in items):
            raise RuntimeError("Responses 缺少有效的输出列表。")
        calls, parts = [], []
        for item in items:
            if item.get("status", "completed") != "completed":
                raise RuntimeError("回复含未完成的输出项。")
            if item.get("type") == "function_call":
                calls.append({"id": item.get("call_id"), "function": item})
            elif item.get("type") == "message":
                # 保存原始顺序供下一轮续接。进度说明不能用作最终交付。
                if item.get("phase") not in (None, "final_answer"):
                    continue
                for part in item.get("content", []):
                    if part.get("type") == "refusal":
                        raise RuntimeError("模型拒绝该请求，停止执行。")
                    if part.get("type") == "output_text":
                        parts.append(part["text"])
        text = "".join(parts)
        return ChatResponse(
            content=text, tool_calls=_normalize_tool_calls(calls),
            finish_reason="tool_calls" if calls else "stop",
            **response_counts(payload.get("usage"), True),
            latency_ms=latency_ms, model=payload.get("model", self.model),
            raw_message={"role": "assistant", "content": text, "_response_items": items},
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
                return json_object(raw)
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and exhausted_quota(exc.read(64 * 1024)):
                raise NonRetryableAPIError("HTTP 429，额度不足，暂停并核对项目和用量上限。") from None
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
        def submit():
            self.meter.begin()
            result = self._post_json(body)
            self.meter.record(result.get("usage"), self.responses)
            return result

        payload = retry_with_full_jitter(submit, max_retries=self.max_retries)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        if self.responses:
            return self._decode_response(payload, latency_ms)
        choices = payload.get("choices") or []
        if not choices:
            raise RuntimeError("API 响应缺少 choices 字段。")
        choice = choices[0]
        msg = choice.get("message") or {}
        expected = "tool_calls" if msg.get("tool_calls") else "stop"
        if choice.get("finish_reason") != expected or msg.get("refusal"):
            raise RuntimeError("Chat 没有正常完成，停止执行。请检查 finish_reason 和输出限制。")
        return ChatResponse(
            content=str(msg.get("content") or ""),
            tool_calls=_normalize_tool_calls(msg.get("tool_calls")),
            finish_reason=expected,
            **response_counts(payload.get("usage"), False),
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
        if not self.responses and self.host in ("api.openai.com", "api.deepseek.com"):
            body["stream_options"] = {"include_usage": True}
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
        self.meter.begin()
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            def _iter_bytes() -> Iterator[bytes]:
                while True:
                    chunk = resp.read1(1024)
                    if not chunk:
                        break
                    yield chunk

            answer, frame_count, usage = _read_text_frames(
                _iter_bytes(), self._decode_response if self.responses else None)
        self.meter.record(usage, self.responses)
        self.last_stream_usage = read_usage(usage, self.responses)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return answer, frame_count, latency_ms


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
        self.recorded_requests.append(copy.deepcopy({"messages":messages, "stream":True}))
        chunks = [
            b'data: {"choices":[{"delta":{"content":"\xe6\xb5\x81"}}]}\n\n',
            b'data: {"choices":[{"delta":{"content":"\xe5\xbc\x8f\xe5\x93\x8d"}}]}\n\n',
            b'data: {"choices":[{"delta":{"content":"\xe5\xba\x94\xe5\xb0\xb1\xe7\xbb\xaa"}}]}\n\n',
            b'data: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":'
            b'{"prompt_tokens":917,"completion_tokens":6,"prompt_cache_hit_tokens":896}}\n\n',
            b"data: [DONE]\n\n",
        ]
        text, frames, usage = _read_text_frames(iter(chunks))
        self.last_stream_usage = read_usage(usage, False)
        return text, frames, 2.5


def make_client(live: Optional[bool] = None, script: Optional[List[ChatResponse]] = None) -> Any:
    """默认离线。即使终端已有密钥，也需要显式传入 live=True。"""
    if live is not True:
        return ScriptedReplayClient(script or [])
    return OpenAICompatClient()
