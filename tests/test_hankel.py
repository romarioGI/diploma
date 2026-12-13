"""Parametric ordinary sums, including exceptional parameter strata."""
from itertools import product
from random import Random
from unittest import TestCase

import sympy as sp

from tarski.algebra import LimitExceeded
from tarski.hankel import rational_graph
from tarski.syntax import parse, render
from tests.test_elimination import evaluate

a, b, r, y, z = sp.symbols("a b r y z")
half = sp.Rational(1, 2)
GRID = (-2, -1, -half, 0, half, 1, 2)


def coefficients(p):
    return sp.Poly(p, z).all_coeffs()[::-1]


class HankelTests(TestCase):
    def check(self, numerator, denominator, parameters, reference, grid=GRID):
        p, q = map(coefficients, (numerator, denominator))
        convergence = rational_graph(p, q)
        graph = rational_graph(p, q, y)
        for args in product(map(sp.Rational, grid), repeat=len(parameters)):
            subs = dict(zip(parameters, args))
            expected = reference(*args)
            with self.subTest(parameters=args):
                self.assertEqual(evaluate(convergence, subs), expected is not None)
                trials = (0, 1) if expected is None else (expected, expected + 1)
                for target in trials:
                    self.assertEqual(evaluate(graph, {**subs, y: sp.Rational(target)}),
                                     target == expected)

    def test_constants_zero_and_polynomial_prefix(self):
        self.assertIs(rational_graph([0], [1, -1], 0), True)
        self.assertIs(rational_graph([1], [1, -1]), False)
        self.assertIs(rational_graph([1], [1, 1]), False)
        self.assertIs(rational_graph([1], [1, 0, -4]), False)
        self.assertIs(rational_graph([0, 1, 0], [-2, 0], -half), True)
        self.check((1-z)*(a + 3*z**5), 1-z, (a,), lambda x: x + 3)
        self.check(1-z**4, 1-r*z, (r,),
                   lambda t: 4 if t == 1 else 0 if abs(t) <= 1 else None)

    def test_specialization_cancels_repeated_poles(self):
        # The fixed root at one must cancel with its full multiplicity.
        self.check((1-a*z)**2, (1-z)**2 * (1-r*z), (a, r),
                   lambda x, t: 1/(1-t) if x == 1 and abs(t) < 1 else None)
        self.check((1-a*z)**3, (1-z)**3, (a,), lambda x: 1 if x == 1 else None)
        self.check((1-a*z)**4, (1-z)**4, (a,), lambda x: 1 if x == 1 else None)

    def test_fixed_unit_roots_with_a_moving_pole(self):
        self.check(1-a*z, (1-z)*(1-r*z), (a, r),
                   lambda x, t: 1/(1-t) if x == 1 and abs(t) < 1 else None)
        self.check((1-a*z)*(1-b*z)**2, (1-z)*(1+z)**2, (a, b),
                   lambda x, t: 1 if (x, t) == (1, -1) else None)
        self.check(a, (1-z)*(1+r*z), (a, r), lambda x, t: 0 if not x else None)

    def test_zero_leading_minor_does_not_end_the_rank_search(self):
        # L=3. At a=1 the tail starts with zero but has rank two.
        self.check(1-4*a*z**2, (1-4*z**2)*(1-z**2/4), (a,),
                   lambda x: sp.Rational(4, 3) if x == 1 else None)
        # One cancelled pole leaves a rank-three recurrence.
        self.check(1-a*z, (1-2*z)*(1+z**3/8), (a,),
                   lambda x: sp.Rational(8, 9) if x == 2 else None)

    def test_conjugate_pair_and_double_root(self):
        self.check(1-a*z**2, 1+r**2*z**2, (a, r),
                   lambda x, t: (1-x)/(1+t**2) if abs(t) < 1 or x == -t**2 else None,
                   (*GRID, -4))
        # At a=r=1 the value uses the second derivative.
        self.check((1-a*z)**2, (1-r*z)**2, (a, r),
                   lambda x, t: 1 if x == t else (1-x)**2/(1-t)**2 if abs(t) < 1 else None)

    def test_moving_pole_and_polynomial_target(self):
        # Exact cancellation t=a makes the series constant for arbitrary t.
        self.check(1-a*z, 1-r*z, (a, r),
                   lambda x, t: 1 if x == t else (1-x)/(1-t) if abs(t) < 1 else None)
        condition = rational_graph([a, b], [2, -1], a+b)
        self.assertIs(condition, True)
        # The result can be embedded in the ordinary ordered-ring grammar.
        result = parse(render(rational_graph([a], [1, -r], b**2)))
        self.assertTrue(evaluate(result, {a: sp.Integer(2), b: sp.Integer(-2), r: half}))
        self.assertFalse(evaluate(result, {a: sp.Integer(2), b: sp.Integer(2), r: sp.S.One}))

    def test_independent_known_poles(self):
        # Compare with explicit cancellation of known factors, without using
        # Hankel ranks, a gcd computation, or a second stability recursion.
        rng = Random(782)
        factors = [1-z, 1+2*z, 1-z/2, 1+z**2, 1+z**2/4, 1-3*z+sp.Rational(5, 2)*z**2]
        for _ in range(24):
            choices = [rng.randrange(len(factors)) for _ in range(2)]
            selected = rng.randrange(2)
            i, j = choices[selected], choices[1-selected]
            f, g = factors[i], factors[j]

            def expected(x):
                # The numerator is either exactly f or the nonzero constant 1.
                if j not in (2, 4) or (x == 0 and i not in (2, 4)):
                    return None
                return sp.S.One/((g if x == 1 else g*f).subs(z, 1))

            self.check(1 + a*(f-1), f*g, (a,), expected, (0, 1))

    def test_invalid_or_over_budget_inputs_are_not_decisions(self):
        for bad in [True, 1.0, "a", sp.pi, sp.I, sp.sin(a), a**-1, a*sp.sqrt(2)]:
            with self.subTest(value=bad), self.assertRaises(ValueError):
                rational_graph([bad], [1])
        for bad in [[], [0], [r, 1], [sp.Float(1)]]:
            with self.subTest(value=bad), self.assertRaises(ValueError):
                rational_graph([1], bad)
        with self.assertRaises(ValueError):
            rational_graph([], [1])
        with self.assertRaises(ValueError):
            rational_graph([1], [1], 0.3)
        self.assertIs(rational_graph([0]*34 + [1], [1], 1), True)
        with self.assertRaises(LimitExceeded):
            rational_graph([0]*35 + [1], [1])
        with self.assertRaises(LimitExceeded):
            rational_graph([1], [1, 2, 3, 4, 5, 6])
