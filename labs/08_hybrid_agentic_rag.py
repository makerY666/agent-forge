# -*- coding: utf-8 -*-
"""Stage 08 (Ch 09): Hybrid RAG (Contextual Chunks + BM25 + Dense + RRF) & Agentic RAG.

Demonstrates:
- Contextual Retrieval prefixing before indexing
- Exact BM25 (IDF + k1 saturation + b length norm) + Dense cosine + RRF (k=60)
- Recall@3, MRR, and NDCG@3 evaluation metrics
- Real LLM Agentic RAG deciding query formulation and citing exact chunk IDs
"""

import json
import math
import re
import sys
import time
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from agent_builder.llm_client import ChatResponse, make_client
from agent_builder.types import StageResult, ToolCall, ToolSpec


CORPUS = [
    {"id": "chk_err429", "ctx": "[手册：API网关-限流恢复]", "text": "HTTP 429 rate limit Retry-After exponential backoff full jitter avoid thundering herd ERR-429", "vec": {"network": 0.88, "retry": 0.90, "rate": 0.90, "error": 0.85}},
    {"id": "chk_err503", "ctx": "[手册：API网关-过载保护]", "text": "HTTP 503 service unavailable upstream overload retry circuit breaker ERR-503", "vec": {"network": 0.92, "retry": 0.95, "rate": 0.86, "error": 0.92}},
    {"id": "chk_lock", "ctx": "[手册：并发控制-租约锁]", "text": "shared resource TTL lease lock timeout avoid deadlock bypass emergency stop", "vec": {"async": 0.90, "safety": 0.85, "lock": 0.95, "timeout": 0.72}},
    {"id": "chk_hash", "ctx": "[手册：状态机-收据验证]", "text": "dual hash artifact_hash test_suite_hash SHA-256 invalidation reset unknown", "vec": {"state": 0.95, "verify": 0.95, "hash": 0.90, "security": 0.60}},
    {"id": "chk_sse", "ctx": "[手册：流式传输-分帧缓冲]", "text": "SSE Server-Sent Events TCP byte stream incremental UTF-8 decoder newline delimiter", "vec": {"network": 0.80, "stream": 0.95, "encoding": 0.95, "protocol": 0.70}},
    {"id": "chk_rrf", "ctx": "[手册：检索融合-RRF算法]", "text": "Reciprocal Rank Fusion k=60 scale invariant combine BM25 sparse and dense vector rank", "vec": {"rag": 0.95, "ranking": 0.95, "search": 0.90, "math": 0.60}},
    {"id": "chk_pin", "ctx": "[手册：安全审计-MCP钉死]", "text": "MCP tool poisoning rug-pull pin description schema SHA-256 review diff", "vec": {"security": 0.95, "protocol": 0.85, "tool": 0.80, "audit": 0.80}},
    {"id": "chk_pin_legacy", "ctx": "[手册：安全审计-旧版权限]", "text": "legacy prompt guardrail audit policy static allowlist check", "vec": {"security": 0.96, "protocol": 0.88, "tool": 0.82, "audit": 0.84}},
]

QUERIES = [
    ("ERR-429 Retry-After backoff", {"network": 0.90, "retry": 0.95, "error": 0.90}, "chk_err429"),
    ("rug-pull MCP description SHA-256", {"security": 0.96, "protocol": 0.87, "tool": 0.82, "audit": 0.83}, "chk_pin"),
    ("combine sparse and vector ranks", {"rag": 0.90, "ranking": 0.95, "search": 0.90}, "chk_rrf"),
    ("garbled multibyte text chunks", {"stream": 0.96, "encoding": 0.96, "network": 0.65}, "chk_sse"),
]


def _tok(text: str) -> List[str]:
    """Tokenize BOTH ASCII terms (e.g. ERR-429) AND CJK unigrams/bigrams for Chinese BM25."""
    low = text.lower()
    ascii_toks = re.findall(r"[a-z0-9_-]+", low)
    cjk_runs = re.findall(r"[\u4e00-\u9fff]+", low)
    cjk_toks = []  # type: List[str]
    for run in cjk_runs:
        cjk_toks.extend(list(run))
        cjk_toks.extend(run[i:i + 2] for i in range(len(run) - 1))
    return ascii_toks + cjk_toks


