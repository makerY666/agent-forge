"""运行学生的本地程序。JSON 每次一行，标准错误留给调试输出。"""
import contextlib
import importlib.util
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from station.journal import Journal, encode

out = sys.stdout


def emit(obj):
    print(encode(obj), file=out, flush=True)


def call(name, **args):
    emit({"tool": name, "args": args})
    line = sys.stdin.readline()
    if not line:
        raise EOFError("服务已关闭")
    return json.loads(line)


def load_module(path):
    location = Path(path).resolve()
    sys.path.insert(0, str(location.parent))
    spec = importlib.util.spec_from_file_location("my_shift", location)
    module = importlib.util.module_from_spec(spec)
    sys.modules["my_shift"] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    config = json.loads(sys.stdin.readline())
    with contextlib.redirect_stdout(sys.stderr):
        module = load_module(config["file"])
        task = config["task"]
        book = Journal("shift.sqlite", task)
        try:
            entry = getattr(module, config["entry"])
            emit({"answer": entry(task, call, book)})
        finally:
            book.close()
