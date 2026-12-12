"""Semantic tests, independent of the shape of the generated formula."""

import operator
import random
import unittest
from itertools import product

import sympy as sp

from tarski import solve
from tarski.syntax import Atom, Logic, parse


COMPARISONS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    ">": operator.gt, "<=": operator.le, ">=": operator.ge,
}


def evaluate(formula, env):
    """Interpret a quantifier-free output without calling the solver again."""
    if isinstance(formula, bool):
        return formula
    if isinstance(formula, Atom):
        value = formula.poly.xreplace(env)
        if value.free_symbols:
            raise AssertionError(f"Unbound variables in result: {value.free_symbols}")
        return bool(COMPARISONS[formula.op](value, 0))
    if isinstance(formula, Logic):
        values = [evaluate(arg, env) for arg in formula.args]
        if formula.op == "not":
            return not values[0]
        if formula.op == "and":
            return all(values)
        if formula.op == "or":
            return any(values)
        if formula.op == "->":
            return not values[0] or values[1]
        if formula.op == "<->":
            return values[0] == values[1]
    raise AssertionError(f"Unexpected result (remaining quantifier?): {formula}")


def realizable_signs(polys):
    """Recover signs from exact real-root isolation and root multiplicities."""
    signs = [int(sp.sign(p.LC())) * (-1) ** p.degree() for p in polys]
    yield tuple(signs)
    if all(poly.degree() == 0 for poly in polys):
        return  # intervals() cannot infer a generator from constants.
    # SymPy isolates all distinct real roots of the family in increasing
    # order. A polynomial changes sign exactly at its roots of odd order.
    for _, orders in sp.intervals(polys):
        yield tuple(0 if i in orders else s for i, s in enumerate(signs))
        for i, order in orders.items():
            signs[i] *= (-1) ** order
        yield tuple(signs)


class EliminationTests(unittest.TestCase):
    def assert_closed(self, text, expected):
        self.assertEqual(solve(text, trace=False)["result"], "true" if expected else "false", text)

    def check_grid(self, text, variables, predicate, grid=range(-2, 3)):
        result = solve(text, trace=False)["result"]
        formula = parse(result)
        symbols = list(map(sp.Symbol, variables))
        for point in product(grid, repeat=len(symbols)):
            env = dict(zip(symbols, map(sp.Rational, point)))
            with self.subTest(formula=text, env=env, result=result):
                self.assertEqual(evaluate(formula, env), bool(predicate(*point)))

    def test_examples_from_original_thesis(self):
        self.assert_closed(r"(\forall x) x=x", True)
        self.assert_closed(r"(\exists x) x^2 - 2*x + 1 = 0 \land x = 0", False)
        self.check_grid(r"((\exists x) x^2 - 2*x + 1 = 0) \land x=0", "x", lambda x: x == 0)
        self.assert_closed(r"(\forall a) a^10 + 1 > 0 \land ((\exists b) b^3 + 10 = 0)", True)
        self.check_grid(r"(\forall x)(y < 0 \to x^2 > y)", "y", lambda y: True)

    def test_triangle_altitudes(self):
        # A=(0,0), B=(1,0), C=(a,b). The three dot products vanish at D=(x,y).
        self.assert_closed(
            "forall a. forall b. (b!=0 -> (exists x. exists y. "
            "((a-1)*x+b*y=0 and a*(x-1)+b*y=0 and x=a)))",
            True,
        )

    def test_vacuous_quantifiers_and_shadowing(self):
        self.assert_closed("exists x. 0*x = 1", False)
        self.assert_closed("forall x. x-x = 0", True)
        self.assert_closed("forall x. (x=0 or (exists x. x=0))", True)
        self.assert_closed("exists x. (x=1 and (forall x. x=1))", False)
        self.check_grid("exists x. a<1", "a", lambda a: a < 1)
        self.check_grid("(forall x. x^2>=0) and x!=0", "x", lambda x: x != 0)

    def test_shared_and_multiple_roots(self):
        self.assert_closed("exists x. (x^2-2)^2=0 and x^3-2*x!=0", False)
        self.assert_closed("exists x. (x+1)*(x-1)^2=0 and x>0", True)
        self.assert_closed("forall x. (x^2-2)^2>0", False)
        self.assert_closed("exists x. (x^2-2)^2<0", False)
        self.assert_closed("forall x. not (x^2<2) <-> x^2>=2", True)

    def test_exact_rational_endpoints(self):
        # Both endpoints would round to 1 in binary64.
        upper = "1000000000000000001/1000000000000000000"
        self.assert_closed(f"exists x. x>1 and x<{upper}", True)
        self.assert_closed(f"exists x. x<1 and x>{upper}", False)
        self.assert_closed("exists x. 3*x=1 and x<1/3", False)

    def test_quadratic_degree_drops(self):
        self.check_grid(
            "exists x. a*x^2+b*x+c=0", "abc",
            lambda a, b, c: b*b >= 4*a*c if a else b != 0 or c == 0,
        )
        self.check_grid(
            "forall x. a*x^2+b*x+c>=0", "abc",
            lambda a, b, c: (a > 0 and b*b <= 4*a*c) or (a == b == 0 and c >= 0),
        )

    def test_parameter_dependent_root_order(self):
        grid = (-2, -1, -sp.Rational(1, 2), 0, sp.Rational(1, 2), 1, 2)
        # At a root of a*x+b, prem(x, a*x+b) = -b. Its sign needs
        # the sign of a as a correction factor, even when a is negative.
        self.check_grid(
            "exists x. a*x+b=0 and x>0", "ab",
            lambda a, b: a*b < 0 or a == b == 0, grid,
        )
        self.check_grid(
            "exists x. x^2=a and x>b", "ab",
            lambda a, b: a >= 0 and (b < 0 or a > b*b), grid,
        )
        self.check_grid(
            "exists x. a*x+b=0 and x^2<1", "ab",
            lambda a, b: abs(b) < abs(a) or a == b == 0, grid,
        )

    def test_quantifier_order(self):
        self.assert_closed("forall x. exists y. y>x", True)
        self.assert_closed("exists y. forall x. y>x", False)
        self.assert_closed("forall x. exists y. y^2=x", False)
        self.check_grid("forall x. exists y. y^2=x^2+a", "a", lambda a: a >= 0)
        self.check_grid("exists x. forall y. y^2+x*y+a>=0", "a", lambda a: a >= 0)
        self.assert_closed("forall x. exists y. forall z. z^2+2*x*z+y>=0", True)
        self.assert_closed("exists y. forall x. exists z. x^2+y^2+z^2=0", False)

    def test_against_independent_root_isolation(self):
        rng = random.Random(2022)
        x = sp.Symbol("x")

        def polynomial():
            leading = rng.choice((-2, -1, 1, 2))
            rest = [rng.randint(-3, 3) for _ in range(rng.randint(1, 3))]
            return sp.Poly([leading, *rest], x)

        for _ in range(12):
            polys = [polynomial(), polynomial()]
            p, q = (str(poly.as_expr()).replace("**", "^") for poly in polys)
            signs = set(realizable_signs(polys))
            # Probe every possible sign pair, including those absent from
            # the real line. Alternate direct and dual formulations.
            operators = {-1: "<", 0: "=", 1: ">"}
            for s, t in product(operators, repeat=2):
                body = f"({p} {operators[s]} 0 and {q} {operators[t]} 0)"
                if (s + t) % 2:
                    text = f"forall x. not {body}"
                    expected = (s, t) not in signs
                else:
                    text = f"exists x. {body}"
                    expected = (s, t) in signs
                with self.subTest(formula=text):
                    self.assert_closed(text, expected)