def bm25_rank(query: str, docs: Sequence[Dict[str, Any]], k1: float = 1.5, b: float = 0.75) -> List[str]:
    toks_all = [_tok(d["ctx"] + " " + d["text"]) for d in docs]
    n = len(docs)
    avgdl = sum(len(t) for t in toks_all) / float(max(1, n))
    df = Counter()  # type: Counter
    for toks in toks_all:
        for term in set(toks):
            df[term] += 1
    q_terms = _tok(query)
    scored = []  # type: List[Tuple[float, str]]
    for doc, toks in zip(docs, toks_all):
        tf = Counter(toks)
        dl = len(toks)
        s = 0.0
        for qt in q_terms:
            if qt in tf:
                idf = math.log((n - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
                f = tf[qt]
                s += idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / avgdl))
        scored.append((s, doc["id"]))
    scored.sort(key=lambda x: (-x[0], x[1]))
    # 真实倒排索引仅返回至少命中 1 个词项（score > 0）的候选文档，避免 0 分噪声污染 RRF 排名
    return [doc_id for s, doc_id in scored if s > 0.0]


def _cos(a: Dict[str, float], b: Dict[str, float]) -> float:
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return 0.0 if na == 0.0 or nb == 0.0 else dot / (na * nb)


def rrf_fuse(rankings: Sequence[Sequence[str]], k: int = 60) -> List[Tuple[str, float]]:
    acc = {}  # type: Dict[str, float]
    for r in rankings:
        for pos, did in enumerate(r, start=1):
            acc[did] = acc.get(did, 0.0) + 1.0 / float(k + pos)
    return sorted(acc.items(), key=lambda x: (-x[1], x[0]))


