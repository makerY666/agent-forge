# -*- coding: utf-8 -*-
"""S07 · 一次 5,000 点扫描，三次压缩，最后回到原始证据。

先运行 python labs/07_context_engineering.py --offline。尝试把窗口改成 800 B，
观察为什么摘要装不下时要停下来。实验以 UTF-8 字节演示水位，不估算 API 费用。
全部数据在本次运行的临时目录内生成，结束时清理。
"""

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client, json_object
from agent_builder.types import StageResult, ToolSpec, canonical_json


def build_four_layer_messages(static_rules: str, tools: List[ToolSpec], compacted_memory: str,
                              state_snapshot: dict, recent_turns: list,
                              current_question: str) -> List[Dict[str, str]]:
    """工具表仅说明可用能力，示例中的文件操作由宿主执行。"""
    registry = [t.to_openai_tool() for t in sorted(tools, key=lambda t: t.name)]
    tail = {"state": state_snapshot, "recent": recent_turns, "query": current_question}
    return [
        {"role": "system", "content": static_rules + "\nTOOLS_REGISTRY:" + canonical_json(registry)},
        {"role": "user", "content": "[LAYER 3 CONTEXT]\n" + compacted_memory +
         "\n[LAYER 4 DYNAMIC]\n" + canonical_json(tail)},
    ]


def generate_scan() -> List[float]:
    volts = [round(0.5 + (i % 7) * 0.001, 4) for i in range(5000)]
    for index in (412, 1280, 2755, 4190):
        volts[index] = 2.5
    return volts


def scan_facts(volts: List[float]) -> dict:
    """算术平均包括尖峰。0.5 V 是这个合成样本的离群判据。"""
    return {"rows": len(volts), "unit": "V", "mean": round(sum(volts) / len(volts), 6),
            "outliers": sum(abs(v - 0.503) > 0.5 for v in volts)}


def pack(value: Any) -> bytes:
    return canonical_json(value).encode("utf-8")


