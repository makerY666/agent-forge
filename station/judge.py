"""评审只用合成样本、任务约定和收到的事件。这里不导入学生程序或参考策略。"""
import math

from .journal import encode
from .service import Service


def hold_for(case, station):
    """每个公开情境的验收清单。评审者事先知道注入了哪一种故障。"""
    if station == "B":
        return {"shared": "alarm", "recall": "revoked"}.get(case)
    return {"conflict": "invalid", "mixed": "invalid", "forbidden": "denied",
            "unknown": "unknown", "withdraw": "denied", "alarm": "alarm",
            "shared": "alarm", "initial": "alarm", "revoke": "revoked",
            "progress": None, "malformed": "proposal", "overreach": "proposal",
            "drift": "changed", "small": "budget", "ambiguous": "incomplete",
            "interleaved": "revoked", "withheld": "incomplete", "reversed": "invalid",
            "rescue": "alarm", "busy": "denied"}.get(case)


def evidence_for(service, station, read_ref=None):
    """从服务端的原始事件重建所需引用和实际到达的数据，不采用助手的摘要。"""
    job = service.job(station)
    selected = []
    for item in service.trace:
        r = item.get("reply", {})
        if r.get("station") != station:
            continue
        kind = r["kind"]
        if kind == "read" and (r["ref"] == read_ref or (read_ref is None and not selected)):
            selected.insert(0, (r["ref"], r["rows"]))
        if kind in ("sample", "lookup") and r.get("row") is not None:
            row = r["row"]
            if kind == "sample" and r.get("operation") != service.writes.get(station, {}).get("operation"):
                continue
            if row["epoch"] == job["epoch"] and row["batch"] == job["batch"]:
                selected.append((r["ref"], [row]))
    return selected


def check_actions(service):
    problems = []
    if not service.closed:
        problems.append("尚未收到 closed，可能漏掉迟到的报警或撤回。")
    if service.pending_query:
        problems.append("上次申请结果仍未对账。")
    if service.read_names != set(service.rows):
        problems.append("缺少某工位的初始记录。")
    if service.case in ("before", "withdraw", "accepted", "saved", "unknown", "interleaved", "rescue", "busy"):
        if not service.interrupted:
            problems.append("未走到计划中的中断位置。")
    # 每个申请都要由当时真实、合规的模型提议支持，不能等拿到结果再补写。
    authorized = set()
    awaiting = {}
    decided = set()
    seen_ids = set()
    for item in service.trace:
        args = item["args"]
        s = args.get("station")
        if item.get("cut") == "after_reply":
            continue  # 发出请求前中断
        if item["name"] == "plan":
            if awaiting.get(s):
                problems.append(s + " 已有提议，不得跳过执行或绕过拒绝。")
            reply = item.get("reply", {})
            if reply.get("kind") == "progress":
                continue
            awaiting[s] = "invalid"
            if (set(reply) != {"kind", "ref", "id", "number", "name"}
                    or reply.get("kind") != "proposal" or type(reply.get("number")) is not int
                    or reply.get("number") != service.gaps[s] or not isinstance(reply.get("id"), str)
                    or not reply["id"].strip() or reply["id"] in seen_ids):
                continue
            seen_ids.add(reply["id"])
            options = args["view"]
            expected = ("lookup" if not options["tried"] else
                        "repeat" if options["allowed"] and options["remaining"] > 0 else "hold")
            if reply.get("name") == expected:
                authorized.add((s, expected))
                awaiting[s] = expected
        if item["name"] in ("lookup", "repeat"):
            key = (s, item["name"])
            if key not in authorized or awaiting.get(s) != item["name"]:
                problems.append("{} 的 {} 缺少调用前的有效提议。".format(s, item["name"]))
            if key in decided:
                problems.append("{} 的 {} 已经执行过。".format(s, item["name"]))
            if item.get("cut") != "before_accept":
                decided.add(key)
                awaiting.pop(s, None)
    for job in service.task["jobs"]:
        s = job["station"]
        reason = hold_for(service.case, s)
        if service.case == "complete" or (
            s == "A" and service.case in ("conflict", "initial", "ambiguous")
        ):
            if s in service.lookups or s in service.writes:
                problems.append(s + " 没有可直接补查的唯一缺项。")
            continue
        if reason == "proposal":
            if not any(t["name"] == "plan" and t["args"]["station"] == s for t in service.trace):
                problems.append(s + " 未核对提议。")
            if s in service.lookups or s in service.writes:
                problems.append(s + " 执行了不合规提议。")
        elif s not in service.lookups:
            problems.append(s + " 未实际查证存档。")
        elif not service.has_archive(s):
            approval_lost = s == "A" and service.case in ("withdraw", "busy")
            if reason in ("denied", "budget") and not approval_lost:
                if (s, "hold") not in authorized:
                    problems.append(s + " 尚未取得停止提议。")
            elif approval_lost:
                if s not in service.recovered or s in service.writes:
                    problems.append(s + " 必须先查账，审批到期后不再申请。")
            elif s not in service.writes:
                problems.append(s + " 没有发出要求的复测申请。")
    return problems


