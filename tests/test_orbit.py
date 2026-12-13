"""Exact forward flow t ↦ (exp(it), exp(i√2t)), t ≥ 0."""
from itertools import product
from unittest import TestCase

from sympy import Rational, Symbol

from tarski.orbit import orbit
from tarski.syntax import parse
from tests.test_elimination import evaluate


EPS = Rational(1, 10**20)
GRID = (-3, -2-EPS, -2, -2+EPS, -1-EPS, -1, -1+EPS, 0,
        1-EPS, 1, 1+EPS, 2-EPS, 2, 2+EPS, 3)


class OrbitTests(TestCase):
    def check(self, query, expected, *, quantifier="exists", exact=True, names=("a",), grid=GRID):
        # The core is a full answer only in the semialgebraic case.
        data = orbit(query, quantifier=quantifier)
        self.assertEqual(data["status"], "semialgebraic" if exact else "nonsemialgebraic")
        self.assertEqual(data["witness_projection"] is None, exact)
        if not exact:
            self.assertIsNone(data["result"])
        outputs = ("core", "result") if exact else ("core",)
        for key in outputs:
            formula = parse(data[key])
            for point in product(grid, repeat=len(names)):
                env = dict(zip(map(Symbol, names), map(Rational, point)))
                with self.subTest(query=query, quantifier=quantifier, key=key, point=point):
                    self.assertEqual(evaluate(formula, env), bool(expected(*point)))
        return data["witness_projection"]

    def test_isolated_points_and_time_zero(self):
        for query, answer in [
            ("cos(x)=1 and cos(y)=1", True),    # t = 0
            ("cos(x)=-1 and cos(y)=1", False),  # incompatible half and full periods
            ("sin(x)=0 and cos(y)=0", False),
            ("cos(x)=1 and cos(y)<1", True),    # e.g. t = 2π
            ("cos(x)=-1 and cos(y)<1", True),   # e.g. t = π
            ("sin(x)^2+cos(x)^2=1", True),
            ("sin(x)^2+cos(x)^2=0", False),
        ]:
            with self.subTest(query=query):
                self.check(query, lambda: answer, names=())

    def test_dense_orbit_need_not_attain_the_extrema(self):
        self.check("cos(x)=a", lambda a: -1 <= a <= 1)
        self.check("cos(x)+cos(y)=a", lambda a: -2 < a <= 2)
        self.check("cos(x)-cos(y)=a", lambda a: -2 < a < 2)
        self.check("sin(x)^2+sin(y)^2=a", lambda a: 0 <= a < 2)
        self.check("cos(x)+cos(y)>a", lambda a: a <= -2, quantifier="forall")
        self.check("cos(x)+cos(y)<a", lambda a: a > 2, quantifier="forall")

    def test_moving_finite_fibres_and_the_universal_dual(self):
        # For t = 2πk the second cosine ranges through a countably
        # infinite set. The algebraic core sees only k = 0.
        self.check("cos(x)=1 and cos(y)=a", lambda a: a == 1, exact=False)
        self.check("cos(x)!=1 or cos(y)!=a", lambda a: a != 1,
                   quantifier="forall", exact=False)
        self.check("cos(x)=a and cos(y)=a", lambda a: a == 1, exact=False)
        self.check("cos(x)=orbitX and cos(y)=1", lambda a: a == 1,
                   exact=False, names=("orbitX",))

    def test_only_the_omitted_chart_point_contributes(self):
        # Both sine and cosine force a half-angle chart. A finite
        # tan(x/2) misses x = π, which carries the entire obstruction.
        query = "sin(x)=0 and cos(x)=-1 and cos(y)"
        self.check(query + "<1", lambda: True, names=())
        witness = self.check(query + "=a", lambda a: False, exact=False)
        self.assertEqual(witness["chart"]["x"]["kind"], "pole")

    def test_only_the_union_outside_the_core_matters(self):
        # The moving points at a ≠ 0 belong to infinite fibres. Only
        # (1, ±i) remain at a = 0, neither one on the orbit.
        self.check("(cos(x)=1 and cos(y)=a) or a!=0", lambda a: a != 0)
        # Infinitely many parameter values, just two candidate points.
        self.check("a>0 and cos(x)=1 and cos(y)=0", lambda a: False)
        # At a=0 a polynomial vanishes identically in a coordinate,
        # turning a finite fibre into an infinite one.
        self.check("a*cos(x)=0 and cos(y)=-1", lambda a: a == 0)
        # A nonempty core may coexist with a nonsemialgebraic remainder.
        self.check("(cos(x)=1 and cos(y)=a) or a=0", lambda a: a in (0, 1), exact=False)

    def test_moving_points_on_a_lower_dimensional_parameter_set(self):
        # No open subset of the parameter plane consists of solutions.
        # The line b=2a nevertheless carries infinitely many witnesses.
        self.check("b=2*a and cos(x)=1 and cos(y)=a",
                   lambda a, b: a == 1 and b == 2, exact=False,
                   names=("a", "b"), grid=(-2, -1, 0, 1, 2))

    def test_zero_without_sign_change(self):
        # t=π/(1+√2) is a positive zero, and t=0 is not a witness.
        self.check("(cos(x)+cos(y))^2=0", lambda: True, names=())

    def test_two_geometric_fourier_sums(self):
        # With n ≥ 0 each sum ranges from 2/3 to 2. Simultaneous
        # minima are impossible. Both maxima occur at time zero.
        self.check("fcos(x,[1],[1,-1/2])+fcos(y,[1],[1,-1/2])=a",
                   lambda a: Rational(4, 3) < a <= 4,
                   grid=(1, Rational(4, 3), Rational(4, 3)+EPS, 3, 4, 4+EPS))
        # With n ≥ 1 the maximum is 1. Fixing the first component
        # to its maximum leaves only times 2πk for the second one.
        witness = self.check("fcos(x,1/2)=1 and fcos(y,1/2)=a",
                             lambda a: a == 1, exact=False)
        projection = parse(witness["condition"])
        coordinate = Symbol(witness["coordinate"])
        for c in GRID:
            self.assertEqual(evaluate(projection, {coordinate: Rational(c)}), bool(-1 <= c < 1))

    def test_invalid_quantifier_or_phase(self):
        with self.assertRaises(ValueError):
            orbit("sin(x)>0", quantifier="sometimes")
        for query in ("sin(z)=1", "sin(x)=x", "exp(x)=1", "exists a. sin(x)=a"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                orbit(query)
