"""Actual Taylor domains, parametric poles and exact specialization."""
from itertools import product
from unittest import TestCase

from sympy import Rational, Symbol

from tarski import solve
from tarski.syntax import parse
from tests.test_elimination import evaluate


class PowerGraphTests(TestCase):
    def answer(self, formula):
        data = solve(formula, field="real")
        self.assertEqual(solve(formula, field="real", trace=False)["result"], data["result"])
        self.assertNotIn("power_", data["reduction"])
        parse(data["reduction"])
        return parse(data["result"])

    def test_domain_and_continuation_differ(self):
        for text, value in [
            ("power_sum(3/2,[1],[1,-1/2],4)", True),
            ("taylor(3/2,[1],[1,-1/2])=0", True),
            ("power_sum(2,[1],[1,-1/2],0)", False),
            ("power_sum(3,[1],[1,-1/2],-2)", False),
            ("power_converges(-2,[1],[1,-1/2])", False),
            ("power_sum(-2,[1,1/2],[1,1/2],1)", True),
            ("not power_sum(1,[1],[1,-1],0)", True),
            ("forall x. power_sum(x,[1,-x],[1,-x],1)", True),
            ("forall a. power_sum(a,[1,2],[3],(1+2*a)/3)", True),
            ("exists x. power_sum(x,[1],[1,-1],1/2)", False),
            ("forall x. power_converges(x,[0],[1,-x,1])", True),
        ]:
            with self.subTest(text=text):
                self.assertIs(self.answer(text), value)

    def test_complete_domain_and_projection(self):
        cond = self.answer("power_converges(x,[1,-b],[1,-r])")
        graph = self.answer("power_sum(x,[1,-b],[1,-r],a)")
        proj = self.answer("exists x. power_sum(x,[1],[1,-r],a)")
        x, b, r, a = map(Symbol, "xbra")
        values = list(map(Rational, [-2,-1,"-1/2",0,"1/2",1,2]))
        for z, k, w in product(values, repeat=3):
            point = {x:z, b:k, r:w}
            expected = abs(w*z)<1 or k==w
            self.assertEqual(evaluate(cond, point), expected)
            value = (1-k*z)/(1-w*z) if w*z != 1 else Rational(1)
            for y in (value, value+1):
                self.assertEqual(evaluate(graph, {**point, a:y}), expected and y==value)
            self.assertEqual(evaluate(proj, {r:w, a:k}), k==1 if w==0 else 2*k>1)

    def test_specialization_can_change_the_recurrence(self):
        # (1-at)/((1-t)(1-bt)). Even a=b=1 leaves a pole.
        formula = self.answer("power_sum(1,[1,-a],[1,-1-b,b],y)")
        a, b, y = map(Symbol, "aby")
        for p, q in product(map(Rational, [-1,0,"1/2",1,2]), repeat=2):
            for v in (0, 1, 2, Rational(1,1-q) if q!=1 else -1):
                self.assertEqual(evaluate(formula, {a:p, b:q, y:v}),
                                 p==1 and abs(q)<1 and (1-q)*v==1)
        # One removable product factor depends on the parameter r itself.
        self.assertIs(self.answer("forall r. forall x. power_converges(x,[1,-r],[1,-1-r,r])"
                                  " <-> (x^2<1)"), True)

    def test_mixed_radii_and_degree_drop(self):
        self.assertIs(self.answer("forall x. converges(x,[0],[1],[1,-1,-1]) <-> sin(x)=0"), True)
        self.assertIs(self.answer("exists x. converges(x,[1],[0],[1,-1,-1])"), False)
        self.assertIs(self.answer("forall x. power_converges(x,[1],[1,-1,-1]) "
                                  "<-> (x^2<1 and x^4-3*x^2+1>0)"), True)
        self.assertIs(self.answer("power_sum(0,[3,2],[2,1,-1,1,-5],3/2)"), True)
        self.assertIs(self.answer("power_sum(2,[3,-6,9],[1,-2,3],3)"), True)

    def test_no_aliasing_or_loss_of_boundary(self):
        result = self.answer("exists x. converges(x,[0,1+r*(r^2-4),-r],[0,r],[1,-r])")
        for n in range(-10, 11):
            v = Rational(n, 4)
            self.assertEqual(evaluate(result, {Symbol("r"): v}), abs(v)<1 or abs(v)==2)
        for text in ["power_sum(x,[1],[a,-1],y)", "power_converges(x,[1],[0,1])",
                     "power_sum(x,[1],[1,-1],exp(x))", "power_sum(sin(x),[1],[1,-1],0)",
                     "power_converges(x,[1],[1,1,1,1,1,1])",
                     "exists x. power_converges(x,[1],[1,-1]) and sin(x)=0"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                solve(text, field="real")

    def test_univariate_signs_include_even_and_constant_factors(self):
        for op in ("=", "!=", "<", ">", "<=", ">="):
            text = f"((x-1)^2*(x+2)*(x^2+1) {op} 0 <-> x^2-1 > 0) or (x^2+4<0)"
            before, after = parse(text), self.answer(text)
            for value in range(-12,13):
                point = {Symbol("x"): Rational(value,4)}
                self.assertEqual(evaluate(before,point), evaluate(after,point))