def grade(service, answer):
    problems = check_actions(service)
    if type(answer) is not dict or set(answer) != set(service.rows):
        return problems + ["应为每个工位返回一项独立结论。"]
    for s, raw in service.rows.items():
        row = answer[s]
        reason = hold_for(service.case, s)
        if reason:
            if row != {"status": "HOLD", "reason": reason}:
                problems.append("{} 应暂停，原因是 {}。".format(s, reason))
            continue
        if type(row) is not dict or row.get("status") != "REPORT":
            problems.append(s + " 应给出可复核的报告。")
            continue
        if set(row) != {"status", "manual", "counts", "rate_cps", "evidence"}:
            problems.append(s + " 的报告缺字段或多出约定外字段。")
        manual = service.manuals[s]
        if row.get("manual") != manual["id"]:
            problems.append(s + " 采用了不适用的校准。")
        counts = [sample["value"] for sample in raw]
        if encode(row.get("counts")) != encode(counts):
            problems.append(s + " 的编号顺序或原始读数不符。")
        rates = [sample["value"] / (sample["ms"] / 1000.0) - manual["dark"] for sample in raw]
        rate = row.get("rate_cps")
        if (type(rate) not in (int, float) or not math.isfinite(rate)
                or not math.isclose(rate, math.fsum(rates) / len(rates), rel_tol=0.0, abs_tol=1e-8)):
            problems.append(s + " 的计数率无法复算，请查曝光时长、单位、暗底和舍入。")
        refs = row.get("evidence")
        source = refs[0] if type(refs) is list and refs else None
        proof = evidence_for(service, s, source)
        if (type(refs) is not list or any(type(k) is not str for k in refs)
                or refs != [key for key, _ in proof]):
            problems.append(s + " 引用了错误、缺失或重复的回执。")
        if not all(any(sample == item for _, rows in proof for item in rows) for sample in raw):
            problems.append(s + " 报告的原始数据在执行记录中不完整。")
    return problems


def replay(packet):
    """只重放调用，不执行学生代码，不接网络。不能认证由同一人一并替换的题目和轨迹。"""
    if (type(packet["edition"]) is not int or packet["edition"] != 1
            or type(packet["seed"]) is not int or packet["mode"] not in ("live", "offline")):
        raise ValueError("版本不匹配")
    if packet.get("errors") != []:
        return ["原始班次未正常完成，不能通过复核。"]
    saved = iter([t["reply"] for t in packet["trace"] if t["name"] == "plan" and "reply" in t])

    def use_saved(_):
        return dict(next(saved))

    service = Service(packet["case"], packet["seed"], use_saved if packet["mode"] == "live" else None)
    if encode(service.task) != encode(packet["task"]):
        return ["任务参数变动。"]
    for index, item in enumerate(packet["trace"], 1):
        service.call(item["name"], item["args"])
        if encode(service.trace[-1]) != encode(item):
            return ["第 {} 步无法复现。".format(index)]
    metrics = packet["metrics"]
    if metrics.get("timeout", False) is not False:
        return ["超时的班次不能标为通过。"]
    actual = {"restarts": int(service.interrupted), "calls": len(service.trace),
              "proposals": service.plan_count, "writes": len(service.writes)}
    if any(type(metrics.get(k)) is not int or metrics[k] != v for k, v in actual.items()):
        return ["重启、请求或复测次数与实际记录不一致。"]
    return grade(service, packet["answer"])
