"""Parameterized series, checked against closed forms, including boundary values."""
from itertools import product
from unittest import TestCase

from sympy import Rational, Symbol

from tarski import solve
from tarski.syntax import parse
from tests.test_elimination import evaluate


EPS = Rational(1, 10**20)
RATIOS = tuple(map(Rational, (-2, -1-EPS, -1, -1+EPS, "-1/2", 0,
                              "1/2", 1-EPS, 1, 1+EPS, 2)))


class ParametricFamiliesTests(TestCase):
    def projection(self, query):
        """Check the returned formula directly, without using QE as the oracle."""
        formula = parse(solve(query, field="real", trace=False)["result"])

        def check(expected, **point):
            env = {Symbol(k): Rational(v) for k, v in point.items()}
            with self.subTest(query=query, **point):
                self.assertEqual(evaluate(formula, env), bool(expected))
        return check

    def test_geometric_sum_ranges(self):
        # For |r|<1, w=r*u/(1-r*u), |u|=1, runs through a circle of
        # centre r²/(1-r²) and radius |r|/(1-r²). Take projections with
        # weights (a,b), using a Pythagorean triple for rational endpoints.
        for a, b, norm in [(1, 0, 1), (0, 1, 1), (3, 4, 5)]:
            check = self.projection(
                f"exists x. sum_is(x,[0,{a}*r],[0,{b}*r],[1,-r],y)")
            for r in RATIOS:
                if abs(r) < 1:
                    centre = a*r**2/(1-r**2)
                    width = norm*abs(r)/(1-r**2)
                    for y in (centre-width-EPS, centre-width, centre,
                              centre+width, centre+width+EPS):
                        check(abs(y-centre) <= width, r=r, y=y)
                else:
                    # An undamped cosine component prevents convergence.
                    # The sine series alone sums to zero on phases 0 and π.
                    for y in (-1, 0, 1):
                        check(a == 0 and y == 0, r=r, y=y)

    def test_transition_between_all_two_and_no_phases(self):
        # cos x + Σ rⁿ ((r²−4) cos(nx) + sin(nx)), n ≥ 1.
        # At |r|=2 the cosine tail cancels, leaving cos(x) on two phases.
        series = "[0,1+r*(r^2-4),-r],[0,r],[1,-r]"
        some = self.projection(f"exists x. converges(x,{series})")
        every = self.projection(f"forall x. converges(x,{series})")
        for r in (*RATIOS, -2+EPS, 2+EPS):
            some(abs(r) < 1 or abs(r) == 2, r=r)
            every(abs(r) < 1, r=r)

        at_zero = self.projection(f"sum_is(0,{series},1)")
        at_pi = self.projection(f"exists x. cos(x)=-1 and sum_is(x,{series},-1)")
        for r in RATIOS:
            at_zero(r in (-2, 0, 2), r=r)
            at_pi(r in (-2, 0, 2), r=r)

    def test_convergence_rotates_with_the_poles(self):
        # A−iB=−i/(1−r exp(iφ)z), with cos φ=3/5 and sin φ=4/5.
        # The paired term rⁿ sin(n(x+φ)) vanishes at x=−φ or π−φ.
        # For |r|≥1 these are the only convergent phases.
        series = "[0,4*r],[5,-3*r],[5,-6*r,5*r^2]"
        check = self.projection(f"exists x. converges(x,{series}) and cos(x)=y")
        edge = Rational(3, 5)
        for r, y in product(RATIOS, (-1, -edge, 0, edge-EPS, edge, edge+EPS, 1, 1+EPS)):
            check(abs(y) <= 1 if abs(r) < 1 else abs(y) == edge, r=r, y=y)
        # A check of the orientation as well as the two projected values.
        pair = self.projection(f"exists x. converges(x,{series}) and "
                               "3*sin(x)=4*cos(x)")
        for r in RATIOS:
            pair(abs(r) < 1, r=r)

    def test_removable_pole_and_degree_drop(self):
        # At r=1 the formal power series reduces to 1, even though
        # substituting z=1 directly into (1-z)/(1-rz) would yield 0/0.
        cases = [
            ("[1,-1]", "[1,-r]", True),
            ("[1,-2,1]", "[1,-2*r,r^2]", True),
            # One zero of 1-z cannot cancel both copies of a double pole.
            ("[1,-1]", "[1,-2*r,r^2]", False),
        ]
        for p, q, complete in cases:
            check = self.projection(f"sum_is(0,{p},[0],{q},y)")
            for r, y in product(RATIOS, (-1, 0, 1)):
                check((complete and r == 1 and y == 1) or (abs(r) < 1 and y == 0), r=r, y=y)

    def test_fixed_denominator_and_bound_coefficient(self):
        # At r=1 the cosine coefficient must vanish. A nonzero
        # sine tail then selects 0 or π.
        check = self.projection("exists x. converges(x,[0,a],[0,b],[1,-1])")
        for a, b in product((-1, 0, 1), repeat=2):
            check(a == 0, a=a, b=b)
        for query, answer in [
            ("exists a. forall x. converges(x,[0,a],[0,a],[1,-1])", "true"),
            ("forall a. exists x. converges(x,[0,a],[0,a],[1,-1])", "false"),
        ]:
            with self.subTest(query=query):
                self.assertEqual(solve(query, field="real", trace=False)["result"], answer)

    def test_bound_phase_cannot_double_as_polynomial_parameter(self):
        for query in ("exists x. converges(x,[0,x],[1],[1,-1])",
                      "exists x. sum_is(x,[0],[1],[1,-x],0)",
                      "exists x. exists y. converges(y+x,[x],[1],[1,-1]) and sin(x)=0"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                solve(query, field="real", trace=False)
