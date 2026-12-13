"""Verify square partitions from their exact coordinates, independently of SVG."""
from fractions import Fraction as Q
from itertools import product
import json
import re
from unittest import TestCase
from xml.etree import ElementTree

from examples.extensions import SQUARE, draw_square
from tarski.functions import calculate as solve_functions
from tarski.partition import calculate, demonstration
from tarski.web import html


class PartitionTests(TestCase):
    def test_from_solver(self):
        query = SQUARE.replace("24", "7/2").replace("chi(f>0)=0", "chi(f>0)=-1").replace("-3", "-1")
        solution = solve_functions(dict(formula=query, dimension="2"))
        rows = solution["steps"][0]["witness"]
        drawing = draw_square(rows, dict(mode="partition", parts="4"))
        self.assertEqual(drawing["length"], "7/2")
        self.verify(drawing, chi=-1, points=3, k=4)

    def test_example(self):
        data = calculate({"mode": "partition"})
        self.assertEqual((data["length"], data["points"], data["chi"]), ("24", 4, 0))
        self.assertEqual([s["before"] for s in data["strips"]], [-2, -1, 0])
        self.assertEqual(data["removed_count"], 0)
        self.assertEqual(len(data["transfers"]), 1)
        self.assertIn("Перенос 3 → 1    (7/10, 2/3)", demonstration(data))
        self.assertEqual([s["final"] for s in data["strips"]], [-1, -1, -1])

    def test_negative_remainder_and_whole_square(self):
        example = calculate({"parts": "4"})
        self.assertEqual(example["remainder_chi"], -3)
        self.assertEqual(example["removed_count"], 1)
        self.assertEqual(example["target_chi"], -1)
        whole = calculate({"length": "0", "points": "0"})
        self.assertEqual(whole["removed_count"], 1)
        self.assertEqual(whole["target_chi"], 0)
        self.assertEqual(whole["segments"], [])

    def test_witnesses(self):
        for length, chi, points, k in product(("1/19", "3,5", "32"), (-16, -1, 0, 5, 16),
                                               (0, 3, 24), range(2, 9)):
            with self.subTest(length=length, chi=chi, points=points, k=k):
                data = calculate(dict(length=length, chi=str(chi), points=str(points), parts=str(k)))
                self.assertEqual(Q(data["length"]), Q(length.replace(",", ".")))
                self.verify(data, chi, points, k)

    def verify(self, data, chi, points, k):
        segments = {Q(s["x"]): Q(s["y"]) for s in data["segments"]}
        self.assertEqual(len(segments), len(data["segments"]))
        self.assertEqual(sum(segments.values()), Q(data["length"]))
        self.assertTrue(all(0 < x < 1 and 0 < y <= 1 for x, y in segments.items()))
        # Half-open strips and segments contribute zero. Only the closed
        # strip contributes one. Point membership can then be checked directly.
        values = [0] * (k - 1) + [1]
        seen = set()
        for key in ("holes", "added", "isolated", "removed", "transfers"):
            for p in data[key]:
                xy = x, y = Q(p["x"]), Q(p["y"])
                self.assertNotIn(xy, seen)
                seen.add(xy)
                self.assertTrue(0 < x < 1 and 0 < y < 1)
                self.assertEqual(y < segments.get(x, 0), key == "holes")
                i = int(x * k)
                self.assertEqual(p["source"], i + 1)
                values[i] += 1 if key == "holes" else -1
                if key == "transfers":
                    self.assertTrue(1 <= p["to"] <= k and p["to"] != p["source"])
                    values[p["to"] - 1] += 1
            if key == "isolated":
                self.assertEqual(values, [s["before"] for s in data["strips"]])
        self.assertEqual(len(data["isolated"]), points)
        self.assertEqual(len(data["added"]) - len(data["holes"]), chi)
        self.assertEqual(len(data["removed"]), (1 - points - chi) % k)
        self.assertEqual(values, [(1 - points - chi) // k] * k)
        for i, strip in enumerate(data["strips"]):
            self.assertEqual(Q(strip["left"]), Q(i, k))
            self.assertEqual(Q(strip["right"]), Q(i + 1, k))
            self.assertEqual(strip["final"], values[i])
        self.assertEqual(Q(data["area"]), Q(1, k))

    def test_dynamic_svg_and_json(self):
        data = calculate(dict(length="7/2", points="3", chi="-3", parts="4"))
        passed = json.loads(json.dumps(data))
        report = html(passed)
        self.assertIn(data["result"], report)
        self.assertIn("(1/12, 2/3)", report)
        charts = re.findall(r"<svg.*?</svg>", report, re.DOTALL)
        self.assertEqual(len(charts), 2)
        first, second = map(ElementTree.fromstring, charts)
        self.assertEqual(len(first.findall(".//line")), 4)
        self.assertEqual(len(second.findall(".//line")), 4 + 3)
        self.assertNotIn("<script", report)

    def test_invalid_inputs(self):
        for bad in ({"points": "1/2"}, {"chi": "2.0"}, {"length": "0", "chi": "-1"},
                    {"parts": "0"}, {"parts": "9"}, {"length": "-1"}, {"length": "0/0"},
                    {"length": "<svg>"}, {"points": "25"}, {"chi": "-17"}, {"length": "33"},
                    {"other": "2"}, {"length": 1.0}, {"length": "1" * 10000}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                calculate(bad)
