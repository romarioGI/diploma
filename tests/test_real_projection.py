"""Public solver, certificate, reduction and display must describe the same phases."""
import json
from itertools import product
from unittest import TestCase

from sympy import Rational, Symbol

from tarski import convergence_locus, solve
from tarski.application import demonstration
from tarski.syntax import parse
from tarski.web import html
from tests.test_elimination import evaluate


class RealProjectionTests(TestCase):
    def assert_decision(self, text, truth):
        report = solve(text, field="real", method="isolate")
        self.assertEqual(report["result"], str(truth).lower())
        self.assertEqual(solve(report["reduction"], method="isolate", trace=False)["result"],
                         report["result"])
        self.assertEqual(solve(text, field="real", trace=False)["result"], report["result"])

    def test_paired_convergence_is_a_predicate(self):
        relation = "converges(x,[0,1],[0,-1],[1,0,0,0,-1])"
        self.assert_decision(f"forall x. {relation} <-> sin(x)=cos(x)", True)
        self.assert_decision(f"exists x. {relation} and cos(x)=0", False)
        self.assert_decision("forall x. not converges(x,[1],[0],[1,-1])", True)
        self.assert_decision("forall x. converges(x,[1],[0],[1,-1/2])", True)
        self.assert_decision("converges(0,[0],[1],[1,-1])", True)
        self.assert_decision("converges(0,[1],[0],[1,-1])", False)

    def test_phase_pole_in_combined_angle(self):
        # x = y = π/2 are finite in both charts, while x+y = π is not.
        for pred, expected in [("converges(x+y,[0],[1],[1,-1])", True),
                               ("converges(x+y,[0,1],[0,-1],[1,0,0,0,-1])", False)]:
            self.assert_decision("exists x. exists y. sin(x)=1 and sin(y)=1 and " + pred, expected)

    def test_graph_of_a_partially_defined_sum(self):
        # A=z/(2-z), B=z²/(1-z²). The second component vanishes at
        # all four admissible phases, including both poles of B.
        pair = "[0,1,0,-1],[0,0,2,-1],[2,-1,-2,1]"
        report = solve(f"exists x. sum_is(x,{pair},a)", field="real")
        self.assertEqual(report["loci"][0]["count"], 4)
        values = "a=1 or 5*a=-1 or 3*a=-1"
        self.assertEqual(solve(f"forall a. ({report['result']}) <-> ({values})")["result"], "true")
        self.assert_decision(f"sum_is(0,{pair},1)", True)
        self.assert_decision(f"exists x. sum_is(x,{pair},-1/3) and cos(x)=-1", True)
        self.assert_decision(f"exists x. sum_is(x,{pair},0)", False)

    def test_sum_is_does_not_assign_a_value_at_divergence(self):
        self.assert_decision("forall x. not sum_is(x,[1],[0],[1,-1],0)", True)
        self.assert_decision("forall x. sum_is(x,[0],[1],[1,-1],0) <-> sin(x)=0", True)
        self.assert_decision("exists x. sum_is(x,[0,1],[0,-1],[1,0,0,0,-1],0)", True)
        self.assert_decision("forall x. exists a. sum_is(x,[0,1],[0],[2,-1],a)", True)
        self.assert_decision("exists x. sum_is(x,[0,1],[0],[1],1+1)", False)
        self.assert_decision("forall x. sum_is(x,[1],[0],[1],1)", True)

    def test_forced_linear_factor(self):
        self.assert_decision("forall a. (forall x. (x-1)^2 != 0 or x=a) <-> a=1", True)
        self.assert_decision("forall a. (exists x. (2*x+1)^3=0 and x>a) <-> a < -1/2", True)

    def test_four_phases_but_three_cosine_values(self):
        formula = "exists x. converges(x,[0],[0,0,1],[1,0,-1]) and cos(x)=a"
        data = solve(formula, field="real")
        locus, = data["loci"]
        self.assertEqual(locus["count"], 4)
        self.assertEqual(locus["rotation"], ["1", "0"])
        self.assertTrue(locus["pole"])
        self.assertEqual(sorted(locus["points"]), [[-1, 0], [0, -1], [0, 1], [1, 0]])
        answer = parse(data["result"])
        for n in range(-5, 6):
            a = Rational(n, 3)
            self.assertEqual(evaluate(answer, {Symbol("a"): a}), n in (-3, 0, 3))
        self.assertIn("t^3 - t", demonstration(data))
        page = html(data)
        self.assertIn("<svg", page)
        self.assertIn("t^3 - t", page)
        self.assertNotIn("<script", page)
        self.assertEqual(data, json.loads(json.dumps(data)))

    def test_shift_is_bijective_but_shared(self):
        f = "exists x. sin(x+a)=1 and cos(2*x+2*a)=1"
        self.assert_decision(f, False)
        self.assertTrue(solve(f, field="real")["shifts"])
        self.assert_decision("exists x. exists y. sin(x/3+y/6)=1 and cos(2*x/3+y/3)=1", False)
        self.assert_decision("forall x. exists y. exp(x-y)=1", True)
        for text in ["exists x. sin(x+a)=0 and cos(x)=1",
                     "exists x. sin(x+a)=x", "exists x. sin(x+a)=exp(x+a)"]:
            with self.assertRaises(ValueError):
                solve(text, field="real")

    def test_genuine_compact_answers(self):
        for text, answer in [
            ("exists x. fcos(x,1/2)=a", "3*a + 1 >= 0 and a - 1 <= 0"),
            ("exists x. exp(x)+exp(-x)=a", "a - 2 >= 0"),
            ("exists x. taylor(x,[1],[1,-1/2])=a", "a = 0 or 3*a - 2 >= 0 and a - 2 <= 0"),
        ]:
            self.assertEqual(solve(text, field="real")["result"], answer)

    def test_linear_output_preserves_open_endpoints(self):
        a = Symbol("a")
        for op, joint in product(("=", "!=", "<", ">", ">=", "<="), ("or", "and", "<->", "->")):
            text = f"(a {op} 1 {joint} a >= 2) or (a>0 and a<1)"
            before = parse(solve(text, field="rcf")["result"])
            after = parse(solve(text, field="real")["result"])
            for i in range(-1, 6):
                point = {a: Rational(i, 2)}
                self.assertEqual(evaluate(before, point), evaluate(after, point))

    def test_no_capture_of_user_variables(self):
        data = solve("exists t. sin(t)=u1 and cos(t)=0", field="real")
        self.assertNotEqual(data["charts"][0]["coordinate"], "u1")
        for i in range(-2, 3):
            self.assertEqual(evaluate(parse(data["result"]), {Symbol("u1"): Rational(i)}), abs(i)==1)
        self.assert_decision("exists t. converges(t,[0],[1],[1,-1]) and cos(t)=-1", True)

    def test_invalid_inputs_cannot_masquerade_as_false(self):
        for text in ["exists x. converges(x,[1],[2],[0])", "converges(x,[1],[1])",
                     "exists a. converges(0,[a],[1],[a,-1])",
                     "exists a. exists x. converges(x,[x],[1],[1,-1])",
                     "exists a. sum_is(0,[1],[sin(a)],[1,-1],0)",
                     "exists x. sum_is(x,[1],[0],[1],cos(x))",
                     "exists x. sum_is(x,[1],[0],[1],x)",
                     "exists x. sum_is(x,[1],[0],[0],a)",
                     "exists x. sin(x)*x=0", "exists x. cos(x)^65=0",
                     "exists x. taylor(x^4096,[1],[1,-1/2])=0",
                     "exists x. sin(exp(x))=0", "exists x. fcos(x,1/2,1)=0",
                     "exists x. fcos(x,[1],[1],[1])=0"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                solve(text, field="real")
        with self.assertRaises(ValueError):
            convergence_locus([0, -16, 32, -52], [-32, 96, -40, -24], [16, -64, 40, 48, 41])