def compute_metrics(eval_pairs: Sequence[Tuple[List[str], str]], k: int = 3) -> Dict[str, float]:
    hits = 0
    mrr = 0.0
    ndcg = 0.0
    for ranked, gold in eval_pairs:
        if gold not in ranked:
            continue
        pos = ranked.index(gold) + 1
        if pos <= k:
            hits += 1
            ndcg += 1.0 / math.log2(pos + 1)
        mrr += 1.0 / float(pos)
    n = float(len(eval_pairs))
    return {"recall@3": round(hits / n, 3), "mrr": round(mrr / n, 3), "ndcg@3": round(ndcg / n, 3)}


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(content="先调用 hybrid_search 检索 ERR-429 限流与重试规范。", tool_calls=[ToolCall("r1", "hybrid_search", {"query": "ERR-429 Retry-After backoff"})], finish_reason="tool_calls", prompt_tokens=260, completion_tokens=26, latency_ms=8.0),
        ChatResponse(content="根据检索证据 [chk_err429]，遇到 HTTP 429 应优先读取 Retry-After 响应头，并配合指数退避与 Full Jitter 避免惊群效应。", finish_reason="stop", prompt_tokens=340, completion_tokens=36, cache_hit_tokens=240, latency_ms=7.0),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    steps = []  # type: List[Dict[str, Any]]

    # 1. Offline benchmark comparing BM25 vs Dense vs Hybrid RRF
    bm_res, dn_res, hy_res = [], [], []
    for qt, qv, gold in QUERIES:
        rb = bm25_rank(qt, CORPUS)
        rd = [did for _, did in sorted([(_cos(qv, d["vec"]), d["id"]) for d in CORPUS], key=lambda x: (-x[0], x[1]))]
        rh = [did for did, _ in rrf_fuse([rb, rd], k=60)]
        bm_res.append((rb, gold))
        dn_res.append((rd, gold))
        hy_res.append((rh, gold))
    metrics = {"bm25": compute_metrics(bm_res), "dense": compute_metrics(dn_res), "hybrid_rrf": compute_metrics(hy_res)}
    steps.append({"step": 1, "role": "EVAL", "action": "retrieval_metrics", "ok": True, "detail": json.dumps(metrics, ensure_ascii=False)})

    # 2. Agentic RAG loop with real LLM issuing search query & citing chunk ID
    def _search_tool(q: str) -> List[Dict[str, str]]:
        rb = bm25_rank(q, CORPUS)
        ql = q.lower()
        qv = {
            "network": 0.85 if any(k in ql for k in ("429", "retry", "限流", "流式", "sse")) else 0.3,
            "retry": 0.95 if any(k in ql for k in ("429", "backoff", "限流", "重试")) else 0.1,
            "stream": 0.95 if any(k in ql for k in ("sse", "utf", "流式", "乱码", "断帧")) else 0.1,
            "encoding": 0.95 if any(k in ql for k in ("utf", "乱码", "中文", "编码")) else 0.1,
            "rag": 0.95 if any(k in ql for k in ("rrf", "bm25", "检索", "融合")) else 0.1,
            "security": 0.95 if any(k in ql for k in ("mcp", "投毒", "rug", "钉死")) else 0.1,
            "state": 0.95 if any(k in ql for k in ("hash", "哈希", "状态机", "收据")) else 0.1,
            "lock": 0.95 if any(k in ql for k in ("lock", "锁", "死锁", "租约")) else 0.1,
        }
        rd = [did for _, did in sorted([(_cos(qv, d["vec"]), d["id"]) for d in CORPUS], key=lambda x: (-x[0], x[1]))]
        top_ids = [did for did, _ in rrf_fuse([rb, rd], k=60)[:2]]
        by_id = {d["id"]: d for d in CORPUS}
        return [{"id": i, "ctx": by_id[i]["ctx"], "text": by_id[i]["text"]} for i in top_ids]

    client = make_client(live=live, script=_offline_script())
    tool_spec = ToolSpec("hybrid_search", "混合检索内部手册（BM25+向量+RRF），返回 Top-2 带 id 片段。", {"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}}})
    q_user = (custom_prompt or "遇到 ERR-429 限流时应该怎么重试？请调用 hybrid_search 并在回答里注明证据 id。").strip()
    messages = [
        {"role": "system", "content": "你是一个开卷检索智能体。必须先调用 hybrid_search 获取手册依据，并在回答中显式引用 [chk_xxx] 编号。"},
        {"role": "user", "content": q_user},
    ]  # type: List[Dict[str, Any]]
    pt = ct = ch = 0
    final_answer = ""
    cited = False

    for turn in range(1, 4):
        resp = client.chat(messages, tools=[tool_spec.to_openai_tool()], temperature=0.0, max_tokens=200)
        pt += resp.prompt_tokens
        ct += resp.completion_tokens
        ch += resp.cache_hit_tokens
        messages.append(resp.to_assistant_message())
        if not resp.tool_calls:
            final_answer = resp.content
            cited = "chk_" in final_answer
            steps.append({"step": turn + 1, "role": "AGENT", "action": "cited_answer", "ok": cited, "detail": final_answer})
            break
        for tc in resp.tool_calls:
            hits = _search_tool(str(tc.arguments.get("query", "")))
            txt = json.dumps(hits, ensure_ascii=False)
            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": txt})
            steps.append({"step": turn + 1, "role": "RAG", "action": "hybrid_search", "ok": True, "detail": txt})

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = (
        metrics["hybrid_rrf"]["recall@3"] >= 1.0
        and metrics["hybrid_rrf"]["mrr"] >= max(metrics["bm25"]["mrr"], metrics["dense"]["mrr"])
        and cited
    )
    result = StageResult(
        stage_id="stage-08",
        title="混合 RAG、RRF 融合与 Agentic 溯源检索",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={"metrics": metrics, "cited_chunk_id": cited},
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=pt,
        completion_tokens=ct,
        cache_hit_tokens=ch,
        final_answer=final_answer,
    )
    print("[Stage 08 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
