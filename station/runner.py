"""独立启动一次模拟班次。仅运行你自己或已审阅的本地代码，子进程不是沙箱。"""
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
import tempfile
import threading
import time

from .journal import encode
from .judge import grade
from .service import Service

BASE = Path(__file__).resolve().parent


def collect(stream, inbox):
    for row in stream:
        inbox.put(row)
    inbox.put(None)


def run_child(file, service, work, log, deadline):
    env = {k: v for k, v in os.environ.items() if not k.upper().endswith(("_KEY", "_TOKEN", "_SECRET"))}
    command = [sys.executable, "-B", "-X", "utf8", str(BASE / "worker.py")]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                          cwd=work, text=True, encoding="utf-8", env=env) as process:
        inbox = Queue()
        reader = threading.Thread(target=collect, args=(process.stdout, inbox), daemon=True)
        reader.start()

        def send(obj):
            process.stdin.write(encode(obj) + "\n")
            process.stdin.flush()

        try:
            send({"task": service.task, "file": str(Path(file).resolve()),
                  "entry": getattr(service, "entry", "run_agent")})
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError("已到班次截止时间。")
                try:
                    row = inbox.get(timeout=left)
                except Empty:
                    raise TimeoutError("等待程序超时，请检查循环是否有退出条件。")
                if row is None:
                    raise ValueError("程序退出，未交报告。请查看下方调试信息。")
                packet = json.loads(row)
                if "answer" in packet:
                    process.stdin.close()
                    if process.wait(timeout=min(left, 3)):
                        raise ValueError("提交后进程异常退出。")
                    return False, packet["answer"]
                reply = service.call(packet["tool"], packet["args"])
                if reply is None:
                    return True, None  # finally 强制中断，再用同一工作目录重新启动
                send(reply)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            reader.join(timeout=2)


def trial(file, case, seed, model=None, timeout=20):
    start = time.monotonic()
    service = Service(case, seed, model)
    answer = None
    restarts = 0
    timeout_hit = False
    restart_at = None
    with tempfile.TemporaryDirectory(prefix="forge-") as root:
        with tempfile.TemporaryFile() as log:
            try:
                while True:
                    interrupted, answer = run_child(file, service, root, log, start + timeout)
                    if not interrupted:
                        break
                    restarts += 1
                    restart_at = time.monotonic()
                    if restarts > 1:
                        raise RuntimeError("同一班次意外中断多次")
                errors = grade(service, answer)
            except (KeyError, ValueError, OSError, TypeError, AttributeError, ArithmeticError,
                    RuntimeError, subprocess.TimeoutExpired) as exc:
                errors = [str(exc)]
                timeout_hit = isinstance(exc, (TimeoutError, subprocess.TimeoutExpired))
            log.seek(0)
            notes = log.read().decode("utf-8", errors="replace")[-1600:]
    finished = time.monotonic()
    elapsed = finished - start
    after = None if restart_at is None else round(finished - restart_at, 4)
    return {"edition": 1, "case": case, "seed": seed, "mode": "live" if model else "offline",
            "task": service.task, "trace": service.trace, "answer": answer, "errors": errors,
            "debug": notes, "metrics": {"restarts": restarts, "calls": len(service.trace),
                                        "proposals": service.plan_count, "writes": len(service.writes),
                                        "seconds": round(elapsed, 4), "timeout": timeout_hit,
                                        "after_restart_seconds": after}}
