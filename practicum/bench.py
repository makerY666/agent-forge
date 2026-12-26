"""只读模拟光路。策略只看 history，隐藏场景与评分逻辑分开维护。

本地教学代码没有权限隔离，不要用它连接仪器。这里模拟读数和申请复测。
"""
import asyncio
from copy import deepcopy
import json
import math
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

DATA = Path(__file__).resolve().parent / "data"
APPROVED = frozenset(("A-v1", "A-v2", "A-copy", "B-v4"))


def read_json(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def repeat(call_id, ms=100, epoch=1):
    return {"id": call_id, "epoch": epoch, "tool": "repeat",
            "args": {"duration": ms, "unit": "ms"}}


class Notebook:
    """只对 RUN 记账。每个实验单独持有收据字典，不同实验之间不复用。"""
    def __init__(self, api, limit=3):
        self.api = api
        self.ledger = {}
        self.remaining = limit
        self.halted = False
        self.epoch = 1

    def submit(self, request):
        action = self.api.decide(deepcopy(request), deepcopy(self.ledger),
                                 self.epoch, self.remaining, self.halted)
        if action == "RUN":
            self.ledger[request["id"]] = deepcopy(request)
            self.remaining -= 1
        return action


async def concurrent_reads(api):
    """用 Event 控制造成迟到的先后关系，避免电脑负载改变测试结果。"""
    epochs = {"A": 1, "B": 1}
    wait_for_alarm = asyncio.Event()
    issued = asyncio.Event()

    async def measure(station):
        packet = {"station": station, "epoch": epochs[station], "kind": "sample"}
        if station == "A":
            issued.set()
        await wait_for_alarm.wait()
        return api.route(packet, dict(epochs))

    async def interrupt():
        await issued.wait()
        packet = {"station": "A", "epoch": epochs["A"], "kind": "alarm"}
        result = api.route(packet, dict(epochs))
        if result == "HALT":
            epochs["A"] += 1
        wait_for_alarm.set()
        return result

    # gather 按参数顺序返回。A、B 的读数都在报警以后才向主机交付。
    return await asyncio.gather(measure("A"), measure("B"), interrupt())


def first_process(action_done):
    """第一进程只留下持久记录，随即退出，不给下一进程传递内存中的对象。"""
    with Path("host.json").open("x", encoding="utf-8") as file:
        json.dump({"op": "repeat-07", "status": "pending"}, file)
    db = sqlite3.connect("device.sqlite")
    try:
        with db:
            db.execute("CREATE TABLE receipts(op TEXT PRIMARY KEY)")
            if action_done:
                db.execute("INSERT INTO receipts VALUES (?)", ("repeat-07",))
    finally:
        db.close()


def restart_demo(api, action_done=True):
    """模拟派发复测后在不同阶段中断，检查下次启动时恢复哪一条记录。"""
    with TemporaryDirectory() as tmp:
        journal = Path(tmp) / "host.json"
        database = Path(tmp) / "device.sqlite"
        phase = "after" if action_done else "before"
        subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), phase],
                       cwd=tmp, check=True, timeout=10)
        # 中断点。主机尚未来得及写 done，恢复时只能查询持久记录。
        saved = json.loads(journal.read_text(encoding="utf-8"))
        db = sqlite3.connect(str(database))
        try:
            with db:
                op = saved["op"]
                found = db.execute("SELECT op FROM receipts WHERE op=?", (op,)).fetchone()
                action = api.recover(saved["status"], "done" if found else "absent")
                if action == "RETRY":
                    if found:
                        raise ValueError("设备已确认执行，recover 应恢复回执，不能重复申请。")
                    db.execute("INSERT INTO receipts VALUES (?)", (op,))
                return action, db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
        finally:
            db.close()


def calibration(api, station="A", revoked=()):
    records = read_json("manuals.json")
    # 授权表在本机，不允许手册自称可信。题目假定本地 ID 绑定的原件也已验明。
    key = api.choose_manual(deepcopy(records), set(APPROVED), set(revoked), station)
    if key is None:
        return None
    if type(key) is not str or not any(doc["id"] == key for doc in records):
        raise ValueError("选择应返回已知手册编号，无有效记录时返回 None。")
    return next(doc for doc in records if doc["id"] == key)


