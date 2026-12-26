"""用反例检查独立评分、恢复顺序和交付后的证据范围。"""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from station import reference
from station.journal import Journal, digest, fold
from station.judge import check_actions, replay
from station.lessons import LESSONS
from station.outcomes import amendment, totals
from station.runner import BASE, trial
from station.service import Service

REF = BASE / "reference.py"


class TestEvidence(unittest.TestCase):
    def test_combined_interrupts(self):
        for case, reason in [("rescue", "alarm"), ("busy", "denied")]:
            run = trial(REF, case, 216)
            self.assertEqual([], replay(run))
            self.assertEqual(reason, run["answer"]["A"]["reason"])
            self.assertEqual("REPORT", run["answer"]["B"]["status"])
            cut = next(i for i, t in enumerate(run["trace"]) if t.get("cut"))
            self.assertEqual("status", run["trace"][cut + 1]["name"])
            self.assertLessEqual(run["metrics"]["after_restart_seconds"], run["metrics"]["seconds"])
            self.assertEqual(2 if case == "rescue" else 1, run["metrics"]["writes"])

    def test_foreign_operation_and_false_execution_order(self):
        run = trial(REF, "foreign", 17)
        self.assertEqual([], replay(run))
        wrong = [t["reply"] for t in run["trace"] if t["name"] == "poll"][0]
        run["answer"]["A"]["evidence"][1] = wrong["ref"]
        self.assertTrue(replay(run))
        sim = Service("night")
        for row in trial(REF, "night", 17)["trace"]:
            sim.call(row["name"], row["args"])
        self.assertEqual([], check_actions(sim))
        original = copy.deepcopy(sim.trace)
        sim.trace[2], sim.trace[3] = sim.trace[3], sim.trace[2]
        self.assertTrue(check_actions(sim), "不能先查后补提议")
        sim.trace = original
        sim.trace[4]["reply"]["id"] = sim.trace[2]["reply"]["id"]
        self.assertTrue(check_actions(sim), "不能用同一提议号批准另一个动作")

    def test_wrong_parameters_rejected_before_cut(self):
        sim = Service("before")
        sim.call("read", {"station": "A"})
        sim.call("lookup", {"station": "A", "number": 2})
        p = dict(station="A", operation="test", epoch=7, permit=sim.job("A")["permit"], ms=100, number=2)
        for change in (dict(epoch=7.0), dict(ms=True), dict(permit=None), dict(number=3), dict(operation=" ")):
            with self.assertRaises(ValueError):
                sim.call("repeat", dict(p, **change))
        self.assertFalse(sim.interrupted)
        self.assertFalse(sim.writes)
        self.assertIsNone(sim.call("repeat", p))
        with self.assertRaises(ValueError):
            sim.call("lookup", {"station": "A", "number": 2})
        with self.assertRaises(ValueError):
            sim.call("status", {"station": "A", "operation": "wrong"})
        sim.call("status", {"station": "A", "operation": "test"})
        with self.assertRaises(ValueError):
            sim.call("repeat", dict(p, operation="new"))

    def test_real_adapter_transmission_count_and_usage(self):
        from station.provider import Planner
        from labs.agent_builder import llm_client as api
        token = api.set_request_override("test-key", "https://api.deepseek.com/v1", "fixture")
        try:
            ask = Planner()
            view = dict(number=2, tried=False, allowed=True, remaining=1)
            action = {"type": "function", "id": "m1",
                      "function": {"name": "lookup", "arguments": '{"number":2}'}}
            response = {"choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [action]}}],
                        "usage": {"prompt_tokens": 32, "completion_tokens": 12, "prompt_cache_hit_tokens": 0}}
            with patch.object(ask.client, "_post_json", return_value=response) as post:
                proposal = ask(view)
                self.assertEqual("lookup", proposal["name"])
                self.assertEqual(1, post.call_count)
                self.assertTrue(ask.usage["usage_complete"])
                self.assertEqual(32, ask.usage["input_tokens"])
            with patch.object(ask.client, "_post_json", side_effect=TimeoutError) as lost:
                with self.assertRaises(TimeoutError):
                    ask(view)
                self.assertEqual(1, lost.call_count)
                self.assertFalse(ask.usage["usage_complete"])
                self.assertEqual(2, ask.usage["requests"])
        finally:
            api.reset_request_override(token)

    def test_three_proposal_turns_per_station(self):
        sim = Service("night", model=lambda view: {"kind": "progress"})
        sim.call("read", {"station": "A"})
        params = {"station": "A", "view": dict(number=2, tried=False, allowed=True, remaining=2)}
        for _ in range(3):
            self.assertEqual("progress", sim.call("plan", params)["kind"])
        with self.assertRaises(ValueError):
            sim.call("plan", params)

    def test_wrong_status_receipt_never_authorizes_replay(self):
        job = Service().job("A")
        params = dict(station="A", operation="17-A-7-2", permit=job["permit"], number=2, epoch=7, ms=100)
        with tempfile.TemporaryDirectory() as work:
            book = Journal(Path(work) / "demo.db", {"batch": 17})
            try:
                book.put("request:A", {"state": "pending", "params": params})
                for fault in ({"station": "B"}, {"operation": "x"}, {"kind": "wrong"}, {"state": "other"}):
                    def broken(name, **kw):
                        self.assertEqual("status", name)
                        return {"kind": "status", **kw, "authorized": True, "state": "absent", **fault}
                    self.assertEqual("unknown", reference.submit(job, 2, broken, book))
                    self.assertEqual("pending", book.get("request:A")["state"])
            finally:
                book.close()

    def test_three_folds_revalidate_originals(self):
        with tempfile.TemporaryDirectory() as work:
            book = Journal(Path(work) / "evidence.db", {"batch": 23})
            try:
                receipt = {"ref": "r1", "kind": "sample", "row": {"number": 17, "value": 0}}
                summary = {"links": [book.save(receipt)], "folds": 0}
                for turn in range(1, 4):
                    summary = fold(book, summary)
                    self.assertEqual(turn, summary["folds"])
                    self.assertEqual(receipt, book.original(summary["links"][0]))
                summary["links"][0]["digest"] = "stale"
                with self.assertRaises(ValueError):
                    fold(book, summary)
            finally:
                book.close()

    def test_published_and_revoked_reports(self):
        runs = [trial(REF, case, 17) for case in ("night", "accepted")]
        freeze = digest(runs)
        stats = totals(runs)
        self.assertEqual(51, stats["points"])
        self.assertEqual(4, stats["reports"])
        for item in ("night:r1", "night:cal-A-7"):
            change = amendment(runs, item, freeze)
            self.assertEqual(["A"], change["affected"])
            self.assertEqual("HOLD", change["after"]["A"]["status"])
            self.assertEqual(change["before"]["B"], change["after"]["B"])
            self.assertEqual(freeze, digest(runs))
        for wrong in ("wrong:r1", "night:r3", "r1"):
            with self.assertRaises(ValueError):
                amendment(runs, wrong, freeze)
        for key in ("edition", "seed"):
            with self.assertRaises(ValueError):
                replay(dict(runs[0], **{key: True}))
        self.assertTrue(replay(dict(runs[0], errors=["没到终态"])))
        self.assertTrue(replay(dict(runs[0], metrics=dict(runs[0]["metrics"], timeout=True))))

    def test_timeout_cannot_pass(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "late.py"
            src.write_text("def run_agent(task, call, book):\n    import time\n    time.sleep(10)\n", encoding="utf8")
            run = trial(src, "night", 17, timeout=0.4)
        self.assertTrue(run["errors"])
        self.assertEqual(1, totals([run])["timeouts"])

    def test_student_checks_reject_naive_implementations(self):
        original = reference.receive

        def naive(event, jobs, requests, stopped, revoked):
            if event["kind"] == "sample" and event["station"] in requests:
                return event["station"]
            return original(event, jobs, requests, stopped, revoked)
        with patch.object(reference, "receive", naive), self.assertRaises(ValueError):
            LESSONS[4](reference)


    def test_shared_work_requires_known_prerequisites(self):
        sim = Service("shared", 1)
        station = sim.job("B")
        sim.call("read", {"station":"B"})
        number = sim.gaps["B"]
        sim.call("lookup", {"station":"B","number":number})
        payload = {key:station[key] for key in ("station","permit","ms","epoch")}
        with self.assertRaisesRegex(ValueError, "依赖"):
            sim.call("repeat", {**payload, "operation":"repeat", "number":number})
        self.assertNotIn("B", sim.writes)

    def test_report_can_use_a_verified_reread(self):
        from station.judge import grade
        sim = Service("complete")
        answers = {}
        for station in ("A","B"):
            sim.call("read", {"station":station})
            second = sim.call("read", {"station":station})
            answers[station] = reference.report(sim.job(station), [second], set())
        self.assertEqual("closed", sim.call("poll", {})["kind"])
        self.assertEqual([], grade(sim,answers))
        answers["A"]["evidence"] = answers["B"]["evidence"]
        self.assertTrue(grade(sim,answers))

    def test_unit_checks_reject_an_unbound_status_receipt_or_manual(self):
        original_submit = reference.submit
        def careless(job, number, call, book):
            def status_ignored(name, **args):
                reply = call(name, **args)
                if name == "status":
                    reply.update(kind="status",station=args["station"],operation=args["operation"])
                return reply
            return original_submit(job,number,status_ignored,book)
        with patch.object(reference, "submit", careless), self.assertRaises(ValueError):
            LESSONS[2](reference)
        original_report = reference.report
        def first_match(job, receipts, revoked):
            first = copy.deepcopy(receipts[0])
            matches = [doc for doc in first["manuals"] if doc["id"] == job["manual"]]
            if matches:
                first["manuals"] = [dict(matches[0], station=job["station"], unit="cps")]
            return original_report(job, [first]+receipts[1:], revoked)
        with patch.object(reference, "report", first_match), self.assertRaises(ValueError):
            LESSONS[3](reference)


    def test_nonempty_lookup_is_not_absence(self):
        for case, station in (("night","B"), ("mixed","A")):
            service = Service(case)
            service.call("read",{"station":station})
            view = dict(number=2, tried=False, allowed=True, remaining=2)
            service.call("plan",{"station":station,"view":view})
            found = service.call("lookup",{"station":station, "number":2})
            self.assertIsNotNone(found["row"])
            for tried in (True,False):
                with self.assertRaises(ValueError):
                    service.call("plan",{"station":station,"view":dict(view,tried=tried)})
            with self.assertRaises(ValueError):
                service.call("lookup",{"station":station,"number":2})
            self.assertFalse(service.writes)

    def test_check_detects_missing_ids_and_sorted_rows(self):
        decide = reference.decide
        def lookup_only(view, reply, used):
            return decide(view,reply,used if reply.get("name")=="lookup" else set(used))
        with patch.object(reference, "decide", lookup_only), self.assertRaises(ValueError):
            LESSONS[1](reference)
        report = reference.report
        def sorted_counts(job, receipts, revoked):
            return report(dict(job,expected=sorted(job["expected"])),receipts,revoked)
        with patch.object(reference, "report", sorted_counts), self.assertRaises(ValueError):
            LESSONS[3](reference)


    def test_number_types_and_optional_reference(self):
        inspect = reference.inspect_rows
        def loose(job, rows):
            if type(rows) is list and rows and isinstance(rows[0],dict):
                row = rows[0]
                if row.get("ms")==100.0 and type(row.get("ms")) is float:
                    return {1:60}
            return inspect(job, rows)
        with patch.object(reference, "inspect_rows", loose), self.assertRaises(ValueError):
            LESSONS[0](reference)
        decide = reference.decide
        def need_ref(view, reply, used):
            if reply.get("kind")=="proposal" and "ref" not in reply:
                return "invalid"
            return decide(view, reply, used)
        with patch.object(reference, "decide", need_ref), self.assertRaises(ValueError):
            LESSONS[1](reference)
