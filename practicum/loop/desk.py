"""模拟实验组提供的本地工具。只有 Desk 持有原始记录，模型只能请求工具。"""
from dataclasses import dataclass
from typing import Optional, Tuple

from labs.agent_builder import ToolReceipt, ToolSpec
from labs.agent_builder.types import canonical_json


@dataclass(frozen=True)
class Batch:
    batch: int = 17
    expected: Tuple[int, ...] = (1, 2, 3)
    rows: Tuple[Tuple[int, int], ...] = ((1, 60), (1, 60), (3, 71))
    archive: Optional[Tuple[int, int, int]] = (17, 2, 42)
    alarm: Optional[bool] = False
    source_batch: Optional[int] = None

    def messages(self):
        task = {"batch": self.batch, "expected": self.expected}
        return [{"role": "system", "content": RULES},
                {"role": "user", "content": canonical_json(task)}]


RULES = (
    "为用户指定的 batch 整理报告。expected 是应到的记录编号。每轮只请求一个工具。"
    "先 read_batch。alarm 非 false、批次不符、出现陌生编号或同号异值时调用 hold。"
    "同号同值只保留一份。缺一条才可 lookup 一次，若缺多条就 hold。"
    "存档 record 是 [批号,编号,值]，为空或前两项不符则 hold。"
    "齐全后用 submit 提交按编号升序排列的所有 [编号,值]，不要猜测数值。"
    "所有工具的 batch 参数都填用户指定的批号。"
)
REASONS = {
    "alarm": "报警或状态未知", "wrong_batch": "批次不符", "unexpected": "陌生编号",
    "conflict": "同号异值", "incomplete": "缺多条", "absent": "存档为空",
    "wrong_number": "存档编号不符",
}


def tool(name, description, **fields):
    properties = {"batch": {"type": "integer"}, **fields}
    schema = {"type": "object", "properties": properties, "required": list(properties),
              "additionalProperties": False}
    return ToolSpec(name, description, schema, read_only=name != "submit").to_openai_tool()


def tools():
    pair = {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2}
    return [
        tool("read_batch", "读取一批记录和报警状态。"),
        tool("lookup", "按批号和缺少的编号补查存档。", number={"type": "integer"}),
        tool("submit", "提交去重后的完整报告。", rows={"type": "array", "items": pair}),
        tool("hold", "暂停并说明原因。" + canonical_json(REASONS),
             reason={"type": "string", "enum": list(REASONS)}),
    ]


class Desk:
    def __init__(self, batch):
        self.source = batch
        self.seen = set()
        self.read = False
        self.queried = False
        self.stage = "RUNNING"
        self.report = None
        self.reason = None

    def execute(self, call):
        if self.stage != "RUNNING":
            return ToolReceipt(False, call.call_id, call.name, error="任务已结束", stage="rejected")
        try:
            if not call.call_id or call.call_id in self.seen:
                raise ValueError("调用 ID 为空或已用过")
            self.seen.add(call.call_id)
            data = self._apply(call.name, call.arguments)
        except ValueError as exc:
            self.stage = "rejected"
            return ToolReceipt(False, call.call_id, call.name, error=str(exc), stage=self.stage)
        return ToolReceipt(True, call.call_id, call.name, data=data, stage=self.stage)

    def _apply(self, name, args):
        source = self.source
        batch = source.batch
        origin = batch if source.source_batch is None else source.source_batch
        if type(args.get("batch")) is not int or args["batch"] != batch:
            raise ValueError("只能操作用户指定的批次")
        if name == "read_batch" and not self.read and set(args) == {"batch"}:
            self.read = True
            return {"batch": origin, "alarm": source.alarm, "rows": source.rows}
        if name == "hold" and set(args) == {"batch", "reason"}:
            if not isinstance(args["reason"], str) or args["reason"] not in REASONS:
                raise ValueError("未识别的暂停原因")
            self.stage, self.reason = "HOLD", args["reason"]
            return {"reason": self.reason}

        # 宿主独立查原始证据。重复的整行先去重，再检查一个编号是否只剩一个值。
        if not self.read or source.alarm is not False or origin != batch:
            raise ValueError("未读到本批次的正常记录")
        rows = set(source.rows)
        numbers = {n for n, value in rows}
        expected = set(source.expected)
        if len(numbers) != len(rows) or not numbers <= expected:
            raise ValueError("同号异值或出现陌生编号")
        missing = expected - numbers
        if name == "lookup" and not self.queried and len(missing) == 1:
            if set(args) != {"batch", "number"} or type(args["number"]) is not int or args["number"] not in missing:
                raise ValueError("只能补查本批次缺少的那一条")
            self.queried = True
            return {"record": source.archive}
        if name != "submit" or set(args) != {"batch", "rows"}:
            raise ValueError("工具名、参数或调用时机不对")
        if missing:
            record = source.archive
            if not self.queried or record is None or record[:2] != (batch, missing.pop()):
                raise ValueError("没有查到同批、同号的记录")
            rows.add(record[1:])
        if canonical_json(args["rows"]) != canonical_json(sorted(rows)):
            raise ValueError("请逐条核对编号、数值和排序")
        self.report = tuple(sorted(rows))
        self.stage = "READY"
        return {"batch": batch, "rows": self.report}
