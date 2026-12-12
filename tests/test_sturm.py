import json
import random
import unittest

from sympy import Float, Rational, Symbol, intervals, sign, sqrt

from tarski.sturm import explain_sturm, sturm_query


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
