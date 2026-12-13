"""Exact image checks for a continuous family with a certified remainder."""
from fractions import Fraction
import json
import unittest

import sympy as sp

from tarski.enclosure import solve_image
from tarski.engine import solve


class EnclosureTests(unittest.TestCase):
    def test_infinite_nonrational_series(self):
        # h=P+(1/8)*sum_{k>=0}(x/2)^(2^k). The unbounded gaps between
        # nonzero coefficients preclude an eventual linear recurrence of
        # fixed order, hence a rational generating function. The tail is
        # continuous by uniform convergence and bounded by (1/8)*2=1/4.
        p = "3/4*(4*(2*x-1)^3-3*(2*x-1))"
        data = solve_image("u^2=a and u>1/2", polynomial=p, error=Fraction(1, 4))
        check = f"forall a. (({data['result']}) <-> (4*a>1 and a<=1))"
        self.assertEqual(solve(check, trace=False)["result"], "true")
        proof = data["certificate"]
        self.assertTrue(proof["conditional"])
        self.assertEqual(proof["error"], "1/4")
        self.assertEqual(len(proof["assumptions"]), 2)
        self.assertEqual(set(proof["checks"]), {"lower", "upper"})
        for bound in proof["checks"].values():
            self.assertEqual(bound["result"], "true")
            self.assertEqual(bound["steps"][0]["method"], "isolate")
        self.assertEqual(json.loads(json.dumps(data)), data)

    def test_quantifiers_include_endpoints(self):
        for kind, body, expected in [
            ("exists", "v=0 or v>3", "true"),
            ("exists", "v=1", "true"),
            ("exists", "v>1", "false"),
            ("forall", "v>=0 and v<=1", "true"),
            ("forall", "v<1", "false"),
        ]:
            with self.subTest(kind=kind, body=body):
                data = solve_image(body, variable="v", quantifier=kind, polynomial="0",
                                   error=sp.Rational(1), trace=False)
                self.assertEqual(data["result"], expected)
                self.assertEqual(data["steps"], [])
                self.assertTrue(data["certificate"]["conditional"])
                for bound in data["certificate"]["checks"].values():
                    self.assertEqual(bound["steps"], [])

    def test_sharp_envelope_can_exceed_unit_bound(self):
        # h(x)=3/2-x can exceed 1, yet 0<=h and x*h<=9/16 on [0,1].
        data = solve_image("x=1", variable="x", polynomial="3/2-x", error="0")
        self.assertEqual(data["result"], "true")

    def test_binding_and_scope(self):
        # A local x must not collide with the source in either bound.
        args = dict(polynomial="x", error=0)
        data = solve_image("u=0 and (exists x. x=u+1) and (exists u. u=7)", **args)
        self.assertEqual(data["result"], "true")
        data = solve_image("u=a and (forall u. u=u) and (exists b. b=a)", **args)
        check = f"forall a. (({data['result']}) <-> (a>=0 and a<=1))"
        self.assertEqual(solve(check, trace=False)["result"], "true")
        with self.assertRaisesRegex(ValueError, "Свободный x"):
            solve_image("u>x", **args)

    def test_inconclusive_even_if_query_would_be_true(self):
        for p, e, side in [("-2", 0, "нижняя"), ("2", 0, "верхняя"), ("0", 2, "нижняя")]:
            with self.subTest(p=p, e=e), self.assertRaisesRegex(
                    ValueError, f"Сертификат недостаточен.*{side}"):
                solve_image("u=0", polynomial=p, error=e, trace=False)

    def test_reject_invalid_data_before_evaluating(self):
        defaults = dict(polynomial="x", error=0)
        for override in [
            {"polynomial": "x) or true or (x"}, {"polynomial": "x=0"},
            {"polynomial": "x+a"}, {"polynomial": "1/x"}, {"polynomial": "sin(x)"},
            {"variable": "u + 0"}, {"variable": "u. true or u"},
            {"error": 0.1}, {"error": True}, {"error": -1}, {"error": "1/0"},
            {"error": "1=1"}, {"error": "x"}, {"quantifier": "no"},
        ]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                solve_image("u=1", **{**defaults, **override})
