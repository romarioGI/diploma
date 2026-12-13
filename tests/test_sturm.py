import json
import random
import unittest
from fractions import Fraction

from sympy import Float, Rational, Symbol, intervals, oo, sign, sqrt

from tarski.algebra import LimitExceeded
from tarski.sturm import count_strict_roots, explain_sturm, sturm_query


x = Symbol("x")


class SturmTests(unittest.TestCase):
    def test_comparison_example(self):
        p, q = x**2 - 2, x - 1
        counts = []
        for weight, chain, left, right in (
            (1, ["x^2 - 2", "2*x", "2"], 2, 0),
            (q, ["x^2 - 2", "4 - 2*x", "-2"], 1, 1),
            (q**2, ["x^2 - 2", "6*x - 8", "2/9"], 2, 0),
        ):
            trace = json.loads(json.dumps(explain_sturm(p, weight, x)))
            self.assertEqual(trace["chain"], chain)
            self.assertEqual(trace["variations_minus"], left)
            self.assertEqual(trace["variations_plus"], right)
            self.assertEqual(trace["result"], left - right)
            self.assertEqual(sturm_query(p, weight, x), trace["result"])
            counts.append(trace["result"])
        self.assertEqual((counts[1] + counts[2]) // 2, 1)  # ровно один корень > 1

    def test_repeated_and_shared_roots(self):
        p = -(x - 1)**4 * (x**2 - 2)**3 * (x**2 + 7) / 5
        self.assertEqual(sturm_query(p, 1, x), 3)
        self.assertEqual(sturm_query(p, x**2 - 2, x), -1)
        self.assertEqual(sturm_query(p, (x - 1)**2, x), 2)
        self.assertEqual(sturm_query(p, p, x), 0)
        self.assertEqual(sturm_query(p, 0, x), 0)
        self.assertEqual(sturm_query(p, Rational(-1, 7), x), -3)

    def test_end_signs(self):
        trace = explain_sturm(-x**3, 1, x)
        self.assertEqual(trace["minus"], [1, -1])
        self.assertEqual(trace["plus"], [-1, -1])
        self.assertEqual(trace["result"], 1)
        self.assertEqual(sturm_query(-3, x**2, x), 0)
        self.assertEqual(sturm_query(x**2 + 1, 1, x), 0)
        self.assertEqual(sturm_query(1 - 2*x, x - Rational(1, 2), x), 0)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            sturm_query(0, 1, x)
        for invalid in [x + Symbol("a"), 1/x, sqrt(2), Float("0.1")*x, "x"]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                sturm_query(x, invalid, x)

    def test_against_isolating_intervals(self):
        rng = random.Random(2731)

        def polynomial(degree):
            return x**degree + sum(rng.randint(-3, 3)*x**i for i in range(degree))

        for _ in range(50):
            p, q = polynomial(rng.randint(1, 6)), polynomial(rng.randint(1, 8))
            # Изолируем корни обоих полиномов. В интервале только с корнем
            # p знак q постоянен, в общем корне вклад равен нулю.
            expected = sum(
                sign(q.subs(x, (a + b)/2))
                for (a, b), multiplicities in intervals([p, q], strict=True)
                if 0 in multiplicities and 1 not in multiplicities
            )
            with self.subTest(p=p, q=q):
                self.assertEqual(sturm_query(p, q, x), expected)

    def test_open_interval_and_rays(self):
        p = x**2 - 2
        data = explain_sturm(p, 1, x, left=1)
        self.assertEqual((data["left"], data["right"]), ("1", "oo"))
        self.assertEqual(data["minus"], [-1, 1, 1])
        self.assertEqual(data["plus"], [1, 1, 1])
        self.assertEqual(data["result"], 1)
        self.assertEqual(sturm_query(p, x, x, right=-1), -1)
        self.assertEqual(sturm_query(p, x, x, left=1), 1)
        self.assertEqual(sturm_query(p, 1, x, left=-oo, right=oo), 2)
        self.assertEqual(sturm_query(1, x, x, left=-1, right=1), 0)

    def test_one_sided_limits_and_common_zeros(self):
        # Both endpoints are roots. Simply ignoring zeros at b would count it.
        p = (x - 1)**3 * (x + 1)**2 * x
        for q, expected in [(1, 1), (x, 0), (x**2 - 1, -1), (p, 0)]:
            data = explain_sturm(p, q, x, left=-1, right=1)
            self.assertEqual(data["result"], expected)
            self.assertTrue(all(s in (-1, 1) for s in data["minus"] + data["plus"]))
        self.assertEqual(sturm_query(p, 1, x, left=-1, right=0), 0)
        self.assertEqual(sturm_query(p, 1, x, left=0, right=1), 0)
        self.assertEqual(sturm_query(p, x, x, left=-1, right=2), 1)
        self.assertEqual(sturm_query(p, x, x, left=-2, right=1), -1)
        data = explain_sturm(-x**5, 1, x)
        self.assertEqual(data["p"], "-x^5")
        self.assertEqual(data["chain"], ["-x", "-1"])

    def test_exact_rational_interval(self):
        a = Fraction(1, 3)
        eps = Rational(1, 10**30)
        b = a + 2 * eps
        p = (x - a) * (x - a - eps) * (x - b)
        self.assertEqual(sturm_query(p, 1, x, left=a, right=b), 1)
        self.assertEqual(sturm_query(p, x - b, x, left=a, right=b), -1)
        self.assertEqual(sturm_query(p, x - a - eps, x, left=a, right=b), 0)
        self.assertEqual(explain_sturm(p, 1, x, left=a)["left"], "1/3")

    def test_invalid_bounds(self):
        for a, b in [(1, 1), (2, 1), (0.0, 1), (0, sqrt(2)), (x, 1),
                     (oo, None), (None, -oo), (True, 2), ("1/2", None)]:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                sturm_query(x, 1, x, left=a, right=b)

    def test_weighted_intervals_against_real_root_isolation(self):
        rng = random.Random(127)
        for _ in range(40):
            a = Rational(rng.randint(-6, 0), 2)
            b = Rational(rng.randint(1, 6), 2)
            # Known extra endpoint roots also separate the interior in the
            # independent isolator. Hence no comparison of approximate roots.
            p = (x - a)**2 * (x - b) * (x**3 + rng.randint(-4, 4)*x + rng.randint(-4, 4))
            q = x**2 + rng.randint(-4, 4)*x + rng.randint(-4, 4)
            expected = sum(
                sign(q.subs(x, (lo + hi) / 2))
                for (lo, hi), orders in intervals([p, q], strict=True)
                if 0 in orders and 1 not in orders and a < lo and hi < b
            )
            with self.subTest(p=p, q=q, a=a, b=b):
                self.assertEqual(sturm_query(p, q, x, left=a, right=b), expected)

    def test_strict_sign_conditions(self):
        p = x**2 * (x**2 - 2)**3 * (x - 3)
        self.assertEqual(count_strict_roots(p, [], x), 4)
        self.assertEqual(count_strict_roots(p, [x, 2 - x], x), 1)
        self.assertEqual(count_strict_roots(p, [x, x**2 - 2], x), 1)
        self.assertEqual(count_strict_roots(p, [x, -x], x), 0)
        self.assertEqual(count_strict_roots(p, [x, 0], x), 0)
        self.assertEqual(count_strict_roots(p, [x, 1], x, left=0, right=3), 1)
        self.assertEqual(count_strict_roots(p, [-x], x, right=0), 1)
        self.assertEqual(count_strict_roots(p, [x - 2], x, right=3), 0)
        self.assertEqual(count_strict_roots(1, [], x), 0)
        self.assertEqual(count_strict_roots(3, [x], x), 0)

    def test_four_queries_example(self):
        p, q, r = (x**2 - 2)**2 * (x - 1), x - 1, 2 - x
        queries = [sturm_query(p, q**i * r**j, x) for i in (1, 2) for j in (1, 2)]
        self.assertEqual(queries, [0, 0, 2, 2])
        self.assertEqual(count_strict_roots(p, [q, r], x), 1)

    def test_query_budget_and_validation(self):
        p = (x**2 - 2)**3
        # x, x^3/2 и x + (x^2-2) совпадают на корнях p, а x^2 > 0 всюду на них.
        tests = (q for q in [x, x**3 / 2, x + (x**2 - 2), x**2, 1])
        self.assertEqual(count_strict_roots(p, tests, x, max_queries=2), 1)
        with self.assertRaises(LimitExceeded):
            count_strict_roots(p, [x + i for i in range(11)], x)
        with self.assertRaises(LimitExceeded):
            count_strict_roots(p, [x, 2 - x], x, max_queries=3)
        for invalid in [True, -3, 0, 3.2]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                count_strict_roots(p, [x], x, max_queries=invalid)
        with self.assertRaises(ValueError):
            count_strict_roots(0, [], x)
        with self.assertRaises(ValueError):
            count_strict_roots(p, [0, x + Symbol("y")], x)
        with self.assertRaises(ValueError):
            count_strict_roots(p, [x], x, left=1, right=1)

    def test_strict_counts_against_exact_evaluations(self):
        rng = random.Random(72)
        p = x**3 * (x**2 - 2)**2 * (x - 1) * (x + 2)
        roots = [-2, -sqrt(2), 0, 1, sqrt(2)]
        for _ in range(30):
            qs = [x**2 + rng.randint(-3, 3)*x + rng.randint(-2, 4)
                  for _ in range(rng.randint(0, 4))]
            expected = sum(all(q.subs(x, r) > 0 for q in qs) for r in roots)
            with self.subTest(qs=qs):
                self.assertEqual(count_strict_roots(p, qs, x), expected)
