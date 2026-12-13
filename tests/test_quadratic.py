"""Check the phase predicates before projection, independently of chart selection."""
from unittest import TestCase

import sympy as sp

from tarski.parametric import C, S, paired_graph
from tests.test_elimination import evaluate


R, T, Y = sp.symbols("r t y")
P, Q = sp.Rational(3, 5), sp.Rational(4, 5)


class PairedGraphTests(TestCase):
    def predicate(self, a, b, q):
        args = [tuple(map(sp.sympify, poly)) for poly in (a, b, q)]
        domain = paired_graph(*args)
        graph = paired_graph(*args, Y)

        def check(c, s, value, r=0, t=0):
            env = {C: sp.Rational(c), S: sp.Rational(s), R: sp.Rational(r), T: sp.Rational(t)}
            with self.subTest(point=(c, s), r=r, t=t):
                self.assertEqual(evaluate(domain, env), value is not None)
                for target in ((0, 1, -1) if value is None else (value, value + 1)):
                    self.assertEqual(evaluate(graph, {**env, Y: sp.Rational(target)}), target == value)
        return check

    def test_degree_drop_and_cancellation_on_only_one_stream(self):
        check = self.predicate([1, -1], [1], [1, R, T])
        # Q=(1-z)(1-z/2). The cosine series reduces to 1/(1-z/2),
        # but the sine coefficients do not decay.
        for c, s, value in [(1, 0, 2), (-1, 0, sp.Rational(2, 3)), (0, 1, None)]:
            check(c, s, value, r=-sp.Rational(3, 2), t=sp.Rational(1, 2))
        check(1, 0, None, r=-2, t=1)  # Only one copy of the double pole cancels.
        check(1, 0, 1, r=-1, t=0)
        check(P, Q, 1-P, r=0, t=0)
        # When Q=1-z² the opposite real poles may cancel off the axis.
        odd = self.predicate([0, 1], [0], [1, R, T])
        odd(0, 1, 0, r=0, t=-1)
        odd(1, 0, None, r=0, t=-1)

    def test_fourth_coefficient_is_needed_on_the_boundary(self):
        # At u=(3+4i)/5 the first four terms are 0, 0, 0, -36/5.
        # Neither root of Q lies strictly outside the unit circle.
        check = self.predicate([0, -8], [5, 3], [1, -P, 1])
        check(P, Q, None)
        # A pure sine stream with these poles can only vanish on the axis.
        sine = self.predicate([0], [1], [1, -P, 1])
        sine(1, 0, 0)
        sine(0, 1, None)

    def test_complex_tail_vanishes_but_the_prefix_remains(self):
        # 3+cos x+2 sin x + Σ rⁿ sin(n(x+φ)), exp(iφ)=(3+4i)/5.
        d = (1, -2*P*R, R**2)
        a = (3, 1+3*d[1]+Q*R, d[1]+3*d[2], d[2])
        b = (1, 2-P*R, 2*d[1], 2*d[2])
        check = self.predicate(a, b, d)
        for r in (-2, -1, 0, 1, 2):
            check(P, -Q, 2, r)
            check(-P, Q, 4, r)
            check(1, 0, 4 if not r else None, r)
        # At x=0 the regular sum is 4 + (4r/5)/(1-6r/5+r²).
        check(1, 0, 4+sp.Rational(8, 13), sp.Rational(1, 2))

    def test_binomial_requires_every_residue_class(self):
        # 2 + cos x + Σ r^k (cos((4k+5)x) + sin((4k+6)x)).
        # The two tail frequencies are separate terms in the ordered sum.
        check = self.predicate([2, 1, 0, 0, -2*R, 1-R], [0, 0, 0, 0, 0, 0, 1],
                               [1, 0, 0, 0, -R])
        for r in (-2, -1, 1, 2):
            check(0, 1, 2, r)
            check(0, -1, 2, r)
            check(1, 0, None, r)
            check(P, Q, None, r)
        check(1, 0, 5, sp.Rational(1, 2))
        check(-1, 0, -1, sp.Rational(1, 2))
        # At π/2 every cos((4k+1)x) vanishes, but sin((4k+3)x) is −1.
        two_terms = self.predicate([0, 1], [0, 0, 0, 1], [1, 0, 0, 0, -R])
        two_terms(0, 1, None, 1)