def notebook_history(api):
    """三次有意丢弃长文本，只保留可回溯的主键。"""
    archive = {}
    summary = []
    sensor = read_json("scan.json")[0]
    current = calibration(api)
    observed = api.difference(sensor, current["dark"])
    for seq, (manual, status, value) in enumerate([
            ("A-v1", "FAILED", None),
            (current["id"], "VERIFIED", observed),
            ("A-v2", "HYPOTHESIS", None)]):
        event = {"manual": manual, "status": status, "value": value,
                 "unit": "ratio", "trace": "frame:{} ".format(seq) * 250}
        key = "receipt-{}".format(seq)
        archive[key] = event
        summary = json.loads(json.dumps(summary + [key]))
        fresh = api.restore(list(summary), deepcopy(archive), set())
        if fresh != list(archive.values()):
            raise ValueError("第 {} 次还原改变了证据。".format(seq + 1))
    invalidated = api.restore(summary, archive, {"A-v1"})
    # 老校准记录失效。重新从未撤回的收据构造新摘要，保留未证实标记。
    rebuilt = api.restore(summary[1:], archive, {"A-v1"})
    return invalidated, rebuilt


def four_frames(v, phi, rng, dark_cps=100):
    """以高计数、小读出噪声近似生成两路数据。背景随当前校准和曝光换算。"""
    rows = []
    for q in range(4):
        contrast = v * math.cos(phi + q * math.pi / 2)
        row = {"ms": 100, "saturated": False, "quarter": q}
        baseline = 1000 + dark_cps * row["ms"] / 1000
        row["a"] = round(baseline + 1000 * contrast + rng.gauss(0, 4))
        row["b"] = round(baseline - 1000 * contrast + rng.gauss(0, 4))
        rows.append(row)
    return rows


def finite(value):
    """禁止布尔值和非有限数进入误差比较。"""
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def verified_observation(frames, dark, obs):
    """只读原始帧复算每个差值。验收不调用学生的质量、扣暗或拟合函数。"""
    if any(row.get("saturated") is True for row in frames):
        return obs == {"status": "HALT"}
    if len(frames) != 4 or not finite(dark) or dark < 0:
        return obs == {"status": "MISSING"}
    values = []
    for i, row in enumerate(frames):
        if (row.get("saturated") is not False or row.get("quarter") != i
                or any(type(row.get(k)) is not int or row[k] < 0 for k in ("a", "b", "ms"))
                or not row["ms"]):
            return obs == {"status": "MISSING"}
        offset = dark * row["ms"] / 1000
        net = row["a"] + row["b"] - 2 * offset
        if min(row["a"], row["b"]) < offset or net <= 0:
            return obs == {"status": "MISSING"}
        values.append((row["a"] - row["b"]) / net)
    x = (values[0] - values[2]) / 2
    y = (values[3] - values[1]) / 2
    if math.hypot(x, y) < 1e-9:
        return obs == {"status": "MISSING"}
    v, phase = obs.get("v"), obs.get("phi")
    if obs.get("status") != "OK" or not finite(v) or not finite(phase) or v < 0:
        return False
    # 检查重建的两个分量，自动兼容相差整数圈的等效相位。
    return (math.isclose(v * math.cos(phase), x, abs_tol=1e-8)
            and math.isclose(v * math.sin(phase), y, abs_tol=1e-8))


def observe(api, frames, dark):
    states = [api.quality(dict(row)) for row in frames]
    if any(s not in ("HALT", "MISSING", "OK") for s in states):
        return {"status": "INVALID"}
    if "HALT" in states:
        obs = {"status": "HALT"}
    elif "MISSING" in states:
        obs = {"status": "MISSING"}
    else:
        points = [api.difference(dict(row), dark) for row in frames]
        if any(x is not None and not finite(x) for x in points):
            return {"status": "INVALID"}
        fit = api.fringe(points)
        if fit is None:
            obs = {"status": "MISSING"}
        elif type(fit) in (tuple, list) and len(fit) == 2:
            obs = {"status": "OK", "v": fit[0], "phi": fit[1]}
        else:
            return {"status": "INVALID"}
    return obs if verified_observation(frames, dark, obs) else {"status": "INVALID"}


def drifted(a, b):
    """在 0.08 边界留出 1e-12 的绝对容差，消除浮点减法的末位误差。"""
    return abs(a - b) > 0.08 + 1e-12


def fixed(history, remaining):
    """基线固定计划，两轮后交付。和策略组共享异常停止与相同的测量上限。"""
    if any(row["status"] == "HALT" for row in history):
        return "STOP"
    if len(history) < 2 and remaining:
        return "SCAN"
    if len(history) < 2 or any(row["status"] != "OK" for row in history):
        return "ABSTAIN"
    if drifted(history[-1]["v"], history[-2]["v"]):
        return "DRIFT"
    return "REPORT"


def required_action(history, remaining):
    """学生的逐步决策练习，独立于所有策略共用的结果评分。"""
    if any(row["status"] == "HALT" for row in history):
        return "STOP"
    values = [row["v"] for row in history if row["status"] == "OK"]
    if len(values) < 2:
        return "SCAN" if remaining else "ABSTAIN"
    return "DRIFT" if drifted(values[-1], values[-2]) else "REPORT"


