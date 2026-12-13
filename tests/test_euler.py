"""Numerical and logical boundary cases for the Euler characteristic."""
from fractions import Fraction
from itertools import product
import re
from unittest import TestCase

from sympy import Rational, Symbol

from examples.extensions import SQUARE, game
from tarski.functions import calculate, eliminate
from tarski.syntax import parse
from tests.test_elimination import evaluate


class EulerTests(TestCase):
    def test_numeric_witness_and_consistency(self):
        data = calculate(dict(formula=SQUARE, dimension="2"))
        self.assertEqual(data["result"], "true")
        rows = data["steps"][0]["witness"]
        self.assertEqual({row["bits"]: (row["dimension"], Fraction(row["measure"]), int(row["chi"]))
                          for row in rows},
                         {"001": (0, 4, 4), "010": (1, 24, 0), "100": (2, 1, -3)})
        self.assertEqual(eliminate(SQUARE + " and not many4(f<0)", dimension=2), "false")
        self.assertEqual(eliminate(SQUARE.replace("-3", "-2") + " and many4(f<0)", dimension=2), "false")
        self.assertEqual(eliminate(SQUARE.replace("24", "0"), dimension=2), "true")

    def test_counterexample(self):
        data = calculate(dict(formula="forall f. chi(f=0)=0"))
        self.assertEqual(data["result"], "false")
        rows = data["steps"][0]["witness"]
        self.assertEqual(sum(int(row["chi"]) for row in rows), 1)
        self.assertTrue(any(row["bits"] == "1" and int(row["chi"]) for row in rows))

    def test_empty_fibre_under_alternating_quantifiers(self):
        # Even the constant nonpositive f must have a witness. Then the
        # intersection is empty. Conversely g=0 always witnesses n=0.
        for m in (1, 2, 3):
            q = "forall f. exists g. chi(f>0 and g=1)=n"
            ans = parse(eliminate(q, integers="n", dimension=m))
            for n in range(-2, 3):
                with self.subTest(dimension=m, n=n):
                    self.assertEqual(evaluate(ans, {Symbol("n"): Rational(n)}), n == 0)
                    self.assertEqual(eliminate(q[:-1]+str(n), dimension=m), str(n == 0).lower())

    def test_two_colour_game(self):
        ans = parse(eliminate(game(), dimension=2))
        eps = Rational(1, 10**20)
        for u, v in product((-1, 0, eps, Rational(1, 2), Rational(1, 2)+eps, 1),
                            (-2, 0, eps, 1, 24)):
            env = {Symbol("u"): Rational(u), Symbol("v"): Rational(v)}
            self.assertEqual(evaluate(ans, env), bool(0 < u <= Rational(1, 2) and v > 0))

    def test_ends_of_interval(self):
        # On [0,1] the complement has Euler characteristic 1-q.
        query = "exists f. vol1(f>0)=t and chi(f>0)=q"
        ans = parse(eliminate(query, integers="q"))
        for t, q in product((-1, 0, Rational(1, 3), 1, 2), (-10, -1, 0, 1, 12)):
            expected = 0 < t < 1 or (t == 0 and q >= 0) or (t == 1 and q <= 1)
            env = {Symbol("t"): Rational(t), Symbol("q"): Rational(q)}
            self.assertEqual(evaluate(ans, env), bool(expected))
        # In a square vol1=0 may also represent a two-dimensional set.
        self.assertEqual(eliminate("exists f. vol1(f>0)=0 and chi(f>0)=-3", dimension=2), "true")
        self.assertEqual(eliminate("exists f. vol1(f>0)=0 and chi(f>0)=-3"), "false")

    def test_observations_and_alternation(self):
        checks = [
            ("exists f. every(f=0) and chi(f=0)=1", True),
            ("exists f. every(f=0) and chi(f=0)=-1", False),
            ("exists f. bijection(f=0,f!=0)", False),
            ("exists f. bijection(f=0,f>0) and vol1(f=0)=2 and vol1(f>0)=3", True),
            ("exists f. bijection(f=0,f>0) and dim1(f=0) and dim2(f>0)", False),
            ("exists f. dim0(f>0) and chi(f>0)=0", False),
            ("exists f. dim0(f>0) and chi(f>0)=-1", False),
            ("exists f. vol2(f>0)>0 and chi(f>0)=-1 and many400(f>0)", True),
            ("forall f. exists g. chi(f=g)=-2", True),
            ("exists g. forall f. chi(f=g)=-2", False),
            ("forall f. chi(f=0)+chi(f!=0)=1", True),
            ("exists f. chi(f=0)=1 and chi(f!=0)=1", False),
            ("chi(true)=1 and chi(false)=0 and mod3(-1)=2", True),
            ("exists f. dim0(f<0) and not many1(f<0)", False),
            ("exists f. dim1(f=0) and dim2(f=0)", False),
        ]
        for q, truth in checks:
            with self.subTest(q=q):
                self.assertEqual(eliminate(q, dimension=2), str(truth).lower())

    def test_integer_projection_roundtrip(self):
        for k in (2, 3, 5):
            out = eliminate(f"exists n. {k}*n=chi(f>0)", integers="n")
            self.assertNotIn("qeAux", out)
            for value in (0, 1):
                self.assertEqual(eliminate(re.sub(r"\bf\b", str(value), out)),
                                 str(value == 0).lower())
        for q in ["exists n. 2*n+mod5(chi(f=0))=0", "bijection(f=0,g=0)",
                  "chi(f=0)=0 <-> chi(g=0)=0",
                  "exists f. vol1(f^2>=0 and h>0)=a and chi(f^2>=0 and h=1)=1"]:
            with self.subTest(q=q):
                data = calculate(dict(formula=q, integers="n", dimension="2"))
                eliminate(data["result"], dimension=2, integers="n")
                self.assertNotIn("qeAux", data["result"])

    def test_type_errors(self):
        for q in ["chi(f>0)=t", "vol1(f>0)=n", "chi(f=0)=vol1(f<0)",
                  "chi(f=0)=vol1(true)", "mod3(vol1(true))=0", "chi(n>0)=0",
                  "vol1(f=0)^2=1", "chi(f>0)*n=0", "chi(f>0)=1/2",
                  "n^2=1", "mod1(n)=0", "dim2(f>0)", "bijection(f>0)"]:
            with self.subTest(q=q), self.assertRaises(ValueError):
                eliminate(q, integers="n")
