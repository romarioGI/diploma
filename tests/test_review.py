"""Regression cases found by independent review of the solver and command line."""
import subprocess
import sys
import unittest

from tarski import solve
from tarski.syntax import parse


class ReviewTests(unittest.TestCase):
    def test_leading_minus_in_command_line_math(self):
        for args, expected in [
            (["--sturm", "-x^2+1"], "2"),
            (["--sturm", "x-1", "--weight", "-x"], "-1"),
            (["-x+1>0"], "x - 1 < 0"),
        ]:
            with self.subTest(arguments=args):
                proc = subprocess.run([sys.executable, "-m", "tarski", *args],
                                      capture_output=True, text=True, timeout=20)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(), expected)

    def test_impossible_cases_are_not_presented_as_witnesses(self):
        # Both x² and a² are nonnegative in every real closed field.
        result = solve("exists x. x^2+a^2+1=0")
        self.assertEqual(result["result"], "false")
        for step in result["steps"]:
            self.assertEqual(len(step["branches"]), 1)
            only, = step["branches"]
            self.assertFalse(only["result"])
            self.assertFalse(any(only["truth"]))
        self.assertEqual(solve("exists x. x^2+a^2+1=0", field="acf0")["result"], "true")

    def test_expanded_result_respects_the_input_digit_limit(self):
        # The odd linear coefficient stays coprime to 4 in the discriminant.
        # Its square has 3600, 3601, and 4401 digits, respectively.
        text = "exists x. x^2+({}+1)*x+a=0"
        result = solve(text.format("4*10^1799"), trace=False)["result"]
        parse(result)
        for coefficient in ("10^1800", "10^2200"):
            with self.subTest(coefficient=coefficient), self.assertRaises(ValueError):
                solve(text.format(coefficient), trace=False)

    def test_signs_of_terms_rule_out_incompatible_conditions(self):
        data = solve("exists x. x^2+a^2+b^2=0")
        cases = data["steps"][0]["branches"]
        self.assertEqual([b["solutions"] for b in cases], [1, 0])
        data = solve("exists x. x^2=a and x=b")
        for branch in data["steps"][0]["branches"]:
            if branch["result"]:
                self.assertNotIn("a < 0", branch["condition"])
        # Positive and negative terms can cancel.
        self.assertNotEqual(solve("exists x. x^2+a^2-b^2=0")["result"], "false")
