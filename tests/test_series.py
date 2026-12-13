"""Semantic checks for the exact analytic fragment, including chart boundaries."""
import json
import unittest

from sympy import Rational, Symbol

from tarski import solve
from tarski.syntax import parse
from tests.test_elimination import evaluate


class SeriesTests(unittest.TestCase):
    def check_closed(self, cases, method="isolate"):
        for formula, expected in cases:
            with self.subTest(formula=formula, method=method):
                result = solve(formula, field="real", trace=False, method=method)
                self.assertEqual(result["result"], "true" if expected else "false")

    def check_parameter(self, formula, points, predicate, name="a"):
        # A polynomial answer may be written many ways. Evaluate it exactly,
        # independently of the projection algorithm and its variable names.
        answer = parse(solve(formula, field="real", trace=False)["result"])
        for value in map(Rational, points):
            with self.subTest(formula=formula, value=value):
                self.assertEqual(evaluate(answer, {Symbol(name): value}), bool(predicate(value)))

    def test_punctured_circle_and_universal_dual(self):
        # The point (-1, 0) cannot be attained with any finite tan(x/2).
        cases = [
            ("exists x. cos(x)=-1 and sin(x)=0", True),
            ("forall x. sin(x)=0 -> cos(x)=1", False),
            ("exists x. sin(x)=1 and cos(x)=1", False),
            ("forall x. cos(x)^2+sin(x)^2=1", True),
        ]
        for method in ("table", "isolate"):
            self.check_closed(cases, method)

    def test_shared_rational_phases(self):
        self.check_closed([
            ("forall x. cos(x)=1-2*sin(x/2)^2", True),
            ("exists x. cos(x/2)=0 and cos(x)=1", False),
            ("forall x. sin(-3*x/2)=-sin(3*x/2)", True),
            ("forall x. forall y. sin(x+y)=sin(x)*cos(y)+cos(x)*sin(y)", True),
            ("forall x. forall y. cos(x-y)=cos(x)*cos(y)+sin(x)*sin(y)", True),
            ("forall x. exp(-x)*exp(x/2)^2=1", True),
            ("forall x. forall y. exp(x-y)*exp(y)=exp(x)", True),
            ("forall x. exp(x)+exp(-x)>=2", True),
            ("exists x. exp(x)+exp(-x)<2", False),
            ("forall x. exists y. exp(y)>sin(x)", True),
        ])

    def test_scope_and_quantifier_order(self):
        self.check_closed([
            ("forall x. exists y. sin(y)=cos(x)", True),
            ("exists y. forall x. sin(y)=cos(x)", False),
            # For x=-pi/2 the only possible y is pi modulo 2*pi.
            ("forall x. exists y. sin(x+y)=1", True),
            ("exists y. forall x. sin(x+y)=1", False),
            ("exists x. cos(x)=-1 and (forall x. exp(x)>0)", True),
            ("exists x. x=0 and (exists x. sin(x)=1)", True),
        ])
        self.check_parameter("(exists x. sin(x)=1) and x>0", [-1, 0, 1],
                             lambda x: x > 0, name="x")
        # A fresh chart coordinate must not capture an existing parameter.
        self.check_parameter("exists x. cos(x)=u1", [-2, -1, 0, 1, 2],
                             lambda u: abs(u) <= 1, name="u1")

    def test_parameter_images(self):
        eps = Rational(1, 10**20)
        grid = (-1-eps, -1, -eps, 0, eps, 1, 1+eps)
        self.check_parameter("exists x. sin(x)=a", grid, lambda a: -1 <= a <= 1)
        self.check_parameter("forall x. cos(x)<a", grid, lambda a: a > 1)
        self.check_parameter("exists x. exp(-x/3)=a", grid, lambda a: a > 0)
        self.check_parameter("forall x. exp(x)>a", grid, lambda a: a <= 0)

    def test_geometric_fourier(self):
        # z/(2-z) maps |z|=1 onto the circle of centre 1/3 and radius 2/3.
        self.check_closed([
            ("forall x. (3*fcos(x,1/2)-1)^2+9*fsin(x,1/2)^2=4", True),
            ("exists x. fcos(x,1/2)=-1/3 and fsin(x,1/2)=0", True),
            ("exists x. fsin(x,-1/2)=2/3", True),
            ("exists x. fsin(x,1/2)>2/3", False),
            ("forall x. fcos(x,0)=0 and fsin(x,0)=0", True),
        ])
        self.check_parameter("exists x. fcos(x,1/2)=a",
                             [-1, "-1/3", 0, 1, "1000001/1000000"],
                             lambda a: Rational(-1, 3) <= a <= 1)

    def test_fourier_from_coefficients(self):
        # The constant coefficient contributes to cosine, never to sine.
        self.check_closed([
            ("forall x. fcos(x,[1],[1,-1/2])=1+fcos(x,1/2)", True),
            ("forall x. fsin(x,[1],[1,-1/2])=fsin(x,1/2)", True),
            ("forall x. fcos(x,[1,0,2],[1])=1+2*cos(2*x)", True),
            ("forall x. fsin(x,[1,0,2],[1])=2*sin(2*x)", True),
            # At z=(3-4i)/5, (2-3z+z²)/(1+z/3+z²/4)=(-2952+5712i)/5521.
            ("exists x. cos(x)=3/5 and sin(x)=-4/5 and "
             "fcos(x,[2,-3,1],[1,1/3,1/4])=-2952/5521 and "
             "fsin(x,[2,-3,1],[1,1/3,1/4])=5712/5521", True),
            # A removable singularity in the generating function is harmless.
            ("forall x. fcos(x,[1,-1],[1,-1])=1", True),
        ])

    def test_taylor_closed_domain_and_zero_extension(self):
        # 1/(1-x/2) has a pole at 2; extension by zero must happen before
        # any denominator is cleared outside the specified closed interval.
        grid = [-2, -1, "-1/2", 0, "1/2", 1, 2, 3]
        self.check_parameter("taylor(a,[1],[1,-1/2])=0", grid, lambda a: abs(a) > 1)
        self.check_parameter("taylor(a,[1],[1,-1/2])>1", grid, lambda a: 0 < a <= 1)
        self.check_parameter("taylor(2*a,[-1],[-1,1/2])>0", grid, lambda a: abs(a) <= Rational(1, 2))
        self.check_closed([
            ("forall x. (x>=-1 and x<=1) -> (2-x)*taylor(x,[1],[1,-1/2])=2", True),
            ("exists x. x=2 and taylor(x,[1],[1,-1/2])=0", True),
            ("exists x. taylor(x,[1],[1,-1/2])>2", False),
        ])

    def test_reduction_is_a_polynomial_formula(self):
        for formula in ("exists x. sin(x)=0 and cos(x)=-1", "forall x. exp(x)>0"):
            with self.subTest(formula=formula):
                report = solve(formula, field="real")
                self.assertEqual(json.loads(json.dumps(report)), report)
                self.assertIsInstance(report["charts"], list)
                self.assertTrue(report["charts"])
                self.assertEqual(solve(report["reduction"], trace=False)["result"], "true")
                self.assertEqual(report["result"], "true")

    def test_explicit_rejections(self):
        for formula in (
            "exists x. x=sin(x)", "exists x. sin(x)=exp(x)",
            "exists x. sin(x^2)=0", "exists x. exp(x+1)>0",
            "exists x. cos(a*x)=0", "sin(a)>0", "exp(a)=2",
            "exists x. fcos(x,1)=0", "exists x. fsin(x,-1)=0",
            "exists x. fcos(x,[1],[1,0,1])=0",
            "exists x. fsin(x,[1],[1,-2])=0",
            "taylor(a,[1],[0])=0", "taylor(a,[1],[1,-1])=0",
        ):
            with self.subTest(formula=formula), self.assertRaises(ValueError):
                solve(formula, field="real", trace=False)
        for field in ("rcf", "acf0"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                solve("exists x. sin(x)=0", field=field)
