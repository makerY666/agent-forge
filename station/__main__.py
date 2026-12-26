"""python -m station demo | check 1 [--student] | grade my_shift.py | verify packet.json"""
import argparse
import json
from pathlib import Path
import secrets
import sys

if sys.version_info < (3, 11):
    raise SystemExit("双站项目使用 Python 3.11 及以上。请激活全书共用的 .venv。")

from .journal import digest
from .judge import replay
from .lessons import LESSONS
from .outcomes import amendment, totals, notice_path, check_withdrawal
from .runner import BASE, trial
from .service import CASES


def cli():
    parser = argparse.ArgumentParser(description="双站实验助手 · 标准库即可离线练习")
    modes = parser.add_subparsers(dest="cmd", required=True)
    modes.add_parser("cases", help="显示可单独复现的情境")
    demo = modes.add_parser("demo", help="一次完整的参考运行，默认离线")
    demo.add_argument("--live", action="store_true", help="向已配置模型发送模拟任务，至多 6 次，可能产生费用")
    check = modes.add_parser("check", help="单项或整体验收")
    check.add_argument("lesson", choices=[str(i) for i in range(1, 7)] + ["all"])
    check.add_argument("--student", action="store_true", help="检查 station/student.py")
    grade = modes.add_parser("grade", help="在新进程中检验指定入口。只使用自己写的或已审阅的程序。")
    grade.add_argument("file", type=Path)
    exam = modes.add_parser("exam", help="换成带参照通道的实验，考查自主选择")
    exam.add_argument("file", type=Path)
    seeds = exam.add_mutually_exclusive_group()
    seeds.add_argument("--seed", type=int)
    seeds.add_argument("--fresh", action="store_true")
    exam.add_argument("--trace", action="store_true")
    verify = modes.add_parser("verify", help="独立重放验收记录，不执行学生程序")
    verify.add_argument("packet", type=Path)
    verify.add_argument("--digest", help="与另存的交付包指纹对照")
    verify.add_argument("--withdraw", help="模拟交付后撤回本班次证据，例如 night:r1")
    verify.add_argument("--record", action="store_true", help="在同目录登记撤回。此包将不能再获批。")
    for command in [demo, grade, check]:
        command.add_argument("--export", type=Path, help="保存复核包到新文件，仅适用于完整班次")
        flags = command.add_mutually_exclusive_group()
        flags.add_argument("--seed", type=int)
        flags.add_argument("--fresh", action="store_true", help="随机换一批题目参数，在结果里保留随机种子")
        command.add_argument("--trace", action="store_true", help="逐项打印工具回执")
        command.add_argument("--case", choices=list(CASES), help="只运行一个完整场景")
    args = parser.parse_args()
    if args.cmd == "check" and args.lesson not in ("6", "all") and (
            args.case or args.export or args.seed is not None or args.fresh or args.trace):
        parser.error("前五站使用固定的公开样本，完整班次参数请放在 check 6 或 grade 后。")
    if args.cmd in ("grade", "exam") and not args.file.is_file():
        parser.error("请检查入口文件路径。示例：python -m station grade station/reference.py")
    if getattr(args, "export", None) and (args.export.exists() or not args.export.parent.is_dir()):
        parser.error("目标已存在或目录不存在。请指定已有目录下的新文件。")
    if args.cmd == "verify" and args.record and not args.withdraw:
        parser.error("--record 用于登记 --withdraw 指定的更正。")
    return args


def verify(args):
    packet = json.loads(args.packet.read_text(encoding="utf-8"))
    actual = digest(packet["runs"])
    if packet["digest"] != actual or (args.digest and args.digest != actual):
        raise ValueError("交付包指纹不匹配，不能接受这份记录。")
    runs = packet["runs"]
    if not runs or not isinstance(runs, list):
        raise ValueError("没有可复核的记录。")
    passed = 0
    for run in runs:
        errors = replay(run)
        if errors:
            print("FAIL", run["case"], *errors)
        else:
            passed += 1
    full = (len(runs) == len(CASES) and {r["case"] for r in runs} == set(CASES)
            and len({r["seed"] for r in runs}) == 1)
    check_withdrawal(args.packet, actual)
    print("复核 {}/{} · {}".format(passed, len(runs), "全套情境" if full else "部分情境"))
    if passed != len(runs):
        return False
    if args.withdraw:
        change = amendment(runs, args.withdraw, actual)
        print("更正结果" if args.record else "模拟更正，未写入文件。", json.dumps(change, ensure_ascii=False, indent=2))
        if args.record:
            notice = notice_path(args.packet, actual)
            with notice.open("x", encoding="utf-8") as stream:
                json.dump(change, stream, ensure_ascii=False, indent=2, allow_nan=False)
            print("原包已暂停使用，更正记录另存至", notice)
    return True


