"""教材中可以直接调用的函数。模型只能选编号，不能上传源码或指定模块。"""

import hashlib
import inspect
import math
from typing import Any, Dict


def raw_contrast(hi: float, lo: float) -> float:
    return (hi - lo) / (hi + lo)


def guarded_contrast(hi: float, lo: float) -> float:
    if not (0 <= lo <= hi):
        raise ValueError("需要 0 ≤ lo ≤ hi")
    if hi + lo == 0:
        return 0.0  # 本题约定的边界行为。真实测量应报告无有效信号。
    return (hi - lo) / (hi + lo)


CONTRAST = {"raw": raw_contrast, "guarded": guarded_contrast}
CONTRAST_CASES = ((10, 2, 8 / 12), (0, 0, 0.0), (-1, 0, None), (1, -0.5, None), (2, 5, None))


def suite_hash():
    body = repr(CONTRAST_CASES) + inspect.getsource(check_contrast)
    return "sha256:" + hashlib.sha256(body.encode("utf8")).hexdigest()


def check_contrast(candidate_id: str) -> Dict[str, Any]:
    """固定回放和反馈分支共用同一张试卷。每例单独记录，第一处失败不会掩盖下一处。"""
    fn = CONTRAST.get(candidate_id)
    if fn is None:
        return {"passed": False, "error": "请选择 raw 或 guarded。"}
    cases = CONTRAST_CASES
    identity = "sha256:" + hashlib.sha256(inspect.getsource(fn).encode("utf8")).hexdigest()
    failures = []
    for hi, lo, expected in cases:
        try:
            actual = fn(hi, lo)
            ok = expected is not None and math.isclose(expected, actual, abs_tol=1e-9)
        except (ValueError, ZeroDivisionError) as exc:
            actual = type(exc).__name__
            ok = expected is None and isinstance(exc, ValueError)
        if not ok:
            failures.append({"args": [hi, lo], "expected": "ValueError" if expected is None else expected,
                             "got": actual})
    return {"passed": not failures, "checked_cases": len(cases), "failures": failures,
            "artifact_hash": identity, "test_suite_hash": suite_hash()}


def raw_div(a: float, b: float) -> float:
    return a / b


def guarded_div(a: float, b: float) -> float:
    return 0.0 if b == 0 else a / b


DIVISION = {"raw": raw_div, "guarded": guarded_div}
DIVISION_TESTS = ((6, 2, 3.0), (5, 0, 0.0), (-3, 2, -1.5))


def check_division(source: str) -> bool:
    """只比较提交内容与本地函数源码，绝不把传入的字符串当成程序执行。"""
    for fn in DIVISION.values():
        if source == inspect.getsource(fn):
            try:
                return all(fn(a, b) == expected for a, b, expected in DIVISION_TESTS)
            except ZeroDivisionError:
                return False
    return False
