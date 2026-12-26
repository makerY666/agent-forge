"""在独立解释器里检查本书标为可运行的离线 Python 示例。只对已审阅的课程源码使用。"""
import ast
from pathlib import Path
import os
import json
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if sys.version_info < (3, 11):
    raise SystemExit("请激活本项目 Python 3.11 及以上版本的 .venv。")
source = sorted((ROOT / 'chapters').glob('*.md'))
source += [ROOT / name / 'README.md' for name in ('station', 'practicum', 'practicum/loop', 'practicum/transfer')]
ran = parsed = partial = 0
errors = []
for file in source:
    text = file.read_text(encoding='utf-8')
    previous = ''
    for m in re.finditer(r'^`{3}(python|json)([^\n]*)\n(.*?)^`{3}', text, re.M|re.S):
        kind, label, code = m.groups()
        pos = '{}:{}'.format(file.relative_to(ROOT), text.count('\n', 0, m.start()) + 1)
        if kind == 'json':
            json.loads(code)
            parsed += 1
            continue
        if not label:
            raise ValueError('未标运行方式 ' + pos)
        if file.name == 'README.md' and not any(t in label for t in ('可单独运行', '在仓库根目录运行')):
            # 供学生补写的函数体、带错练习和输出样例只核对语法。验收另测完整实现。
            ast.parse(code + ('    pass\n' if '函数签名' in label else ''))
            partial += 1
            continue
        if '接在上一段' in label or '接在 reading.py' in label:
            code = previous + '\n' + code
        previous = code
        if 'class LeaseResourceGuard:' in code:
            code += """
async def swallowed_timeout():
    guard = LeaseResourceGuard("test", ttl_s=.04)
    async def bad_worker():
        try:
            await asyncio.sleep(.2)
        except asyncio.CancelledError:
            return {"ok": True}
    try:
        await guard.run_exclusive("first", bad_worker)
    except TimeoutError:
        assert guard.safe_halted and not guard._lock.locked()
        assert (await guard.run_exclusive("again", bad_worker))["ok"] is False
    else:
        raise AssertionError("吞掉取消的超时任务不应算成功")
asyncio.run(swallowed_timeout())
"""
        if 'def review(row, station=' in code:
            code += """
assert review(dict(row, expected=6, received=6)) == 'CHECK_RECORD'
assert review(dict(row, expected=10, received=10)) == 'ANALYZE'
"""
        if "class Metric:" in code and 'error_rate_pct' in code:
            code += """
assert audit[-2] == ("display_metrics", "MISSING_EVIDENCE", False)
assert audit[-1] == ("send_external", "VERIFIED", False)
"""
        if 'def execute(call, table, stage' in code:
            code += """
assert stage["target"] == 22.5 and not execute(guess, table, {"target":None})["ok"]
assert not execute(guess, {"calib.cfg":18.0}, {"target":None}, 22.5)["ok"]
"""
        if "class MockAgent:" in code and 'r42-repeat-1' in code:
            code += """
names = [row[0] for row in agent.log]
assert names.count("SENT") == 1 and names.count("REFUSED") == 4
assert names[names.index("ALARM") + 1:] == ["REFUSED"] * 3
"""
        ast.parse(code)
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'example.py'
            script.write_text(code, encoding='utf-8')
            steps = [('start',), ('resume',), ('resume',)] if 'resume_demo' in label else [()]
            for args in steps:
                script_args=[str(script),*args]
                if 'MCP 服务端' in label:
                    script_args=[str(ROOT / 'labs_ecosystem/04_fastmcp_server_client.py'),
                                 '--probe','--server',str(script)]
                run = subprocess.run([sys.executable,'-X','utf8',*script_args], timeout=30,
                                     cwd=ROOT if '仓库根目录' in label else tmp,
                                     env={**os.environ, "PYTHONPATH": str(ROOT)} if file.name == "README.md" else None,
                                     capture_output=True, text=True, encoding='utf-8')
                if run.returncode:
                    errors.append((pos,run.stderr.strip()[-450:]))
                elif 'MCP 服务端' in label and (run.stdout.count("isError=True")!=8 or run.stdout.count("isError=False")!=4):
                    errors.append((pos,"MCP 服务未通过双协议核验"))
                elif args:
                    expected = 'PENDING 1' if args[0]=='start' else 'DONE 1'
                    if run.stdout.strip()!=expected:
                        errors.append((pos,run.stdout[:200]))
        ran += 1

print('Python {} / JSON {} / partial syntax {} / errors {}'.format(ran,parsed,partial,len(errors)))
for line, error in errors:
    print(line,error)
raise SystemExit(int(bool(errors)))
