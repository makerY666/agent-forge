"""在仓库根目录运行 python practicum/run.py --help 选任务。仅执行离线模拟。"""
import argparse
import asyncio
import importlib
import json
import math
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

if sys.version_info < (3, 11):
    raise SystemExit("编程练习使用 Python 3.11 及以上。请激活项目根目录的 .venv。")

import bench
import photons
import reference

FUNCTIONS = (
    "quality", "difference", "permitted", "decide", "route", "recover",
    "choose_manual", "restore", "fringe", "policy", "coincidences", "g2"
)
AGENT_TASKS = (1, 3, 4, 5, 6, 7, 8, 10)
TITLES = (
    "读懂双路计数", "扣除暗计数", "限制工具输入", "识别重放和过期请求",
    "丢弃迟到回包", "重启后对账", "选择有效手册", "三次压缩与撤回",
    "反演四点扫描", "根据证据复测", "从时间标签数符合", "给关联估计加误差条"
)


def check(actual, expected, label):
    if type(actual) is not type(expected) or actual != expected:
        raise ValueError("{} 应得到 {!r}，实际为 {!r}".format(label, expected, actual))


def near(actual, expected, label):
    if type(actual) not in (float, int) or not math.isclose(actual, expected, abs_tol=1e-8):
        raise ValueError("{} 应接近 {:.7g}，实际为 {!r}".format(label, expected, actual))


