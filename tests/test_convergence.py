"""Convergence sets, including phases where the two divergent tails cancel."""
import json
from random import Random
import unittest

from sympy import Poly, Rational, Symbol

from tarski.algebra import LimitExceeded
from tarski.convergence import convergence_locus, phase_polynomial, regular_parts
from tarski.generating import fourier_parts
from tarski.syntax import parse_term


class ConvergenceTests(unittest.TestCase):
    def test_everywhere_and_nowhere(self):
        for a, b, q in [
            ([1], [1], [2, -1]),
            ([0, 0, 2], [1, -8], [-7]),
            ([1, -1], [2, -2], [1, -1]),
            ([0], [0], [1, -1, -1]),
        ]:
            with self.subTest(a=a, b=b, q=q):
                self.assertEqual(convergence_locus(a, b, q),
                                 dict(kind="all", count="infinite", polynomial="0",
                                      pole=True, degree=0, checks=0))
        # Neither cos(nθ) nor cos(nθ)+sin(nθ) tends to zero at any θ.
        for b in ([0], [1]):
            self.assertEqual(convergence_locus([1], b, [1, -1]),
                             dict(kind="empty", count=0, polynomial="1",
                                  pole=False, degree=1, checks=2))

    def test_symbolic_predicate_interface(self):
        for a, b, q, expr, include_pi, degree in [
            ([0], [1], [1, -1], "t", True, 1),
            ([0], [1], [2, -1], "0", True, 0),
            ([1], [0], [1, -1], "1", False, 1),
            ([0, 1], [0, -1], [1, 0, 0, 0, -1], "t^2+2*t-1", False, 4),
        ]:
            with self.subTest(a=a, b=b, q=q):
                g, pole, d, checks = phase_polynomial(a, b, q)
                self.assertIsInstance(g, Poly)
                self.assertEqual(g.gen, Symbol("t"))
                self.assertEqual(g.as_expr(), parse_term(expr))
                self.assertEqual((pole, d, checks), (include_pi, degree, 2*degree))

    def test_cross_cancellation(self):
        # cos((4k+1)θ)-sin((4k+1)θ) vanishes at π/4 and 5π/4.
        result = convergence_locus([0, 1], [0, -1], [1, 0, 0, 0, -1])
        self.assertEqual(json.loads(json.dumps(result)),
                         dict(kind="finite", count=2, polynomial="t^2 + 2*t - 1",
                              pole=False, degree=4, checks=8, rotation=["0", "1"]))

    def test_bezout_and_nontrivial_rotation(self):
        # The nonzero indices start at 2, 3. Their Bézout relation 3-2=1
        # yields u²=i from u^4=-1 and u^6=-i.
        q = [1, 0, 0, 0, -1]
        hit = convergence_locus([0, 0, 1, 1], [0, 0, 0, 1], q)
        self.assertEqual((hit["count"], hit["rotation"]), (2, ["0", "1"]))
        miss = convergence_locus([0, 0, 1], [0, 0, 0, 1], q)
        self.assertEqual(miss["kind"], "empty")
        # h_n = i ((3-4i)/5)^n. The two phases ±(3+4i)/5 satisfy
        # u²=(-7+24i)/25. This checks the sign of the imaginary part.
        hit = convergence_locus([0, 4], [-5, 3], [5, -6, 5])
        self.assertEqual(hit["rotation"], ["-7/25", "24/25"])
        self.assertEqual(hit["polynomial"], "2*t^2 + 3*t - 2")

    def test_last_of_four_coefficients_can_be_decisive(self):
        # At u=(3+4i)/5, n=0,1,2 vanish, n=3 gives 120/25.
        # Thus a shorter prefix would falsely accept this phase.
        result = convergence_locus([0, -4], [0, 3], [1, 0, -1])
        self.assertEqual((result["checks"], result["kind"]), (4, "empty"))

    def test_maximum_number_of_phases_and_missing_chart_point(self):
        # B = z^d / (1 - z^d). Convergence requires sin(dθ) = 0.
        for d in (1, 2, 3, 5, 12, 32):
            result = convergence_locus([0], [0]*d + [1], [1] + [0]*(d-1) + [-1])
            t = Symbol("t")
            g = Poly(parse_term(result["polynomial"]), t)
            self.assertEqual((result["degree"], result["checks"], result["count"]),
                             (d, 2*d, 2*d))
            self.assertTrue(result["pole"])
            self.assertEqual(result["rotation"], ["1", "0"])
            self.assertEqual(g.degree(), 2*d - 1)
            self.assertTrue(g.is_sqf)
            self.assertTrue(g.gcd(Poly(t*t + 1, t)).is_ground)

    def test_proper_part_is_taken_before_the_coefficient_test(self):
        # A = 1/(2-z), B = 1/(1-z). The stable part has a nonzero constant
        # coefficient. Requiring the original n=0 term to vanish would fail.
        result = convergence_locus([1, -1], [2, -1], [2, -3, 1])
        self.assertEqual(result, dict(kind="finite", count=2, polynomial="t",
                                      pole=True, degree=1, checks=2, rotation=["1", "0"]))
        # A polynomial prefix also has no effect on convergence.
        self.assertEqual(convergence_locus([1, -2, 1], [1, -1], [1, -2, 1]), result)

    def test_noncyclotomic_boundary_and_multiple_poles(self):
        for q, degree in (([5, -6, 5], 2),  # poles (3 ± 4i)/5
                          ([1, -4, 4], 2),  # double pole 1/2
                          ([1, 0, 4], 2),   # poles ±i/2
                          ([5, 0, -6, 0, 5], 4)):
            with self.subTest(q=q):
                result = convergence_locus([0], [1], q)
                self.assertEqual(result["count"], 4 if not q[1] else 2)
                self.assertEqual(result["degree"], degree)
                self.assertTrue(result["pole"])

    def test_mixed_irreducible_radii_are_not_silently_discarded(self):
        for q in ([1, -1, -1], [1, -1, -1, -1, 1], [2, -5, 1], [1, -5, 2],
                  [16, -64, 40, 48, 41]):
            with self.subTest(q=q), self.assertRaisesRegex(ValueError, "смешанные радиусы"):
                convergence_locus([0], [1], q)
        # Common cancellation removes the offending irreducible factor.
        result = convergence_locus([0], [1, -1, -1], [1, -2, 0, 1])
        self.assertEqual((result["degree"], result["count"]), (1, 2))

    def test_direct_periodic_support(self):
        # Q=1-r z^d, |r|≥1. Each nonzero residue forces θ=jπ/d.
        # Check cos(kθ), sin(kθ) and cos(kθ)±sin(kθ) by modular arithmetic.
        rng = Random(4589)
        for _ in range(60):
            d = rng.randint(2, 10)
            r = rng.choice([-2, -1, 1, 2])
            a, b = [0]*d, [0]*d
            for k in rng.sample(range(d), rng.randint(1, 3 if d > 2 else 2)):
                a[k], b[k] = rng.choice([(1, 0), (0, 1), (1, 1), (1, -1)])

            def vanishes(j, k):
                if not a[k] and not b[k]:
                    return True
                if not a[k]:
                    return (k*j) % d == 0
                if not b[k]:
                    return (2*k*j) % (2*d) == d
                return (4*k*j) % (4*d) == (3*d if b[k] == 1 else d)

            expected = {j for j in range(2*d) if all(vanishes(j, k) for k in range(d))}
            result = convergence_locus(a, b, [1] + [0]*(d-1) + [-r])
            with self.subTest(a=a, b=b, d=d, r=r):
                self.assertEqual(result["count"], len(expected))
                self.assertEqual(result["pole"], d in expected)

    def test_input_rejection(self):
        for q in ([0], [0, 1], [], [1.0], [1, Symbol("x")]):
            with self.subTest(q=q), self.assertRaises(ValueError):
                convergence_locus([1], [0], q)
        with self.assertRaises(LimitExceeded):
            convergence_locus([0]*33 + [1], [0], [1])
        self.assertEqual(convergence_locus([0], [1], [1, -Rational(1, 2)])["kind"], "all")


