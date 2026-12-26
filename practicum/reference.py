"""选择感兴趣的实验，在 student.py 动手，再按函数名查阅参考实现。只用于离线练习。"""
import math


def quality(frame):
    """1. 先处理报警。缺值、负值、布尔值和零曝光都不能混进正常读数。"""
    if frame.get("saturated") is True:
        return "HALT"
    if frame.get("saturated") is not False:
        return "MISSING"
    for key in ("a", "b", "ms"):
        # Python 把 True 也看成 int 的一种。这里只接受普通整数。
        if type(frame.get(key)) is not int or frame[key] < 0:
            return "MISSING"
    if frame["ms"] == 0:
        return "MISSING"
    return "OK"


def difference(frame, dark_cps):
    """2. 两个通道的暗计数率在本题中相等，曝光时长也相同。"""
    if quality(frame) != "OK" or type(dark_cps) not in (int, float):
        return None
    if not math.isfinite(dark_cps) or dark_cps < 0:
        return None
    dark = dark_cps * frame["ms"] / 1000
    a, b = frame["a"] - dark, frame["b"] - dark
    # 本练习对低信号帧请求复测。切勿把这种筛选当作无偏统计处理。
    if a < 0 or b < 0 or a + b <= 0:
        return None
    return (a - b) / (a + b)


def permitted(tool, args):
    """3. 只授权模拟读数、分析和按毫秒申请复测。"""
    if type(args) is not dict:
        return False
    if tool in ("read", "analyze"):
        return args == {}
    if tool != "repeat" or set(args) != {"duration", "unit"}:
        return False
    t = args["duration"]
    return args["unit"] == "ms" and type(t) is int and 1 <= t <= 500


def decide(request, ledger, epoch, remaining, halted):
    """4. 这里的 ledger 由运行器维护，策略只能看到它的一份副本。"""
    if halted:
        return "HALT"
    if (type(request) is not dict or type(request.get("epoch")) is not int
            or type(epoch) is not int or min(epoch, request["epoch"]) < 0):
        return "DENY"
    if request["epoch"] != epoch:
        return "STALE"
    if (set(request) != {"id", "epoch", "tool", "args"}
            or type(request["id"]) is not str or not request["id"].strip()):
        return "DENY"
    if not permitted(request["tool"], request["args"]):
        return "DENY"
    old = ledger.get(request["id"])
    if old is not None:
        return "REPLAY" if old == request else "CONFLICT"
    return "RUN" if remaining > 0 else "LIMIT"


def route(event, epochs):
    """5. 先转交报警，再验证普通读数的来源和版本。"""
    if event.get("kind") == "alarm":
        return "HALT"
    station = event.get("station")
    if event.get("kind") != "sample" or type(station) is not str or not station:
        return "DROP"
    if station not in epochs:
        return "DROP"
    issued = event.get("epoch")
    current = epochs[station]
    # 缺失不能代替版本号，且 True == 1。先验证类型，再比较数值。
    if type(issued) is not int or type(current) is not int or min(issued, current) < 0:
        return "DROP"
    return "KEEP" if issued == current else "DROP"


def recover(saved, device):
    """6. 主机记录 pending 时先查设备。只有明确未执行才允许重新提交。"""
    if device == "unknown":
        return "HOLD"
    if device == "done":
        return "RESTORE"
    if saved == "pending" and device == "absent":
        return "RETRY"
    return "HOLD"


def choose_manual(records, trusted, revoked, station):
    """7. 先核准来源和单位，再在有效版本中选最近的一份。"""
    valid = []
    for doc in records:
        if doc["id"] not in trusted or doc["id"] in revoked:
            continue
        if doc["station"] == station and doc["unit"] == "cps":
            valid.append(doc)
    if not valid:
        return None
    return max(valid, key=lambda doc: doc["version"])["id"]


def restore(summary, archive, revoked):
    """8. 从原始收据恢复。每份摘要只记录来源 ID，不把上一轮的推断当数据。"""
    result = []
    for key in summary:
        row = archive.get(key)
        if row is None or key in revoked or row["manual"] in revoked:
            return None
        result.append(row)
    return result


def fringe(points):
    """9. 四个归一化差值按相位 0、π/2、π、3π/2 排列。"""
    if len(points) != 4 or any(x is None for x in points):
        return None
    c = (points[0] - points[2]) / 2
    s = (points[3] - points[1]) / 2
    amplitude = math.hypot(c, s)
    if amplitude < 1e-9:
        return None  # 没有可分辨的波纹，相位无从确定。
    return amplitude, math.atan2(s, c)


def policy(history, remaining):
    """10. 只读观察记录，无权读取场景类别或真实参数。"""
    good = []
    for obs in history:
        if obs["status"] == "HALT":
            return "STOP"
        if obs["status"] == "OK":
            good.append(obs["v"])
    if len(good) >= 2:
        # 0.81 - 0.73 在浮点运算中略大于 0.08，留出绝对容差。
        if abs(good[-1] - good[-2]) > 0.08 + 1e-12:
            return "DRIFT"
        return "REPORT"
    if remaining <= 0:
        return "ABSTAIN"
    return "SCAN"


def coincidences(triggers, a_times, b_times, shift):
    """11. 每个预告只看两路各有没有点击。纳秒为整数，窗宽固定为 4 ns。"""
    a_set = set(a_times)
    b_set = set(b_times)
    ha = hb = hab = 0
    for h in triggers:
        a = any(h + 7 + shift + j in a_set for j in range(-2, 2))
        b = any(h + 12 + shift + j in b_set for j in range(-2, 2))
        ha += int(a)
        hb += int(b)
        hab += int(a and b)
    return len(triggers), ha, hb, hab


def g2(counts):
    """12. 此处只做点估计。区间和拒绝结论的检查由独立评分器负责。"""
    h, ha, hb, hab = counts
    if ha == 0 or hb == 0:
        return None
    return h * hab / (ha * hb)
