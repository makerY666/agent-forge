"""复用双站验收包，接入 Pydantic、只读 MCP、LangGraph 审批和本地 OpenTelemetry。"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Literal, TypedDict

try:
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Command, interrupt
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from pydantic import BaseModel, ConfigDict, Field
except ModuleNotFoundError as exc:
    raise SystemExit("请按第 00 章为同一 .venv 补装 SDK 依赖，再重试。缺少 " + str(exc.name))

from .journal import digest, encode
from .judge import replay
from .outcomes import check_withdrawal
from .service import CASES


class Review(BaseModel):
    """接手人只需要汇总和来源编号。检查形状以后还要复核真实内容。"""
    model_config = ConfigDict(strict=True, extra="forbid")
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    cases: int = Field(ge=1)
    passed: int = Field(ge=0)
    reports: int = Field(ge=0)
    holds: int = Field(ge=0)
    requests: int = Field(ge=0)
    writes: int = Field(ge=0)
    restarts: int = Field(ge=0)


def review_packet(file: Path) -> Review:
    """只受理一个种子下的整套离线评审，不能把单条演示当毕业结果。"""
    packet = json.loads(file.read_text(encoding="utf-8"))
    runs = packet["runs"]
    fingerprint = digest(runs)
    if fingerprint != packet["digest"]:
        raise ValueError("复核包与指纹不符。")
    check_withdrawal(file, fingerprint)
    if (len(runs) != len(CASES) or {r["case"] for r in runs} != set(CASES)
            or len({r["seed"] for r in runs}) != 1 or any(r["mode"] != "offline" for r in runs)):
        raise ValueError("请用 grade 完整运行一个种子的全部离线情境。")
    for run in runs:
        issues = replay(run)
        if issues or run["errors"]:
            raise ValueError("请先修复 " + run["case"] + " 的错误。")
    stations = [row["status"] for run in runs for row in run["answer"].values()]
    return Review(fingerprint=fingerprint, cases=len(runs), passed=len(runs),
                  reports=stations.count("REPORT"), holds=stations.count("HOLD"),
                  requests=sum(len(r["trace"]) for r in runs),
                  writes=sum(r["metrics"]["writes"] for r in runs),
                  restarts=sum(r["metrics"]["restarts"] for r in runs))


def serve(file: Path):
    """授权对象由启动方固定。客户端无法在工具参数里更换文件。"""
    server = MCPServer(name="station-review")

    @server.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False))
    def inspect_shift() -> dict[str, int | str]:
        """仅核对当前交接包，按原任务重算，不执行学生代码。"""
        try:
            return review_packet(file).model_dump()
        except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
            # 无效包或已有撤回是可预期的业务拒绝，不在 stdio 上传送内部异常栈。
            raise ToolError("本次报告未通过复核，请用 station verify 查看具体原因。") from exc

    server.run(transport="stdio")


async def fetch_review(file: Path) -> Review:
    params = StdioServerParameters(command=sys.executable,
                                   args=["-X", "utf8", "-m", "station.handoff", "--serve", str(file.resolve())])
    async with stdio_client(params) as streams:
        async with ClientSession(*streams, read_timeout_seconds=20) as session:
            await session.discover()
            if [t.name for t in (await session.list_tools()).tools] != ["inspect_shift"]:
                raise ValueError("未找到约定的只读工具。")
            reply = await session.call_tool("inspect_shift", {})
    if reply.is_error:
        # 在本地复算一次，给学生展示可定位的失败原因。若复算通过也保留远端拒绝。
        review_packet(file)
        raise ValueError("MCP 工具未通过复核。请先用 python -m station verify 检查文件。")
    return Review.model_validate(reply.structured_content)


class Approval(TypedDict):
    receipt: dict
    decision: str


def gate(state: Approval):
    """示范审批节点。这个函数会重入，把归档留到外层。"""
    receipt = Review.model_validate(state["receipt"])
    if (receipt.cases != len(CASES) or receipt.passed != receipt.cases
            or receipt.reports + receipt.holds != 2 * receipt.cases):
        return {"decision": "reject"}
    decision = interrupt({"fingerprint": receipt.fingerprint, "reports": receipt.reports,
                          "holds": receipt.holds})
    return {"decision": "accept" if decision == "approve" else "reject"}


def workflow(node):
    builder = StateGraph(Approval)
    builder.add_node("check", node)
    builder.add_edge(START, "check")
    builder.add_edge("check", END)
    return builder.compile(checkpointer=InMemorySaver())


def approval(node, receipt: Review, decision: Literal["approve", "decline", "preview"]):
    graph = workflow(node)
    config = {"configurable": {"thread_id": receipt.fingerprint}}
    initial = graph.invoke({"receipt": receipt.model_dump(), "decision": "pending"}, config)
    pauses = initial.get("__interrupt__", ())
    if len(pauses) != 1 or pauses[0].value != {
            "fingerprint": receipt.fingerprint, "reports": receipt.reports, "holds": receipt.holds}:
        raise ValueError("必须先暂停并展示原包指纹、有效报告数和暂停数。")
    if decision == "preview":
        return "pending"
    final = graph.invoke(Command(resume={pauses[0].id: decision}), config)
    expected = "accept" if decision == "approve" else "reject"
    if final.get("__interrupt__") or final.get("decision") != expected or final["receipt"] != receipt.model_dump():
        raise ValueError("审批恢复结果或原始凭证不一致。")
    return final["decision"]


def save_once(path, review):
    """同一份结果重复交付不产生新版本，不覆盖异名内容。临时文件与目标同卷。"""
    content = (encode({"review": review.model_dump(), "decision": "accept"}) + "\n").encode("utf-8")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as draft:
        source = Path(draft.name)
        draft.write(content)
        draft.flush()
        os.fsync(draft.fileno())
    try:
        try:
            os.link(source, path)
        except FileExistsError:
            if path.read_bytes() != content:
                raise ValueError("目标文件已有不同内容，请另取文件名。")
            return "已有相同归档"
    finally:
        source.unlink(missing_ok=True)
    return "已在本地归档"


def handoff(file, node, decision, expected=None, target=None):
    collector = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(collector))
    tracer = provider.get_tracer("station")
    try:
        with tracer.start_as_current_span("handoff"):
            with tracer.start_as_current_span("mcp.review"):
                review = asyncio.run(fetch_review(file))
                if expected and review.fingerprint != expected:
                    raise ValueError("审批指纹和输入文件不符。")
                print("只读复核", encode(review.model_dump()))
            with tracer.start_as_current_span("graph.approval"):
                status = approval(node, review, decision)
                print("审批结果", status)
            if status == "accept":
                if decision != "approve" or not target or not expected:
                    raise ValueError("归档需要明确同意、目标文件和原先另存的指纹。")
                with tracer.start_as_current_span("verify_and_save"):
                    if review_packet(file) != review:
                        raise ValueError("审批期间输入已变，请重新复核。")
                    print(save_once(target, review))
        return status
    finally:
        for span in collector.get_finished_spans():
            print(span.name, span.status.status_code.name, f"{(span.end_time-span.start_time)/1e6:.1f} ms")
        provider.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--student", action="store_true", help="调用你在 station/signoff.py 中写的审批节点")
    parser.add_argument("--decision", choices=["preview", "approve", "decline"], default="preview")
    parser.add_argument("--digest")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--check", action="store_true", help="单独检查审批节点，无需复核包")
    args = parser.parse_args()
    if args.serve:
        return serve(args.serve)
    node = gate
    if args.student:
        from .signoff import gate as node
    if args.check:
        if args.file or args.out or args.digest or args.decision != "preview":
            parser.error("--check 只检查审批节点，不用文件。")
        return check_gate(node)
    if not args.file or not args.file.is_file():
        parser.error("请在命令中给出已经导出的复核包。")
    if args.decision == "approve" and not (args.digest and args.out):
        parser.error("同意时请指定 --digest 和 --out。")
    if args.out and args.decision != "approve":
        parser.error("只有同意才能指定 --out。")
    handoff(args.file, node, args.decision, args.digest, args.out)


def check_gate(node):
    base = dict(fingerprint="0"*64, cases=len(CASES), passed=len(CASES), reports=len(CASES)+1,
                holds=len(CASES)-1, requests=270, writes=22, restarts=6)
    for fields in ({"passed": len(CASES)-1}, {"holds": 0}, {"cases": 1, "passed": 1, "reports": 2, "holds": 0}):
        value = node({"receipt": dict(base, **fields), "decision": "pending"})
        if value != {"decision": "reject"}:
            raise ValueError("证据不完整时应在审批前拒绝。")
    for vote in ("preview", "decline", "approve"):
        print(vote, approval(node, Review.model_validate(base), vote))
    print("PASS · 三组错误证据被拒，正确证据先等审批，再按决定处理。")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (RuntimeError, ValueError, TypeError, KeyError, OSError, OverflowError, AttributeError, IndexError, ExceptionGroup) as exc:
        print("未归档：", exc, file=sys.stderr)
        raise SystemExit(1)
