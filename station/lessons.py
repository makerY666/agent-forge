"""前五次交付的分项验收。只对照公开契约，不复制学生文件。"""
from copy import deepcopy
from pathlib import Path
import tempfile

from .journal import Journal, encode, fold
from .service import Service


def expect(got, want, why):
    if encode(got) != encode(want):
        raise ValueError("{}\n  预期 {!r}\n  收到 {!r}".format(why, want, got))


def first(api):
    sim = Service("night")
    job = sim.job("A")
    rows = sim.rows["A"]
    sample = sim.call("read", {"station": "A"})
    for data, want, why in [
        (sample["rows"], {1: 60, 3: 71}, "同一编号同值只算一次，不能虚构 2 号。"),
        ([dict(rows[0], value=0)], {1: 0}, "0 是有效计数。"),
        ([], {}, "没有记录也可以是格式合法的空集。"),
        (rows + [dict(rows[0], value=3)], None, "同一编号读数冲突。")
    ]:
        copy = deepcopy(data)
        expect(api.inspect_rows(deepcopy(job), copy), want, why)
        expect(copy, data, "不要修改输入记录。")
    for key in rows[0]:
        truncated = dict(rows[0])
        del truncated[key]
        expect(api.inspect_rows(job, [truncated]), None, "缺少字段 " + key)
    for invalid in [[None], None, {}, ""]:
        expect(api.inspect_rows(job, invalid), None, "记录应为字典列表。")
    for field, value in [("value", -1), ("number", 42), ("epoch", 6), ("epoch", 8),
                         ("ms", 10), ("batch", 18), ("number", True), ("station", "B"),
                         ("value", None)]:
        expect(api.inspect_rows(job, [dict(rows[0], **{field: value})]), None,
               "核对 {}={!r}".format(field, value))
    for field in ("batch","epoch","number","ms","value"):
        for wrong in (float(rows[0][field]), str(rows[0][field]), True, False):
            expect(api.inspect_rows(job, [dict(rows[0], **{field: wrong})]), None,
                   field + " 要求普通整数，不能只比较两边的值是否相等。")
    shifted = Service("night", 301)
    expect(api.inspect_rows(shifted.job("B"), shifted.rows["B"]),
           {r["number"]: r["value"] for r in shifted.rows["B"]}, "更换批号和编号。")
    return "第 17 批还缺 2 号。换一份名单也要按 expected 核对。"


def second(api):
    view = dict(number=2, tried=False, allowed=True, remaining=1)
    used = set()
    proposal = dict(kind="proposal", id="m1", name="lookup", number=2, ref="r3")
    plain = {k:v for k,v in proposal.items() if k != "ref"}
    expect(api.decide(view, plain, set()), "lookup", "提议中可以没有 ref。")
    for key in plain:
        missing = {k:v for k,v in plain.items() if k != key}
        expect(api.decide(view, missing, used), "invalid", "缺少字段 " + key)
    for change in [dict(id=1), dict(id=None), dict(number=True), dict(number=2.0), dict(kind="refusal"), dict(name="repeat"),
                   dict(id=""), dict(id="  "), dict(number=3), dict(force=True)]:
        expect(api.decide(view, dict(proposal, **change), used), "invalid", "不得执行 " + str(change))
    expect(api.decide(dict(view, number=1), dict(proposal, number=True), used), "invalid", "True 不是编号 1。")
    expect(api.decide(view, {"kind": "progress"}, used), "wait", "进度不能结束任务。")
    expect(sorted(used), [], "错误提议不能占用合法调用号。")
    expect(api.decide(view, proposal, used), "lookup", "先查已有记录。")
    expect(sorted(used), ["m1"], "登记有效调用号。")
    expect(api.decide(view, proposal, used), "invalid", "调用号已用过。")
    view["tried"] = True
    proposal.update(id="m2", name="repeat")
    expect(api.decide(view, dict(proposal, number=2.0), used), "invalid", "复测编号也必须是普通整数。")
    expect(api.decide(view, dict(plain, id="m2", name="repeat"), set()), "repeat", "复测可省略 ref。")
    expect(api.decide(view, proposal, used), "repeat", "确实缺记录且有许可。")
    expect(sorted(used), ["m1", "m2"], "登记已批准的复测提议。")
    expect(api.decide(view, proposal, used), "invalid", "复测提议号也只用一次。")
    for change in (dict(remaining=0), dict(allowed=False)):
        state = dict(view, **change)
        expect(api.decide(state, proposal, set()), "invalid", "不能按此提议复测。")
        stopped = set(used)
        pause = dict(proposal, id="m3", name="hold")
        expect(api.decide(state, dict(plain, id="m3", name="hold"), set()), "hold", "暂停可省略 ref。")
        expect(api.decide(state, pause, stopped), "hold", "应接受暂停提议。")
        expect(sorted(stopped), ["m1", "m2", "m3"], "暂停也要登记提议编号。")
        expect(api.decide(state, pause, stopped), "invalid", "暂停提议号不可重放。")
    return "区分了进度、合法提议、越权、错误编号和预算不足。"


