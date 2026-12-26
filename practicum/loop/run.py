"""演示一条轨迹，或用 --check 对多组输入和错误回复进行独立验收。"""
import argparse
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
import sys
from types import SimpleNamespace

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from labs.agent_builder import ChatResponse, OpenAICompatClient
from labs.agent_builder.types import canonical_json
from practicum.loop import desk
from practicum.loop.model import OfflineClient


@dataclass(frozen=True)
class Case:
    source: desk.Batch
    path: str
    answer: object  # 正确报告、暂停原因，或因协议错误/预算耗尽而没有终态收据的 None
    budget: int = 3
    fault: str = ""


# 每个考题的预期结果直接列在这里，不调用离线替身来生成标准答案。
Batch = desk.Batch
REPORT = ((1, 60), (2, 42), (3, 71))
FILL = "read_batch lookup submit"
STOP = "read_batch hold"
LOOK_STOP = "read_batch lookup hold"
CASES = {
    "missing": Case(Batch(), FILL, REPORT),
    "complete": Case(Batch(rows=REPORT, archive=None), "read_batch submit", REPORT),
    "alarm": Case(Batch(alarm=True), STOP, "alarm"),
    "unknown": Case(Batch(alarm=None), STOP, "alarm"),
    "conflict": Case(Batch(rows=((1, 60), (1, 62), (3, 71))), STOP, "conflict"),
    "absent": Case(Batch(archive=None), LOOK_STOP, "absent"),
    "wrong-batch": Case(Batch(archive=(18, 2, 42)), LOOK_STOP, "wrong_batch"),
    "wrong-source": Case(Batch(source_batch=16), STOP, "wrong_batch"),
    "wrong-number": Case(Batch(archive=(17, 4, 42)), LOOK_STOP, "wrong_number"),
    "unexpected": Case(Batch(rows=((1, 60), (4, 71))), STOP, "unexpected"),
    "two-missing": Case(Batch(rows=((2, 42),)), STOP, "incomplete"),
    "changed": Case(Batch(81, (8, 3, 5), ((8, 0), (5, 19), (8, 0)), (81, 3, -2)),
                    FILL, ((3, -2), (5, 19), (8, 0))),
}
PROBES = {
    "opaque-id": Case(Batch(), FILL, REPORT, fault="opaque-id"),
    "short": Case(Batch(), "read_batch lookup", None, budget=2),
    "zero": Case(Batch(), "", None, budget=0),
    "replay": Case(Batch(), "read_batch", None, fault="replay"),
    "empty-id": Case(Batch(), "", None, fault="empty-id"),
    "oral": Case(Batch(), "", None, fault="oral"),
    "multiple": Case(Batch(), "", None, fault="multiple"),
    "mixed-id": Case(Batch(), "read_batch", None, fault="mixed-id"),
    "mixed-tool": Case(Batch(), "read_batch", None, fault="mixed-tool"),
    "denied": Case(Batch(), "read_batch", None, fault="denied"),
}


def require(condition, hint):
    if not condition:
        raise ValueError(hint)


