"""Independent semantic checks. For parametric assertions search for a real
counterexample to the proposed answer, rather than compare pretty printing.
"""
import unittest

import sympy as sp
import z3

from tarski.nash_finite import compatible
from tarski.nash_qe import eliminate
from tarski.nash_rcf import Projection
from tarski.syntax import parse, render
from tests.test_landmarks import as_z3


class NashIndependentTests(unittest.TestCase):
    def equivalent(self, answer, expected, **params):
        actual = as_z3(answer, **params)
        solver = z3.SolverFor("QF_NRA")
        solver.set(timeout=5000)
        solver.add(actual != expected)
        result = solver.check()
        if result == z3.sat:
            self.fail(f"{answer} differs from {expected} at {solver.model()}")
        self.assertEqual(result, z3.unsat, solver.reason_unknown())

    def point(self, formula, degree=2):
        result = eliminate(formula, {"T": degree})
        self.assertTrue(result.startswith("every(") and result.endswith(")"), result)
        return result[6:-1]

    def test_one_response_or_a_fresh_one_for_each_argument(self):
        # A constant response works at any one given f. No response of
        # total degree two agrees with t³ at every real t.
        for obs in ("every", "many23"):
            body = f"{obs}(T(f)=f^3)"
            with self.subTest(observation=obs):
                self.assertEqual(eliminate("exists T. exists f. "+body, {"T": 2}), "true")
                self.assertEqual(eliminate("forall T. forall f. "+body, {"T": 2}), "false")
                self.assertEqual(eliminate("forall f. exists T. "+body, {"T": 2}), "true")
                self.assertEqual(eliminate("exists T. forall f. "+body, {"T": 2}), "false")
                self.assertEqual(eliminate("exists T. forall f. "+body, {"T": 3}), "true")

    def test_global_observations_and_alternation(self):
        for body in ("vol1(T(0)=f)=1", "every(T(0)=f) or every(T(1)=f)"):
            with self.subTest(body=body):
                self.assertEqual(eliminate("forall f. exists T. "+body, {"T": 2}), "true")
                self.assertEqual(eliminate("exists T. forall f. "+body, {"T": 2}), "false")
        # Distinct observations of the same call must use exactly one value.
        for node, expected in ((0, "false"), (1, "true")):
            formula = f"exists T. every(T(0)=1) and vol1(T({node})=0)>0"
            self.assertEqual(eliminate(formula, {"T": 2}), expected)

    def test_affine_against_quadratic_response(self):
        degrees = {"S": 1, "T": 2}
        two = "every(S(0)=T(0) and S(1)=T(1))"
        three = "every(S(0)=T(0) and S(1)=T(1) and S(2)=T(2))"
        # An affine response interpolates two distinct nodes. T(t)=t² is
        # a counterexample to interpolation at a third prescribed node.
        for prefix, body, expected in [
            ("forall T. exists S. ", two, "true"),
            ("exists S. forall T. ", two, "false"),
            ("forall T. exists S. ", three, "false"),
            ("forall S. exists T. ", three, "true"),
        ]:
            with self.subTest(prefix=prefix, body=body):
                self.assertEqual(eliminate(prefix+body, degrees), expected)

    def test_adaptive_arguments_and_coalescence(self):
        a, b, c = z3.Reals("a b c")
        body = self.point("exists T. every(T(a)=b and T(T(a))=c)")
        self.equivalent(body, z3.Or(a != b, b == c), a=a, b=b, c=c)
        self.assertEqual(eliminate("forall T. every(T(a)=a -> T(T(a))=a)", {"T": 2}), "true")
        formula = "exists T. every(T(0)=1 and T(T(0))=T(0) and T(1)=0)"
        self.assertEqual(eliminate(formula, {"T": 2}), "false")

    def test_free_operators_survive_nested_calls(self):
        d = {"T": 2, "S": 1}
        formula = "exists T. every(T(S(S(x)))=b and T(S(y))=c)"
        answer = eliminate(formula, d)
        self.assertNotRegex(answer, r"\b(T|exists|forall|qeNash\d+)\b")
        self.assertIn("S(S(x))", answer)
        self.assertIn("S(y)", answer)
        # Reparse and specialize both occurrences of S to the same constant.
        body = answer.replace("S(S(x))", "0").replace("S(y)", "0")
        b, c = z3.Reals("b c")
        self.equivalent(body[6:-1], b == c, b=b, c=c)
        self.assertEqual(eliminate(answer, d), answer)

    def test_no_capture_of_private_looking_user_names(self):
        x, y, b, c = z3.Reals("x y b c")
        body = self.point("exists T. every(T(qeNash0)=b and T(qeNashX0)=c)")
        self.equivalent(body, z3.Or(x != y, b == c), qeNash0=x, qeNashX0=y, b=b, c=c)

    def test_quadratic_discriminant_including_constant_and_linear_fibers(self):
        a, b, c, u = z3.Reals("a b c u")
        body = self.point("exists T. forall f. every(T(f)^2=a*f^2+b*f+c and T(0)=u)")
        # For a>0 use the minimum at -b/(2a). For a=0 only a nonnegative
        # constant survives. The prescribed value at 0 fixes its sign.
        expected = z3.And(c == u*u, z3.Or(z3.And(a > 0, 4*a*c >= b*b),
                                           z3.And(a == 0, b == 0)))
        self.equivalent(body, expected, a=a, b=b, c=c, u=u)

    def test_branch_choice_at_and_away_from_a_double_zero(self):
        a, b = z3.Reals("a b")
        same = self.point("exists T. forall x. every(T(x)^2=1+x^2 and T(-1)=a and T(1)=b)")
        switch = self.point("exists T. forall x. every(T(x)^2=x^2 and T(-1)=a and T(1)=b)")
        self.equivalent(same, z3.And(a*a == 2, b == a), a=a, b=b)
        self.equivalent(switch, z3.And(a*a == 1, b == -a), a=a, b=b)

    def test_multiplicities_and_minimal_degree(self):
        for equation, degree, result in [
            ("T(x)^4=(x^2+1)^2", 2, "true"),     # square root, not fourth degree
            ("T(x)^4=(x^2+1)^3", 5, "false"),    # irreducible relation, degree 6
            ("T(x)^4=(x^2+1)^3", 6, "true"),
            ("T(x)^3=-(x^2+1)^3", 2, "true"),
            ("T(x)^2=x^2*(x^2+1)^2", 2, "false"),
            ("T(x)^2=x^2*(x^2+1)^2", 3, "true"),
            ("T(x)^4=x^2", 4, "false"),          # nonanalytic at 0
            ("T(x)^4=-(x^2+1)^4", 8, "false"),
            ("T(x)^4=x^4 and T(-1)=1 and T(1)=1", 4, "false"),
            ("T(x)^4=x^4 and T(-1)=-1 and T(1)=1", 4, "true"),
        ]:
            with self.subTest(equation=equation, degree=degree):
                formula = f"exists T. forall x. every({equation})"
                self.assertEqual(eliminate(formula, {"T": degree}), result)

    def test_polynomial_degree_drop_and_extra_sample(self):
        a, b, c, d = z3.Reals("a b c d")
        body = self.point("exists T. forall x. every(T(x)=a*x^7+b*x^3+c*x and T(2)=d)")
        self.equivalent(body, z3.And(a == 0, b == 0, d == 2*c), a=a, b=b, c=c, d=d)

    def test_rigid_inverse_and_nonanalytic_or_partial_inverses(self):
        x, y = sp.symbols("x y")
        a, b = z3.Reals("a b")
        for sign in (-1, 1):
            pairs = [(sign*(j**3+j), j) for j in range(10)]
            result = compatible(3, pairs+[(x, y)], Projection())
            self.equivalent(render(result), a == sign*(b**3+b), x=a, y=b)
        for p in (lambda j: j**3, lambda j: j**2, lambda j: j**3-2*j):
            # All the sample abscissae are distinct; obstruction is global.
            self.assertIs(compatible(3, [(p(j), j) for j in range(10)], Projection()), False)

    def test_rcf_alternation_and_degenerate_quadratic(self):
        qe = Projection()
        a, b, c = z3.Reals("a b c")
        result = qe.eliminate(parse("forall x. exists y. y^2=x^2+a"))
        self.equivalent(render(result), a >= 0, a=a)
        self.assertIs(qe.eliminate(parse("exists y. forall x. y^2=x^2+a")), False)
        result = qe.eliminate(parse("exists x. a*x^2+b*x+c=0"))
        expected = z3.If(a == 0, z3.Or(b != 0, c == 0), b*b >= 4*a*c)
        self.equivalent(render(result), expected, a=a, b=b, c=c)
