"""Public CLI, recovery of free functions and small exact degree certificates."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tarski.nash_qe import calculate, eliminate


class NashCliTests(unittest.TestCase):
    def command(self, *args):
        return subprocess.run([sys.executable, "-m", "tarski", *args], text=True,
                              capture_output=True, timeout=20)

    def test_multiple_sorts_and_export(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)/"nash.html"
            result = self.command("--nash", "T=2", "--nash", "S=1", "--json",
                                  "--html", str(out), "forall T. exists S. "
                                  "every(S(0)=T(0) and S(1)=T(1))")
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["degrees"], {"T": 2, "S": 1})
            self.assertEqual(data["result"], "true")
            self.assertIn("Операторы Нэша", out.read_text(encoding="utf-8"))

    def test_refuse_incompatible_modes_and_duplicate_declarations(self):
        for args in (["--compare"], ["--nash", "T=3"], ["--functions"]):
            result = self.command("--nash", "T=2", *args, "every(T(a)=b)")
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("false", result.stdout)

    def test_quantifier_pair_is_a_single_step(self):
        data = calculate("exists T. forall f. every(T(f)^2=1+f^2 and T(0)=b)", {"T": 2})
        self.assertEqual(data["result"], "every(b^2 - 1 = 0)")
        self.assertEqual(len(data["steps"]), 1)
        self.assertIn("∀f", data["steps"][0]["variable"])

    def test_short_polynomial_witness_and_forced_line(self):
        # A quadratic witness through 5 points need not be unique for D=3.
        n = {"T": 3}
        pairs = " and ".join(f"T({i})={i*i}" for i in range(5))
        self.assertEqual(eliminate(f"exists T. every({pairs})", n), "true")
        line = " and ".join(f"T({i})={i}" for i in range(4))
        self.assertEqual(eliminate(f"exists T. every({line} and T(5)=6)", n), "false")
        self.assertEqual(eliminate(f"exists T. every({line} and T(x)=y)", n),
                         "every(x - y = 0)")

    def test_free_response_source(self):
        formula = "forall f. every(T(f)^2=1+f^2)"
        result = eliminate(formula, {"T": 2})
        for i in range(5):
            self.assertIn(f"T({i})", result)
        self.assertNotIn("qeNash", result)
        self.assertEqual(eliminate(result, {"T": 2}), result)

    def test_errors_are_not_boolean_answers(self):
        for formula in ("every(T(a)=0) and a=0", "exists T. exists T. every(T(a)=0)",
                        "exists T. every(T(0)=T)", "every(T(1,2)=0)"):
            with self.assertRaises(ValueError):
                eliminate(formula, {"T": 2})
        with self.assertRaises(ValueError):
            eliminate("every(T(0)=1)", {"T": 0})
