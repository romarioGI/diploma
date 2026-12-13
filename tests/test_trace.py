"""Check the shape and the mathematical meaning of actual exported frames."""
import json
import unittest
from itertools import product

import sympy as sp

from examples.compare import compare
from tarski import solve
from tarski.syntax import parse, parse_term
from tests.test_elimination import evaluate, realizable_signs


class TraceTests(unittest.TestCase):
    def test_exact_cells_at_each_insertion(self):
        x = sp.Symbol("x")
        for text in ("exists x. x^2=2 and x>1",
                     "forall x. x^2-1=0 -> (x-1)^2=0",
                     "exists x. (x^2-2)^2=0 and x^3-2*x!=0",
                     "exists x. (x-3)^3+x=1/10"):
            step, = solve(text)["steps"]
            branch, = step["branches"]
            for i, frame in enumerate(branch["frames"], 1):
                with self.subTest(text=text, frame=i):
                    rows = frame["rows"]
                    self.assertEqual(len(rows), i)
                    polys = [sp.Poly(parse_term(row["polynomial"]), x) for row in rows]
                    actual = list(zip(*(row["signs"] for row in rows)))
                    self.assertEqual(len(frame["columns"]), len(actual))
                    self.assertEqual(actual, list(realizable_signs(polys)))
                    # Check the precise transfer of old signs through each split,
                    # including shared roots, where no columns may be inserted.
                    previous = branch["frames"][i-2] if i > 1 else None
                    old_count = len(previous["columns"]) if previous else 1
                    inherited = list(range(old_count))
                    for split in frame["splits"]:
                        old, new = split["interval"], split["point"]
                        self.assertEqual((old % 2, new % 2), (0, 1))
                        self.assertEqual(inherited[new-1], old)
                        self.assertEqual(rows[-1]["signs"][new], 0)
                        inherited[new:new] = [old, old]
                    self.assertEqual(len(inherited), len(actual))
                    if previous:
                        for prior, row in zip(previous["rows"], rows[:-1], strict=True):
                            self.assertEqual([prior["signs"][j] for j in inherited], row["signs"])
            self.assertEqual(len(branch["truth"]), len(actual))
            fold = all if step["quantifier"] == "forall" else any
            self.assertEqual(fold(branch["truth"]), branch["result"])

    def test_quadratic_cases_partition_and_agree(self):
        x, a, b, c = sp.symbols("x a b c")
        data = solve("exists x. a*x^2+b*x+c=0")
        step, = data["steps"]
        cases = [(parse(case["condition"]), case) for case in step["branches"]]
        for point in product(map(sp.Integer, range(-2, 3)), repeat=3):
            env = dict(zip((a, b, c), point))
            with self.subTest(point=point):
                chosen = [case for guard, case in cases if evaluate(guard, env)]
                self.assertEqual(len(chosen), 1)
                case, = chosen
                self.assertEqual(case["result"], evaluate(parse(data["result"]), env))
                # Every zero row of the specialized quadratic must be a witness.
                p = sp.Poly((a*x**2+b*x+c).subs(env), x)
                if p.is_zero:
                    self.assertTrue(all(case["truth"]))
                elif p.degree() == 0:
                    self.assertFalse(any(case["truth"]))
                else:
                    self.assertEqual(sum(case["truth"]), len(p.intervals()))

    def test_open_interval_and_nested_quantifiers(self):
        branch, = solve("exists x. x^2<2 and x>1")["steps"][0]["branches"]
        witnesses = [i for i, value in enumerate(branch["truth"]) if value]
        self.assertEqual(witnesses, [6])  # the open interval (1, sqrt(2))
        answer = solve("∀y ∃x (x^2=y^2+a)")
        self.assertEqual(answer["result"], "a >= 0")
        self.assertEqual([step["variable"] for step in answer["steps"]], ["x", "y"])
        self.assertEqual(json.loads(json.dumps(answer)), answer)

    def test_restricted_domains(self):
        result = parse(solve("exists x. x>=0 and x<=1 and x^2=a")["result"])
        for v in [-1, 0, sp.Rational(1, 2), 1, 2]:
            self.assertEqual(evaluate(result, {sp.Symbol("a"): sp.Rational(v)}), 0 <= v <= 1)
        self.assertEqual(solve("forall x. (x>1 and x<0) -> x=7")["result"], "true")
        self.assertEqual(solve("exists x. x>1 and x<0 and x=7")["result"], "false")

    def test_shortcuts_preserve_conditions(self):
        guard = " and ".join(f"a{i}=0" for i in range(12))
        self.assertEqual(solve("exists x. " + guard)["steps"], [])
        data = solve("exists x. x=0 and " + guard)
        self.assertEqual(len(data["steps"][0]["branches"]), 1)
        self.assertEqual(parse(data["result"]), parse(guard))
        text = "forall x. a*x^2+b*x-1!=0 -> a*x+b*x^2+1=0"
        self.assertEqual(solve(text)["result"], "false")
        for text, expected in [
            ("forall x. a*x+b=0 or c*x=0", "c=0 or (a=0 and b=0)"),
            ("exists x. a*x+b!=0 and c*x!=0", "c!=0 and (a!=0 or b!=0)"),
        ]:
            for trace in (False, True):
                result = parse(solve(text, trace=trace)["result"])
                for abc in product(map(sp.Integer, (-1, 0, 1)), repeat=3):
                    env = dict(zip(sp.symbols("a b c"), abc))
                    self.assertEqual(evaluate(result, env), evaluate(parse(expected), env))

    def test_thesis_comparison_table(self):
        for row in [(2, 4, 9, 3, 3, 3, 2, 1), (3, 5, 7, 3, 4, 4, 1, 1),
                    (4, 6, 9, 3, 4, 5, 2, 1), (8, 10, 9, 3, 4, 5, 2, 1),
                    (16, 18, 9, 3, 4, 5, 2, 1)]:
            self.assertEqual(compare(row[0]), row)