def run_task(api, task, seed):
    rows = bench.read_json("scan.json")
    first = rows[0]
    if task == 1:
        for frame, result in [
            (first, "OK"), (dict(first, a=0), "OK"), (dict(first, a=None), "MISSING"),
            (dict(first, b=0), "OK"), (dict(first, a=0, b=0), "OK"),
            (dict(first, saturated=0), "MISSING"), (dict(first, saturated="false"), "MISSING"),
            (dict(first, saturated=None), "MISSING"), ({"saturated": True}, "HALT"),
            (dict(first, ms=-1), "MISSING"), (dict(first, ms=True), "MISSING"),
            (dict(first, ms=100.0), "MISSING"), (dict(first, a=-1), "MISSING"),
            (dict(first, a=1.5), "MISSING"), (dict(first, b=True), "MISSING"),
            (dict(first, b=None), "MISSING"), (dict(first, a="1"), "MISSING"),
            (dict(first, b=-1), "MISSING"), (dict(first, a=True), "MISSING"),
            (dict(first, ms=0), "MISSING"), (dict(first, ms=0, saturated=True), "HALT"),
            ({"a": 1, "b": 2, "ms": 10}, "MISSING"), (dict(first, b=0.3), "MISSING"),
        ]:
            check(api.quality(frame), result, str(frame))
        for field in ("a", "b", "ms", "saturated"):
            incomplete = dict(first)
            del incomplete[field]
            check(api.quality(incomplete), "MISSING", "缺少字段 " + field)
        return {"first": first, "status": api.quality(first)}
    if task == 2:
        near(api.difference(first, 100), 0.8, "100 ms")
        near(api.difference(first, 20), 80/116, "改用 20 cps，100 ms 每路各扣 2")
        near(api.difference(first, 0), 80/120, "背景为 0")
        near(api.difference(dict(first, a=10), 100), -1.0, "A 净计数为 0，B 为正")
        near(api.difference(dict(first, b=10), 100), 1.0, "B 净计数为 0，A 为正")
        near(api.difference(dict(first, ms=50), 100), 80/110, "50 ms")
        near(api.difference(rows[2], 100), -0.8, "暗端口")
        for bad in [dict(first, a=5), dict(first, b=5), dict(first, saturated=True), dict(first, a=10, b=10)]:
            check(api.difference(bad, 100), None, repr(bad))
        for bad_cps in [float("nan"), float("inf"), -1, True, None, "100"]:
            check(api.difference(first, bad_cps), None, "暗计数率")
        return {"normalized": [api.difference(row, 100) for row in rows]}
    if task == 3:
        for tool, args, expected in [
            ("read", {}, True), ("read", {"channel": 3}, False),
            ("analyze", {}, True), ("write", {}, False),
            ("repeat", {"duration": 1, "unit": "ms"}, True),
            ("repeat", {"duration": 500, "unit": "ms"}, True),
            ("repeat", {"duration": 500, "unit": "s"}, False),
            ("repeat", {"duration": 1, "unit": "ms", "extra": 1}, False),
            ("repeat", {"duration": 0, "unit": "ms"}, False),
            ("repeat", {"duration": 501, "unit": "ms"}, False),
            ("repeat", {"duration": True, "unit": "ms"}, False),
            ("repeat", {"duration": 12.0, "unit": "ms"}, False),
            ("repeat", {"duration": "10", "unit": "ms"}, False),
            ("repeat", {"duration": 10}, False), ("repeat", {"unit":"ms"}, False),
            ("repeat", {"duration": 114, "unit": "ms"}, True),
            ("repeat", None, False), ("read", [], False),
        ]:
            check(api.permitted(tool, args), expected, "{}({})".format(tool, args))
        return {"allowed": ["read", "analyze", "repeat"], "duration_ms": [1, 500]}
    if task == 4:
        for request, current in [
            (bench.repeat("X", epoch=True), 1), (bench.repeat("X", epoch=1.0), 1),
            (bench.repeat("X", epoch=-1), -1), (bench.repeat("X"), True),
            (bench.repeat(" "), 1), (dict(bench.repeat("X"), extra=0), 1), ({}, 1)
        ]:
            check(api.decide(request, {}, current, 1, False), "DENY",
                  "先核对版本类型、编号和字段。申请 {!r}，当前版本 {!r}".format(request, current))
        book = bench.Notebook(api, 1)
        actions = [book.submit(bench.repeat("X")), book.submit(bench.repeat("X")),
                   book.submit(bench.repeat("X", 20)), book.submit(bench.repeat("Y")),
                   book.submit(bench.repeat("Y", 0)), book.submit(bench.repeat("X", epoch=0))]
        book.halted = True
        actions.append(book.submit(bench.repeat("X")))
        check(actions, ["RUN", "REPLAY", "CONFLICT", "LIMIT", "DENY", "STALE", "HALT"], "申请顺序")
        return {"actions": actions, "used": len(book.ledger)}
    if task == 5:
        sample = {"kind": "sample", "station": "A", "epoch": 1}
        cases = [
            ({"station": "C"}, {"A": 1}, "DROP", "缺少消息类型和版本"),
            ({"kind": "sample", "station": "C"}, {"A": 1}, "DROP", "未知工位且缺版本"),
            (dict(sample, station="C"), {"A": 1}, "DROP", "未知工位"),
            ({"kind": "sample", "station": "A"}, {"A": 1}, "DROP", "缺少 epoch"),
            ({"kind": "sample", "epoch": 1}, {"A": 1}, "DROP", "缺少 station"),
            (dict(sample, epoch=True), {"A": 1}, "DROP", "True 不能代替 1"),
            (sample, {"A": True}, "DROP", "宿主版本为布尔值"),
            (dict(sample, epoch=1.0), {"A": 1}, "DROP", "版本必须是整数"),
            (dict(sample, epoch=-1), {"A": -1}, "DROP", "负版本"),
            (dict(sample, epoch=2), {"A": 1}, "DROP", "版本超前"),
            (dict(sample, kind="unknown"), {"A": 1}, "DROP", "未知事件类型"),
            (dict(sample, epoch=0), {"A": 0}, "KEEP", "初始版本为 0"),
            (dict(sample, station="C"), {"A": 9, "C": 1}, "KEEP", "新登记的工位"),
            (dict(sample, kind="alarm"), {"A": 2}, "HALT", "迟到的报警"),
            ({"kind": "alarm", "station": "C"}, {"A": 1}, "HALT", "来源待核的报警"),
        ]
        for message, versions, expected, label in cases:
            event, epochs = dict(message), dict(versions)
            try:
                result = api.route(event, epochs)
            except (KeyError, TypeError) as exc:
                raise ValueError("{}，请先检查字段与类型。收到 {!r}，版本表 {!r}".format(
                    label, message, versions)) from exc
            check(result, expected, "{}，收到 {!r}，版本表 {!r}".format(label, message, versions))
            check((event, epochs), (message, versions), "route 只能读取事件与版本表")
        routes = asyncio.run(bench.concurrent_reads(api))
        check(routes, ["DROP", "KEEP", "HALT"], "A、B、A 报警")
        return {"routes": routes}
    if task == 6:
        done = bench.restart_demo(api)
        absent = bench.restart_demo(api, action_done=False)
        check(done, ("RESTORE", 1), "动作完成后重启")
        check(absent, ("RETRY", 1), "明确未执行")
        for saved in ("pending", "done"):
            check(api.recover(saved, "unknown"), "HOLD", "设备状态不明")
        check(api.recover("done", "absent"), "HOLD", "记录冲突")
        check(api.recover("done", "done"), "RESTORE", "结果已保存且设备确认已完成")
        return {"done": done, "absent": absent, "unknown": "HOLD"}
    if task == 7:
        selected = bench.calibration(api)
        if selected is None:
            raise ValueError("工位 A 有可用手册，请检查筛选条件")
        check(selected["id"], "A-v2", "工位 A")
        selected_b = bench.calibration(api, "B")
        check(selected_b and selected_b["id"], "B-v4", "工位 B 有可用手册，请检查工位和单位")
        prior = bench.calibration(api, revoked=("A-v2",))
        check(prior and prior["id"], "A-v1", "仅撤回 A-v2，先排除撤回项再选有效版本")
        same = bench.calibration(api, revoked=("B-v4",))
        check(same and same["id"], "A-v2", "撤回另一工位的手册，本站不受影响")
        check(bench.calibration(api, revoked=("A-v1", "A-v2")), None, "全部撤回后")
        check(api.choose_manual(bench.read_json("manuals.json"), set(), set(), "A"), None,
              "没有任何核准的手册，不能返回其他占位字符串")
        return {"selected": selected}
    if task == 8:
        invalid, rebuilt = bench.notebook_history(api)
        check(invalid, None, "撤回旧手册")
        check(api.restore(["missing"], {}, set()), None, "缺少原件")
        check(api.restore(["id"], {"id": {"manual": "A-v2"}}, {"id"}), None, "收据撤回")
        rows = {"r1": {"manual": "A-v1"}, "r2": {"manual": "A-v2"}}
        check(api.restore(["r2", "r1"], rows, set()), [rows["r2"], rows["r1"]], "保留摘要中的顺序")
        check(api.restore(["r1","r2"], rows, {"A-v2"}), None, "末项撤回也不能返回部分原件")
        check(api.restore(["r1","r2"], rows, {"r1"}), None, "回执撤回不能忽略")
        check(api.restore(["r2"], rows, {"r1"}), [rows["r2"]], "无关撤回不影响其他原件")
        check([item["status"] for item in rebuilt], ["VERIFIED", "HYPOTHESIS"], "证据状态")
        return {"folds": 3, "kept": [item["status"] for item in rebuilt]}
    if task == 9:
        manual = bench.calibration(api)
        obs = bench.observe(api, rows, manual["dark"])
        check(obs["status"], "OK", "四点拟合须与原始帧一致且结果有限")
        near(obs["v"], 0.8, "四点可见度")
        near(math.remainder(obs["phi"], math.tau), 0, "四点相位")
        for angle, amplitude in ((1.3, 0.73), (-2.1, 0.73), (2.8, 0.73),
                                 (math.pi / 4, math.hypot(0.4, 0.4))):
            points = [amplitude * math.cos(angle + i * math.pi / 2) for i in range(4)]
            v, phase = api.fringe(points)
            near(v, amplitude, "可见度，返回前请保留完整精度")
            if not bench.finite(phase):
                raise ValueError("相位应为有限数。")
            near(math.remainder(phase - angle, math.tau), 0, "相位符号和象限，返回前请保留完整精度")
        for points, expected_phase in (([0.8, 0, -0.6, 0], 0.0), ([0, -0.6, 0, 0.8], math.pi / 2)):
            value, phase = api.fringe(points)
            near(value, 0.7, "振幅需要用相对的两个读数作差，再除以二")
            if not bench.finite(phase):
                raise ValueError("相位应为有限数。")
            near(math.remainder(phase - expected_phase, math.tau), 0, "检查对面两点的差及其顺序")
        edge = api.fringe([1e-9, 0, -1e-9, 0])
        if edge is None or not bench.finite(edge[0]) or not math.isclose(edge[0], 1e-9, rel_tol=1e-8):
            raise ValueError("振幅恰好等于 1e-9 时仍可返回估计。")
        for points in ([0.1, 0.2], [1, None, -1, 0], [0, 0, 0, 0], [5e-10, 0, -5e-10, 0]):
            check(api.fringe(points), None, "欠定或无条纹")
        return obs
    if task == 10:
        runs = compare(api, seed)
        # 先保留五个场景的失败轨迹。场景都通过时，再用确定性输入检查浮点边界。
        if all(row["policy_ok"] for row in runs["adaptive"]):
            for v, expected in ((0.73, "REPORT"), (0.729999, "DRIFT"), (0.7, "DRIFT"),
                                (0.73 - 5e-13, "REPORT"), (0.73 - 2e-12, "DRIFT")):
                for pair in ((0.81, v), (v, 0.81)):
                    history = [{"status": "OK", "v": x, "phi": 0.25} for x in pair]
                    check(api.policy(history, 1), expected,
                          f"比较 {pair}，请把差的绝对值与 0.08 + 1e-12 比较")
        return runs
    if task == 11:
        # 左边界纳入，右边界排除，同门多次点击只计一次。
        h = [100, 200, 300, 400]
        a = [105, 106, 207, 309, 432]
        b = [112, 214, 312, 437]
        check(api.coincidences(h, a, b, 0), (4, 2, 2, 1), "主窗")
        check(api.coincidences(h, a, b, 25), (4, 1, 1, 1), "旁窗")
        samples = photons.read_samples()["split"]
        main = photons.totals(photons.count_each(api, samples))
        side = photons.totals(photons.count_each(api, samples, 25))
        check(main, (4800, 1080, 1068, 40), "全样本主窗")
        check(side, (4800, 15, 21, 1), "全样本旁窗")
        return {"main": main, "side": side}
    near(api.g2((4, 2, 2, 1)), 1.0, "微型样本")
    near(api.g2((100, 20, 25, 2)), 0.4, "有效样本")
    for ha,hb in ((0,1), (1,0), (0,0)):
        check(api.g2((100, ha, hb, 0)), None, "任一路符合数为 0 时分母为零")
    near(api.g2((100, 1, 1, 0)), 0.0, "分母非零但没有三重符合")
    samples = photons.read_samples()
    summary = {name: photons.analyze(api, blocks, samples["dark"])
               for name, blocks in samples.items()}
    summary["tiny"] = photons.analyze(api, samples["split"][:1], samples["dark"])
    expected = {"split": "BELOW_ONE", "independent": "NOT_ESTABLISHED",
                "dark": "INSUFFICIENT", "tiny": "INSUFFICIENT"}
    check({k: r["decision"] for k, r in summary.items()}, expected, "含对照的最终结论")
    near(summary["split"]["raw"], 4800*40/(1080*1068), "预告关联")
    return summary


