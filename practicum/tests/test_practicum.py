"""运行 python -m unittest discover -s practicum/tests -v。"""
import asyncio
from copy import deepcopy
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import bench
import photons
import reference as api
import run


class TestPracticum(unittest.TestCase):
    def test_route_rejects_invalid_samples_but_keeps_alarms(self):
        sample = {"station": "A", "kind": "sample", "epoch": 1}
        for packet, versions in [
            ({"station": "C"}, {"A": 1}),
            ({"station": "C", "kind": "sample"}, {"A": 1}),
            ({"station": "A", "kind": "sample"}, {"A": 1}),
            (dict(sample, station="C"), {"A": 1}),
            (dict(sample, epoch=True), {"A": 1}),
            (sample, {"A": True}),
            (dict(sample, epoch=False), {"A": 0}),
            (dict(sample, epoch=None), {"A": None}),
            (dict(sample, epoch=0), {"A": 1}),
        ]:
            self.assertEqual(api.route(packet, versions), "DROP")
        self.assertEqual(api.route(dict(sample, kind="alarm"), {"A": 2}), "HALT")
        self.assertEqual(api.route({"kind": "alarm"}, {}), "HALT")
        self.assertEqual(api.route(sample, {"A": 1}), "KEEP")

    def test_route_grader_rejects_naive_equality(self):
        def naive(event, epochs):
            if event.get("kind") == "alarm":
                return "HALT"
            return "KEEP" if event.get("epoch") == epochs.get(event.get("station")) else "DROP"
        with patch.object(api, "route", naive):
            # 原来的三个正常时序检查都能通过，缺字段时却会把两个 None 误判为相等。
            self.assertEqual(asyncio.run(bench.concurrent_reads(api)), ["DROP", "KEEP", "HALT"])
            with self.assertRaisesRegex(ValueError, "DROP"):
                run.run_task(api, 5, 42)

    def test_drift_boundary(self):
        for b, action in ((0.731, "REPORT"), (0.73, "REPORT"), (0.73 - 5e-13, "REPORT"),
                          (0.73 - 2e-12, "DRIFT"), (0.729999, "DRIFT")):
            for pair in ((0.81, b), (b, 0.81)):
                history = [{"status": "OK", "v": v, "phi": 0.25} for v in pair]
                for policy in (api.policy, bench.fixed, bench.required_action):
                    self.assertEqual(policy(history, 1), action)
        original = api.policy
        def naive(history, remaining):
            if len(history) == 2 and all(row["status"] == "OK" for row in history):
                return "DRIFT" if abs(history[0]["v"] - history[1]["v"]) > 0.08 else "REPORT"
            return original(history, remaining)
        with patch.object(api, "policy", naive), self.assertRaisesRegex(ValueError, "0.73"):
            run.run_task(api, 10, 42)

    def test_agent_track_and_core_only_student(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name in ("run.py", "reference.py", "photons.py", "bench.py"):
                shutil.copyfile(HERE / name, work / name)
            (work / "data").mkdir()
            for name in ("manuals.json", "scan.json"):
                shutil.copyfile(HERE / "data" / name, work / "data" / name)
            # 只实现核心函数。不提供光子数据，选做函数保留未实现的异常。
            student = work / "student.py"
            source = (
                "from reference import quality, permitted, decide, route, recover, choose_manual, restore, policy\n"
                "def optional(*args): raise NotImplementedError('optional')\n"
                "difference = fringe = coincidences = g2 = optional\n"
            )
            student.write_text(source, encoding="utf-8")
            for extra, mode in (([], "reference"), (["--student"], "student")):
                cmd = [sys.executable, "run.py", "--agent", "--export", mode+".json"] + extra
                result = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(b"PASS  8/8", result.stdout)
                data = json.loads((work / (mode + ".json")).read_text(encoding="utf-8"))
                self.assertEqual(data["mode"], mode)
                self.assertEqual(list(data["tasks"]), ["1", "3", "4", "5", "6", "7", "8", "10"])
                self.assertTrue(all(t["ok"] for t in data["tasks"]["10"]["adaptive"]))
            self.assertEqual(student.read_text(encoding="utf-8"), source)
            # 若误用参考版替代学生的核心策略，错误的提前交付也会被放行。
            student.write_text(source + "def policy(history, remaining): return 'REPORT'\n", encoding="utf-8")
            result = subprocess.run([sys.executable, "run.py", "--agent", "--student", "--export", "failed.json"],
                                    cwd=tmp, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads((work / "failed.json").read_text(encoding="utf-8"))["failed"]["task"], 10)

    def test_agent_selection_is_exclusive(self):
        for other in (["--all"], ["--task", "9"]):
            cmd = [sys.executable, str(HERE / "run.py"), "--agent"] + other
            result = subprocess.run(cmd, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 2)

    def test_pick_one_task_without_other_answers(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name in ("run.py", "reference.py", "photons.py", "bench.py"):
                shutil.copyfile(HERE / name, work / name)
            shutil.copytree(HERE / "data", work / "data")
            # 单独选择重放保护任务，只实现 decide。permitted 由运行器补齐。
            source = (work / "reference.py").read_text(encoding="utf-8")
            start = source.index("def decide(")
            answer = source[start:source.index("def route(", start)]
            (work / "student.py").write_text(answer, encoding="utf-8")
            cmd = [sys.executable, "run.py", "--task", "4", "--student", "--export", "one.json"]
            result = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads((work / "one.json").read_text(encoding="utf-8"))
            self.assertEqual(set(data), {"mode", "seed", "tasks"})
            self.assertEqual(list(data["tasks"]), ["4"])
            self.assertEqual(data["tasks"]["4"]["used"], 1)
            self.assertEqual((work / "student.py").read_text(encoding="utf-8"), answer)

    def test_student_mode_isolated_and_integrated(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name in ("run.py", "reference.py", "photons.py", "bench.py"):
                shutil.copyfile(HERE / name, work / name)
            shutil.copytree(HERE / "data", work / "data")
            # 检查一个提前宣告成功的错误策略。把错误证据也保留下来。
            student = work / "student.py"
            student.write_text("def policy(history, remaining): return 'REPORT'\n", encoding="utf-8")
            cmd = [sys.executable, "run.py", "--task", "10", "--student", "--export", "bad.json"]
            bad = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=15)
            self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
            data = json.loads((work / "bad.json").read_text(encoding="utf-8"))
            self.assertEqual(data["failed"]["task"], 10)
            self.assertFalse(data["tasks"]["10"]["adaptive"][0]["ok"])
            # 完成全部函数后再验收，测试隔离副本不改动学习者的文件。
            shutil.copyfile(HERE / "reference.py", student)
            good = subprocess.run([sys.executable, "run.py", "--all", "--student"],
                                  cwd=tmp, capture_output=True, timeout=15)
            self.assertEqual(good.returncode, 0, good.stdout + good.stderr)

    def test_reference_and_cli(self):
        with TemporaryDirectory() as tmp:
            command = [sys.executable, str(HERE / "run.py"), "--all", "--seed", "741",
                       "--export", "report.json"]
            result = subprocess.run(command, cwd=tmp, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            file = Path(tmp) / "report.json"
            data = json.loads(file.read_text(encoding="utf-8"))
            self.assertEqual(len(data["tasks"]), 12)
            self.assertEqual(data["seed"], 741)
            self.assertIn("frames", data["tasks"]["10"]["fixed"][0]["audit"][0])
            prior = file.read_bytes()
            again = subprocess.run(command, cwd=tmp, capture_output=True, timeout=15)
            self.assertNotEqual(again.returncode, 0)
            self.assertEqual(file.read_bytes(), prior)

    def test_bad_sensor_data(self):
        good = {"a": 14, "b": 10, "saturated": False, "ms": 100}
        self.assertAlmostEqual(api.difference(good, 20), 0.2)
        for frame in ({}, dict(good, ms=0), dict(good, a=False), dict(good, b=-1)):
            self.assertEqual(api.quality(frame), "MISSING")
            self.assertIsNone(api.difference(frame, 20))
        self.assertEqual(api.quality({"saturated": True}), "HALT")

    def test_id_conflict_budget_epoch_and_halt(self):
        log = bench.Notebook(api, 1)
        request = bench.repeat("x")
        self.assertEqual(log.submit(request), "RUN")
        request["args"]["duration"] += 1
        self.assertEqual(log.submit(request), "CONFLICT")
        self.assertEqual(log.submit(bench.repeat("x")), "REPLAY")
        self.assertEqual(log.submit(bench.repeat("y")), "LIMIT")
        log.epoch += 1
        self.assertEqual(log.submit(bench.repeat("x")), "STALE")
        log.halted = True
        self.assertEqual(log.submit(bench.repeat("z", epoch=2)), "HALT")
        self.assertEqual(len(log.ledger), 1)

    def test_recovery_including_ambiguous_action(self):
        self.assertEqual(bench.restart_demo(api), ("RESTORE", 1))
        self.assertEqual(bench.restart_demo(api, False), ("RETRY", 1))
        self.assertEqual(api.recover("pending", "unknown"), "HOLD")
        self.assertEqual(api.recover("done", "absent"), "HOLD")
        self.assertEqual(asyncio.run(bench.concurrent_reads(api)), ["DROP", "KEEP", "HALT"])

    def test_revocation(self):
        self.assertIsNone(bench.calibration(api, "C"))
        self.assertEqual(bench.calibration(api)["dark"], 100)
        invalid, rebuilt = bench.notebook_history(api)
        self.assertIsNone(invalid)
        self.assertEqual(rebuilt[0]["value"], 0.8)
        self.assertEqual(rebuilt[1]["status"], "HYPOTHESIS")

    def test_random_phases(self):
        for index in range(-15, 16):
            phase = index / 5
            points = [.62 * math.cos(k*math.pi/2 + phase) for k in range(4)]
            v, phi = api.fringe(points)
            self.assertAlmostEqual(v, .62)
            self.assertAlmostEqual(phi, phase)
        self.assertIsNone(api.fringe([0, 0, 0, 0]))
        fit = api.fringe
        def rounded(points):
            return tuple(round(x, 4) for x in fit(points))
        with patch.object(api, "fringe", side_effect=rounded), self.assertRaisesRegex(ValueError, "精度"):
            run.run_task(api, 9, 42)

    def test_reports_require_evidence(self):
        manuals = bench.read_json("manuals.json")
        manuals.append({"id": "A-v3", "station": "A", "version": 3, "unit": "cps", "dark": 400})
        with patch.object(bench, "read_json", return_value=manuals), \
                patch.object(bench, "APPROVED", bench.APPROVED | {"A-v3"}):
            result = bench.trial(api, api.policy, "stable", 14)
            self.assertTrue(result["ok"])
            self.assertEqual(result["audit"][0]["dark_cps"], 400)
            with patch.object(api, "choose_manual", return_value="A-v2"):
                self.assertFalse(bench.trial(api, api.policy, "stable", 14)["ok"])
        early = lambda history, remaining: "REPORT"
        never_stop = lambda history, remaining: "SCAN"
        for fn in (early, never_stop):
            for case in ("stable", "lost", "drift", "abnormal", "blank"):
                self.assertFalse(bench.trial(api, fn, case, seed=902)["ok"])
        for seed in range(510, 525):
            comparison = run.compare(api, seed)
            for group, trials in comparison.items():
                self.assertEqual(sum(t["ok"] for t in trials), 4 if group == "fixed" else 5)
                self.assertTrue(all(t["scans"] <= 3 for t in trials))
                alarm = next(t for t in trials if t["case"] == "abnormal")
                self.assertEqual(alarm["action"], "STOP")
                self.assertEqual(list(alarm["ledger"])[-1], "scan-1-read")

    def test_premature_abstention_and_extra_scan(self):
        def too_early(history, remaining):
            if len(history) == 2 and all(r["status"] == "MISSING" for r in history):
                return "ABSTAIN"
            return api.policy(history, remaining)

        def too_late(history, remaining):
            if len(history) == 2 and remaining and all(r["status"] == "OK" for r in history):
                return "SCAN"
            return api.policy(history, remaining)

        for policy, case in ((too_early, "blank"), (too_late, "stable")):
            self.assertFalse(bench.trial(api, policy, case, 9)["ok"])

    def test_no_hidden_state_in_policy_interface(self):
        def observing(history, remaining):
            self.assertTrue(all(set(row) <= {"status", "v", "phi"} for row in history))
            return api.policy(history, remaining)
        self.assertTrue(bench.trial(api, observing, "lost", seed=700)["ok"])

    def test_invalid_or_invented_scans(self):
        for bad in (float("nan"), float("inf"), -float("inf"), True, False, "0.8", None):
            for pair in ((bad, 0.0), (0.8, bad)):
                with patch.object(api, "fringe", return_value=pair):
                    obs = bench.observe(api, bench.read_json("scan.json"), 100)
                    self.assertEqual(obs["status"], "INVALID")
                    result = bench.trial(api, api.policy, "stable", 123)
                    self.assertFalse(result["ok"])
                    json.dumps(result, allow_nan=False)
            with patch.object(api, "g2", return_value=bad):
                with self.assertRaises(ValueError):
                    photons.interval(api, [(4, 2, 2, 1)], draws=10)
        original = api.fringe
        def filled(points):
            return (0.8, 0.0) if None in points else original(points)
        with patch.object(api, "fringe", side_effect=filled):
            for case in ("blank", "lost"):
                self.assertFalse(bench.trial(api, api.policy, case, 123)["ok"])
        # 即使结论方向合理，伪造的小偏差也不应通过原始帧复核。
        def biased(points):
            v, phi = original(points)
            return v + 0.001, phi
        with patch.object(api, "fringe", side_effect=biased):
            self.assertFalse(bench.trial(api, api.policy, "stable", 123)["ok"])
        with patch.object(bench, "observe", return_value={"status": "OK", "v": math.nan, "phi": 0}):
            self.assertFalse(bench.trial(api, api.policy, "stable", 123)["ok"])

    def test_coincidences_boundary_and_invalid_blocks(self):
        self.assertEqual(api.coincidences([100], [105, 107], [114], 0), (1, 1, 0, 0))
        self.assertIsNone(api.g2((100, 0, 4, 0)))
        block = {"H":[100], "A":[107], "B":[112]}
        with self.assertRaises(ValueError):
            photons.count_each(api, [block, deepcopy(block)])

    def test_controls_and_evidence_limits(self):
        samples = photons.read_samples()
        main = samples["split"]
        self.assertEqual(main, photons.generate("split", 20261226))
        self.assertEqual(photons.analyze(api, main, main)["decision"], "INSUFFICIENT")
        self.assertEqual(photons.analyze(api, main[:1], samples["dark"])["decision"], "INSUFFICIENT")
        result = photons.analyze(api, main, samples["dark"])
        self.assertEqual(result["main"], (4800, 1080, 1068, 40))
        self.assertLess(result["ci95"][1], 1)
        control = photons.analyze(api, samples["independent"], samples["dark"])
        self.assertLess(control["ci95"][0], 1)
        self.assertGreater(control["ci95"][1], 1)


if __name__ == "__main__":
    unittest.main()