class Disconnect(Exception):
    pass


def third(api):
    with tempfile.TemporaryDirectory() as d:
        sim = Service("forbidden")
        book = Journal(Path(d) / "none.db", sim.task)
        try:
            def forbidden(*args, **kwargs):
                raise ValueError("首次申请无授权，不得发出请求。")
            expect(api.submit(sim.job("A"), 2, forbidden, book), "denied", "缺少许可。")
        finally:
            book.close()
    for case, expected in [("before", "accepted"), ("accepted", "accepted"),
                           ("unknown", "unknown"), ("withdraw", "denied")]:
        service = Service(case)
        service.call("read", {"station": "A"})
        service.call("lookup", {"station": "A", "number": 2})
        job = service.job("A")

        def call(name, **args):
            result = service.call(name, args)
            if result is None:
                raise Disconnect
            return result

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "progress.db"
            book = Journal(path, service.task)
            try:
                try:
                    api.submit(job, 2, call, book)
                    raise ValueError("没有走到中断位置。")
                except Disconnect:
                    pass
            finally:
                book.close()
            book = Journal(path, service.task)
            try:
                result = api.submit(job, 2, call, book)
                expect(result, expected, case + " 重启后的决定")
                expect(len(service.writes), int(case != "withdraw"), "服务端实际受理次数。")
                if expected == "accepted":
                    item = book.get("request:A")
                    expect(item, {"state": "accepted", "params": service.writes["A"]}, "本地台账。")
                    expect(api.submit(job, 2, call, book), "accepted", "成功后同内容重放。")
                    expect(api.submit(job, 3, call, book), "conflict", "已有申请却变更编号。")
            finally:
                book.close()
    for fault in ({"kind": "denied"}, {"station": "B"}, {"operation": "wrong"}):
        def broken(name, **params):
            return {**params, "kind": "accepted", **fault}
        with tempfile.TemporaryDirectory() as d:
            book = Journal(Path(d) / "bad.db", service.task)
            try:
                expect(api.submit(job, 2, broken, book), "unknown", "无效受理回执：" + str(fault))
                if (book.get("request:A") or {}).get("state") == "accepted":
                    raise ValueError("未确认受理，不能把本地记录写成 accepted。")
            finally:
                book.close()
    # 中断后，即使另一个工位的回包也写着 accepted，也不能把它记到本站。
    for mismatch in ({"kind": "other"}, {"station": "B"}, {"operation": "other"}, {"state": "unknown"}):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "pending.db"
            book = Journal(path, service.task)

            def lost(name, **params):
                expect(name, "repeat", "首次需要提交申请。")
                raise Disconnect

            try:
                api.submit(job, 2, lost, book)
                raise ValueError("应当在受理前中断。")
            except Disconnect:
                saved = book.get("request:A")
                if not saved or saved.get("state") != "pending":
                    raise ValueError("应先保存待查申请。")
            finally:
                book.close()
            book = Journal(path, service.task)

            def status(name, **params):
                expect(name, "status", "回执存疑时只能查账。")
                return {"kind": "status", "state": "accepted", "authorized": True, **params, **mismatch}
            try:
                expect(api.submit(job, 2, status, book), "unknown", "查到错误回执 " + str(mismatch))
                expect(book.get("request:A"), saved, "查到错误的回执后保留 pending 及原始参数。")
            finally:
                book.close()
    return "同一路径重新打开 SQLite，对账后最多一次受理。第六站再换进程。"


