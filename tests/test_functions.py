"""Semantic tests on the ring of definable (not necessarily continuous) functions."""
from contextlib import redirect_stdout
from io import StringIO
import re
from unittest import TestCase

from sympy import Rational, Symbol

from tarski.functions import eliminate
from tarski.syntax import parse
from tests.test_elimination import evaluate


class FunctionTests(TestCase):
    def closed(self, text, truth, dimension=1):
        with self.subTest(text=text, dimension=dimension):
            self.assertEqual(eliminate(text, dimension=dimension), "true" if truth else "false")

    def scalar(self, text, predicate, dimension=1):
        formula = parse(eliminate(text, dimension=dimension))
        eps = Rational(1, 10**20)
        quarter = Rational(1, 4)
        half = Rational(1, 2)
        grid = (-1, -eps, 0, eps, quarter, quarter+eps, half, half+eps, 1-eps, 1, 1+eps, 12)
        for a in map(Rational, grid):
            with self.subTest(text=text, dimension=dimension, a=a):
                self.assertEqual(evaluate(formula, {Symbol("a"): a}), bool(predicate(a)))

    def test_ambient_measure_and_lower_dimensional_volume(self):
        # A subset of the interval has length ≤1. In a square, disjoint
        # parallel segments can be packed to reach any prescribed length.
        query = "exists f. vol1(f>0)=a"
        self.scalar(query, lambda a: 0 <= a <= 1)
        self.scalar(query, lambda a: a >= 0, dimension=2)
        self.scalar("exists f. vol2(f>0)=a", lambda a: 0 <= a <= 1, dimension=2)

    def test_only_the_top_dimensional_measure_is_reported(self):
        for text, truth in [
            ("vol1(f>0)=2 and vol1(f<0)=3 and vol2(f=0)=1", True),
            ("vol2(f>0)=1 and vol1(f>0)=1", False),
            ("vol1(f>0)=1 and vol1(f<=0)=1", False),
            # Adding a region of positive area makes vol1 switch to zero.
            ("vol1(f>0)=2 and vol1(f>=0)=0", True),
            ("vol2(f>0)=2/3 and vol2(f<0)=2/3", False),
        ]:
            self.closed("exists f. " + text, truth, dimension=2)

    def test_full_measure_is_weaker_than_everywhere(self):
        self.closed("exists f. vol1(f>0)=1 and many2(f<=0) and not many3(f<=0)", True)
        self.closed("exists f. every(f>0) and many1(f<=0)", False)
        self.closed("exists f. vol1(f=0)>0 and not many3(f=0)", False)
        self.closed("exists f. vol2(f>0)=1/3 and vol2(f<0)=2/3 "
                    "and many2(f=0) and not many3(f=0)", True, dimension=2)

    def test_disjoint_finite_parts_require_the_sum_of_their_bounds(self):
        for n in (5, 6):
            self.closed(f"exists f. many2(f>0) and many3(f<0) and not many{n}(f!=0)", n == 6)

    def test_cardinality_under_two_binders(self):
        for n in (4, 5):
            self.closed(f"forall f. exists g. many{n}(f=0) -> "
                        "(many2(f=0 and g=0) and many3(f=0 and g!=0))", n == 5)

    def test_pointwise_witness_and_quantifier_order(self):
        # Take g=1/f where f is nonzero and g=0 elsewhere. A fixed
        # g cannot serve for both f=1 and f=2.
        self.closed("forall f. exists g. every(f*g*f=f)", True)
        self.closed("exists g. forall f. every(f*g*f=f)", False)
        self.closed("forall f. exists g. every(g^2=f)", False)
        self.closed("forall f. exists g. every(g^2=f^2 and g>=0)", True)

    def test_real_operations_and_scalar_quantifier_order(self):
        # A subset and its complement have product of lengths x(1−x).
        self.scalar("exists f. vol1(f>0)*vol1(f<=0)=a", lambda a: 0 <= 4*a <= 1)
        body = "(a>=0 and a<=1) -> vol1(f=0)=a"
        self.closed("forall a. exists f. " + body, True)
        self.closed("exists f. forall a. " + body, False)

    def test_subdivision_inside_an_arbitrary_definable_set(self):
        self.closed("forall f. exists g. 2*vol1(f>0 and g>0)=vol1(f>0)", True)
        # Even a tiny two-dimensional cell contains arbitrarily many
        # disjoint short segments, independent of its own area.
        self.closed("forall f. exists g. vol2(f>0)>0 -> vol1(f>0 and g>0)=2", True, dimension=2)
        for d in (1, 2):
            # One can carve length L² from length L precisely when L≤1.
            self.closed("forall f. exists g. vol1(f>0 and g>0)=vol1(f>0)^2", d == 1, dimension=d)

    def test_best_uniform_lower_bound_for_the_larger_region(self):
        # Either f>0 or its complement has length at least 1/2.
        # Equality is attained when the two sets split the interval evenly.
        self.scalar("forall f. exists g. vol1(f>0 and g=1)=a or vol1(f<=0 and g=1)=a",
                    lambda a: 0 <= 2*a <= 1)

    def test_demo_records_the_actual_truth_vectors(self):
        output = StringIO()
        with redirect_stdout(output):
            result = eliminate("forall f. exists g. vol2(f>0 and g=1)=u or "
                               "vol2(f<=0 and g=1)=u", dimension=2, demo=True)
        self.assertIn("f > 0 | 00, 10", output.getvalue())
        self.assertIn("f <= 0 | 00, 01", output.getvalue())
        self.assertIn("true | 01, 10", output.getvalue())
        self.assertNotIn("qeAux", output.getvalue())
        for u in (-1, 0, Rational(1, 2), 1):
            self.assertEqual(evaluate(parse(result), {Symbol("u"): Rational(u)}), 0 <= 2*u <= 1)

    def test_different_dimensions_in_one_cube(self):
        self.closed("exists f. vol3(f=0)=1 and vol2(f=1)=7 and vol1(f=2)=4 "
                    "and many1(f=3)", True, dimension=3)
        self.closed("exists f. vol3(f=0)=1 and vol2(f>=0)>0", False, dimension=3)

    def test_free_function_answers_can_be_specialized_and_read_back(self):
        # Feed the elimination result back as a formula after specializing a
        # free function to a constant. A name resembling an auxiliary variable
        # tests that projection does not capture user-supplied symbols.
        square = eliminate("exists g. every(g^2=qeAux1)")
        segment = eliminate("exists g. vol1(f>0 and g>0)=a")
        for value in (-1, 0, 1):
            replacement = f"({value})"
            self.closed(re.sub(r"\bqeAux1\b", replacement, square), value >= 0)
            self.scalar(re.sub(r"\bf\b", replacement, segment),
                        lambda a: 0 <= a <= int(value > 0))

    def test_closed_substitutions_on_the_product_of_volumes(self):
        for a, truth in [("-1", False), ("0", True), ("1/4", True), ("1/3", False)]:
            self.closed("exists f. vol1(f>0)*vol1(f<=0)=" + a, truth)

    def test_ill_typed_and_non_prenex_formulas(self):
        for dimension in (0, -1, True):
            with self.subTest(dimension=dimension), self.assertRaises(ValueError):
                eliminate("exists g. every(g=1)", dimension=dimension)
        for text in (
            "exists f. vol1(f>0)=f",
            "exists a. many1(f>a) and a=0",
            "exists f. every(f=f) and f=2",
            "exists f. vol1(f=0)=f-f",
            "exists f. vol2(f=0)=1",
            "exists f. many0(f=0)",
            "exists f. every(vol1(f=0)>0)",
            "exists f. many1(exists g. g=f)",
            "many1(f>0) and (exists g. many1(g=0))",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                eliminate(text)
