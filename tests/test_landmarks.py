"""Independent checks for the examples in the last section of part V."""
from fractions import Fraction as Q
from itertools import combinations, product
from math import prod
import operator
import subprocess
import sys
from unittest import TestCase

import sympy as sp
import z3

from examples import landmarks as cases, responses
from tarski import compare_queries, solve, sturm_query
from tarski.application import calculate
from tarski.syntax import Atom, Logic, parse, parse_term
from tests.test_elimination import COMPARISONS, evaluate


def as_z3(text, **variables):
    """Read an answer in the project syntax, then check it outside the QE engine."""
    def term(p):
        if p.is_Rational:
            return z3.RealVal(str(p))
        if p.is_Symbol:
            return variables[str(p)]  # Reject any unexpected free variable.
        if p.is_Add:
            return sum(map(term, p.args))
        if p.is_Mul:
            return prod(map(term, p.args))
        if p.is_Pow and p.exp.is_Integer and p.exp >= 0:
            return term(p.base) ** int(p.exp)
        raise AssertionError(p)

    def visit(f):
        if isinstance(f, bool):
            return z3.BoolVal(f)
        if isinstance(f, Atom):
            return COMPARISONS[f.op](term(f.poly), 0)
        if isinstance(f, Logic):
            op = {"not": z3.Not, "and": z3.And, "or": z3.Or,
                  "->": z3.Implies, "<->": operator.eq}
            return op[f.op](*map(visit, f.args))
        raise AssertionError(f"Uneliminated binder in {text}")

    return visit(parse(text))


