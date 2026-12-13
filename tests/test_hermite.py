"""Check trace forms independently using sums over known distinct roots."""
import json
import unittest
from unittest.mock import patch

from sympy import I, Rational, Symbol, expand, oo

from tarski import compare_queries, explain_hermite
from tarski.algebra import LimitExceeded


x = Symbol("x")


class HermiteTests(unittest.TestCase):
    def test_quadratic_trace_forms_and_characteristic_polynomials(self):
        data = compare_queries(x**2 - 2, x - 1, x)
        self.assertEqual(json.loads(json.dumps(data)), data)
        self.assertIsNone(data["window"])
        self.assertEqual(data["counts"], {"negative": 1, "zero": 0, "positive": 1})
        expected = [
            ([["2", "0"], ["0", "4"]], ["1", "-6", "8"], 2),
            ([["-2", "4"], ["4", "-4"]], ["1", "6", "-8"], 0),
            ([["6", "-8"], ["-8", "12"]], ["1", "-18", "8"], 2),
        ]
        self.assertEqual(len(data["queries"]), len(expected))
        for item, (matrix, characteristic, signature) in zip(data["queries"], expected):
            form, = item["forms"]
            self.assertEqual(form["matrix"], matrix)
            self.assertEqual(form["characteristic"], characteristic)
            self.assertEqual(form["result"], signature)
            self.assertEqual(item["hermite"], signature)
            self.assertEqual(item["sturm"]["result"], signature)

    def test_direct_sum_over_real_and_complex_roots(self):
        p = -(2*x + 1)**4 * (x - 1)**2 * (x**2 + 1)**3 / 7
        roots = [Rational(-1, 2), 1, I, -I]
        q = (2*x + 1) * (x**2 + 2)
        # Multiplicities in p disappear in the quotient by its radical.
        expected = [[str(expand(sum(q.subs(x, r) * r**(i+j) for r in roots)))
                     for j in range(4)] for i in range(4)]
        for weight in (q, q + p*x**5):
            form = explain_hermite(p, weight, x)
            self.assertEqual(form["matrix"], expected)
            self.assertEqual((form["positive"], form["negative"], form["nullity"]), (2, 1, 1))
            self.assertEqual(form["result"], 1)

    def test_degenerate_forms(self):
        for p, q, inertia in [
            (-5, x, (0, 0, 0)), (x**2 + 1, 1, (1, 1, 0)),
            (x**2 + 1, 0, (0, 0, 2)), (x**3 - x, x**4 - x**2, (0, 0, 3)),
            (x**2 - 1, x - 1, (0, 1, 1)), (-x**40, -1, (0, 1, 0)),
        ]:
            with self.subTest(p=p, q=q):
                form = explain_hermite(p, q, x)
                self.assertEqual((form["positive"], form["negative"], form["nullity"]), inertia)
                self.assertEqual(form["result"], inertia[0] - inertia[1])
        self.assertEqual(explain_hermite(5, 1, x)["matrix"], [])
        self.assertEqual(compare_queries(x**3 - x, 0, x)["counts"],
                         {"negative": 0, "zero": 3, "positive": 0})

    def test_interval_and_rays_exclude_endpoints(self):
        p = (x + 2)**2 * (x + 1) * x**3 * (x - 1) * (x - 2)**2
        for a, b, distribution in [
            (-2, 2, (1, 1, 1)), (0, 2, (0, 0, 1)), (-1, 0, (0, 0, 0)),
            (-oo, 0, (2, 0, 0)), (0, oo, (0, 0, 2)),
            (Rational(-1, 2), Rational(3, 2), (0, 1, 1)),
        ]:
            with self.subTest(left=a, right=b):
                data = compare_queries(p, x, x, left=a, right=b)
                expected = dict(zip(("negative", "zero", "positive"), distribution))
                self.assertEqual(data["counts"], expected)
                self.assertEqual(data["result"], distribution[2] - distribution[0])
                for item in data["queries"]:
                    first, second = item["forms"]
                    self.assertEqual(first["result"] + second["result"], 2*item["hermite"])
                    self.assertEqual(item["hermite"], item["sturm"]["result"])

    def test_limits_and_invalid_inputs(self):
        with self.assertRaises(LimitExceeded):
            explain_hermite(x**33 - 1, 1, x)
        for p, q, variable in [(0, 1, x), (x, x + Symbol("a"), x), (x, 1, "x"), (x, 0.1, x)]:
            with self.subTest(p=p, q=q, variable=variable), self.assertRaises(ValueError):
                explain_hermite(p, q, variable)
        with self.assertRaises(ValueError):
            compare_queries(x, x, x, left=2, right=2)

    def test_disagreement_is_rejected(self):
        with patch("tarski.hermite.explain_hermite", return_value={"result": 0}):
            with self.assertRaises(ArithmeticError):
                compare_queries(x**2 - 1, x, x)
