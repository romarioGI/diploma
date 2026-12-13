"""Cross-check variation bounds, signed polynomial witnesses and Z3 partitions."""
from fractions import Fraction as Q
from functools import lru_cache
from random import Random
import subprocess
import sys
from unittest import TestCase

from sympy import Poly, Symbol

from examples.responses import _trial, feasible, minimum_degree, solve
from tarski.syntax import parse_term


@lru_cache(None)
def polynomial(text):
    return Poly(parse_term(text), Symbol("t"))


class ResponseTests(TestCase):
    def verify(self, solution, volumes, chi, m):
        rows = solution.regions
        self.assertEqual(len(set(r.bits for r in rows)), len(rows))
        self.assertEqual(sum(r.volume for r in rows), 1)
        self.assertEqual(sum(r.chi for r in rows), 1)
        for row in rows:
            self.assertGreaterEqual(row.volume, 0)
            if m == 1 and not row.volume:
                self.assertGreaterEqual(row.chi, 0)
            p = polynomial(row.polynomial)
            self.assertLessEqual(p.degree(), solution.degree)
            self.assertEqual(row.bits, "".join("1" if p(i) > 0 else "0"
                                                for i in range(1, len(volumes)+1)))
        for i, (u, n) in enumerate(zip(volumes, chi)):
            self.assertEqual(sum(r.volume for r in rows if r.bits[i] == "1"), u)
            self.assertEqual(sum(r.chi for r in rows if r.bits[i] == "1"), n)

    def test_examples(self):
        for u, q, d1, d2 in [
            ([1, 0, 1], [0, -1, 0], None, 2),
            (["3/4", "1/2", "3/4"], [7, -3, 2], 2, 1),
            (["3/4", "1/2", "3/4"], [0, -1, 0], 1, 1),
            (["3/4", "1/4", "3/4"], [0, -1, 0], 2, 2),
            ([1, 1, 1], [1, 0, 1], 2, 1),
            ([0, "1/2", "1/2", 1], [0, 1, 0, 1], 3, 1),
            ([0, "1/2", "1/2", 1, 0], [0, 1, 0, 1, 0], 4, 2),
            ([0, 0], [1, 2], 1, 1), ([0, 0], [2, 2], 0, 0),
            ([1, 1], [3, 3], None, 0), ([-1], [0], None, None),
        ]:
            for m, expected in enumerate((d1, d2), 1):
                with self.subTest(u=u, q=q, m=m):
                    self.assertEqual(minimum_degree(u, q, m), expected)
                    result = solve(u, q, m)
                    if expected is None:
                        self.assertIsNone(result)
                    else:
                        self.assertEqual(result.degree, expected)
                        self.verify(result, list(map(Q, u)), q, m)

    def test_every_bound_against_independent_partitions(self):
        random = Random(1283)
        for m in (1, 2):
            for k in range(1, 6):
                for j in range(5):
                    u = [Q(random.randint(0, 4), 4) for _ in range(k)]
                    q = [random.randint(-5, 5) for _ in range(k)]
                    if m == 1 and not j % 2:
                        q = [abs(b) if a == 0 else 1-abs(b) if a == 1 else b
                             for a, b in zip(u, q)]
                    first = None
                    for d in range(k):
                        result = _trial(u, q, m, d)
                        self.assertEqual(bool(result), feasible(u, q, d, m), (u, q, d, m))
                        if result:
                            self.verify(result, u, q, m)
                            if first is None:
                                first = d
                    self.assertEqual(minimum_degree(u, q, m), first)

    def test_exact_direction_and_large_inputs(self):
        half, delta = Q(1, 2), Q(1, 10**60)
        q = [10**100, -1, 10**100]
        for offset, expected in ((-delta, 2), (0, 2), (delta, 1)):
            u = [Q(3, 4), half + offset, Q(3, 4)]
            self.assertEqual(minimum_degree(u, q), expected)
        self.assertEqual(minimum_degree([0, 1]*500, [0, 1]*500), 999)
        with self.assertRaises(ValueError):
            solve([0]*9, [0]*9)

    def test_invalid_inputs(self):
        for u, q, m in [([], [], 1), ([1], [0, 1], 1), ([1], [0], 0), ([0.5], [0], 2),
                        (["1/0"], [1], 1), ([1], [Q(1, 2)], 1)]:
            with self.subTest(u=u, q=q, m=m), self.assertRaises(ValueError):
                solve(u, q, m)
        with self.assertRaises(ValueError):
            feasible([1], [1], -1)

    def test_cli(self):
        cmd = [sys.executable, "-m", "examples.responses", "--dimension", "2",
               "--volumes", "1", "0", "1", "--chi", "0", "-1", "0"]
        direct = subprocess.check_output(cmd, text=True)
        fast = subprocess.check_output([*cmd, "--fast"], text=True)
        self.assertIn("степень — 2", fast)
        self.assertTrue(direct.startswith(fast))
        self.assertIn("(3-2*t)*(5-2*t)", direct)
        self.assertNotIn("Многочлен", fast)
