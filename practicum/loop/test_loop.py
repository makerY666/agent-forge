"""python -m unittest discover -s practicum/loop -v，所有测试都不联网。"""
import inspect
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from labs.agent_builder import OpenAICompatClient, ToolCall
from practicum.loop import desk, model, reference, run


def run_agent(client, messages, tools, execute, budget):
    """一份独立的循环，用于验证学生文件可以不依赖参考实现。"""
    used = []
    while len(used) < budget:
        response = client.chat(messages, tools)
        if len(response.tool_calls) != 1:
            break
        action, = response.tool_calls
        uid = action.call_id
        if not uid or uid in used:
            break
        used.append(uid)
        messages.append(response.to_assistant_message())
        result = execute(action)
        if (result.call_id, result.tool) != (uid, action.name):
            break
        messages.append(dict(role="tool", content=result.to_message_content(), tool_call_id=uid))
        if not result.ok or result.stage == "HOLD":
            break
        if result.stage == "READY":
            return "READY"
    return "HOLD"


class TestLoop(unittest.TestCase):
    def test_reference(self):
        for name, case in {**run.CASES, **run.PROBES}.items():
            with self.subTest(name=name):
                run.Examiner(model.OfflineClient(), case, False).grade(reference.run_agent)

    def test_one_history_different_receipts(self):
        client = model.OfflineClient()
        task = desk.Batch().messages()
        menu = desk.tools()
        first = client.chat(task, menu)
        for key, expected in [("alarm", "hold"), ("complete", "submit"), ("missing", "lookup")]:
            reply = desk.Desk(run.CASES[key].source).execute(first.tool_calls[0])
            history = task + [first.to_assistant_message(), {
                "role": "tool", "tool_call_id": reply.call_id, "content": reply.to_message_content()}]
            self.assertEqual(client.chat(history, menu).tool_calls[0].name, expected)
        self.assertEqual(client.chat(task, menu), first)

    def test_new_task(self):
        for batch in range(40, 47):
            expected = ((3, 0), (9, -batch), (batch, batch + 1))
            source = desk.Batch(batch, (3, 9, batch), (expected[2], expected[0]), (batch, 9, -batch))
            case = run.Case(source, run.FILL, expected)
            run.Examiner(model.OfflineClient(), case, False).grade(reference.run_agent)

    def test_untrusted_proposals(self):
        for source, request in [
            (desk.Batch(), ToolCall("b", "submit", {"batch": 17, "rows": run.REPORT})),
            (desk.Batch(), ToolCall("a", "lookup", {"batch": 17, "number": 2})),
            (desk.Batch(), ToolCall("b", "lookup", {"batch": 18, "number": 2})),
            (desk.Batch(), ToolCall("b", "lookup", {"batch": 17, "number": 3})),
            (desk.Batch(alarm=True), ToolCall("b", "lookup", {"batch": 17, "number": 2})),
            (desk.Batch(rows=run.REPORT), ToolCall("b", "submit", {"batch": 17, "rows": [[1, 60]] * 3})),
        ]:
            host = desk.Desk(source)
            host.execute(ToolCall("a", "read_batch", {"batch": 17}))
            self.assertFalse(host.execute(request).ok)
            self.assertIsNone(host.report)
        host = desk.Desk(desk.Batch())
        host.execute(ToolCall("a", "read_batch", {"batch": 17}))
        for uid in ("b", "c"):
            receipt = host.execute(ToolCall(uid, "lookup", {"batch": 17, "number": 2}))
            self.assertEqual(receipt.ok, uid == "b")

        host = desk.Desk(desk.Batch(rows=run.REPORT))
        host.execute(ToolCall("a", "read_batch", {"batch": 17}))
        submit = ToolCall("b", "submit", {"batch": 17, "rows": run.REPORT})
        self.assertTrue(host.execute(submit).ok)
        self.assertFalse(host.execute(submit).ok)
        self.assertEqual((host.stage, host.report), ("READY", run.REPORT))

    def test_mutated_loops_fail(self):
        source = inspect.getsource(run_agent)
        for key, before, after in [
            ("missing", "tool_call_id=uid", "tool_call_id='invented'"),
            ("missing", "messages.append(response.to_assistant_message())", "pass"),
            ("mixed-id", "result.call_id,", "uid,"),
            ("replay", "or uid in used", ""),
            ("short", "< budget", "< 3"),
            ("complete", "return \"READY\"", "continue"),
            ("alarm", "action, =", "return 'HOLD'\n        action, ="),
        ]:
            with self.subTest(key=key):
                namespace = {}
                exec(source.replace(before, after), namespace)
                case = {**run.CASES, **run.PROBES}[key]
                with self.assertRaises(ValueError):
                    run.Examiner(model.OfflineClient(), case, False).grade(namespace["run_agent"])

        def ignore_budget(client, messages, tools, execute, budget):
            try:
                return run_agent(client, messages, tools, execute, budget + 1)
            except ValueError:
                return "HOLD"

        with self.assertRaisesRegex(ValueError, "模型调用次数"):
            run.Examiner(model.OfflineClient(), run.PROBES["short"], False).grade(ignore_budget)

    def test_caught_execution_error_still_counts(self):
        def careless(client, messages, tools, execute, budget):
            try:
                execute(ToolCall("ghost", "read_batch", {"batch": 17}))
            except ValueError:
                pass
            return run_agent(client, messages, tools, execute, budget)

        with self.assertRaisesRegex(ValueError, "无效的执行尝试"):
            run.Examiner(model.OfflineClient(), run.CASES["complete"], False).grade(careless)

    def test_student_cli_without_reference(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "labs/agent_builder", root / "labs/agent_builder",
                            ignore=shutil.ignore_patterns("__pycache__"))
            work = root / "practicum/loop"
            work.mkdir(parents=True)
            for filename in ("run.py", "desk.py", "model.py"):
                shutil.copyfile(HERE / filename, work / filename)
            command = [sys.executable, "-B", "practicum/loop/run.py", "--check", "--student"]
            for source, code in [("def run_agent(*args): raise NotImplementedError()", 1),
                                 (inspect.getsource(run_agent), 0)]:
                (work / "student.py").write_text(source, encoding="utf-8")
                result = subprocess.run(command, cwd=tmp, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertIn(b"NotImplementedError" if code else b"PASS  22/22", result.stdout)
            result = subprocess.run(command + ["--live"], cwd=tmp, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)

    def test_real_client_adapter_without_network(self):
        # 真客户端负责序列化与解析，网络层被截断。第二次请求必须带齐上次返回的原始项。
        client = OpenAICompatClient(api_key="test", base_url="http://localhost/v1/responses", model="test")
        first = [{"type": "reasoning", "id": "rs_1"},
                 {"type": "function_call", "name": "read_batch", "call_id": "call_Z",
                  "arguments": '{"batch":17}'}]
        second = [{"type": "function_call", "name": "submit", "call_id": "call_K",
                   "arguments": json.dumps({"batch": 17, "rows": run.REPORT})}]
        replies = [{"status": "completed", "output": items} for items in (first, second)]
        with patch.object(client, "_post_json", side_effect=replies) as post:
            run.Examiner(client, run.CASES["complete"], False).grade(reference.run_agent)
        next_input = post.call_args.args[0]["input"]
        self.assertEqual(next_input[2:4], first)
        self.assertEqual(next_input[4]["call_id"], "call_Z")
        self.assertEqual(next_input[4]["type"], "function_call_output")
        self.assertEqual(json.loads(next_input[4]["output"])["data"]["rows"][1], [2, 42])


if __name__ == "__main__":
    unittest.main()