class FieldBenchmarks(TestCase):
    def assert_valid(self, claim):
        solver = z3.SolverFor("QF_NRA")
        solver.set(timeout=5000)
        solver.add(z3.Not(claim))
        result = solver.check()
        if result == z3.sat:
            self.fail(f"Counterexample {solver.model()} to {claim}")
        self.assertEqual(result, z3.unsat, solver.reason_unknown())

    def test_cauchy_and_equality_including_zero_vectors(self):
        a, b, c, d = sp.symbols("a b c d")
        gap = (a*a+b*b)*(c*c+d*d) - (a*c+b*d)**2
        self.assertEqual(sp.expand(gap - (a*d-b*c)**2), 0)
        for text in (cases.CAUCHY, cases.EQUALITY):
            self.assertEqual(solve(text)["result"], "true")

    def test_altitudes_without_a_hidden_nondegeneracy_assumption(self):
        self.assertEqual(solve(cases.ALTITUDES)["result"], "true")
        answer = solve(cases.INCIDENCE)["result"]
        u, v = z3.Reals("u v")
        self.assert_valid(as_z3(answer, u=u, v=v) == z3.Or(v != 0, u*(1-u) == 0))
        self.assertEqual(solve("forall u. forall v. " + cases.INCIDENCE)["result"], "false")
        # At C=A and C=B every y works. A third distinct collinear vertex
        # makes the same system inconsistent, regardless of y.
        for value in (0, 1, 2):
            quantifier = "forall" if value != 2 else "exists"
            text = (f"forall u. forall v. (u={value} and v=0 -> "
                    f"({quantifier} y. exists x. {cases.LINES}))")
            self.assertEqual(solve(text)["result"], str(value != 2).lower())

    def check_counts(self, formula, expected, **variables):
        data = solve(formula)
        step, = data["steps"]
        guards = []
        for branch in step["branches"]:
            guard = as_z3(branch["condition"], **variables)
            guards.append(guard)
            n = branch["solutions"]
            self.assertIs(branch["result"], n != 0)
            self.assert_valid(z3.Implies(guard, expected[n]))
        self.assert_valid(z3.Or(guards))
        self.assert_valid(z3.And([z3.Not(z3.And(p, q)) for p, q in combinations(guards, 2)]))
        self.assert_valid(as_z3(data["result"], **variables) == z3.Not(expected[0]))

    def test_quadratic_all_parameters_and_degree_drops(self):
        a, b, c = z3.Reals("a b c")
        delta = b*b - 4*a*c
        self.check_counts(cases.QUADRATIC, {
            2: z3.And(a != 0, delta > 0),
            1: z3.Or(z3.And(a != 0, delta == 0), z3.And(a == 0, b != 0)),
            0: z3.Or(z3.And(a != 0, delta < 0), z3.And(a == 0, b == 0, c != 0)),
            "infinite": z3.And(a == 0, b == 0, c == 0),
        }, a=a, b=b, c=c)

    def test_cubic_all_parameters_and_irrational_boundaries(self):
        a = z3.Real("a")
        self.check_counts(cases.CUBIC, {
            3: 27*a*a < 4, 2: 27*a*a == 4, 1: 27*a*a > 4, 0: False,
        }, a=a)

    def test_critical_points_multiplicity_and_shared_roots(self):
        x = sp.Symbol("x")
        # Put t=sqrt(3)*x, h=3*sqrt(3)*a. Then p=t^3-3t-h.
        for h, counts in [(-3, (0, 0, 1)), (-2, (0, 1, 1)), (0, (1, 0, 2)),
                          (2, (0, 1, 1)), (3, (0, 0, 1))]:
            with self.subTest(h=h):
                p = x**3 - 3*x - h
                result = compare_queries(p, p.diff(x), x)
                self.assertEqual(result["counts"], dict(zip(("negative", "zero", "positive"), counts)))
                if abs(h) == 2:
                    r = -h//2
                    self.assertEqual(sp.expand(p - (x-r)**2*(x+2*r)), 0)
                    data = solve(f"exists x. x^3-3*x=({h}) and 3*x^2=3", method="isolate")
                    branch, = data["steps"][0]["branches"]
                    self.assertEqual(branch["solutions"], 1)
                    self.assertEqual(sturm_query(p, 1, x, left=-1, right=1), 0)
                    # Verify every sign in the actual frame by direct substitution,
                    # including the common zero and the non-root of p where p'=0.
                    roots = sorted({-1, 1, -2*r})
                    samples = [roots[0]-1]
                    for s, t in zip(roots, roots[1:]):
                        samples.extend([s, sp.Rational(s+t, 2)])
                    samples.extend([roots[-1], roots[-1]+1])
                    for row in branch["frames"][-1]["rows"]:
                        poly = parse_term(row["polynomial"])
                        self.assertEqual(row["signs"], [sp.sign(poly.subs(x, t)) for t in samples])

    def test_same_sentence_over_two_fields(self):
        for field, expected in (("rcf", "false"), ("acf0", "true")):
            self.assertEqual(calculate(dict(field=field, formula=cases.FIELDS))["result"], expected)
        self.assertEqual(sp.I**2+1, 0)

    def test_quintic_parameter_range_both_open_ends_and_isolation(self):
        a = z3.Real("a")
        answer = solve(cases.QUINTIC, trace=False)["result"]
        self.assert_valid(as_z3(answer, a=a) == z3.And(a > 0, a < 30))
        x = sp.Symbol("x")
        for value, count in ((0, 0), (1, 1), (30, 0)):
            text = cases.QUINTIC.replace("=a", f"={value}")
            self.assertEqual(solve(text)["result"], str(bool(count)).lower())
            p = x**5-x-value
            self.assertEqual(sturm_query(p, 1, x, left=1, right=2), count)
        data = solve("exists x. x^5-x-1=0", method="isolate")
        branch, = data["steps"][0]["branches"]
        self.assertEqual(branch["solutions"], 1)
        self.assertEqual(branch["frames"][0]["rows"][0]["signs"], [-1, 0, 1])
        self.assertIn("(1, 2)", branch["frames"][0]["note"])

    def test_quintic_reductions_for_the_galois_argument(self):
        x = sp.Symbol("x")
        p = x**5-x-1
        for prime, degrees in ((2, [2, 3]), (3, [5])):
            factors = sp.Poly(p, x, modulus=prime).factor_list()[1]
            self.assertEqual(sorted((f.degree(), n) for f, n in factors), [(d, 1) for d in degrees])


