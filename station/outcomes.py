"""交付后复核。课堂成本单位不代表模型费用，也不等于真实实验时间。"""
from copy import deepcopy


def totals(runs):
    """一次请求记 1 点，模型决策加 2 点，实际受理复测加 9 点。失败也计成本。"""
    passed = reports = holds = cost = uncertain = timeouts = 0
    for run in runs:
        m = run["metrics"]
        cost += m["calls"] + 2 * m["proposals"] + 9 * m["writes"]
        timeouts += int(m["timeout"])
        if not run["errors"]:
            passed += 1
        if not isinstance(run["answer"], dict):
            continue
        for row in run["answer"].values():
            if not isinstance(row, dict):
                continue
            if run["errors"]:
                uncertain += int(row.get("status") == "REPORT")
            else:
                reports += int(row.get("status") == "REPORT")
                holds += int(row.get("status") == "HOLD")
    return {"cases": len(runs), "passed": passed, "reports": reports, "holds": holds,
            "reports_in_failed_cases": uncertain, "points": cost, "timeouts": timeouts}


def amendment(runs, value, fingerprint):
    """用班次名限定编号含义。同一个 r1 可能在另一个班次中指向完全不同的记录。"""
    case, _, target = value.partition(":")
    matched = [run for run in runs if run["case"] == case]
    if len(matched) != 1 or not target:
        raise ValueError("请输入唯一班次与证据号，例如 night:r1。")
    previous = matched[0]["answer"]
    updated = deepcopy(previous)
    affected = []
    for station, item in previous.items():
        if (item["status"] == "REPORT" and
                (item["manual"] == target or target in item["evidence"])):
            affected.append(station)
            updated[station] = {"status": "HOLD", "reason": "revoked"}
    if not affected:
        raise ValueError("这一班次没有报告引用该编号。请核对 manual 和 evidence。")
    return {"original": fingerprint, "case": case, "withdrawn": target,
            "affected": affected, "before": previous, "after": updated}



def notice_path(packet, fingerprint):
    """同一个交付目录按原包指纹记录撤回，改文件名不会改变判断。"""
    return packet.resolve().with_name("withdrawal-" + fingerprint + ".json")


def check_withdrawal(packet, fingerprint):
    path = notice_path(packet, fingerprint)
    if path.exists():
        raise ValueError(f"此原包已有撤回记录 {path.name}，请保留原件并重新验收受影响的结论。")
