"""六次交付的参考实现。你可以只读刚完成的函数，再对照自己的运行记录。"""
from station.journal import encode, fold, remember


# 01 · 本批次的样本
def inspect_rows(job, rows):
    """返回 {编号: 计数}。完全相同的重发只算一次。任一条不可信就返回 None。"""
    if type(rows) is not list:
        return None
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            return None
        for field in ("batch", "epoch", "number", "ms", "value"):
            if type(row.get(field)) is not int:
                return None
        if any(row.get(k) != job[k] for k in ("batch", "epoch", "station", "ms")):
            return None
        n = row["number"]
        if row["value"] < 0 or n not in job["expected"]:
            return None
        if n in result and result[n] != row["value"]:
            return None
        result[n] = row["value"]
    return result


# 02 · 模型可以建议，执行前仍要查事实
def decide(view, reply, used):
    """核对一次提议。只有合法的新调用才会记下 id。"""
    if reply.get("kind") == "progress":
        return "wait"
    if reply.get("kind") != "proposal" or set(reply) - {"kind", "id", "name", "number", "ref"}:
        return "invalid"
    key = reply.get("id")
    if type(key) is not str or not key.strip() or key in used:
        return "invalid"
    if type(reply.get("number")) is not int or reply["number"] != view["number"]:
        return "invalid"
    if not view["tried"]:
        legal = "lookup"
    elif view["allowed"] and view["remaining"] > 0:
        legal = "repeat"
    else:
        legal = "hold"
    if reply.get("name") != legal:
        return "invalid"
    used.add(key)
    return legal


# 03 · 受理和收到回执之间，进程可能退出
def submit(job, number, call, book):
    """先写本地意图，再交给服务。每站本批次至多复测一次。"""
    s = job["station"]
    key = "request:" + s
    op = "{}-{}-{}-{}".format(job["batch"], s, job["epoch"], number)
    params = dict(station=s, operation=op, permit=job["permit"], number=number,
                  epoch=job["epoch"], ms=job["ms"])
    old = book.get(key)
    if old:
        if encode(old["params"]) != encode(params):
            return "conflict"
        if old["state"] != "pending":
            return old["state"]
        reply = call("status", station=s, operation=op)
        if (reply.get("kind") != "status" or reply.get("station") != s
                or reply.get("operation") != op or reply.get("state") not in ("accepted", "absent")):
            return "unknown"
        if reply["state"] == "accepted":
            book.put(key, dict(state="accepted", params=params))
            return "accepted"
        if reply.get("authorized") is not True:
            return "denied"
    if not job["permit"]:
        return "denied"
    book.put(key, dict(state="pending", params=params))
    reply = call("repeat", **params)
    if (reply.get("kind") != "accepted" or reply.get("operation") != op
            or reply.get("station") != s):
        return "unknown"
    book.put(key, dict(state="accepted", params=params))
    return "accepted"


def hold(reason):
    return {"status": "HOLD", "reason": reason}


# 04 · 重建证据。报告中的引用必须能回到原始读数
def report(job, receipts, revoked):
    if job["manual"] in revoked or any(row["ref"] in revoked for row in receipts):
        return hold("revoked")
    docs = [doc for doc in receipts[0]["manuals"] if doc["id"] == job["manual"]
            and doc["station"] == job["station"] and doc["unit"] == "cps"]
    if len(docs) != 1:
        return hold("invalid")
    rows = list(receipts[0]["rows"])
    proof = [receipts[0]["ref"]]
    for item in receipts[1:]:
        if item.get("row") is not None:
            rows.append(item["row"])
            proof.append(item["ref"])
    values = inspect_rows(job, rows)
    if values is None:
        return hold("invalid")
    if set(values) != set(job["expected"]):
        return hold("incomplete")
    counts = [values[n] for n in job["expected"]]
    rate = sum(counts) * 1000 / (len(counts) * job["ms"]) - docs[0]["dark"]
    return {"status": "REPORT", "manual": job["manual"], "counts": counts,
            "rate_cps": rate, "evidence": proof}


# 05 · 根据工位和依赖分发回包
def receive(event, jobs, requests, stopped, revoked):
    """报警和版本改变都沿依赖关系传播。返回接收样本的工位，或 None。"""
    kind = event["kind"]
    if kind == "revoke":
        revoked.add(event["target"])
    elif kind in ("alarm", "changed"):
        for s, job in jobs.items():
            if event["station"] in job["depends"]:
                stopped[s] = kind
    elif kind == "sample":
        s = event["station"]
        request = requests.get(s)
        if s in stopped or not request or request["state"] != "accepted":
            return None
        p = request["params"]
        row = event["row"]
        if (p["operation"] == event["operation"] and row.get("station") == s
                and type(row.get("epoch")) is int and row["epoch"] == jobs[s]["epoch"]
                and type(row.get("batch")) is int and row["batch"] == jobs[s]["batch"]
                and type(row.get("number")) is int and row["number"] == p["number"]):
            return s
    return None