class MeasurementBenchmarks(TestCase):
    def test_two_colours_at_equal_and_unequal_volumes(self):
        u, q = sp.symbols("u q")
        half, eps = sp.Rational(1, 2), sp.Rational(1, 10**30)
        for m in (1, 2):
            answer = parse(calculate(cases.colours(m))["result"])
            # Each sort has just one parameter. Include every cut in both
            # the reference condition and the actual output, in any order.
            cuts = {u: {sp.Integer(0), half}, q: {sp.Integer(1)}}
            stack = [answer]
            while stack:
                node = stack.pop()
                if isinstance(node, Logic):
                    stack.extend(node.args)
                elif isinstance(node, Atom) and node.poly.free_symbols:
                    x, = node.poly.free_symbols
                    p = sp.Poly(node.poly, x)
                    self.assertEqual(p.degree(), 1)
                    cuts[x].add(-p.TC()/p.LC())
                else:
                    self.assertIsInstance(node, (Atom, bool))
            edges = sorted(cuts[u])
            volumes = set(edges) | {edges[0]-1, edges[-1]+1, eps, half-eps, half+eps}
            volumes.update((x+y)/2 for x, y in zip(edges, edges[1:]))
            integers = {sp.floor(x)+d for x in cuts[q] for d in (-1, 0, 1)}
            for v, n in product(volumes, integers | {-100, 100}):
                expected = 0 < v < half or (v == half and (m == 2 or n <= 1))
                self.assertEqual(evaluate(answer, {u: sp.Rational(v), q: sp.Integer(n)}),
                                 bool(expected), (m, v, n))

    def test_degrees_and_polynomial_certificates(self):
        t = sp.Symbol("t")
        for m, degree in ((1, 2), (2, 1)):
            data = responses.solve(cases.VOLUMES, cases.CHI, m)
            self.assertEqual(data.degree, degree)
            # Derive membership directly from the polynomials, without using
            # the solver's bit strings to select the rows of the certificate.
            totals = [(0, 0)] * 4
            for row in data.regions:
                self.assertGreaterEqual(row.volume, 0)
                if m == 1 and not row.volume:
                    self.assertGreaterEqual(row.chi, 0)
                p = sp.Poly(parse_term(row.polynomial), t)
                self.assertLessEqual(p.degree(), degree)
                bits = "".join("1" if p(i) > 0 else "0" for i in (1, 2, 3))
                self.assertEqual(bits, row.bits)
                for i, bit in enumerate("1"+bits):
                    if bit == "1":
                        v, q = totals[i]
                        totals[i] = (v+row.volume, q+row.chi)
            self.assertEqual(totals, [(1, 1), (Q(3, 4), 7), (Q(1, 2), -3), (Q(3, 4), 2)])

    def test_explicit_partitions_by_open_cells(self):
        # A point contributes (0,1), an open interval (length,-1).
        # On each product cell the operator is constant as a polynomial in t.
        def cells(extra):
            cuts = sorted({Q(0), Q(1, 4), Q(3, 4), Q(1), *extra})
            for x in cuts:
                yield x, 0, 1
            for x, y in zip(cuts, cuts[1:]):
                yield (x+y)/2, y-x, -1

        moved = {Q(1, 3), Q(5, 12), Q(1, 2), Q(3, 4), Q(31, 32)}
        isolated = {Q(i, 32) for i in range(25, 30)}
        verticals = {Q(j, 48) for j in range(1, 12)}
        heights = {Q(i, 5) for i in range(1, 5)}

        def interval(x, t):
            if x in isolated:
                return 3-2*t
            if x in moved or x < Q(1, 4):
                return (3-2*t)*(5-2*t)
            return 1 if x < Q(3, 4) else -1

        def square(x, y, t):
            if x in verticals and 0 < y < 1:
                return -1
            if x == 0 and y == 0:
                return 1
            if x == Q(1, 2) and y in heights:
                return 2*t-5
            if x < Q(1, 4):
                return 3-2*t
            return 1 if x < Q(3, 4) else 2*t-5

        for t, (u, q) in enumerate(zip(cases.VOLUMES, cases.CHI), 1):
            parts = [(w, c) for x, w, c in cells(moved | isolated) if interval(x, t) > 0]
            grid = product(cells(verticals | {Q(1, 2)}), cells(heights))
            patches = [(w*v, c*d) for (x, w, c), (y, v, d) in grid if square(x, y, t) > 0]
            for selected in (parts, patches):
                self.assertEqual(tuple(map(sum, zip(*selected))), (u, q))


class FormatBenchmarks(TestCase):
    def test_unsupported_inputs_do_not_print_false(self):
        for args, reason in [
            (["--functions", "exists f. vol1(f=0)^2=1 and chi(f=0)=1"], "линейными"),
            (["--functions", "exists f. vol1(f=0)=chi(f=0)"], "смешивать"),
            (["--sturm", "x^33-2", "--compare"], "32"),
            (["--sturm", "x^3-x-a"], "рациональными"),
        ]:
            with self.subTest(args=args):
                proc = subprocess.run([sys.executable, "-m", "tarski", *args],
                                      capture_output=True, text=True, timeout=20)
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertIn(reason, proc.stderr)
