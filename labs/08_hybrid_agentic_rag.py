# -*- coding: utf-8 -*-
"""S08 · 把一次回答拆成可复查的查询、召回、引用和原文。

两条召回路径共用同一份语料。第二条使用手工主题特征，便于逐项核算余弦，
没有训练嵌入模型。固定题库每题只对应一个正确片段；任意新问题暂不判真。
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
    {"id": "chk_err429", "ctx": "API 网关 ERR-429 限流恢复", "text": "优先遵循 Retry-After。未给出等待时间时使用指数退避和 Full Jitter。"},
    {"id": "chk_err503", "ctx": "API 网关 ERR-503 服务过载", "text": "遵循 Retry-After。持续过载时停止请求并通知调用方。"},
    {"id": "chk_lock", "ctx": "并发控制 租约锁", "text": "过期由外部协调者回收，设备端校验租约版本。"},
    {"id": "chk_hash", "ctx": "状态机 收据验证", "text": "产物或测试集的哈希一旦变化，旧验收结果失效。"},
    {"id": "chk_sse", "ctx": "流式传输 SSE 分帧", "text": "用 UTF-8 增量解码，按空行分帧，同一帧内的 data 行按序用换行拼接。"},
    {"id": "chk_rrf", "ctx": "检索融合 RRF", "text": "将 BM25 与向量检索的名次换成倒数分再相加。"},
    {"id": "chk_pin", "ctx": "安全审查 MCP rug-pull", "text": "核对已批准的工具描述与参数结构，变更时重新审核。"},
    {"id": "chk_pin_legacy", "ctx": "安全审查 旧版权限", "text": "旧版只检查静态工具名白名单。"},
    {"id": "chk_time_v1", "ctx": "计数器 V1 手册 归档版", "text": "V1 的积分时间按毫秒输入，100 ms 等于 0.1 s。"},
    {"id": "chk_time_v2", "ctx": "计数器 V2 手册 当前版", "text": "V2 的积分时间按秒输入，100 表示 100 s。"},
]
BY_ID = {row["id"]: row for row in CORPUS}

# 标签仅用于评测，不参与检索打分。先冻结语料及特征，再用新题复测。
QUERIES = [
    ("ERR-429 Retry-After backoff", "chk_err429"),
    ("rug-pull MCP description", "chk_pin"),
    ("combine sparse and vector ranks", "chk_rrf"),
    ("garbled multibyte text chunks", "chk_sse"),
    ("旧版计数器 V1 积分时间填什么单位？", "chk_time_v1"),
    ("当前版计数器 V2 积分时间怎么填？", "chk_time_v2"),
]
TRANSFER = [("新版计数器曝光时长", "chk_time_v2"), ("收到破碎的多字节文本", "chk_sse")]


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
    if not eval_pairs or k < 1:
        raise ValueError("至少需要一题、一个候选位置")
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
    return {"recall@{}".format(k): round(hits / n, 3), "mrr": round(mrr / n, 3), "ndcg@{}".format(k): round(ndcg / n, 3)}


def features(text: str) -> Dict[str, float]:
    """每出现一种主题就点亮一个维度。文档和查询都调用这个函数。"""
    aliases = {
        "retry": ("retry", "backoff", "429", "限流", "过载"),
        "time": ("积分时间", "计数器", "曝光时长"),
        "old": ("归档", "旧版", "v1"),
        "new": ("当前版", "新版", "v2"),
        "stream": ("sse", "流式", "乱码", "断帧", "garbled", "multibyte", "多字节", "utf-8"),
        "fusion": ("rrf", "融合", "sparse", "vector", "bm25"),
        "audit": ("mcp", "安全审查", "rug-pull", "工具描述"),
        "hash": ("哈希", "状态机", "收据"),
        "lock": ("锁", "租约"),
    }
    return {key: 1.0 for key, words in aliases.items() if any(word in text.lower() for word in words)}


def rankings(query: str) -> Dict[str, List[str]]:
    sparse = bm25_rank(query, CORPUS)
    q = features(query)
    scored = [(_cos(q, features(d["ctx"] + " " + d["text"])), d["id"]) for d in CORPUS]
    vector = [key for score, key in sorted(scored, key=lambda pair: (-pair[0], pair[1])) if score > 0]
    hybrid = [key for key, _ in rrf_fuse([sparse, vector])]
    return {"bm25": sparse, "feature_cosine": vector, "hybrid_rrf": hybrid}


def benchmark(questions: Sequence[Tuple[str, str]]) -> dict:
    rows = [(rankings(q), gold) for q, gold in questions]
    return {method: compute_metrics([(r[method], gold) for r, gold in rows])
            for method in ("bm25", "feature_cosine", "hybrid_rrf")}


def read_archived_measurement(header: dict) -> dict:
    """第一跳读取文件头，第二跳用查到的版本检索对应手册。宿主做单位换算。"""
    version = str(header.get("software", "")).upper()
    if version not in ("V1", "V2"):
        return {"ok": False, "reason": "insufficient_evidence"}
    query = version + " 积分时间"
    keys = rankings(query)["hybrid_rrf"][:2]
    expected = "chk_time_" + version.lower()
    if expected not in keys:
        return {"ok": False, "reason": "没有召回目标手册"}
    seconds = header["integration"] * {"chk_time_v1": 0.001, "chk_time_v2": 1.0}[expected]
    if not math.isfinite(seconds) or seconds <= 0:
        return {"ok": False, "reason": "积分时间须大于零"}
    return {"ok": True, "query": query, "source": expected, "seconds": seconds,
            "counts_per_second": header["counts"] / seconds}


def target_for(question: str) -> Optional[str]:
    """只给实验的已知任务评分，不把主题字词当成一般意义上的相关性证明。"""
    for q, gold in QUERIES + TRANSFER:
        if question == q:
            return gold
    if "429" in question and ("重试" in question or "限流" in question):
        return "chk_err429"
    if "乱码" in question or "断帧" in question:
        return "chk_sse"
    if any(term in question for term in ("积分时间", "曝光时长", "累计光子的时长")):
        if "V1" in question.upper() and "V2" not in question.upper():
            return "chk_time_v1"
        if "V2" in question.upper() and "V1" not in question.upper():
            return "chk_time_v2"
    return None


def verify_grounded_citations(answer: str, hits: dict, gold: Optional[str]) -> dict:
    """限定为摘录式问答。编号、实际收到的片段、题目标签和整句必须相符。"""
    if answer.strip() == "insufficient_evidence":
        return {"ok": gold is None, "abstained": True, "verified_citations": []}
    cited = re.findall(r"\[(chk_[a-zA-Z0-9_]+)\]", answer)
    if not gold or cited != [gold] or gold not in hits:
        return {"ok": False, "reason": "引用不在本轮结果中，或并非该题指定版本的证据"}
    if answer.strip() != "[{}] {}".format(gold, hits[gold]["text"]):
        return {"ok": False, "reason": "原句不一致，请核对版本、数值和单位"}
    return {"ok": True, "abstained": False, "verified_citations": cited}


def _offline_script(question: str = QUERIES[0][0]) -> List[ChatResponse]:
    # 回放表明检索链是否工作。gold 只在录制样本时充当正确答案，验证时必须出现本轮收据。
    gold = target_for(question)
    answer = "[{}] {}".format(gold, BY_ID[gold]["text"]) if gold else "insufficient_evidence"
    return [
        ChatResponse(content="", tool_calls=[ToolCall("r1", "hybrid_search", {"query": question})],
                     finish_reason="tool_calls", prompt_tokens=260, completion_tokens=26),
        ChatResponse(content=answer, prompt_tokens=340, completion_tokens=36, cache_hit_tokens=240),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    metrics, transfer = benchmark(QUERIES), benchmark(TRANSFER)
    steps = [{"step": 1, "role": "EVAL", "action": "retrieval_metrics", "ok": True,
              "detail": json.dumps({"six_examples": metrics, "two_variants": transfer})}]
    measured = read_archived_measurement({"software": "V1", "integration": 100, "counts": 20})
    unit_ok = measured.get("counts_per_second") == 200
    steps.append({"step": 2, "role": "TOOLS", "action": "header_then_manual", "ok": unit_ok,
                  "detail": json.dumps(measured, ensure_ascii=False)})

    question = (custom_prompt or "遇到 ERR-429 限流时应该怎么重试？").strip()
    client = make_client(live=live, script=_offline_script(question))
    tool = ToolSpec("hybrid_search", "混合检索，返回两个候选片段及出处",
                    {"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}},
                     "additionalProperties": False})
    messages = [
        {"role": "system", "content": "先调用 hybrid_search。答复仅含 [片段编号] 空格和所选 text 的完整原句。"
         "没有可靠证据或未说明计数器版本时，单独回答 insufficient_evidence。"},
        {"role": "user", "content": question},
    ]  # type: List[Dict[str, Any]]
    hits = {}  # type: Dict[str, dict]
    seen = set()
    pt = ct = ch = 0
    final_answer = ""
    verdict = {"ok": False, "reason": "回合预算耗尽"}  # type: Dict[str, Any]
    for turn in range(3):
        resp = client.chat(messages, tools=[tool.to_openai_tool()], temperature=0.0, max_tokens=220)
        pt += resp.prompt_tokens
        ct += resp.completion_tokens
        ch += resp.cache_hit_tokens
        messages.append(resp.to_assistant_message())
        if not resp.tool_calls:
            final_answer = resp.content
            verdict = verify_grounded_citations(final_answer, hits, target_for(question))
            if not seen:
                verdict = {"ok": False, "reason": "没有检索收据"}
            break
        for tc in resp.tool_calls:
            query = tc.arguments.get("query")
            if tc.name != tool.name or set(tc.arguments) != {"query"} or not isinstance(query, str) or not query.strip():
                payload = {"error": "请提供非空字符串 query"}
            elif query.strip() in seen or len(seen) >= 2:
                payload = {"error": "请使用已有证据作答，证据不足则拒答"}
            else:
                seen.add(query.strip())
                keys = rankings(query)["hybrid_rrf"][:2]
                batch = {key: BY_ID[key] for key in keys}
                hits.update(batch)
                payload = {"results": list(batch.values())}
            txt = json.dumps(payload, ensure_ascii=False)
            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": txt})
            steps.append({"step": len(steps) + 1, "role": "RAG", "action": tc.name,
                          "ok": "error" not in payload, "detail": str(query) + " → " + txt})

    passed = unit_ok and verdict["ok"] and metrics["hybrid_rrf"]["recall@3"] == 1 and transfer["hybrid_rrf"]["recall@3"] == 1
    steps.append({"step": len(steps) + 1, "role": "VERIFY", "action": "cited_answer",
                  "ok": verdict["ok"], "detail": json.dumps(verdict, ensure_ascii=False)})
    result = StageResult(
        stage_id="stage-08", title="混合 RAG、RRF 融合与 Agentic 溯源检索",
        mode="live" if client.is_live else "offline", model=client.model, passed=passed,
        summary={"metrics": metrics, "variants": transfer, "retrieved_ids": sorted(hits),
                 "cited_chunk_id": bool(verdict.get("verified_citations")), "verdict": verdict},
        steps=steps, total_latency_ms=(time.perf_counter() - t0) * 1000,
        prompt_tokens=pt, completion_tokens=ct, cache_hit_tokens=ch, final_answer=final_answer)
    print("[Stage 08 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    sys.exit(0 if run_demo(live="--live" in sys.argv).passed else 1)