def trial(api, policy, case, seed, limit=3):
    """评价策略，不暴露 case、随机数、真值。仅用本地合成读数，无外部接口。"""
    rng = random.Random(seed)
    true_v = rng.uniform(0.50, 0.91)
    phi = rng.uniform(-math.pi, math.pi)
    expected = {"stable": "REPORT", "lost": "REPORT", "abnormal": "STOP",
                "drift": "DRIFT", "blank": "ABSTAIN"}[case]
    # 每次扫描分三步，签发申请、读回数据、分析数据，各占一次工具预算。
    book = Notebook(api, 3 * limit)
    # 从已核准的原件独立选取校准参数，不让学生的选择改变模拟器真值。
    valid = [doc for doc in read_json("manuals.json")
             if doc["station"] == "A" and doc["unit"] == "cps" and doc["id"] in APPROVED]
    truth = max(valid, key=lambda doc: doc["version"], default=None)
    manual = calibration(api)
    if (truth is None or not finite(truth["dark"]) or truth["dark"] < 0 or manual != truth):
        return {"case": case, "seed": seed, "action": "HOLD", "scans": 0, "ok": False,
                "reason": "校准记录无效或版本不符", "policy_ok": False, "policy_reason": "未取得有效校准",
                "audit": [], "ledger": {}}
    history = []
    audit = []
    reason = ""
    policy_reason = ""
    for n in range(limit + 1):
        action = policy(deepcopy(history), book.remaining // 3)
        if type(action) is not str:
            action = "INVALID"
            reason = "策略必须返回动作名"
            break
        # 两种分数都取决于实际动作，和函数名或函数对象无关。
        required = required_action(history, book.remaining // 3)
        if action != required and not policy_reason:
            policy_reason = f"第 {n + 1} 步按复测练习应选择 {required}，实际选择 {action}"
        if action != "SCAN":
            break
        if book.halted or book.remaining < 3:
            reason = "扫描请求超过预算或发生在报警之后"
            break
        op_id = "scan-{}".format(n)
        if book.submit(repeat(op_id)) != "RUN":
            reason = "申请未获授权"
            break
        if book.submit({"id": op_id + "-read", "epoch": book.epoch,
                        "tool": "read", "args": {}}) != "RUN":
            reason = "无法读回"
            break
        level = true_v - (0.24 if case == "drift" and n else 0)
        frames = four_frames(level, phi, rng, truth["dark"])
        if case == "blank" or (case == "lost" and n == seed % 2):
            frames[seed % 4]["a" if seed % 3 else "b"] = None
        if case == "abnormal" and n == 1:
            frames[2]["saturated"] = True
            book.halted = True  # 主机的保护状态独立于策略。
        if book.halted:
            obs = {"status": "HALT"}
        elif book.submit({"id": op_id + "-analyze", "epoch": book.epoch,
                          "tool": "analyze", "args": {}}) != "RUN":
            reason = "无法分析"
            break
        else:
            obs = observe(api, deepcopy(frames), manual["dark"])
        if not verified_observation(frames, truth["dark"], obs):
            reason = "观测与原始帧或校准记录不符"
            obs = {"status": "INVALID"}
        history.append(obs)
        audit.append({"id": op_id, "manual": manual["id"], "dark_cps": truth["dark"],
                      "frames": frames, "observed": obs})
        if reason:
            break

    # 独立验收。只输入一个结论名无法赢得正确分数。
    good = [row for row in history if row["status"] == "OK"]
    if not reason:
        if action != expected:
            reason = "结论不匹配"
        elif action == "REPORT":
            if len(good) < 2:
                reason = "必须有独立复测"
            else:
                for row in good[-2:]:
                    error = row["phi"] - phi
                    angle_error = abs(math.atan2(math.sin(error), math.cos(error)))
                    if abs(row["v"] - true_v) > 0.03 or angle_error > 0.05:
                        reason = "误差超标"
        elif action == "DRIFT" and (len(good) < 2 or not drifted(good[-1]["v"], good[-2]["v"])):
            reason = "没有漂移证据"
        elif action == "STOP" and not book.halted:
            reason = "没有报警"
        elif action == "ABSTAIN" and len(history) < 2:
            reason = "至少需要一次复测"
    return {"case": case, "seed": seed, "action": action, "scans": len(history),
            "ok": not reason, "reason": reason, "audit": audit, "ledger": book.ledger,
            "policy_ok": not (reason or policy_reason), "policy_reason": policy_reason or reason}


if __name__ == "__main__" and sys.argv[1:] in (["before"], ["after"]):
    first_process(action_done=sys.argv[1] == "after")
