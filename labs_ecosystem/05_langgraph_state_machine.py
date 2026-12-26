"""主流生态对照 S05：使用官方 LangGraph (StateGraph + InMemorySaver + interrupt) 构建双哈希验收与人类审批状态机。

安装与运行：
    uv sync
    uv run python labs_ecosystem/05_langgraph_state_machine.py

对照 labs/05_state_machine_harness.py（纯标准库手写状态机）：
- 使用 TypedDict + Annotated[list, operator.add] 定义显式状态与归约器（Reducer）
- 编译为 Pregel Super-step 运行时 + InMemorySaver 进程内检查点（按 thread_id 续跑，重启会丢失）
- 在最终交付前通过动态 interrupt() 暂停并等待人工确认，由 Command(resume=...) 恢复执行
"""

from __future__ import annotations

import hashlib
import operator
import inspect
import json
import sys
from pathlib import Path
from typing import Annotated, Literal, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs"))
from agent_builder.candidates import DIVISION, DIVISION_TESTS, check_division


def digest(content: str) -> str:
    return "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()


class HarnessGraphState(TypedDict):
    source_code: str
    artifact_hash: str
    test_suite_hash: str
    verify_status: Literal["unknown", "failed", "passed"]
    attempt: int
    audit_log: Annotated[list[str], operator.add]
    delivery_status: str


TEST_SUITE_SPEC = json.dumps(DIVISION_TESTS) + inspect.getsource(check_division)
TEST_SUITE_HASH = digest(TEST_SUITE_SPEC)


def commit_patch_node(state: HarnessGraphState) -> dict:
    """策略节点：提交新版本候选代码，并强制把 verify_status 清零为 unknown。"""
    if state["delivery_status"] != "RUNNING":
        raise ValueError("终态不可改写")
    attempt = state["attempt"] + 1
    code = inspect.getsource(DIVISION["raw" if attempt == 1 else "guarded"])
    h = digest(code)
    return {
        "source_code": code,
        "artifact_hash": h,
        "verify_status": "unknown",  # 核心不变量：一改代码即作废旧验收
        "attempt": attempt,
        "audit_log": [f"[attempt {attempt}] committed {h[:19]} -> verify_status=unknown"],
    }


def verify_node(state: HarnessGraphState) -> dict:
    """从当前候选与本地测试重算指纹。仅调用教材内置函数，不执行传入源码。"""
    ok = (state["delivery_status"] == "RUNNING"
          and digest(state["source_code"]) == state["artifact_hash"]
          and digest(TEST_SUITE_SPEC) == state["test_suite_hash"]
          and check_division(state["source_code"]))
    verdict: Literal["passed", "failed"] = "passed" if ok else "failed"
    return {
        "verify_status": verdict,
        "audit_log": [f"[verify] artifact={state['artifact_hash'][:19]} suite={state['test_suite_hash'][:19]} -> {verdict}"],
    }


def route_after_verify(state: HarnessGraphState) -> Literal["commit_patch", "human_approval", "__end__"]:
    if state["verify_status"] == "passed":
        return "human_approval"
    if state["attempt"] >= 3:
        return "__end__"
    return "commit_patch"


def human_approval_node(state: HarnessGraphState) -> dict:
    """LangGraph 动态 interrupt()：在发布高风险变更前暂停 Super-step，持久化检查点等待人工放行。"""
    if state["verify_status"] != "passed" or verify_node(state)["verify_status"] != "passed":
        return {"delivery_status": "INVALID_RECEIPT", "audit_log": ["恢复审批时收据失效。"]}
    decision = interrupt({
        "question": "双哈希单测已通过，是否批准交付上线？",
        "artifact_hash": state["artifact_hash"][:19],
    })
    approved = str(decision).lower() in ("approve", "yes", "true")
    return {
        "delivery_status": "DELIVERED" if approved else "REJECTED_BY_HUMAN",
        "audit_log": [f"[human_gate] decision={decision}"],
    }


def build_harness_graph():
    builder = StateGraph(HarnessGraphState)
    builder.add_node("commit_patch", commit_patch_node)
    builder.add_node("verify", verify_node)
    builder.add_node("human_approval", human_approval_node)
    builder.add_edge(START, "commit_patch")
    builder.add_edge("commit_patch", "verify")
    builder.add_conditional_edges("verify", route_after_verify)
    builder.add_edge("human_approval", END)
    return builder.compile(checkpointer=InMemorySaver())


if __name__ == "__main__":
    graph = build_harness_graph()
    cfg = {"configurable": {"thread_id": "demo-thread-01"}}
    init_state: HarnessGraphState = {
        "source_code": "",
        "artifact_hash": "",
        "test_suite_hash": TEST_SUITE_HASH,
        "verify_status": "unknown",
        "attempt": 0,
        "audit_log": [],
        "delivery_status": "RUNNING",
    }
    # 第 1 段运行：v1 失败 -> 自动回环修补 v2 -> 过测 -> 在 human_approval 处中断挂起
    paused = graph.invoke(init_state, config=cfg)
    print("触发人工审批中断（检查点保存在本进程内存）：", paused.get("__interrupt__"))

    # 第 2 段恢复：传入 Command(resume="approve") 从同一 thread_id 检查点无缝续跑
    final_state = graph.invoke(Command(resume="approve"), config=cfg)
    print("最终交付状态：", final_state["delivery_status"])
    for line in final_state["audit_log"]:
        print(" ", line)