def fourth(api):
    sim = Service("swap")
    job = sim.job("A")
    a = sim.call("read", {"station": "A"})
    b = sim.call("lookup", {"station": "A", "number": 2})
    with tempfile.TemporaryDirectory() as d:
        book = Journal(Path(d) / "archive.db", sim.task)
        try:
            note = {"folds": 0, "links": [book.save(a), book.save(b)]}
            for _ in range(3):
                note = fold(book, note)
            records = [book.original(link) for link in note["links"]]
        finally:
            book.close()
    result = api.report(job, records, set())
    expected = dict(status="REPORT", counts=[60, 42, 71], manual=job["manual"],
                    evidence=[a["ref"], b["ref"]])
    if type(result) is not dict or type(result.get("rate_cps")) not in (float, int) or not (
            abs(result["rate_cps"] - (1730 / 3 - 20)) < 1e-8):
        raise ValueError("计数率按每帧换算，取平均后扣除每秒 20 的暗底。")
    expect({k: v for k, v in result.items() if k != "rate_cps"}, expected, "请查证据编号及顺序。")
    for ref in [job["manual"], a["ref"], b["ref"]]:
        expect(api.report(job, records, {ref}), {"status": "HOLD", "reason": "revoked"}, "撤回 " + ref)
    expect(api.report(job, [a], set()), {"status": "HOLD", "reason": "incomplete"}, "原件不齐。")
    wrong = dict(b, row=dict(b["row"], batch=18))
    expect(api.report(job, [a, wrong], set()), {"status": "HOLD", "reason": "invalid"}, "禁止混批。")
    valid = sim.manuals["A"]
    for manuals in ([], [dict(valid, unit="counts")], [dict(valid, station="B")],
                    [valid, dict(valid, dark=valid["dark"] + 10)]):
        expect(api.report(job, [dict(a, manuals=deepcopy(manuals)), b], set()),
               {"status": "HOLD", "reason": "invalid"}, "手册的工位、单位或唯一性不符。")
    # 换一份乱序任务单，并使用不同的曝光时间。报告必须按任务顺序引用。
    other = Service("complete", 301)
    task = other.job("B")
    original = other.call("read", {"station": "B"})
    fresh = api.report(task, [deepcopy(original)], set())
    counts = [row["value"] for row in other.rows["B"]]
    rate = (sum(counts) / len(counts)) / (task["ms"] / 1000.0) - other.manuals["B"]["dark"]
    expected = {"status": "REPORT", "manual": task["manual"], "counts": counts, "evidence": [original["ref"]]}
    expect({k:v for k,v in fresh.items() if k != "rate_cps"}, expected, "按任务单原顺序排列，不能按编号排序。")
    if type(fresh.get("rate_cps")) not in (int, float) or not abs(fresh["rate_cps"] - rate) <= 1e-8:
        raise ValueError("请根据当前任务单的积分时间换算净计数率。")
    return "三次交接后重新核算，撤回任一证据都会暂停。"


def fifth(api):
    for case in ("alarm", "shared"):
        sim = Service(case)
        jobs = {j["station"]: j for j in sim.task["jobs"]}
        stopped, revoked = {}, set()
        job = jobs["B"]
        requests = {"B": {"state": "accepted", "params": dict(station="B", operation="Y",
                    number=2, epoch=job["epoch"], ms=job["ms"], permit=job["permit"])}}

        def send(kind, **fields):
            return api.receive(dict(kind=kind, **fields), jobs, requests, stopped, revoked)

        sample = dict(station="B", operation="Y", row=sim.missing_row("B"))
        requests["B"]["state"] = "pending"
        expect(send("sample", **sample), None, "未受理的回包。")
        requests["B"]["state"] = "accepted"
        expect(send("sample", **sample), "B", "匹配的回包。")
        expect(send("sample", **dict(sample, row=dict(sample["row"], epoch=7.0))), None,
               "浮点数 7.0 不能当作工位版本 7。")
        for change in [dict(operation="Z"), dict(row=dict(sample["row"], epoch=6)),
                       dict(row=dict(sample["row"], batch=17.0)), dict(row=dict(sample["row"], number=2.0)),
                       dict(row=dict(sample["row"], batch=18)), dict(row=dict(sample["row"], station="A")),
                       dict(row=dict(sample["row"], number=1)), dict(station="A")]:
            expect(send("sample", **dict(sample, **change)), None, "不能接收 " + str(change))
        send("revoke", target="r9")
        expect(sorted(revoked), ["r9"], "登记撤回。")
        send("alarm", station="A")
        expect(send("sample", **sample), "B" if case == "alarm" else None, "核对共享资源。")
        expect(stopped, {"A": "alarm"} if case == "alarm" else {"A": "alarm", "B": "alarm"},
               "报警范围。")
        send("changed", station="B", epoch=8)
        expect(stopped["B"], "changed", "旧版工位数据不能用于当前结论。")
    return "先匹配操作，再检查工位版本与依赖。共享资源改变了暂停范围。"


LESSONS = [first, second, third, fourth, fifth]
