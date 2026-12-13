"""Reconstruction checks against independent arithmetic modulo z^N."""
from fractions import Fraction
from itertools import repeat
from random import Random
from unittest import TestCase

from sympy import I, Float, Poly, QQ, Rational, Symbol, im, re, sqrt

from tarski.algebra import LimitExceeded
from tarski.convergence import convergence_locus
from tarski.pade import MAX_PREFIX, reconstruct, reconstruct_pair, reconstruct_quadratic

Z = Symbol("z")
U = (3+4*I)/5


def _series(p, q, count):
    p, q = (Poly.from_list(list(values)[::-1], Z, domain=QQ) for values in (p, q))
    modulus = Poly(Z**count, Z, domain=QQ)
    series = (p*q.invert(modulus)).rem(modulus)
    return [series.nth(k) for k in range(count)]


def _observe(pa, pb, q, count):
    a = _series(pa, q, count)
    b = _series(pb, q, count)
    return a, [a[k]*re(U**k) + b[k]*im(U**k) for k in range(count)]


class ReconstructionTests(TestCase):
    def test_exact_and_nonunique_denominators(self):
        self.assertEqual(reconstruct([0, 0, 1, 0, 1], 2, 2), ((0, 0, 1), (1, 0, -1)))
        self.assertEqual(reconstruct([1]*9, 4, 4), ((1,), (1, -1)))
        self.assertEqual(reconstruct([0]*9, 4, 4), ((0,), (1,)))
        self.assertEqual(reconstruct([3, -2, 0, 0], 2, 0), ((3, -2), (1,)))
        self.assertEqual(reconstruct([2], 0, 0), ((2,), (1,)))
        self.assertEqual(reconstruct([1, 0, 0, 2], 0, 3), ((1,), (1, 0, 0, -2)))
        self.assertEqual(reconstruct([1]+[0]*31+[1], 0, 32),
                         ((1,), (1,)+(0,)*31+(-1,)))
        a = (Fraction(1, 2**k) for k in range(10))
        p, q = reconstruct(a, 2, 3)
        self.assertEqual((p, q), ((1,), (1, -Rational(1, 2))))
        self.assertTrue(all(isinstance(x, Rational) for x in p+q))

    def test_bad_prefix_or_degree(self):
        for values, n, d in (([0, 1], 0, 1), ([0, 1, 2], 1, 2), ([1, 1, 2], 0, 1),
                             ([1, 2], 0, 0), ([0], -1, 0), ([1], 0, True), ([1], 0.0, 0)):
            with self.subTest(values=values, n=n, d=d), self.assertRaises(ValueError):
                reconstruct(values, n, d)
        for bad in ([True], [0.1], [Float("0.5")], [sqrt(2)], [Z], ["1/2"], None, {1, 2}, {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                reconstruct(bad, 0, 0)
        for n, d in ((33, 0), (0, 33), (0, 0)):
            with self.assertRaises(LimitExceeded):
                reconstruct(repeat(0), n, d)
        self.assertEqual(reconstruct([1]*MAX_PREFIX, 0, 1), ((1,), (1, -1)))

    def test_pair_and_convergence(self):
        values = [0, 0, Rational(24, 25), 0, -Rational(336, 625)]
        triple = reconstruct_pair([0]*5, values, 2, 2)
        self.assertEqual(triple, ((0,), (0, 0, 1), (1, 0, -1)))
        self.assertEqual(convergence_locus(*triple)["count"], 4)
        self.assertEqual(reconstruct_pair([2], [2], 0, 0), ((2,), (0,), (1,)))
        self.assertEqual(reconstruct_pair([2, 0], [2, 3], 1, 0, cosine=0, sine=1),
                         ((2,), (0, 3), (1,)))

    def test_invisible_constant_and_sharp_prefix(self):
        # b_0 changes from 1 to 2. Multiplication by sin(0) hides this.
        one = _observe([0], [1], [1, 0, -1], 5)
        two = _observe([0], [2], [1, 0, -Rational(1, 2)], 5)
        self.assertEqual(one[1][:-1], two[1][:-1])
        self.assertNotEqual(one[1][-1], two[1][-1])
        with self.assertRaises(ValueError):
            reconstruct_pair(one[0][:-1], one[1][:-1], 0, 2)
        singular = reconstruct_pair(*one, 0, 2)
        regular = reconstruct_pair(*two, 0, 2)
        self.assertEqual(singular[1], (1,))
        self.assertEqual(regular[1], (2,))
        self.assertEqual(convergence_locus(*singular)["count"], 4)
        self.assertEqual(convergence_locus(*regular)["kind"], "all")

    def test_inconsistent_observations(self):
        for a, v, m, d in (
            ([1], [2], 0, 0), ([1], [1, 0], 0, 0), ([1, 0], [1, 1], 0, 0),
            # Individually reconstructible, but the common denominator is too large.
            ([1, 1, 1], [1, Rational(7, 5), Rational(41, 25)], 1, 1),
            # Lifting A=1 to the common denominator raises its degree.
            ([1, 0, 0], [1, Rational(4, 5), Rational(24, 25)], 0, 1),
            # No choice of b_0 can make z+b_0(1-z²) constant.
            ([0]*5, [0, Rational(4, 5), 0, Rational(44, 125), 0], 0, 2),
        ):
            with self.subTest(a=a, v=v), self.assertRaises(ValueError):
                reconstruct_pair(a, v, m, d)
        for x, y in ((1, 0), (0, 1), (2, 1), (0.0, 1), (False, 1)):
            with self.subTest(x=x, y=y), self.assertRaises(ValueError):
                reconstruct_pair([1, 0, 0], [1, 0, 0], 2, 0, cosine=x, sine=y)
        # The sine may vanish *after* the guaranteed prefix.
        self.assertEqual(reconstruct_pair([0]*3, [0, 1, 0], 1, 0, cosine=0, sine=1),
                         ((0,), (0, 1), (1,)))
        with self.assertRaises(ValueError):
            reconstruct_pair([0]*3, [0, 1, 1], 1, 0, cosine=0, sine=1)

    def test_one_quadratic_phase(self):
        samples = [(0, 0), (0, 0), (0, Fraction(4, 9)), (0, 0), (0, -Fraction(56, 81))]
        self.assertEqual(reconstruct_quadratic(iter(samples), 2, 2),
                         ((0,), (0, 0, 1), (1, 0, -1)))
        self.assertEqual(reconstruct_quadratic(samples, 0, 2), ((0,), (1,), (1, 0, -1)))
        self.assertEqual(reconstruct_quadratic([(3, 0)], 0, 0), ((3,), (0,), (1,)))
        # Generate the samples by direct powers in Q(i,√2), not the recurrence.
        u = (1+2*I*sqrt(2))/3
        pa, pb, q = (0, 1), (0, -1), (1, 0, 0, 0, -1)
        a, b = (_series(p, q, 12) for p in (pa, pb))
        observed = [(a[k]*re(u**k), b[k]*im(u**k)/sqrt(2)) for k in range(12)]
        recovered = reconstruct_quadratic(observed, 1, 4)
        self.assertEqual(recovered, (pa, pb, q))
        self.assertEqual(convergence_locus(*recovered)["count"], 2)

    def test_quadratic_phase_rejects_bad_samples(self):
        for bad in ([(0, 1)], [(1,)], [(1, 2, 3)], [1], [(1.0, 0)], [(1, True)],
                    [(1, sqrt(2))], [(1, 0), (0, 1)], [(1, 0), (1, 0)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                reconstruct_quadratic(bad, 0, 0)
        with self.assertRaises(ValueError):
            reconstruct_quadratic([(0, 0)]*4, 0, 2)
        with self.assertRaises(ValueError):
            reconstruct_quadratic([(0, 0)]*5+[(0, 1)], 0, 2)
        with self.assertRaises(LimitExceeded):
            reconstruct_quadratic(repeat((0, 0)), 1, 1)

    def test_pairs_with_cancellations_poles_and_overspecified_bounds(self):
        rng = Random(405)
        for m in range(5):
            for d in range(5):
                for extra in (0, 3):
                    pa, pb = ([rng.randint(-2, 2) for _ in range(m+1)] for _ in range(2))
                    q = [rng.choice([-3, 1, 2])] + [rng.randint(-2, 2) for _ in range(d)]
                    count = max(m+d, 2*d)+1+extra
                    a, values = _observe(pa, pb, q, count)
                    ra, rb, rq = reconstruct_pair(a, values, m, d)
                    with self.subTest(pa=pa, pb=pb, q=q):
                        self.assertEqual(rq[0], 1)
                        self.assertLessEqual(max(len(ra), len(rb)), m+1)
                        self.assertLessEqual(len(rq), d+1)
                        self.assertEqual(_series(ra, rq, count+6), _series(pa, q, count+6))
                        self.assertEqual(_series(rb, rq, count+6)[1:], _series(pb, q, count+6)[1:])
