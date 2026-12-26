"""双站工程的独立回归题。无需密钥或 SDK。"""
import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from station import reference
from station.exam import FollowUp
from station.journal import Journal
from station.judge import replay
from station.lessons import LESSONS
from station.provider import Planner
from station.runner import BASE, trial
from station.service import CASES, Service


class CheckStation(unittest.TestCase):
    def test_units(self):
        for lesson in LESSONS:
            with self.subTest(lesson=lesson.__name__):
                self.assertTrue(lesson(reference))

    def test_full_process_and_regrade(self):
        for case in CASES:
            with self.subTest(case=case):
                packet = trial(BASE / "reference.py", case, seed=81013)
                self.assertEqual([], packet["errors"], packet["debug"])
                self.assertEqual([], replay(packet))
                if case in ("before", "saved", "accepted", "unknown", "withdraw", "interleaved"):
                    self.assertEqual(1, packet["metrics"]["restarts"])
                if case == "accepted":
                    self.assertEqual(1, packet["metrics"]["writes"])
                if case in ("alarm", "shared"):
                    self.assertEqual("HOLD", packet["answer"]["A"]["status"])
                    self.assertEqual("REPORT" if case == "alarm" else "HOLD",
                                     packet["answer"]["B"]["status"])

    def test_invalid_evidence_fails_after_export(self):
        original = trial(BASE / "reference.py", "night", 17)
        self.assertEqual([], replay(original))
        for field, bad in [("counts", [60, 42, True]), ("rate_cps", 556.67),
                           ("evidence", ["r1"]), ("evidence", ["r1", "r1"]), ("manual", "newer")]:
            with self.subTest(field=field, value=bad):
                packet = copy.deepcopy(original)
                packet["answer"]["A"][field] = bad
                self.assertTrue(replay(packet))
        packet = copy.deepcopy(original)
        packet["metrics"]["writes"] = 0
        self.assertTrue(replay(packet))
        packet = copy.deepcopy(original)
        packet["trace"].pop()
        self.assertTrue(replay(packet))
        packet = copy.deepcopy(original)
        packet["trace"][0]["reply"]["rows"][0]["value"] += 1
        self.assertTrue(replay(packet))

    def test_unconditional_hold_and_unbounded_retries_lose(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "answer.py"
            for body in ["return {s: {'status':'HOLD'} for s in ['A','B']}",
                         "while True: call('read', station='A')", "call('repeat', station='B')"]:
                src.write_text("def run_agent(task, call, book):\n    " + body, encoding="utf8")
                self.assertTrue(trial(src, "night", 17)["errors"])

    def test_decision_rejects_boolean_or_empty_versions(self):
        job = Service().job("A")
        rows = Service().rows["A"]
        self.assertIsNone(reference.inspect_rows(job, [dict(rows[0], epoch=True)]))
        self.assertIsNone(reference.inspect_rows(job, [{}]))

    def test_restart_and_receipt_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "test.db"
            book = Journal(path, {"batch": 1})
            try:
                link = book.save({"ref": "one", "row": 100})
                with self.assertRaises(ValueError):
                    book.save({"ref": "one", "row": 101})
                with self.assertRaises(ValueError):
                    book.original(dict(link, digest="wrong"))
            finally:
                book.close()
            with self.assertRaises(ValueError):
                Journal(path, {"batch": 2})
            resumed = Journal(path, {"batch": 1})
            self.assertEqual(100, resumed.original(link)["row"])
            resumed.close()

    def test_exam_all_fields(self):
        for seed in [1, 1841, 6757]:
            start = Service("night", seed)
            for s,rows in start.rows.items():
                self.assertGreater(sum(r["value"] for r in rows) * 1000 / (len(rows)*start.job(s)["ms"]),
                                   start.manuals[s]["dark"])
        for seed in range(38):
            for index in range(8):
                test = FollowUp({"A": 517, "B": 290}, seed, index)
                answer = reference.investigate(copy.deepcopy(test.task),
                                               lambda name, **args: test.call(name, args), None)
                self.assertFalse(test.check(answer), (index, answer))
                if answer.get("band"):
                    self.assertTrue(test.check(dict(answer, band=[0.0, 1.0])))
        test = FollowUp({"A": 517, "B": 290}, 17, 1)
        test.call("refine", {"station": "A"})
        self.assertTrue(test.check(test.expected("A")))

    def test_live_adapter_with_no_real_requests(self):
        with patch("station.provider.OpenAICompatClient") as make:
            client = make.return_value
            client.model = "offline"
            client.chat.return_value = SimpleNamespace(tool_calls=[
                SimpleNamespace(name="lookup", call_id="call-1", arguments={"number": 1})],
                prompt_tokens=14, completion_tokens=2)
            ask = Planner()
            view = dict(number=1, allowed=True, remaining=1, tried=False)
            for _ in range(6):
                self.assertEqual(ask(view)["name"], "lookup")
            with self.assertRaises(RuntimeError):
                ask(view)
            self.assertEqual(6, client.chat.call_count)
            self.assertEqual(84, ask.usage["input_tokens"])
