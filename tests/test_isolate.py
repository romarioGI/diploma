import json
import random
import unittest
from unittest.mock import patch

from sympy import Float, Integer, Poly, Rational, Symbol, prod, sign

from tarski.engine import solve
from tarski.isolate import IsolationTable


x = Symbol("x")


class IsolationTests(unittest.TestCase):
    def test_numeric_step_and_symbolic_fallback(self):
        examples = [
            ("exists x. x^2 = 2 and x > 1", "true", ["isolate"]),
            ("exists x. x^2 = 0 and x > 0", "false", ["isolate"]),
            ("forall x. exists y. y^2 = x", "false", ["table", "isolate"]),
            ("exists x. x^2 = a and x > 1", "a - 1 > 0", ["table"]),
        ]
        for formula, expected, methods in examples:
            with self.subTest(formula=formula):
                result = solve(formula, method="isolate")
                self.assertEqual(result["result"], expected)
                self.assertEqual([step["method"] for step in result["steps"]], methods)
                self.assertEqual(solve(formula, method="table", trace=False)["result"], expected)

    def test_shared_irrational_and_repeated_roots(self):
        p, q, r = -(x**2 - 2)**2 / 5, x*(x**2 - 2)**3, x**2 + 1
        sizes = []
        table = IsolationTable(x, {}, True)
        aliases = table.build([p, q, r, p], sizes.append)
        self.assertEqual(len(table.roots), 3)
        self.assertEqual(sizes, [21])
        self.assertEqual(table.signs[p], [-1, 0, -1, -1, -1, 0, -1])
        self.assertEqual(table.signs[q], [-1, 0, 1, 0, -1, 0, 1])
        self.assertEqual(table.signs[r], [1] * 7)
        self.assertEqual(aliases[p], (p, 1))
        frame, = json.loads(json.dumps(table.frames))
        self.assertEqual(len(frame["columns"]), 7)
        self.assertIn("α₁ ∈", frame["note"])
        self.assertIn("α₂ = 0", frame["note"])
        self.assertIn("кратность 2", frame["rows"][0]["source"])
        self.assertIn("кратность 3", frame["rows"][1]["source"])

    def test_no_boundaries_and_zero_polynomial(self):
        for polys in [[], [0, -3, 5], [0, x**2 + 1, -7]]:
            table = IsolationTable(x, {}, True)
            table.build(polys, lambda n: None)
            self.assertEqual(table.roots, [])
            self.assertEqual(len(table.frames[0]["columns"]), 1)
            self.assertEqual(len(table.signs), len(polys))
            if polys:
                self.assertEqual(table.signs[0], [0])
        table = IsolationTable(x, {}, False)
        table.build([0, x, -1], self.fail)
        self.assertEqual(table.signs[0], [0, 0, 0])
        self.assertEqual(table.signs[-1], [-1, -1, -1])
        self.assertEqual(table.frames, [])

    def test_closely_spaced_roots(self):
        a = Rational(1, 3)
        b = a + Rational(1, 10**30)
        table = IsolationTable(x, {}, False)
        table.build([x - a, x - b], self.fail)
        self.assertEqual(table.signs[x - a], [-1, 0, 1, 1, 1])
        self.assertEqual(table.signs[x - b], [-1, -1, -1, 0, 1])

    def test_known_roots_by_exact_substitution(self):
        rng = random.Random(7383)
        for _ in range(20):
            pool = [Rational(rng.randint(-9, 9), rng.randint(1, 7)) for _ in range(6)]
            groups = [rng.sample(pool, k=3) for _ in range(3)]
            polys = [rng.choice([-3, 1]) * (x**2 + 1)
                     * prod((x - a)**rng.randint(1, 3) for a in group) for group in groups]
            roots = sorted(set(a for group in groups for a in group))
            samples = [roots[0] - 1]
            for a, b in zip(roots, roots[1:]):
                samples.extend([a, (a + b)/2])
            samples.extend([roots[-1], roots[-1] + 1])
            table = IsolationTable(x, {}, False)
            table.build(polys, self.fail)
            for p in polys:
                self.assertEqual(table.signs[p], [sign(p.subs(x, a)) for a in samples])

    def test_one_sturm_count_per_multiplicity_group(self):
        p = prod(x - i for i in range(-10, 11))
        with patch.object(Poly, "count_roots", autospec=True, side_effect=Poly.count_roots) as count:
            table = IsolationTable(x, {}, False)
            table.build([p], self.fail)
            self.assertEqual(len(table.roots), 21)
            self.assertEqual(count.call_count, 1)

    def test_reject_incorrect_intervals(self):
        a, b, c = Integer(0), Integer(1), Integer(2)
        tests = [
            ([x], []),  # пропущенный корень
            ([x], [((b, b), {0: 1})]),  # неверная точка
            ([x], [((a, b), {0: 1})]),  # корень на открытом конце
            ([x**2], [((a, a), {0: 1})]),  # неверная кратность
            ([x], [((a, a), {})]),  # ложная граница
            ([x, x**2], [((a, a), {0: 1})]),  # пропущенная строка
            ([x, x - 1], [((-b, c), {0: 1, 1: 1})]),  # разные корни в одном интервале
            ([x*(x - 1)*(x - 2)], [((-b, c + b), {0: 1})]),  # три корня вместо одного
            ([x*(x - 2)], [((-b, b), {0: 1}), ((b, c + b), {0: 1})]),  # касание
            ([x*(x - 1)**2], [((a, a), {0: 2}), ((b, b), {0: 1})]),  # перестановка
        ]
        for polys, roots in tests:
            table = IsolationTable(x, {}, False)
            with self.subTest(polys=polys, roots=roots), patch("tarski.isolate.intervals", return_value=roots):
                with self.assertRaises(ArithmeticError):
                    table.build(polys, self.fail)
                self.assertEqual(table.signs, {})

    def test_reject_non_rational_inputs(self):
        for p in [x + Symbol("y"), x + Float("0.001"), 1/x]:
            with self.subTest(p=p), self.assertRaises(ValueError):
                IsolationTable(x, {}, False).build([p], self.fail)
