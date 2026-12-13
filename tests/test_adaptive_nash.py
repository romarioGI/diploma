"""Verify exact node selection and count actual oracle calls."""
from fractions import Fraction
from unittest import TestCase

from sympy import Matrix, Rational, sqrt

from examples.adaptive_nash import Y, _has_common_real_root, next_node, probe


class AdaptiveNashTests(TestCase):
    def check_calls(self, degree, f, expected):
        calls = []

        def oracle(t):
            calls.append(t)
            return f(t)

        history = probe(degree, oracle)
        self.assertEqual(calls, list(expected))
        self.assertEqual(history, [(t, f(t)) for t in calls])
        self.assertLessEqual(len(calls), degree*(degree+3)//2)
        self.assertTrue(all(0 <= t <= degree**2 for t in calls))
        self.assertIsNone(next_node(degree, history))
        # Independently check the row rank in a different monomial order.
        rows = [[t**i * u**j for i in range(degree+1) for j in range(degree-i+1)]
                for t, u in history]
        self.assertEqual(Matrix(rows).rank(), len(history))

    def test_two_ninth_queries(self):
        for b, last in [(-12, 9), (-11, 8)]:
            with self.subTest(b=b):
                self.check_calls(3, lambda t: t**3 + b*t**2, [*range(8), last])

    def test_full_budget(self):
        self.check_calls(1, lambda t: Fraction(1-2*t, 3), range(2))
        self.check_calls(2, lambda t: t**2, range(5))
        self.check_calls(4, lambda t: t**4, range(14))

    def test_early_stop_on_lower_degree(self):
        self.check_calls(2, lambda t: 0, range(3))
        self.check_calls(3, lambda t: t**2, range(7))
        self.check_calls(4, lambda t: Rational(1, 1+t*t), range(12))

    def test_common_real_root(self):
        self.assertTrue(_has_common_real_root([]))
        self.assertTrue(_has_common_real_root([0, 0]))
        self.assertFalse(_has_common_real_root([0, 5, Y**2-2]))
        self.assertTrue(_has_common_real_root([0, (Y**2-2)**2, Y*(Y**2-2)]))
        self.assertFalse(_has_common_real_root([Y**2+1, Y*(Y**2+1)]))
        self.assertFalse(_has_common_real_root([Y, Y+Rational(1, 10**80)]))

    def test_singular_meeting_on_one_irreducible_curve(self):
        # The two analytic branches ±t*sqrt(3*t**2+1) share the first
        # point, but at t=1 their values are 2 and -2.
        self.assertEqual(next_node(4, [(0, 0)]), 1)
        for y in [2, -2]:
            self.assertEqual(next_node(4, [(0, 0), (1, y)]), 2)

    def test_rational_history_and_quadratic_ambiguity(self):
        # sqrt(40*t**2+9) and 2*t**2+5 give the same four answers.
        points = [(-2, 13), (-1, 7), (1, 7), (2, 13)]
        self.assertEqual(next_node(2, points), 0)
        self.assertEqual(next_node(2, [(Fraction(1, 2), 0), (0, 1)]), 1)

    def test_impossible_answers_do_not_require_a_membership_test(self):
        # Three zeros force the line Y=0 as a factor of every quadratic.
        # The outlying value forbids a single analytic branch.
        self.check_calls(2, lambda t: int(t == 1), range(4))
        # Repeated points can also cause rank loss in a supplied history.
        self.assertEqual(next_node(2, [(0, 0), (0, 0)]), 1)
        self.assertEqual(next_node(2, [(0, 0), (0, 1)]), 1)
        # The budget applies even if some unsampled node would qualify.
        self.assertIsNone(next_node(1, [(-1, 0), (-1, 1)]))

    def test_exact_input_only(self):
        for degree in (0, -1, True, 2.0):
            with self.subTest(degree=degree), self.assertRaises(ValueError):
                next_node(degree, [])
        for value in (0.25, False, sqrt(2), "1/2"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                next_node(3, [(0, value)])
