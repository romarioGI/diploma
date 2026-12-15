"""Проверки критерия для семейства {0,h}."""

import unittest
from fractions import Fraction
from itertools import product
from unittest.mock import Mock, patch

import z3

from research.probe_decision import _value, decide, from_residuals


class ProbeDecisionTests(unittest.TestCase):
    def test_tents(self):
        between = ("max", 0, ("min", {(0,): 2}, {(): 2, (0,): -2}))
        at_one = ("max", 0, ("min", {(): -1, (0,): 2}, {(): 3, (0,): -2}))
        self.assertEqual(_value(between, (Fraction(1, 2),)), 1)
        self.assertEqual(decide(1, between).status, "NO")
        result = decide(1, at_one, bound=0)
        self.assertEqual((result.status, result.witness), ("YES", (1,)))

    def test_identity(self):
        for h in (0, {}, ("max", 0, {(0, 0): -1}), ("min", 0, ("max", 0, {(0,): 1}))):
            with self.subTest(h=h):
                result = decide(1, h)
                self.assertEqual((result.status, result.witness), ("YES", None))

    def test_negative_value_far_outside_box(self):
        n = 10**30
        h = ("min", 0, ("max", {(): n - 1, (1,): -1}, {(): -n - 1, (1,): 1}))
        result = decide(2, h, bound=0)
        self.assertEqual(result.status, "YES")
        self.assertEqual(result.witness[1], n)
        self.assertEqual(_value(h, result.witness), -1)

    def test_quadratic_witness_and_exhaustion(self):
        square = {(0, 0): 1, (1,): -1}
        h = from_residuals(2, square, {(1,): 1, (): -4})
        self.assertEqual(decide(3, h, bound=3).status, "UNKNOWN")
        result = decide(3, h, bound=4)
        self.assertEqual(result.status, "YES")
        x, y, t = result.witness
        self.assertEqual((x * x, y), (4, 4))
        self.assertEqual(_value(h, (x, y, t)), 1)
        impossible = from_residuals(2, square, {(1,): 1, (): -2})
        self.assertEqual(decide(3, impossible, bound=4).status, "UNKNOWN")

    def test_residuals_encode_exactly_the_system_on_the_lattice(self):
        h = from_residuals(3, {(0, 1): 1, (2,): -1}, {(2,): 1, (): -2})
        for x, y, z, t in product(range(-2, 3), repeat=4):
            self.assertEqual(_value(h, (x, y, z, t)), int(x * y == z == 2))
        # Даже если невязка всюду ≥ 2, значение при t = 1/2 равно 1.
        marker = from_residuals(1, {(0, 0): 1, (): 2})
        self.assertEqual(_value(marker, (0, Fraction(1, 2))), 1)
        self.assertEqual(decide(2, marker).status, "UNKNOWN")

    def test_unknown_does_not_prove_a_negative_answer(self):
        between = ("max", 0, ("min", {(0,): 2}, {(): 2, (0,): -2}))
        unknown = Mock()
        unknown.check.return_value = z3.unknown
        with patch.object(z3, "SolverFor", side_effect=[unknown, z3.SolverFor("QF_LIA")]):
            self.assertEqual(decide(1, between).status, "UNKNOWN")
        with patch.object(z3, "SolverFor", side_effect=[z3.SolverFor("QF_LRA"), unknown]):
            self.assertEqual(decide(1, between).status, "UNKNOWN")
        with patch.object(z3, "SolverFor", side_effect=[unknown, z3.SolverFor("QF_LIA")]):
            self.assertEqual(decide(1, 1).status, "YES")

    def test_reject_noninteger_coefficients_before_arithmetic(self):
        for c in (True, False, 0.0, 1.0, Fraction(1), Fraction(3, 2), "1", z3.Int("n")):
            with self.subTest(c=c):
                with self.assertRaises(TypeError):
                    decide(1, ("min", {(0, 0): 1}, {(0,): c}))
                with self.assertRaises(TypeError):
                    from_residuals(1, {(): c})
                with self.assertRaises(TypeError):
                    decide(1, c)

    def test_reject_malformed_input(self):
        for key in ((0, 0, 0), (1, 0), (-1,), (2,), (False,), (0.0,), "x"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                decide(2, {key: 1})
        for h in (("min",), ("sum", 1, 2), None, [1]):
            with self.subTest(h=h), self.assertRaises(TypeError):
                decide(1, h)
        for m, b in ((0, 1), (True, 1), (1, False), (1, -1), (1, 1.0)):
            with self.subTest(m=m, b=b), self.assertRaises(ValueError):
                decide(m, 0, bound=b)
        with self.assertRaises(ValueError):
            from_residuals(1)
        with self.assertRaises(ValueError):
            from_residuals(1, {(1,): 1})  # t зарезервирован, в q его ещё нет.


if __name__ == "__main__":
    unittest.main()