def main():
    args = cli()
    if args.cmd == "cases":
        for code, name in CASES.items():
            print(code, name)
        return True
    if args.cmd == "verify":
        return verify(args)
    seed = secrets.randbelow(2**31) if args.fresh else (17 if args.seed is None else args.seed)
    if args.cmd == "exam":
        from .exam import run_exam
        print("独立迁移 · seed={}".format(seed))
        return run_exam(args.file, seed, args.trace)
    student = getattr(args, "student", False)
    if args.cmd == "check":
        if student:
            from . import student as api
        else:
            from . import reference as api
        print("学生版" if student else "参考版")
        for index, lesson in enumerate(LESSONS, 1):
            if args.lesson in (str(index), "all"):
                print("PASS", index, lesson(api))
        if args.lesson not in ("6", "all"):
            return True

    model = None
    if args.cmd == "demo":
        file = BASE / "reference.py"
        if args.live:
            if args.case in ("progress", "malformed", "overreach"):
                raise ValueError("这三个场景需要注入离线模型回包，请去掉 --live。")
            from .provider import Planner
            model = Planner()
        cases = [args.case or "night"]
    else:
        file = args.file if args.cmd == "grade" else BASE / ("student.py" if student else "reference.py")
        cases = [args.case] if args.case else list(CASES)
    print("入口 {} · seed={} · {}".format(file, seed, "联网模型" if model else "离线"))
    runs = []
    for case in cases:
        run = trial(file, case, seed, model, timeout=300 if model else 20)
        runs.append(run)
        m = run["metrics"]
        ok = not run["errors"]
        print("{}  {} · 调用 {} · 模型轮次 {} · 受理 {} · 重启 {} · {:.3f} s".format(
            "PASS" if ok else "FAIL", case, m["calls"], m["proposals"], m["writes"],
            m["restarts"], m["seconds"]))
        if args.trace or args.cmd == "demo":
            for i, step in enumerate(run["trace"], 1):
                print(i, json.dumps(step, ensure_ascii=False))
        if args.trace or args.cmd == "demo" or not ok:
            print("结论", json.dumps(run["answer"], ensure_ascii=False))
            if run["debug"]:
                print(run["debug"])
        if not ok:
            for error in run["errors"]:
                print(" →", error)
            if not args.trace:
                print("   可以用 --case {} --seed {} --trace 单独复查。".format(case, seed))
            if run["answer"] is None and not run["trace"]:
                break
    if model:
        runs[0]["usage"] = model.usage
        print("API 用量", model.usage, "费用以服务商账单为准。")
    if args.export:
        fingerprint = digest(runs)
        packet = {"digest": fingerprint, "runs": runs}
        with args.export.open("x", encoding="utf-8") as out:
            json.dump(packet, out, ensure_ascii=False, indent=2, allow_nan=False)
        print("保存至", args.export, "请另存指纹", fingerprint)
    count = sum(not run["errors"] for run in runs)
    print("通过 {}/{} · 完整班次耗时 {:.3f} s（含进程重启），共 {} 次复测受理".format(
        count, len(cases), sum(run["metrics"]["seconds"] for run in runs),
        sum(run["metrics"]["writes"] for run in runs)))
    stats = totals(runs)
    print("通过班次中可报告 {reports} 站，正确暂停 {holds} 站。未通过班次中有 {reports_in_failed_cases} 份待查报告。"
          "超时 {timeouts} 次，课堂成本 {points} 点。".format(**stats))
    if len(cases) != len(runs):
        print("已运行 {}/{} 项，其余未运行。".format(len(runs), len(cases)))
    return count == len(cases)


if __name__ == "__main__":
    # Redirected process output on Windows otherwise uses the legacy ANSI code page.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(0 if main() else 1)
    except (ValueError, TypeError, AttributeError, OverflowError, KeyError, IndexError,
            RuntimeError, OSError, StopIteration) as exc:
        print("FAIL", type(exc).__name__, str(exc), file=sys.stderr)
        raise SystemExit(1)