def compare(api, seed):
    cases = ("stable", "lost", "drift", "abnormal", "blank")
    runs = {}
    for name, policy in (("fixed", bench.fixed), ("adaptive", api.policy)):
        runs[name] = [bench.trial(api, policy, case, seed + i) for i, case in enumerate(cases)]
    return runs


def print_report(task, report):
    if task == 10:
        for name, trials in report.items():
            print("  {}  {}/{}  共扫描 {} 次".format(
                name, sum(t["ok"] for t in trials), len(trials), sum(t["scans"] for t in trials)))
            print("    满足逐步练习的场景 {}/{}".format(sum(t["policy_ok"] for t in trials), len(trials)))
            for t in trials:
                print("    {:9} {:8} {} 次 {}".format(
                    t["case"], t["action"], t["scans"], t["reason"] or "OK"))
    elif task == 12:
        for name, result in report.items():
            print("  {}  g2={}  95%={}  {}".format(name, result["raw"], result["ci95"], result["decision"]))
    else:
        print(" ", json.dumps(report, ensure_ascii=False))


def main():
    # 在中文 Windows 的重定向输出中也保留可读的 UTF-8 文本。
    if sys.platform == "win32" and not sys.stdout.isatty() and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    menu = ["实验任务与对应的 Python 函数"]
    for i, (title, name) in enumerate(zip(TITLES, FUNCTIONS), 1):
        group = "Agent" if i in AGENT_TASKS else "选做 "
        menu.append("  {}  {:02d}  {}  ({})".format(group, i, title, name))
    menu.append("\n检查自己的智能体  python practicum/run.py --agent --student")
    parser = argparse.ArgumentParser(
        description="离线开发实验 Agent，仪器与分析工具由模拟 API 提供。无需光学背景。",
        epilog="\n".join(menu), formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--task", type=int, choices=range(1, len(FUNCTIONS)+1),
                        metavar="N", help="按编号运行一项任务，名称见下方")
    choice.add_argument("--agent", action="store_true", help="只检查 8 个 Agent 核心任务，物理计算由参考实现提供")
    choice.add_argument("--all", action="store_true", help="运行全部 12 项任务，含选做的物理计算与光子统计")
    parser.add_argument("--student", action="store_true", help="用 student.py 替换待检查的函数")
    parser.add_argument("--seed", type=int, default=42, help="复测决策任务的起始随机种子")
    parser.add_argument("--export", type=Path, help="把报告写入一个尚不存在的 JSON 文件")
    args = parser.parse_args()
    if args.export and args.export.exists():
        print("文件 {} 已存在。请为本次实验换一个新文件名。".format(args.export))
        return 1
    if args.agent:
        tasks = AGENT_TASKS
    elif args.all:
        tasks = range(1, len(FUNCTIONS)+1)
    else:
        tasks = [args.task]
    report = {"mode": "student" if args.student else "reference", "seed": args.seed, "tasks": {}}
    print("本地仿真 | {}".format("学生练习" if args.student else "参考实现"))
    if args.agent:
        print("Agent 核心任务 {} | 物理分析使用参考接口".format(
            "、".join("{:02d}".format(n) for n in tasks)))
    api = SimpleNamespace(**{fn: getattr(reference, fn) for fn in FUNCTIONS})
    if args.student:
        student = importlib.import_module("student")
        for number, fn in enumerate(FUNCTIONS, 1):
            if number in tasks:
                setattr(api, fn, getattr(student, fn))
            else:
                # 允许直接选做任一题。未选的依赖只在当前进程中使用参考实现。
                setattr(student, fn, getattr(reference, fn))
    for task in tasks:
        print("{:02d}  {}  {}".format(task, TITLES[task-1], FUNCTIONS[task-1]))
        try:
            data = run_task(api, task, args.seed)
        except Exception as error:
            # 教学入口展示并记录学生函数抛出的普通异常，保留非零退出码。
            lines = traceback.extract_tb(error.__traceback__)
            frame = next((x for x in reversed(lines) if Path(x.filename).name == "student.py"), lines[-1])
            location = "{}:{} {}".format(Path(frame.filename).name, frame.lineno, frame.name)
            report["failed"] = {"task": task, "reason": f"{location} · {type(error).__name__} · {error}"}
            break
        print_report(task, data)
        report["tasks"][task] = data
        if task == 10:
            failed = [row for row in data["adaptive"] if not row["policy_ok"]]
            if failed:
                first = failed[0]
                reason = "{}：{}，策略给出 {}".format(first["case"], first["policy_reason"], first["action"])
                report["failed"] = {"task": task, "reason": reason}
                break
    if args.export:
        try:
            with args.export.open("x", encoding="utf-8") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        except OSError as exc:
            print("报告未保存。请检查路径与写入权限。{}".format(exc))
            return 1
    if "failed" in report:
        print("  未通过：{}".format(report["failed"]["reason"]))
        return 1
    print("PASS  {}/{}".format(len(tasks), len(tasks)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
