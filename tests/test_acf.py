"""Semantic checks for the unordered field, including complex parameters."""
import random
import unittest
from itertools import product

import sympy as sp

from tarski import solve
from tarski.acf import eliminate_acf
from tarski.algebra import LimitExceeded
from tarski.syntax import Atom, Logic, parse, pretty, render


def project(text):
    return eliminate_acf(parse(text))


def evaluate(f, env):
    if isinstance(f, bool):
        return f
    if isinstance(f, Atom):
        assert f.op in ("=", "!=")
        value = sp.expand(f.poly.xreplace(env))
        assert not value.free_symbols
        return (value == 0) == (f.op == "=")
    assert isinstance(f, Logic)
    values = [evaluate(a, env) for a in f.args]
    if f.op == "and":
        return all(values)
    if f.op == "or":
        return any(values)
    if f.op == "not":
        return not values[0]
    assert f.op == "<->"
    return values[0] == values[1]


class ACFTests(unittest.TestCase):
    def check_grid(self, text, variables, predicate):
        result = parse(render(project(text)))
        symbols = list(map(sp.Symbol, variables))
        for point in product((sp.S.Zero, 1, -1, sp.I, -sp.I), repeat=len(symbols)):
            with self.subTest(text=text, point=point):
                env = dict(zip(symbols, point))
                self.assertEqual(evaluate(result, env), bool(predicate(*point)))

    def test_select_field(self):
        text = "exists x. x^2+1=0"
        self.assertEqual(solve(text, field="rcf")["result"], "false")
        acf = solve(text, field="acf0")
        self.assertEqual(acf["result"], "true")
        self.assertEqual(acf["steps"], [])
        with self.assertRaises(ValueError):
            solve(text, field="unsupported")

    def test_domain_and_scope(self):
        for text, expected in (
            ("exists x. x^2+1=0", True),
            ("forall x. exists y. y^2=x", True),
            ("exists y. forall x. y^2=x", False),
            ("exists x. (x=1 and (forall x. x=1))", False),
            ("forall x. x^2=1 <-> (x=1 or x=-1)", True),
            ("forall x. x=x <-> false", False),
            ("forall x. x!=0 -> (exists y. x*y=1)", True),
            ("exists x. x/2=1/3 and x!=2/3", False),
            ("exists x. x-x=1", False),
        ):
            with self.subTest(text=text):
                self.assertIs(project(text), expected)
        self.check_grid("(exists x. x^2+1=0) and x^2+1=0", "x", lambda x: x*x == -1)

    def test_repeated_roots_and_exclusions(self):
        self.assertIs(project("exists x. (x-1)^6=0 and x!=1"), False)
        self.assertIs(project("exists x. (x^2+1)^3=0 and x^2!=-1"), False)
        self.assertIs(project("exists x. (x^2-1)^2=0 and x!=1 and x!=-1"), False)
        self.assertIs(project("exists x. (x^2-1)^2=0 and x!=1"), True)
        self.check_grid("exists x. (x-a)^2*(x-b)=0 and x!=a", "ab", lambda a, b: a != b)
        self.check_grid("exists x. a*x+b!=0", "ab", lambda a, b: a != 0 or b != 0)
        self.check_grid("forall x. a*x+b!=0", "ab", lambda a, b: a == 0 and b != 0)

    def test_specialization_before_division(self):
        self.check_grid("exists x. a*x^2+b*x+c=0", "abc",
                        lambda a, b, c: a != 0 or b != 0 or c == 0)
        self.check_grid("exists x. x^2=a and x^3=b", "ab", lambda a, b: a**3 == b**2)
        self.check_grid("exists x. a*x+b=0 and c*x+d=0", "abcd",
                        lambda a, b, c, d: (a*d == b*c if a != 0 or c != 0
                                             else b == d == 0))
        self.check_grid("forall y. exists x. a*x^2+b*x=y", "ab",
                        lambda a, b: a != 0 or b != 0)

    def test_against_known_complex_roots(self):
        # Build rational polynomials with conjugate pairs and repeated roots.
        rng = random.Random(274)
        x = sp.Symbol("x")
        factors = [x, x-1, x+1, x**2 + 1, x**2 + 2*x + 5]
        for _ in range(32):
            p = sp.prod(rng.choices(factors, k=4))
            r, q = (sp.prod(rng.choices(factors, k=2)) for _ in range(2))
            text = f"exists x. {pretty(p)}=0 and {pretty(r)}=0 and {pretty(q)}!=0"
            expected = any(sp.expand(r.subs(x, root)) == 0 and
                           sp.expand(q.subs(x, root)) != 0 for root in sp.roots(p, x))
            with self.subTest(text=text):
                self.assertIs(project(text), expected)

    def test_reject_order_and_excessive_dnf(self):
        for text in ("forall x. x^2>=0", "true or a<0", "x<=0", "0>1"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                project(text)
        large = " and ".join(f"(x={i} or x={i+1})" for i in range(13))
        with self.assertRaises(LimitExceeded):
            project("exists x. " + large)