class Examiner:
    """记录模型请求和实际执行，分别核对消息、调用顺序、交付物。"""
    def __init__(self, client, case, verbose):
        self.client, self.case, self.verbose = client, case, verbose
        self.desk = desk.Desk(case.source)
        self.history = case.source.messages()
        self.messages = deepcopy(self.history)
        self.rounds = 0
        self.pending = None
        self.path = []
        self.attempts = 0

    def check_history(self, messages):
        require(messages == self.history,
                "消息不匹配。请原地追加完整的 assistant 消息，再按调用 ID 回写 tool 收据。")

    def chat(self, messages, tools):
        # 被拦下的请求也计入尝试次数，防止调用方捕获异常后掩盖超预算。
        self.rounds += 1
        self.check_history(messages)
        require(tools == desk.tools(), "请把完整的 tools 传给模型。")
        require(self.rounds <= self.case.budget, "已用尽模型调用预算。")
        require(self.desk.stage == "RUNNING", "收到终态后应立即停止。")
        require(self.pending is None, "上一个调用还没有执行。")
        reply = self.client.chat(messages=messages, tools=tools)
        fault = self.case.fault
        if fault == "oral":
            return ChatResponse("已经完成")
        if fault == "multiple":
            extra = deepcopy(reply.tool_calls[0])
            extra.call_id = "other"
            reply.tool_calls.append(extra)
        if fault == "empty-id":
            reply.tool_calls[0].call_id = ""
        if fault == "opaque-id":
            reply.tool_calls[0].call_id = ("q7", "k9", "b4")[self.rounds - 1]
        if fault == "replay" and self.rounds == 2:
            reply.tool_calls[0].call_id = "r1"
        if fault == "denied":
            reply.tool_calls[0].arguments["batch"] = 18
        if len(reply.tool_calls) == 1:
            self.pending = deepcopy(reply.tool_calls[0])
            if self.verbose:
                call = self.pending
                print("{}. 模型请求 [{}] {} {}".format(
                    self.rounds, call.call_id, call.name, canonical_json(call.arguments)))
        elif self.verbose:
            print("模型返回了 {} 个调用，本轮需要恰好一个。".format(len(reply.tool_calls)))
        self.assistant = deepcopy(reply.to_assistant_message())
        return reply

    def execute(self, call):
        self.attempts += 1
        require(self.pending is not None and call == self.pending, "请执行模型刚提出的那个调用。")
        self.history.append(self.assistant)
        self.check_history(self.messages)
        self.pending = None
        self.path.append(call.name)
        receipt = self.desk.execute(call)
        if self.verbose:
            print("   工具回信 [{}] {}".format(receipt.call_id, receipt.to_message_content()))
        if self.case.fault == "mixed-id":
            receipt.call_id = "another"
        elif self.case.fault == "mixed-tool":
            receipt.tool = "lookup"
        else:
            self.history.append({"role": "tool", "tool_call_id": call.call_id,
                                 "content": receipt.to_message_content()})
        return receipt

    def grade(self, run_agent):
        client = SimpleNamespace(chat=self.chat)
        status = run_agent(client, self.messages, desk.tools(), self.execute, self.case.budget)
        require(self.attempts == len(self.path), "出现重复或无效的执行尝试，请检查每轮是否只调用一次 execute。")
        self.check_history(self.messages)
        case = self.case
        expected = "READY" if isinstance(case.answer, tuple) else "HOLD"
        require(status == expected, "run_agent 应返回 {}，实际为 {!r}。".format(expected, status))
        require(self.path == case.path.split(), "应执行 [{}]，实际执行 [{}]。".format(
            case.path, " ".join(self.path)))
        extra = case.fault in ("replay", "oral", "multiple", "empty-id")
        require(self.rounds == len(self.path) + int(extra), "模型调用次数不符，请检查停止条件。")
        if expected == "READY":
            require(self.desk.stage == "READY" and self.desk.report == case.answer, "报告与原始证据不符。")
        elif case.answer:
            require(self.desk.stage == "HOLD" and self.desk.reason == case.answer,
                    "需要由 hold 工具报告原因 " + case.answer)
        else:
            require(self.desk.report is None, "异常时不能生成报告。")
        return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--student", action="store_true", help="只用本目录 student.py 中的循环")
    parser.add_argument("--live", action="store_true", help="向配置的模型发送单个场景，可能计费")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--case", choices=CASES, help="只跑一个场景，默认为 missing")
    mode.add_argument("--check", action="store_true", help="离线验收所有场景和协议错误")
    args = parser.parse_args()
    if args.check and args.live:
        parser.error("--check 只支持离线验收")

    name = "启动"
    try:
        if args.student:
            from practicum.loop.student import run_agent
        else:
            from practicum.loop.reference import run_agent
        client = OpenAICompatClient(max_retries=1) if args.live else OfflineClient()
        print("{} · {}".format("学生版" if args.student else "参考版",
                              "联网模型" if args.live else "离线替身"))
        name = args.case or "missing"
        cases = {**CASES, **PROBES} if args.check else {name: CASES[name]}
        for name, case in cases.items():
            test = Examiner(client, case, verbose=not args.check)
            if not args.check:
                print("任务", test.messages[1]["content"])
            result = test.grade(run_agent)
            print("PASS  {}  {}".format(name, result))
        if args.check:
            print("PASS  {0}/{0}".format(len(cases)))
        return 0
    except Exception as exc:
        print("FAIL  {}  {}  {}".format(name, type(exc).__name__, exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
