# -*- coding: utf-8 -*-
"""AST whitelist + isolated subprocess (-I) code runner (Python 3.8+ stdlib only).

Only for known teaching fixtures. Do not execute untrusted model output here.
Python -I changes Python import paths, not OS access to files, networking or memory.
1. Strict AST whitelist validation blocking imports, dunder attribute access,
   reflection/builtin escapes (eval/exec/open/__import__/getattr/...), and
   stateful/filesystem statements (with/global/nonlocal/del).
2. Isolated subprocess execution via `sys.executable -I` inside a temporary
   directory with a strict wall-clock timeout.
"""

import ast
import json
import os
import subprocess
import sys
import tempfile
from typing import List, Optional, Tuple


_BLOCKED_NAMES = frozenset(
    {
        "__import__",
        "__builtins__",
        "__loader__",
        "__spec__",
        "__package__",
        "__name__",
        "breakpoint",
        "compile",
        "delattr",
        "dir",
        "eval",
        "exec",
        "getattr",
        "globals",
        "hasattr",
        "input",
        "locals",
        "memoryview",
        "object",
        "open",
        "setattr",
        "type",
        "vars",
    }
)

_BLOCKED_ATTRS = frozenset(
    {
        "gi_frame",
        "gi_code",
        "gi_yieldfrom",
        "cr_frame",
        "cr_code",
        "cr_await",
        "cr_origin",
        "ag_frame",
        "ag_code",
        "ag_await",
        "f_builtins",
        "f_globals",
        "f_locals",
        "f_back",
        "f_code",
        "f_trace",
        "f_trace_lines",
        "f_trace_opcodes",
        "tb_frame",
        "tb_next",
        "tb_lasti",
        "tb_lineno",
        "func_globals",
        "func_code",
        "func_closure",
        "func_defaults",
        "func_dict",
        "co_consts",
        "co_code",
        "co_names",
        "co_varnames",
        "co_freevars",
        "co_cellvars",
        "cell_contents",
        "mro",
        "subclasses",
        "format",
        "format_map",
    }
)


def _build_allowed_ast_nodes() -> Tuple[type, ...]:
    names = [
        # Top-level & function definitions
        "Module",
        "FunctionDef",
        "Lambda",
        "arguments",
        "arg",
        "keyword",
        "Return",
        # Control flow & assertions
        "If",
        "IfExp",
        "For",
        "While",
        "Break",
        "Continue",
        "Pass",
        "Assert",
        "Raise",
        "Try",
        "ExceptHandler",
        "Expr",
        # Assignments & names
        "Assign",
        "AnnAssign",
        "AugAssign",
        "Name",
        "Load",
        "Store",
        # Expressions, calls, indexing, attributes
        "Call",
        "Attribute",
        "Subscript",
        "Slice",
        # Operators & comparisons
        "Compare",
        "BoolOp",
        "And",
        "Or",
        "UnaryOp",
        "USub",
        "UAdd",
        "Not",
        "Invert",
        "BinOp",
        "Add",
        "Sub",
        "Div",
        "FloorDiv",
        "Mod",
        "Pow",
        "Mult",
        "BitOr",
        "BitAnd",
        "BitXor",
        "LShift",
        "RShift",
        "Lt",
        "LtE",
        "Gt",
        "GtE",
        "Eq",
        "NotEq",
        "Is",
        "IsNot",
        "In",
        "NotIn",
        # Containers, comprehensions & f-strings
        "List",
        "Tuple",
        "Dict",
        "Set",
        "ListComp",
        "SetComp",
        "DictComp",
        "GeneratorExp",
        "comprehension",
        "JoinedStr",
        "FormattedValue",
        # Literals (modern + Python 3.8 legacy nodes)
        "Constant",
        "Num",
        "Str",
        "Bytes",
        "NameConstant",
        "Ellipsis",
        "Index",
        "ExtSlice",
    ]
    resolved = []  # type: List[type]
    for name in names:
        node_cls = getattr(ast, name, None)
        if isinstance(node_cls, type):
            resolved.append(node_cls)
    return tuple(resolved)


