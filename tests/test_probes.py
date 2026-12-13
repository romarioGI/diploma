"""Check actual oracle usage and reconstruction on both polynomial families."""
import subprocess
import sys
from unittest import TestCase

from sympy import Poly, Rational, Symbol

from examples.probes import EXAMPLE, calculate, identify
from tarski.syntax import parse_term


class ProbeTests(TestCase):
    def test_only_d_plus_one_queries(self):
        for text, family, value in [(EXAMPLE, 1, "250"), ("50*t-24", 0, "226")]:
            calls = []
            hidden = Poly(parse_term(text), Symbol("t"))

            def oracle(x):
                calls.append(x)
                return hidden(x)

            data = identify(2, oracle)
            self.assertEqual(calls, [1, 2, 5])
            self.assertEqual(data["family"], family)
            self.assertEqual(data["answer"], value)
            self.assertEqual(parse_term(data["result"]), hidden.as_expr())
        zero = calculate(2, "0")
        self.assertEqual(zero["comparisons"], [(3, "0", "18")])

    def test_exact_coefficients(self):
        t = Symbol("t")
        for d in range(1, 9):
            p = sum(Rational(j-2, j+1)*t**j for j in range(d))
            for family, polynomial in enumerate((p, t**(2*d)+t**d*p)):
                with self.subTest(dimension=d, family=family):
                    data = calculate(d, str(polynomial))
                    self.assertEqual(data["family"], family)
                    self.assertEqual(parse_term(data["result"]), polynomial.expand())
                    self.assertEqual(len(data["samples"]), d)
                    self.assertTrue(d < data["comparisons"][-1][0] <= 2*d+1)

    def test_bad_promise(self):
        for d, h in ((0, "0"), (9, "0"), (2, "2*t^4"), (2, "t^4+1"), (2, "t^2"),
                     (2, "s"), (2, "t^3"), (2, "exp(t)"), (2, "1/t")):
            with self.subTest(dimension=d, polynomial=h), self.assertRaises(ValueError):
                calculate(d, h)
        with self.assertRaises(ValueError):
            identify(2, lambda i: int(i == 3))

    def test_cli(self):
        output = subprocess.check_output(
            [sys.executable, "-m", "examples.probes", "--dimension", "2", "--polynomial", EXAMPLE],
            text=True)
        self.assertIn("5\t226\t250\t250", output)
        self.assertIn("Проб — 3", output)