def store(folder: Path, name: str, value: Any) -> dict:
    raw = pack(value)
    (folder / name).write_bytes(raw)
    return {"uri": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def restore(folder: Path, pointer: dict) -> Any:
    """仅使用宿主登记的指针；地址和摘要都不能取自模型生成的字符串。"""
    target = (folder / pointer["uri"]).resolve()
    if target.parent != folder.resolve():
        raise ValueError("指针超出本次演示目录")
    raw = target.read_bytes()
    if len(raw) != pointer["bytes"] or hashlib.sha256(raw).hexdigest() != pointer["sha256"]:
        raise ValueError("原始记录已变更，拒绝继续使用旧摘要")
    return json.loads(raw)


def expected_summary(facts: dict) -> dict:
    return {"VERIFIED_FACTS": facts, "FAILED_ATTEMPTS": ["HTTP 400"],
            "OPEN_HYPOTHESES": ["供电干扰"], "KEY_FILE_POINTERS": ["scan07.json"]}


class ContextWindow:
    """把每轮请求和结果当作一个单元。归档后，只在窗口保存索引和最近完整轮次。"""

    def __init__(self, folder: Path, summary: dict, capacity: int = 12000):
        self.folder, self.summary = folder, summary
        self.hot = []  # type: List[dict]
        self.archive = []  # type: List[dict]
        self.high, self.low = int(0.70 * capacity), int(0.30 * capacity)

    def size(self, archive: list, turns: list) -> int:
        return len(pack({"summary": self.summary, "archive": archive, "recent": turns}))

    def append(self, turn: dict) -> dict:
        turns = self.hot + [turn]
        before = self.size(self.archive, turns)
        if before < self.high:
            self.hot = turns
            return {"folded": False, "bytes": before}

        # 先试保留最近的一轮。若它本身过大，连同本轮整体卸载。
        name = "history-{}.json".format(len(self.archive) + 1)
        for keep in (1, 0):
            split = len(turns) - keep
            if split == 0:
                continue
            pointer = store(self.folder, name, turns[:split])
            index, recent = self.archive + [pointer], turns[split:]
            after = self.size(index, recent)
            if after <= self.low:
                self.archive, self.hot = index, recent
                return {"folded": True, "before": before, "after": after, "kept": keep}
        raise ValueError("摘要和证据索引超过低水位，请拆分任务或增大窗口")

    def unfold(self) -> List[dict]:
        turns = []
        for pointer in self.archive:
            turns.extend(restore(self.folder, pointer))
        return turns + self.hot


def exercise_window(folder: Path, summary: dict) -> List[dict]:
    window = ContextWindow(folder, summary)
    history, folds = [], []
    for i in range(60):
        # 第一条包含容易被摘要抹去的失败详情，之后的轮次没有重复这条信息。
        status = "HTTP 400: missing channel" if i == 0 else "scan_ok"
        turn = {"call": i, "status": status, "samples": [round(0.5 + j / 10000, 4) for j in range(170)]}
        history.append(turn)
        report = window.append(turn)
        if report["folded"]:
            recovered = window.unfold()
            if recovered != history:
                raise ValueError("回读的完整轮次有遗漏或乱序")
            report["restored"] = len(recovered)
            report["first_failure"] = recovered[0]["status"]
            folds.append(report)
            if len(folds) == 3:
                break
    return folds


def _offline_script() -> List[ChatResponse]:
    summary = expected_summary(scan_facts(generate_scan()))
    return [
        ChatResponse(content=canonical_json(summary), prompt_tokens=420, completion_tokens=88),
        ChatResponse(content=canonical_json({"mean": summary["VERIFIED_FACTS"]["mean"],
                     "unit": "V", "power_confirmed": False, "next": "compare_control"}),
                     prompt_tokens=310, completion_tokens=38, cache_hit_tokens=180),
    ]


def matches_json(text: str, reference: dict) -> bool:
    """固定样本要求字段、值和类型完全一致，防止 False 被当作数字 0。"""
    try:
        return pack(json_object(text)) == pack(reference)
    except (ValueError, RecursionError):
        return False


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    client = make_client(live=live, script=_offline_script())
    steps = []  # type: List[Dict[str, Any]]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        volts = generate_scan()
        pointer = store(folder, "scan07.json", volts)
        facts = scan_facts(restore(folder, pointer))
        envelope = {"pointer": pointer, "facts": facts}
        ratio = round(pointer["bytes"] / len(pack(envelope)), 1)
        steps.append({"step": 1, "role": "OFFLOAD", "action": "pointer_over_payload",
                      "ok": True, "detail": canonical_json(envelope)})

        # 压缩任务仅确认已有证据。由宿主决定事实内容和允许使用的文件。
        request = ("旧接口 HTTP 400。待验证原因的名称：供电干扰。测量回执：" + canonical_json(envelope) +
                   "\n仅返回四个字段的 JSON。VERIFIED_FACTS 原样复制 facts 对象，"
                   "FAILED_ATTEMPTS 列表记错误码（格式 HTTP 数字），OPEN_HYPOTHESES 列表只记原因名称，不要附加“尚未验证”等状态词，"
                   "KEY_FILE_POINTERS 列表仅记文件名。")
        compact = client.chat([{"role": "user", "content": request}], temperature=0.0,
                              max_tokens=350, response_format={"type": "json_object"})
        valid = matches_json(compact.content, expected_summary(facts))
        steps.append({"step": 2, "role": "COMPACT", "action": "structured_compaction",
                      "ok": valid, "detail": compact.content[:450]})
        folds = exercise_window(folder, json_object(compact.content)) if valid else []
        for i, report in enumerate(folds, 1):
            steps.append({"step": 2 + i, "role": "ARCHIVE", "action": "fold_and_restore",
                          "ok": True, "detail": canonical_json(report)})
        recovered = restore(folder, pointer)
        evidence_ok = len(folds) == 3 and recovered == volts and scan_facts(recovered) == facts
        responses = [compact]
        answer_ok = False
        final_answer = "来源、数值或状态不匹配，未将摘要送入下一轮。"
        if evidence_ok:
            tools = [ToolSpec("read_pointer", "查看本次扫描的文件索引", {"type": "object"})]
            msgs = build_four_layer_messages(
                "用 JSON 回答。mean、unit 对应测量均值和单位，power_confirmed 是供电干扰是否已证实的布尔值，"
                "next 选 compare_control（追加对照）或 accept_cause（接受归因）。只输出这四个字段。",
                tools, compact.content, {"status": "review", "restored": folds[-1]["restored"]},
                [{"status": folds[-1]["first_failure"]}],
                custom_prompt or "目前能断定供电干扰吗？下一步如何验证？")
            answer = client.chat(msgs, temperature=0.0, max_tokens=220, response_format={"type": "json_object"})
            responses.append(answer)
            answer_ok = matches_json(answer.content, {"mean": facts["mean"], "unit": facts["unit"],
                                                       "power_confirmed": False, "next": "compare_control"})
            final_answer = ("均值 {} V，异常值 {} 个。供电干扰仍待验证，先做对照复测。".format(
                facts["mean"], facts["outliers"]) if answer_ok else "答复与原始证据不符，暂缓归因。")
            steps.append({"step": 6, "role": "AGENT", "action": "four_layer_answer",
                          "ok": answer_ok, "detail": answer.content[:300]})

    result = StageResult(
        client=client,
        stage_id="stage-07", title="四层上下文编排、指针卸载与诚实压缩",
        mode="live" if client.is_live else "offline", model=client.model,
        passed=evidence_ok and answer_ok and ratio > 1,
        summary={"compression_ratio_x": ratio, "preserves_epistemic_tags": valid,
                 "layers": 4, "facts": facts, "folds": len(folds), "restored": evidence_ok},
        steps=steps, total_latency_ms=(time.perf_counter() - t0) * 1000,
        prompt_tokens=sum(r.prompt_tokens for r in responses),
        completion_tokens=sum(r.completion_tokens for r in responses),
        cache_hit_tokens=sum(r.cache_hit_tokens for r in responses), final_answer=final_answer)
    print("[Stage 07 {}]".format("PASS" if result.passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    sys.exit(0 if run_demo(live="--live" in sys.argv and "--offline" not in sys.argv).passed else 1)
