"""Lindemann–Weierstrass reduction for the algebraic phase sort."""
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from sympy import Rational, Symbol

from tarski.phase import calculate, demonstration
from tarski.syntax import parse
from tests.test_elimination import evaluate


class PhaseTests(TestCase):
    def closed(self, text, truth, phases="t,s"):
        with self.subTest(text=text):
            self.assertEqual(calculate({"phases": phases, "formula": text})["result"],
                             "true" if truth else "false")

    def check(self, text, variables, predicate, phases="t,s"):
        result = calculate({"formula": text, "phases": phases})
        answer = parse(result["result"])
        grid = list(map(Rational, [-2, -1, 0, 1, 2])) + [Rational(1, 3), Rational(1, 10**30)]
        for point in product(grid, repeat=len(variables)):
            with self.subTest(text=text, point=point):
                env = dict(zip(map(Symbol, variables), point))
                self.assertEqual(evaluate(answer, env), bool(predicate(*point)))
        return result

    def test_equal_frequencies_and_zero_coefficients(self):
        data = self.check("a*(cos(t)-cos(s))=0", "ats",
                          lambda a, t, s: a == 0 or t == s or t == -s)
        self.assertEqual(data["atoms"][0]["partitions"], 15)
        self.assertEqual(len(data["atoms"][0]["cases"]), 3)
        self.assertEqual(len(data["atoms"][0]["terms"]), 4)
        self.check("a*cos(t)+b*sin(t)=0", "abt",
                   lambda a, b, t: a == 0 and (t == 0 or b == 0))
        self.check("cos(t)^2!=a", "ta", lambda t, a: t != 0 or a != 1)
        self.check("cos(t)*sin(s)=0", "ts", lambda t, s: s == 0)
        self.check("sin(t)=sin(s)", "ts", lambda t, s: t == s)

    def test_closed_identities_and_transcendence(self):
        for text, truth in [
            ("exists t. cos(t)=0", False),
            ("exists t. cos(t)=-1", False),
            ("forall t. (sin(t)=0 <-> t=0)", True),
            ("forall t. sin(t)^2+cos(t)^2=1", True),
            ("forall t. forall s. sin(t+s)=sin(t)*cos(s)+sin(s)*cos(t)", True),
            ("sin(0)=0 and cos(0)=1 and sin(1/7)!=0", True),
            ("exists a. sin(1)=a", False),
            ("forall t. t!=0 or cos(t)=1", True),
            ("forall t. exists s. cos(t)=cos(s) and t!=s", False),
            ("forall t. exists s. sin(s)!=sin(t) and s!=0", True),
            ("exists t. forall s. cos(s)=cos(t)", False),
            ("exists t. t!=0 and (exists t. sin(t)=0)", True),
        ]:
            self.closed(text, truth)

    def test_mixed_quantification_and_affine_shifts(self):
        self.check("exists a. a=cos(t)", "t", lambda t: t == 0)
        self.check("exists a. a^2=b and a>0 and (sin(t)=0 or a=2)",
                   "bt", lambda b, t: b > 0 and (t == 0 or b == 4))
        self.check("exists t. c*(cos(t)-cos(s))=0 and sin(t)=b",
                   "bcs", lambda b, c, s: b == 0 and (c == 0 or s == 0))
        self.check("sin((v+1)/2)=sin(u)", "uv",
                   lambda u, v: v + 1 == 2*u, phases="u, v")
        self.check("cos(2*t)=cos(1-t)", "t", lambda t: t == -1 or 3*t == 1)
        self.closed("forall t. (exists a. cos(t)=a) <-> t=0", True)
        self.closed("exists a. forall t. a*cos(t)=0 and a!=0", False)
        self.closed("forall t. exists a. (t=0 and a=0) or (t!=0 and a=1)", True)
        self.closed("exists a. forall t. (t=0 and a=0) or (t!=0 and a=1)", False)
        self.check("exists t. cos(t)=phaseAux0", ["phaseAux0"], lambda x: x == 1)
        self.closed("exists t. cos(t)=0", False, phases="t,phaseAux0")

    def test_trace_and_rendering(self):
        params = dict(mode="phase", phases="t,s",
                      formula="exists t. c*(cos(t)-cos(s))=0 and sin(t)=b")
        data = json.loads(json.dumps(calculate(params)))
        brief = calculate(params, trace=False)
        self.assertEqual(brief["result"], data["result"])
        self.assertFalse(brief["atoms"] or brief["steps"])
        self.assertEqual(data["steps"][0]["roots"], ["0"])
        self.assertTrue(data["steps"][0]["forced"])
        report = demonstration(data)
        self.assertIn("Проверено разбиений — 15", report)
        self.assertIn("1,3 | 2,4", report)
        self.assertNotIn("phaseAux", report)
        env = Environment(loader=FileSystemLoader(Path(__file__).parents[1] / "tarski"),
                          autoescape=True, undefined=StrictUndefined)
        page = env.get_template("phase.jinja").render(data=data)
        self.assertIn("{1, 3} · {2, 4}", page)
        self.assertIn(data["result"], page)
        self.assertNotIn("phaseAux", page)

    def test_boundaries_and_errors(self):
        for query in ("sin(a*t)=0", "cos(t*t)=0", "sin(t)>0", "t<0", "t=a",
                      "t*cos(t)=0", "sin(cos(t))=0", "sin(x)=0", "sin(",
                      "cos(t)^8=0", "t^2=0", "a<sin(t)", "cos(t)^4096=0"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                calculate({"formula": query})
        for names in ("", "t,t", "t,", "t,s+1", "t,1", "t,and"):
            with self.subTest(names=names), self.assertRaises(ValueError):
                calculate({"phases": names, "formula": "sin(t)=0"})
        for params in ({"mode": "bad"}, {"formula": "true", "parameter": "x"},
                       {"formula": 42}, {"phases": ["t"]}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                calculate(params)