class RegularPartsTests(unittest.TestCase):
    @staticmethod
    def value(parts, c, s):
        a, b, q = parts
        real, _, d1 = fourier_parts(a, q, c, s)
        _, imag, d2 = fourier_parts(b, q, c, s)
        return real/d1 + imag/d2

    def test_polynomial_prefix_survives_subtraction(self):
        # A=3+z, B=-z + z/(1-z)^2. The double pole does not remove -z.
        data = ([3, -5, 1, 1], [0, 0, 2, -1], [1, -2, 1])
        self.assertEqual(regular_parts(*data), ((3, 1), (0, -1), (1,)))
        self.assertEqual(convergence_locus(*data)["polynomial"], "t")
        # No inner poles, with nontrivial normalization and trailing zeros.
        self.assertEqual(regular_parts([6, -3, 0], [0], [-6, 2]),
                         ((-1, Rational(1, 2)), (0,), (1, Rational(-1, 3))))

    def test_convergence_at_a_pole_of_the_input(self):
        # A=1/(2-z), B=1/(1-z). The sine contribution vanishes at 0 and π.
        data = ([1, -1], [2, -1], [2, -3, 1])
        parts = regular_parts(*data)
        self.assertEqual(parts, ((Rational(1, 2),), (0,), (1, Rational(-1, 2))))
        self.assertEqual(self.value(parts, 1, 0), 1)
        self.assertEqual(self.value(parts, -1, 0), Rational(1, 3))
        # A finite regular remainder alone does not imply convergence.
        self.assertEqual(regular_parts([1], [0], [1, -1]), ((0,), (0,), (1,)))
        self.assertEqual(convergence_locus([1], [0], [1, -1])["kind"], "empty")

    def test_nonreal_phases_of_joint_cancellation(self):
        # Add 7+z and 2z to a pair with h_n=i((3-4i)/5)^n.
        data = ([35, -33, 29, 5], [-5, 13, -12, 10], [5, -6, 5])
        self.assertEqual(convergence_locus(*data)["rotation"], ["-7/25", "24/25"])
        parts = regular_parts(*data)
        self.assertEqual(parts, ((7, 1), (0, 2), (1,)))
        c, s = Rational(3, 5), Rational(4, 5)
        self.assertEqual(self.value(parts, c, s), Rational(46, 5))
        self.assertEqual(self.value(parts, -c, -s), Rational(24, 5))

    def test_distinct_remaining_denominators(self):
        # The same unstable pair plus regular terms 1/(2-z) and 1/(3-z).
        data = ([15, 1, 1, -1], [-20, 26, -4, -2], [30, -61, 65, -31, 5])
        self.assertEqual(convergence_locus(*data)["rotation"], ["-7/25", "24/25"])
        parts = regular_parts(*data)
        self.assertEqual(parts, ((Rational(1, 2), Rational(-1, 6)),
                                 (Rational(1, 3), Rational(-1, 6)),
                                 (1, Rational(-5, 6), Rational(1, 6))))
        c, s = Rational(3, 5), Rational(4, 5)
        self.assertEqual(self.value(parts, c, s), Rational(69, 104))
        self.assertEqual(self.value(parts, -c, -s), Rational(184, 629))

    def test_same_admissibility_rules_as_convergence(self):
        with self.assertRaisesRegex(ValueError, "смешанные радиусы"):
            regular_parts([1], [0], [1, -1, -1])
        with self.assertRaises(ValueError):
            regular_parts([1], [0], [0, 1])
        # Mixed factor cancelled before testing the pole radii.
        self.assertEqual(regular_parts([0], [1, -1, -1], [1, -2, 0, 1]),
                         ((0,), (0,), (1,)))
