"""双站实验助手。每次完成一项，再运行 python -m station check 1 --student 等命令。
第六次交付可在此文件继续，也可以在新目录写 my_shift.py，用 grade 独立验收。
"""
from station.journal import fold, remember


def inspect_rows(job, rows):
    """01 · 返回 {编号: 计数}，无效时返回 None。不要把 0 当成缺测。"""
    # result = {}
    # for row in rows:
    #     ...
    raise NotImplementedError("先比对批次与工位，参见项目第一站。")


def decide(view, reply, used):
    """02 · 返回 lookup / repeat / hold / wait / invalid。只把合法提议的编号加入 used。"""
    raise NotImplementedError("检查 reply 的种类、调用号、缺项编号和当前许可。")


def submit(job, number, call, book):
    """03 · 返回 accepted / unknown / denied / conflict。book 是 Journal 实例。"""
    raise NotImplementedError("先把申请状态写进 book，再提交。重启后先查询同一操作。")


def report(job, receipts, revoked):
    """04 · 用原件重算报告。引用失效就暂停，不用旧摘要恢复数值。"""
    raise NotImplementedError("核对手册和每份回执。计数率要用秒作单位。")


def receive(event, jobs, requests, stopped, revoked):
    """05 · 先处理控制事件，原地更新 stopped、revoked。可用样本返回工位名。"""
    raise NotImplementedError("旧版回包只归档，报警按依赖传播。")


def run_agent(task, call, book):
    """06 · 返回以工位名为键的报告字典。书中的模拟服务与评审器由另一进程提供。"""
    raise NotImplementedError("先完成 complete，再做 night，最后测试受理后断线。")



def investigate(task, call, book):
    """迁移答辩。只有一次精读机会，先查 A 还是 B？"""
    raise NotImplementedError("读懂两路相对变化的上下限，再决定要不要精读。")
