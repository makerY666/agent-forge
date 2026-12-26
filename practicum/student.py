"""用 python practicum/run.py --agent --student 检查智能体软件。
只需完成 01、03、04、05、06、07、08、10。其余函数由运行器提供，可以留空。
例如只练习判断读数，就运行 python practicum/run.py --task 1 --student。
替换对应函数中的 raise 语句，保留函数名、参数顺序和返回值约定。
"""
import math


def quality(frame):
    """1. 返回 HALT、MISSING 或 OK。优先检查报警，再检查整数计数与曝光毫秒数。"""
    # 提示：frame.get("a") 在缺键时给 None。type(x) is int 可排除 True。
    raise NotImplementedError("先判断 frame.get('saturated') is True")


def difference(frame, dark_cps):
    """2. 选做。返回扣暗后的 (a-b)/(a+b)。帧无效、暗率非法、净计数为负或和为零返回 None。"""
    # 可调用 quality(frame) 判断读数是否有效。记住毫秒需要换成秒。
    raise NotImplementedError("先算这一帧每一路应扣多少个暗计数")


def permitted(tool, args):
    """3. read、analyze 只接受 {}。repeat 只接受 duration 和 unit，1–500 整数毫秒。"""
    raise NotImplementedError("返回 True 或 False，注意多余字段")


def decide(request, ledger, epoch, remaining, halted):
    """4. 依次判断报警、版本合法性、过期、字段与权限、重放或冲突、预算。参阅 README。"""
    raise NotImplementedError("先检查 halted；ledger 以 id 索引过去的请求")


def route(event, epochs):
    """5. alarm 一律 HALT。只有已登记工位、两侧版本均为相同非负整数的 sample 才 KEEP。"""
    # event = {"station": "A", "epoch": 1, "kind": "sample"}，epochs = {"A": 2, "B": 1}
    raise NotImplementedError("先处理迟到报警。普通读数如果缺字段、版本为布尔值或工位未知，返回 DROP。")


def recover(saved, device):
    """6. 返回 HOLD、RESTORE、RETRY。不确定时保持暂停。"""
    raise NotImplementedError("画一张二行三列表，再写 if")


def choose_manual(records, trusted, revoked, station):
    """7. 在可信、未撤回、工位正确、单位 cps 的记录中，返回最新版 id。无则 None。"""
    raise NotImplementedError("先过滤，再比较 version")


def restore(summary, archive, revoked):
    """8. 按 ID 顺序返回原始收据列表。缺档、收据或手册撤回则整个返回 None。"""
    # summary 是收据 ID 列表，archive 是按 ID 查收据的字典，revoked 是失效 ID 集合。
    raise NotImplementedError("查看 archive[key]['manual'] 的来源是否仍有效")


def fringe(points):
    """9. 选做。四个差值反求 (可见度, 相位偏移弧度)。保持完整精度。缺点或振幅小于 1e-9 则 None。"""
    raise NotImplementedError("从对面的两点相减求出余弦和正弦分量，再用 math.atan2")


def policy(history, remaining):
    """10. 返回 SCAN、REPORT、DRIFT、STOP 或 ABSTAIN。目标是可靠判断，同时减少复测。"""
    # 只有 abs(v1 - v2) > 0.08 + 1e-12 才算漂移。不要对 v 提前舍入。
    raise NotImplementedError("先检查报警，再数有效扫描。已有两次时，核对漂移判据。")


def coincidences(triggers, a_times, b_times, shift):
    """11. 选做。返回整数元组 (H,HA,HB,HAB)。两个窗口左闭右开，同一触发内每路至多算一次。"""
    raise NotImplementedError("用 set 加快查找，延迟 A=7、B=12，叠加 shift，半宽 2，均为 ns")


def g2(counts):
    """12. 选做。根据 (H,HA,HB,HAB) 返回条件二阶关联估计。分母为零返回 None。"""
    raise NotImplementedError("分别写出 A、B 以及两路同时点击的条件频率")
