"""Both branches and all comparisons with an affine function."""
import unittest
from random import Random

import sympy as sp

from tarski.algebra import SIGNS
from tarski.engine import evaluate, polynomials, substitute
from tarski.nash_range import compare
from tarski.syntax import render


class RangeTests(unittest.TestCase):
    def check(self, probes, m, n, signs):
        for op, allowed in SIGNS.items():
            for kind in ("exists", "forall"):
                expected = bool(signs & allowed) if kind == "exists" else signs <= allowed
                self.assertIs(compare(probes, m, n, op, kind), expected, (probes, m, n, op, kind))

    def test_lines_and_parabolas(self):
        self.check([1, 3, 5, 7, 9], 2, 1, {0})
        self.check([1, 3, 5, 7, 9], 2, 0, {1})
        self.check([1, 3, 5, 7, 9], -1, 0, {-1, 0, 1})
        self.check([0, 1, 4, 9, 16], 4, -4, {0, 1})
        self.check([0, -1, -4, -9, -16], -4, 5, {-1})
        self.check([0, -1, -4, -9, -16], -4, 3, {-1, 0, 1})

    def test_crossings_and_contact(self):
        for k in (-1, 1):
            # f(t)=2t+1+k sqrt(40(t-2)^2+9).
            probes = [2*i+1+k*y for i, y in enumerate([13, 7, 3, 7, 13])]
            self.check(probes, 2, 1+3*k, {0, k})
            self.check(probes, 2, 1-3*k, {k})
            self.check(probes, 2, 1+4*k, {-1, 0, 1})
            self.check(probes, 2, 1-4*k, {k})
            self.check(probes, 9, 123, {-1, 0, 1})
            # At t=3 the slope of the square root is 40/7.
            self.check(probes, 2+k*sp.Rational(40, 7), 1-k*sp.Rational(71, 7), {0, k})

    def test_extrema_of_shifted_branches(self):
        # Independent oracle. After translating the vertex and orienting
        # the graph upwards, the function is M*t+N+|k| sqrt(A*t²+G).
        # When M² < A*k² its minimum is N + sqrt(G*(k²-M²/A)).
        rng = Random(17017)
        data = [((13, 7, 3, 7, 13), (40, -160, 169)),
                ((27, 23, 31, 45, 61), (316, -516, 729)),
                ((29, 19, 17, 25, 37), (204, -684, 841)),
                ((34, 19, 16, 29, 46), (345, -1140, 1156)),
                ((37, 25, 43, 71, 101), (984, -1728, 1369))]
        for i in range(24):
            y, (A, B, C) = rng.choice(data)
            a, b, k, m, n = (sp.Rational(rng.randint(-61, 61), rng.randint(1, 11))
                             for _ in range(5))
            k = k or sp.Rational(3, 2)
            s = 1 if k > 0 else -1
            probes = [a*t+b+k*y[t] for t in range(5)]
            if i % 2 == 0:
                t = rng.randrange(5)
                m = a+k*sp.Rational(2*A*t+B, 2*y[t])
                n = probes[t]-m*t+rng.choice([0, 0, sp.Rational(1, 1000), sp.Rational(-1, 1000)])
            M, N = s*(a-m), s*(b-n-(a-m)*sp.Rational(B, 2*A))
            signs = {s}
            if M**2 > A*k**2 or (M**2 == A*k**2 and N < 0):
                signs.update({0, -s})
            elif M**2 < A*k**2 and N < 0:
                bound = (C-sp.Rational(B*B, 4*A))*(k*k-M*M/A)
                if bound == N*N:
                    signs.add(0)
                if bound < N*N:
                    signs.update({0, -s})
            self.check(probes, m, n, signs)

    def test_exact_asymptotes(self):
        m, n = sp.symbols("m n")
        # No decimal approximation for the irrational asymptotic slopes.
        for k in (-1, 1):
            probes = [k*y for y in (13, 7, 3, 7, 13)]
            for op, allowed in SIGNS.items():
                for kind in ("exists", "forall"):
                    q = compare(probes, m, n, op, kind)
                    for slope in (-sp.sqrt(40), sp.sqrt(40)):
                        for shift, signs in [(0, {k}), (-k, {k}), (k, {-1, 0, 1})]:
                            env = {m: slope, n: -2*slope+shift}
                            observed = evaluate(q, {p: int(sp.sign(p.xreplace(env).expand()))
                                                    for p in polynomials(q)})
                            want = bool(signs & allowed) if kind == "exists" else signs <= allowed
                            self.assertIs(observed, want, (k, op, kind, slope, shift))

    def test_uses_only_original_probes(self):
        p = sp.symbols("p:5")
        q = compare(p, 0, 3, "=", "exists")
        self.assertEqual(set().union(*(v.free_symbols for v in polynomials(q))), set(p))
        self.assertNotIn("exists", render(q))
        for values, expected in [([13, 7, 3, 7, 13], True), ([-13, -7, -3, -7, -13], False),
                                 ([0]*5, False), ([3]*5, True), ([0, 1, 4, 9, 16], True)]:
            self.assertIs(substitute(q, dict(zip(p, values))), expected)

    def test_input_validation(self):
        for args in [([1]*4, 0, 0, "=", "exists"), ([0]*5, 0, 0, "==", "exists"),
                     ([1]*5, 0, 0, "=", "some")]:
            with self.assertRaises(ValueError):
                compare(*args)
