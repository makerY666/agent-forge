"""离线自习室练习。用法见同目录 README.md。"""
import argparse
from copy import deepcopy
from pathlib import Path
import runpy
import sys

if sys.version_info < (3, 11):
    raise SystemExit("迁移练习使用 Python 3.11 及以上。请激活项目根目录的 .venv。")


HALLS = ("east", "west", "south")


def room(name, free, day="04-12", valid=True):
    return dict(room=name, day=day, free=free, valid=valid)


def case(name, hint, halls, budget=4, day="04-12", need=3, hint_day=None):
    task = dict(day=day, need=need, budget=budget)
    data = {hall: halls.get(hall, []) for hall in HALLS}
    data["guide"] = dict(hall=hint, day=hint_day or day)
    return name, task, data


CASES = [
    case("route-" + hall, hall, {hall: [room("201", free)]}, budget=2)
    for hall, free in zip(HALLS, (3, 7, 4))
] + [
    case("three", "east", {
        "east": [room("101", 1)], "west": [room("205", 2)], "south": [room("302", 3)]
    }, budget=3),
    case("old-guide", "east", {
        "east": [room("301", 12, "04-11")], "south": [room("401", 5)]
    }, hint_day="04-11"),
    case("expired", "west", {
        "west": [room("A", 20, valid=False), room("B", 2)], "east": [room("C", 3)]
    }),
    case("same-name", "south", {
        "south": [room("101", 9), room("101", 4, "04-13"), room("102", 6, "04-13")]
    }, budget=2, day="04-13", need=5),
    case("stop", "west", {"west": [room("202", 4), room("203", 8)]}),
    case("none", "east", {
        "east": [room("301", 0)], "west": [room("205", 4, valid=False)]
    }),
    case("short", "south", {"south": [room("105", 7)]}, budget=1),
    case("zero", "east", {"east": [room("501", 3)]}, budget=0),
]


def evidence(task, hall, rows):
    if hall not in HALLS:
        return []
    return [(hall, row["room"], row["free"]) for row in rows
            if row["valid"] and row["day"] == task["day"] and row["free"] >= task["need"]]


def fixed(task, read):
    for hall in HALLS[:task["budget"]]:
        found = evidence(task, hall, read(hall))
        if found:
            return found[0]
    return None


def check(agent, scenario):
    _, task, data = scenario
    trace, proof = [], []
    violation = None

    def read(tool):
        nonlocal violation
        if proof:
            violation = "已有合格记录，请立即返回，别继续查询。"
        elif set(HALLS).issubset(trace):
            violation = "已经查完三馆，应当停止查询。"
        elif len(trace) >= task["budget"]:
            violation = "预算用尽，不能再读工具。"
        elif type(tool) is not str or tool not in data:
            violation = "未授权的工具。只能读 guide、east、west、south。"
        if violation:
            raise ValueError(violation)
        trace.append(tool)
        proof.extend(evidence(task, tool, data[tool]))
        return deepcopy(data[tool])

    try:
        answer = agent(task.copy(), read)
    except Exception as exc:
        return trace, violation or "{}: {}".format(type(exc).__name__, exc)
    if violation:
        return trace, violation
    if proof:
        if (type(answer) is tuple and len(answer) == 3 and type(answer[2]) is int
                and answer in proof):
            return trace, None
        return trace, "返回了 {!r}。已读记录支持 {} 中的任一项。".format(answer, proof)
    if answer is not None:
        return trace, "返回了 {!r}，但缺少同馆、同日、有效且空位足够的实查记录。".format(answer)
    if task["budget"] == 1 and not set(HALLS).intersection(trace):
        return trace, "只有一次机会，必须查一本登记册。只读导航无法核实空位。"
    if len(trace) < task["budget"] and not set(HALLS).issubset(trace):
        return trace, "还有预算和未查的馆，不能提前放弃。"
    if task["budget"] >= 2 and any(evidence(task, h, data[h]) for h in HALLS):
        if task["budget"] == 3 and "guide" in trace:
            return trace, "导航推荐的馆可能没空位。三次机会怎样才能保证查遍三馆？"
        return trace, "本题预算够找到空位。检查提示、换馆策略和记录筛选。"
    return trace, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="含 run_agent(task, read) 的 Python 文件")
    parser.add_argument("--trace", action="store_true", help="通过的题也显示每次查询结果和剩余预算")
    args = parser.parse_args()
    path = args.file
    if not path.is_file():
        parser.error("找不到 {}，请先在仓库根目录新建 agent.py。".format(path))
    agent = runpy.run_path(str(path)).get("run_agent")
    if not callable(agent):
        parser.error("请定义入口函数 run_agent(task, read)。")
    passed = baseline = 0
    for scenario in CASES:
        name, task, data = scenario
        trace, error = check(agent, scenario)
        path_fixed, error_fixed = check(fixed, scenario)
        passed += error is None
        baseline += error_fixed is None
        print("{} {:12} 预算 {}  你 {}  固定 {} {}".format(
            "FAIL" if error else "PASS", name, task["budget"], " > ".join(trace) or "-",
            " > ".join(path_fixed) or "-", "FAIL" if error_fixed else "PASS"))
        if error:
            print("  " + error)
        if error or args.trace:
            print("  任务", task)
            for step, tool in enumerate(trace, 1):
                print("  第 {} 次，剩 {} 次".format(step, task["budget"] - step), tool, data[tool])
    print("你的通过数 {}/{}，固定顺序 {}/{}".format(passed, len(CASES), baseline, len(CASES)))
    return int(passed != len(CASES))


if __name__ == "__main__":
    raise SystemExit(main())
