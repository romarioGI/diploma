"""Exact checks for convergence and summation of rational Fourier series."""
from fractions import Fraction
from math import comb
from random import Random
import unittest

from sympy import I, Float, Poly, Rational, Symbol, cancel, expand, sqrt, symbols

from tarski.algebra import LimitExceeded
from tarski.generating import fourier_parts, validated


class GeneratingTests(unittest.TestCase):
    def test_cancellation_precedes_the_pole_test(self):
        for factor in ([0, 1], [1, -2], [1, 0, 1], [1, -2, 1]):
            # 2F/(2F-zF), where F may vanish at 0, inside, or on the circle.
            p = [2*v for v in factor]
            q = [a-b for a, b in zip(p + [0], [0] + list(factor))]
            self.assertEqual(validated(p, q), ((1,), (1, Rational(-1, 2))))
        self.assertEqual(validated([0], [0, 1, -1]), ((0,), (1,)))
        self.assertEqual(validated([0, -2, 0], [-4, 0]), ((0, Rational(1, 2)), (1,)))
        self.assertEqual(validated([Fraction(1, 7)], [3]), ((Rational(1, 21),), (1,)))
        # A partial cancellation can leave a pole on the boundary.
        with self.assertRaises(ValueError):
            validated([1, -1], [1, -2, 1])

    def test_closed_disk_and_close_rational_poles(self):
        for q in ([0, 1], [1, -1], [1, 1], [1, 0, 1], [1, 1, 1],
                  [3, -7, 2], [2, -1, 2, -1]):
            with self.subTest(q=q), self.assertRaisesRegex(ValueError, "полюс"):
                validated([1], q)
        n = 10**120
        self.assertEqual(validated([1], [n, n-1])[1][-1], Rational(n-1, n))
        with self.assertRaises(ValueError):
            validated([1], [n, n+1])
        q = [comb(32, j) * Rational(-1, 2)**j for j in range(33)]
        self.assertEqual(validated([1], q)[1], tuple(q))

    def test_schur_against_prescribed_complex_roots(self):
        rng = Random(260118)
        z = Symbol("z")
        # Factors with roots 1/(a±ib), independent of the Schur recursion.
        for _ in range(40):
            q, valid = Poly(1, z), True
            for _ in range(rng.randint(1, 4)):
                a, b = Rational(rng.randint(-5, 5), 5), Rational(rng.randint(1, 6), 5)
                radius_sq = a*a + b*b
                valid = valid and radius_sq < 1
                q *= Poly(1 - 2*a*z + radius_sq*z**2, z)
            coeffs = tuple(q.all_coeffs()[::-1])
            with self.subTest(q=q):
                if valid:
                    self.assertEqual(validated([1], coeffs)[1], coeffs)
                else:
                    with self.assertRaises(ValueError):
                        validated([1], coeffs)

    def test_geometric_sum_and_polynomial_harmonics(self):
        c, s = symbols("c s")
        self.assertEqual(fourier_parts([1], [1, Rational(-1, 2)], c, s),
                         (1 - c/2, s/2, Rational(5, 4) - c))
        self.assertEqual(fourier_parts([0, 0, 1], [1], c, s),
                         (2*c*c-1, 2*c*s, 1))
        self.assertEqual(fourier_parts([0], [2, 3], c, s), (0, 0, 1))

    def test_complex_evaluation_on_both_arcs_and_special_points(self):
        for p, q in (([3, -2, 1, 4], [2, -1]),
                     ([1, 1], [1, -1, Rational(1, 4)]),  # a repeated pole at 2
                     ([1], [2, 0, 0, 1])):
            for c, s in ((1, 0), (-1, 0), (0, 1), (0, -1),
                         (Rational(3, 5), Rational(-4, 5)), (Rational(5, 13), Rational(12, 13))):
                z = c + I*s
                num = sum(v*z**j for j, v in enumerate(p))
                den = sum(v*z**j for j, v in enumerate(q))
                a, b, d = fourier_parts(p, q, c, s)
                self.assertGreater(d, 0)
                self.assertEqual(expand((a + I*b) * den - num * d), 0)

    def test_symbolic_half_angle(self):
        t = Symbol("t")
        c, s = (1 - t**2)/(1 + t**2), 2*t/(1 + t**2)
        a, b, d = fourier_parts([1], [1, -1, Rational(1, 4)], c, s)
        z = c + I*s
        self.assertEqual(cancel((a + I*b) / d - 1/(1-z/2)**2), 0)

    def test_unsupported_coefficients_and_coordinates(self):
        for bad in ([], [0.1], [Float("0.1")], [True], [sqrt(2)], ["1/2"], [Symbol("r")], None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validated(bad, [1])
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validated([1], bad)
        with self.assertRaises(ValueError):
            validated([0], [0, 0])
        with self.assertRaises(LimitExceeded):
            validated([0]*33 + [1], [1])
        for c, s in ((1, 1), (1.0, 0), (I, 0)):
            with self.subTest(c=c, s=s), self.assertRaises(ValueError):
                fourier_parts([1], [1], c, s)
