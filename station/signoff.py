"""在同一 .venv 补齐 SDK 后，运行 python -m station.handoff --check --student。"""
from langgraph.types import interrupt
from station.handoff import Approval, Review
from station.service import CASES


def gate(state: Approval):
    # 1. 用 Review.model_validate 检查 state["receipt"]。
    # 2. 核对情境总数、通过数和两个工位的报告数加暂停数。错误时不进入审批。
    # 3. 需要审批时用 interrupt 交出指纹、报告数和暂停数。恢复后只读决定。
    raise NotImplementedError("请在 station/signoff.py 补齐 gate。不要在节点里写文件。")
