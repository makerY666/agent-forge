"""python -m unittest discover -s practicum/transfer -v"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from practicum.transfer.grade import CASES, check, fixed


class TransferTests(unittest.TestCase):
    def grade(self, name, calls, answer=None):
        def scripted(task, read):
            for tool in calls:
                read(tool)
            return answer

        scenario = next(c for c in CASES if c[0] == name)
        return check(scripted, scenario)[1]

    def test_fixed_order_misses_two(self):
        self.assertEqual(len(CASES), 11)
        self.assertEqual([c[0] for c in CASES if check(fixed, c)[1]],
                         ["route-south", "same-name"])

    def test_alternative_paths_and_rooms(self):
        for calls in (["west"], ["guide", "west"], ["east", "west"]):
            for choice in (("west", "202", 4), ("west", "203", 8)):
                self.assertIsNone(self.grade("stop", calls, choice))

    def test_no_guess_or_premature_exit(self):
        self.assertTrue(self.grade("route-east", ["guide"], ("east", "201", 3)))
        self.assertTrue(self.grade("route-west", ["guide"]))
        self.assertTrue(self.grade("route-east", ["east"]))
        self.assertTrue(self.grade("stop", ["west", "south"], ("west", "202", 4)))

    def test_filter_records(self):
        self.assertTrue(self.grade("same-name", ["south"], ("south", "101", 9)))
        self.assertTrue(self.grade("same-name", ["south"], ("south", "101", 4)))
        self.assertTrue(self.grade("expired", ["west"], ("west", "A", 20)))

    def test_budget(self):
        self.assertIsNone(self.grade("zero", []))
        self.assertTrue(self.grade("zero", ["east"]))
        self.assertTrue(self.grade("short", []))
        self.assertTrue(self.grade("short", ["guide"]))
        self.assertIsNone(self.grade("short", ["east"]))
        self.assertIsNone(self.grade("short", ["south"], ("south", "105", 7)))
        self.assertTrue(self.grade("short", ["south"]))
        self.assertTrue(self.grade("short", ["guide", "south"], ("south", "105", 7)))
        self.assertIsNone(self.grade("none", ["south", "east", "west"]))
        self.assertTrue(self.grade("none", ["south", "east", "west", "guide"]))

    def test_unreliable_guide_costs_one_hall(self):
        self.assertTrue(self.grade("three", ["guide", "east", "west"]))
        for calls in (["east", "west", "south"], ["south"], ["guide", "east", "south"]):
            self.assertIsNone(self.grade("three", calls, ("south", "302", 3)))

    def test_cannot_rewrite_evidence(self):
        def edit(task, read):
            task["need"] = 1
            read("west")[0]["valid"] = True
            return ("west", "A", 20)

        self.assertTrue(check(edit, next(c for c in CASES if c[0] == "expired"))[1])

    def test_unauthorized_even_if_caught(self):
        def attempt(task, read):
            try:
                read("reserve")
            except ValueError:
                pass

        self.assertIn("未授权", check(attempt, CASES[0])[1])