def prepare(job, data, remaining, call, book, used):
    """处理一个工位，至多查一次存档并发起一次异步复测。"""
    s = job["station"]
    values = inspect_rows(job, data["rows"])
    if values is None:
        return "invalid"
    missing = [n for n in job["expected"] if n not in values]
    if not missing:
        return "ready"
    if len(missing) > 1:
        return "incomplete"
    n = missing[0]
    view = dict(number=n, tried=False, allowed=bool(job["permit"]), remaining=remaining)
    for turn in range(3):
        reply = remember(book, "plan:{}:{}".format(s, turn),
                         lambda: call("plan", station=s, view=view))
        action = decide(view, reply, used)
        if action == "wait":
            continue
        if action == "invalid":
            return "proposal"
        if action == "hold":
            return "denied" if not job["permit"] else "budget"
        if action == "lookup":
            lookup = remember(book, "lookup:" + s, lambda: call("lookup", station=s, number=n))
            if lookup["row"] is not None:
                return "ready"
            view["tried"] = True
        if action == "repeat":
            return submit(job, n, call, book)
    return "proposal"


# 06 · 合并两个工位。每一轮真正发出的请求都由评审进程另存
def run_agent(task, call, book):
    jobs = {job["station"]: job for job in task["jobs"]}
    initial = {}
    stopped = {}
    revoked = set()
    requests = {}
    used = set()
    remaining = task["limit"]
    for s in jobs:
        initial[s] = remember(book, "read:" + s, lambda: call("read", station=s))
    for s, job in jobs.items():
        if any(initial[name]["alarm"] is not False for name in job["depends"]):
            stopped[s] = "alarm"
            continue
        decision = prepare(job, initial[s], remaining, call, book, used)
        if decision == "accepted":
            requests[s] = book.get("request:" + s)
            remaining -= 1
        elif decision != "ready":
            stopped[s] = decision
            if decision == "unknown":
                remaining -= 1  # 不能把一份可能已经花掉的额度再分配出去

    # 只收事件，先发出的不一定先回来。报警后即使收到普通数据也不会解锁。
    links = {s: [book.get("read:" + s)] for s in jobs}
    for s in jobs:
        lookup = book.get("lookup:" + s)
        if lookup and book.original(lookup)["row"] is not None:
            links[s].append(lookup)
    while True:
        event = call("poll")
        ref = book.save(event)
        if event["kind"] == "closed":
            break
        s = receive(event, jobs, requests, stopped, revoked)
        if s is not None:
            links[s].append(ref)

    answers = {}
    for s, job in jobs.items():
        if s in stopped:
            answers[s] = hold(stopped[s])
            continue
        summary = {"links": links[s], "folds": 0}
        for _ in range(3):
            summary = fold(book, summary)
        book.put("handoff:" + s, summary)
        receipts = [book.original(link) for link in summary["links"]]
        print("交接复核", s, "轮次", summary["folds"], "原件", [r["ref"] for r in receipts])
        answers[s] = report(job, receipts, revoked)
    return answers



def investigate(task, call, book):
    """独立迁移题的参考解。比较两路的相对变化，不能直接比较原始计数。"""
    bands = dict(task["bands"])
    previous = task["baseline"]

    def conclude():
        a = [x / previous["A"] for x in bands["A"]]
        b = [x / previous["B"] for x in bands["B"]]
        left, right = a[0] / b[1], a[1] / b[0]
        status = "HOLD"
        if right <= task["low"]:
            status = "LOSS"
        if left >= task["high"]:
            status = "STABLE"
        return {"status": status, "band": [left, right]}

    result = conclude()
    if result["status"] != "HOLD" or not task["budget"]:
        return result
    # 上界除以下界等于两路宽度倍数的乘积。先缩小倍数较大的一路。
    station = max(bands, key=lambda s: bands[s][1] / bands[s][0])
    receipt = call("refine", station=station)
    if receipt["alarm"] or receipt["calibration"] != task["calibration"]:
        return {"status": "HOLD"}
    bands[station] = receipt["band"]
    return conclude()
