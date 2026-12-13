"""Semantic and syntax checks for the operator-to-coefficient translation."""
from itertools import product
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase

from sympy import Rational, Symbol

from examples.operators import IDENTITY, reports
from tarski import functions
from tarski.operators import coefficient_names, eliminate, translate
from tarski.syntax import parse
from tests.test_elimination import evaluate


class OperatorTests(TestCase):
    def test_examples(self):
        results = [r["data"]["result"] for r in reports()]
        self.assertEqual(results[:3], ["false", "true", "true"])
        constant, affine, euler = map(parse, results[3:6])
        self.assertEqual(len(results), 7)
        self.assertIdentity(results[-1])
        points = list(map(Rational, [-1, 0, 1, 2])) + [Rational(1, 2), Rational(1, 10**20)]
        for u, v in product(points, repeat=2):
            env = {Symbol("u"): u, Symbol("v"): v}
            with self.subTest(u=u, v=v):
                self.assertEqual(evaluate(constant, env), bool(0 <= u <= 1 and u == v))
                self.assertEqual(evaluate(affine, env), bool(0 <= u <= 1 and 0 <= v <= 1))
        for u, n in product(points, (-8, 0, 1, 2)):
            with self.subTest(u=u, n=n):
                env = {Symbol("u"): u, Symbol("n"): Rational(n)}
                truth = 0 < u < 1 or (u == 0 and n >= 0) or (u == 1 and n <= 1)
                self.assertEqual(evaluate(euler, env), bool(truth))

    def test_degree_and_composition(self):
        query = "exists P. forall f. every(P(f)=f^2)"
        self.assertEqual(eliminate(query, {"P": 1}), "false")
        self.assertEqual(eliminate(query, {"P": 2}), "true")
        query = "∀P. ∃Q. ∀f. every(Q(f)=P(P(f)))"
        self.assertEqual(eliminate(query, {"P": 1, "Q": 0}), "false")
        self.assertEqual(eliminate("exists P. every(P(0)=0 and P(1)=1)", {"P": 0}), "false")

    def test_free_operators(self):
        query = "forall f. every(P(f)=f)"
        self.assertEqual(coefficient_names(query, {"P": 1}), {"P": ("P_0", "P_1")})
        self.assertEqual(eliminate(query, {"P": 1}), "(not many1(P_1 - 1 != 0 or P_0 != 0))")
        query = "exists Q. forall f. every(Q(f)=P(f))"
        result = eliminate(query, {"P": 1, "Q": 0})
        self.assertIn("P_1", result)
        self.assertNotIn("Q_", result)

    def test_free_composition_with_a_separate_parameter(self):
        # For P(f) = a*f + b, composition gives a²*f + (a+1)*b.
        query = "forall f. every(P(P(f))=f+P_0)"
        result = eliminate(query, {"P": 1})
        for a, b, shift in product((-1, 0, 1, 2), (-2, 0, 1), (-4, 0, 2)):
            with self.subTest(a=a, b=b, shift=shift):
                closed = (result.replace("P__1", f"({a})").replace("P__0", f"({b})")
                          .replace("P_0", f"({shift})"))
                expected = a*a == 1 and (a+1)*b == shift
                self.assertEqual(functions.eliminate(closed), str(expected).lower())

    def test_capture_avoidance(self):
        # Capturing P_0 would make the first sentence true.
        query = "exists P. forall P_0. every(P(0)=P_0)"
        self.assertEqual(eliminate(query, {"P": 0}), "false")
        query = "forall P_0. exists P. every(P(0)=P_0)"
        self.assertEqual(eliminate(query, {"P": 0}), "true")
        degrees = {"P": 1, "P_": 1}
        names = coefficient_names(query, degrees, integers="P__1")
        all_names = [x for cs in names.values() for x in cs]
        self.assertEqual(len(set(all_names)), 4)
        self.assertTrue(set(all_names).isdisjoint({"P_0", "P__1", "P", "P_"}))
        self.assertIn("P__0", translate(query, {"P": 0}))

    def test_identifiers_next_to_tex_commands(self):
        # A constant operator can always return the free function Π_0 + 1.
        # Capturing Π_0 turns the equality into the contradiction a = a + 1.
        query = r"exists Π. every(Π(0)=1\cdotΠ_0+1)"
        self.assertEqual(coefficient_names(query, {"Π": 0}), {"Π": ("Π__0",)})
        self.assertEqual(eliminate(query, {"Π": 0}), "true")
        query = r"\forallΠ. every(Π(0)=0)"
        self.assertEqual(eliminate(query, {"Π": 0}), "false")
        query = r"\forallП. \forall f. every(П(f)=1\timesП(П(f)))"
        self.assertEqual(eliminate(query, {"П": 0}), "true")
        self.assertEqual(eliminate(query, {"П": 1}), "false")
        with self.assertRaises(ValueError):
            translate(r"every(Π(f)=1\cdotΠ)", {"Π": 0})

    def test_function_is_not_a_scalar_after_cancellation(self):
        prefix = "exists P. every(P(f)=0) and "
        for arg in ("f-f", "mod3(f-f)", "chi(P(f)=0)+f-f"):
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                eliminate(prefix + f"mod2({arg})=0", {"P": 0})
        query = prefix + "mod2(mod3(chi(P(f)=0)))=1"
        self.assertEqual(eliminate(query, {"P": 0}), "true")

    def test_argument_grouping_and_dimension(self):
        q = "forall P. forall f. every(P(f-1)+P(f+1)=2*P(f))"
        self.assertEqual(eliminate(q, {"P": 1}), "true")
        self.assertEqual(eliminate(q, {"P": 2}), "false")
        q = "exists P. vol1(P(0)>0)=2"
        self.assertEqual(eliminate(q, {"P": 1}, dimension=1), "false")
        self.assertEqual(eliminate(q, {"P": 1}, dimension=2), "true")

    def test_invalid_queries(self):
        for query in ("P(f)=0", "every(P=0)", "exists P. forall P. every(P(f)=0)",
                      "every(P()=0)", "every(P(f,g)=0)", "every(P(f=0)=0)",
                      "every(P(f)=Q(f))", "every(P(f)=0) and f=2", "every(P(f)=P)",
                      "exists P every(P(f)=0)", "not (exists P. every(P(f)=0))",
                      "every(" + "P("*9 + "f" + ")"*9 + "=0)"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                eliminate(query, {"P": 0})
        for degrees in ({}, {"P": -1}, {"P": 9}, {"P": True}, {"P": "1"}, {"P!": 1},
                        {"exists": 1}, {"vol1": 1}, {"mod2": 1}, {"every": 1}, {"chi": 1}):
            with self.subTest(degrees=degrees), self.assertRaises(ValueError):
                translate("every(P(f)=f)", degrees)
        with self.assertRaises(ValueError):
            translate("every(P(f)=f)", {"P": 1}, integers="P")

    def test_cli_and_export(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "operators.html"
            run = subprocess.check_output(
                [sys.executable, "-m", "examples.operators", "--operator", "P=1",
                 "--demo", "--html", str(out), "exists P. forall f. every(P(f)^2=f^2+1)"],
                text=True)
            self.assertIn("exists P_0. exists P_1. forall f.", run)
            self.assertIn("false", run)
            page = out.read_text("utf-8")
            self.assertIn("Глава 10", page)
            self.assertIn("P(f)^2=f^2+1", page)
            self.assertIn("P_0", page)
            self.assertIn("<code>false</code>", page)

    def assertIdentity(self, answer):
        self.assertNotIn("P_", answer)
        self.assertIn("P(0)", answer)
        self.assertIn("P(1)", answer)
        query = f"forall P. ({answer}) <-> every(P(0)=0 and P(1)=1)"
        self.assertEqual(eliminate(query, {"P": 1}), "true")

    def test_free_operator_cli_and_export(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "free.html"
            args = [sys.executable, "-m", "examples.operators", "--operator", "P=1",
                    "--html", str(path), IDENTITY]
            source = subprocess.check_output(args, text=True)
            self.assertNotIn("P_", source)
            answer = source.strip().splitlines()[-1]
            self.assertIdentity(answer)
            page = path.read_text("utf-8")
            self.assertIn(f"<code>{answer}</code>", page)
            self.assertIn("P_1 = P(1) − P(0)", page)
            self.assertIn("Переход к коэффициентам", page)
            self.assertIn("--output source", page)
            raw = subprocess.check_output([*args, "--output", "coefficients"], text=True)
            self.assertIn("P_1", raw)
            self.assertIn("--output coefficients", path.read_text("utf-8"))