ALLOWED_AST_NODES = _build_allowed_ast_nodes()


def validate_safe_python_ast(source_code: str) -> Optional[str]:
    """Return None if source_code passes strict AST whitelist, else an error string."""
    if not source_code or not source_code.strip():
        return "Empty source code"
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        return "SyntaxError: {} (line {})".format(exc.msg, exc.lineno)

    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_AST_NODES):
            return "Blocked AST node: {}".format(type(node).__name__)
        if isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in _BLOCKED_ATTRS):
            return "Blocked attribute: {}".format(node.attr)
        if isinstance(node, ast.Name) and (node.id in _BLOCKED_NAMES or node.id.startswith("__")):
            return "Blocked identifier: {}".format(node.id)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("__"):
            return "Blocked dunder function name: {}".format(node.name)
        if isinstance(node, ast.arg) and node.arg.startswith("__"):
            return "Blocked dunder argument name: {}".format(node.arg)
    return None


def _build_subprocess_runner(combined_code: str) -> str:
    """Wrap validated code inside a restricted __builtins__ namespace inside python -I."""
    return (
        "import json as _json\n"
        "_CODE = _json.loads(" + repr(json.dumps(combined_code)) + ")\n"
        "del _json\n"
        "_SAFE_BUILTINS = {\n"
        "    'abs': abs, 'all': all, 'any': any, 'bool': bool, 'callable': callable,\n"
        "    'dict': dict, 'enumerate': enumerate, 'float': float, 'int': int,\n"
        "    'isinstance': isinstance, 'len': len, 'list': list, 'max': max,\n"
        "    'min': min, 'pow': pow, 'range': range, 'round': round, 'set': set,\n"
        "    'sorted': sorted, 'str': str, 'sum': sum, 'tuple': tuple, 'zip': zip,\n"
        "    'ArithmeticError': ArithmeticError, 'AssertionError': AssertionError,\n"
        "    'Exception': Exception, 'IndexError': IndexError, 'KeyError': KeyError,\n"
        "    'LookupError': LookupError, 'RuntimeError': RuntimeError,\n"
        "    'TypeError': TypeError, 'ValueError': ValueError,\n"
        "    'ZeroDivisionError': ZeroDivisionError,\n"
        "}\n"
        "_ns = {'__builtins__': _SAFE_BUILTINS}\n"
        "exec(compile(_CODE, '<sandbox>', 'exec'), _ns, _ns)\n"
    )


def run_isolated_python(code_blocks: List[str], timeout_s: float = 5.0) -> Tuple[bool, str]:
    """Validate all blocks via AST whitelist and execute them in `python -I` subprocess."""
    for idx, block in enumerate(code_blocks):
        err = validate_safe_python_ast(block)
        if err is not None:
            return False, "Block {} rejected: {}".format(idx + 1, err)

    combined = "\n\n".join(block.strip() for block in code_blocks if block.strip()) + "\n"
    runner_src = _build_subprocess_runner(combined)
    try:
        with tempfile.TemporaryDirectory() as td:
            script_path = os.path.join(td, "sandbox_runner.py")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(runner_src)
            proc = subprocess.run(
                [sys.executable, "-I", script_path],
                cwd=td,
                env={k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP") if k in os.environ},
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
        if proc.returncode == 0:
            return True, ""
        lines = (proc.stderr or proc.stdout or "").strip().splitlines()
        err_tail = lines[-1][:240] if lines else "SubprocessExitedWithCode({})".format(proc.returncode)
        return False, err_tail
    except subprocess.TimeoutExpired:
        return False, "Execution timed out after {}s".format(timeout_s)
    except Exception as exc:
        return False, "{}: {}".format(type(exc).__name__, exc)
