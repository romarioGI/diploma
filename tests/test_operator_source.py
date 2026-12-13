"""Round trips through the source language for free polynomial operators."""
import subprocess
import sys
from unittest import TestCase

from tarski.operators import calculate, eliminate


class OperatorSourceTests(TestCase):
    def assertEquivalent(self, answer, expected, degrees, others=(), integers=""):
        # Reparse and universally close the equivalence. This checks every
        # pointwise coefficient choice, including nonconstant functions.
        prefix = "".join(f"forall {name}. " for name in (*degrees, *others))
        query = prefix + f"({answer}) <-> ({expected})"
        self.assertEqual(eliminate(query, degrees, integers=integers), "true")

    def test_identity_and_coefficient_api(self):
        query, degrees = "forall f. every(P(f)=f)", {"P": 1}
        report = calculate(query, degrees)
        answer = report["result"]
        self.assertNotIn("P_", answer)
        self.assertIn("P(0)", answer)
        self.assertIn("P(1)", answer)
        self.assertEquivalent(answer, "every(P(0)=0 and P(1)=1)", degrees)
        self.assertIn("P_1", report["steps"][-1]["result"])
        self.assertEqual(eliminate(query, degrees),
                         calculate(query, degrees, output="coefficients")["result"])
        with self.assertRaises(ValueError):
            eliminate(query, degrees, output="invalid")

    def test_all_degrees_and_exact_interpolation(self):
        query = "every(P(9)=f)"
        for degree in range(9):
            with self.subTest(degree=degree):
                degrees = {"P": degree}
                answer = eliminate(query, degrees, output="source")
                self.assertNotIn("P_", answer)
                self.assertNotIn("P(9)", answer)
                for i in range(degree + 1):
                    self.assertIn(f"P({i})", answer)
                self.assertEquivalent(answer, query, degrees, ("f",))

    def test_bound_and_free_operators(self):
        degrees = {"P": 1, "Q": 0}
        query = "exists Q. forall f. every(Q(f)=P(f))"
        answer = eliminate(query, degrees, output="source")
        self.assertNotIn("Q", answer)
        self.assertEquivalent(answer, "every(P(0)=P(1))", degrees)
        self.assertEqual(eliminate("exists P. " + query, degrees, output="source"), "true")

    def test_composition_of_two_free_operators(self):
        degrees = {"P": 1, "Q": 1}
        answer = eliminate("forall f. every(P(Q(f))=f)", degrees, output="source")
        self.assertNotIn("P_", answer)
        self.assertNotIn("Q_", answer)
        self.assertEquivalent(answer, "every(P(Q(0))=0 and P(Q(1))=1)", degrees)

    def test_coincident_prefixes_and_nonintegral_weights(self):
        query = "every(P_0(P(f))=P_0_0)"
        degrees = {"P": 2, "P_0": 1}
        answer = eliminate(query, degrees, output="source")
        self.assertNotIn("P__", answer)
        self.assertNotIn("P_0__", answer)
        self.assertEquivalent(answer, query, degrees, ("f", "P_0_0"))

    def test_user_function_in_composition(self):
        degrees = {"Π": 1}
        answer = eliminate(r"\forall f. every(Π(Π(f))=f+Π_0)", degrees, output="source")
        self.assertNotIn("Π__", answer)
        self.assertEquivalent(answer,
            "every((Π(1)-Π(0))^2=1 and (Π(1)-Π(0)+1)*Π(0)=Π_0)", degrees, ("Π_0",))

    def test_scalar_and_integer_names_with_euler(self):
        degrees = {"P": 1}
        query = "vol1(P(1)>0)=P_0 and chi(P(1)>0)=P_1"
        answer = eliminate(query, degrees, output="source", integers="P_1")
        self.assertNotIn("P__", answer)
        self.assertEquivalent(answer, query, degrees, ("P_0", "P_1"), integers="P_1")

    def test_cli_source_default(self):
        query = "forall f. every(P(f)=f)"
        command = [sys.executable, "-m", "tarski.operators", "--operator", "P=1", query]
        result = subprocess.check_output(command, text=True)
        self.assertEquivalent(result, "every(P(0)=0 and P(1)=1)", {"P": 1})
        raw = subprocess.check_output(command + ["--output", "coefficients"], text=True)
        self.assertIn("P_0", raw)
