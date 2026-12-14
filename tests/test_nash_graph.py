"""Checks of the finite real formula, separate from generic projection."""
import unittest
from fractions import Fraction

import sympy as sp
import z3

from tarski.engine import Elimination
from tarski.nash_graph import _Certificate, _peano_error, codes, compatibility, graph
from tarski.syntax import Atom, Logic, Quantifier, render
from tests.test_landmarks import as_z3


def free(tree):
    if isinstance(tree, bool):
        return set()
    if isinstance(tree, Atom):
        return tree.poly.free_symbols
    if isinstance(tree, Quantifier):
        return free(tree.body) - {tree.variable}
    return set().union(*map(free, tree.args))


def check_parabola(tree, slope=2):
    """Prove the full D=2 formula for Y=T² by explicit Skolem witnesses.

    The remaining universal variables are arbitrary reals. All quantifiers
    occur positively so their universal closure can be checked in QF_NRA.
    """
    t2 = lambda t: t*t
    shifted = lambda a, eps, s, t: t*t
    witnesses = iter([
        0, 0, -1, 1, 0, 0,  # P=Y-T²
        1, -2, -1, 0, 1, *([1]*5),  # m, cuts and ranks
        0, 1, 0,  # V=0, W=1
        1, t2, t2, t2,  # rank, value, padded root list
        t2, lambda a: slope*a, 1, 0, 0,  # U(s)=a²+2as+s²
        1,  # delta
        1, shifted, shifted, shifted,
    ])

    def instantiate(f, universal=(), mapping=None):
        if isinstance(f, bool):
            return f
        if isinstance(f, Atom):
            return Atom(f.poly.xreplace(mapping), f.op)
        if isinstance(f, Logic):
            return Logic(f.op, tuple(instantiate(child, universal, mapping) for child in f.args))
        if f.kind == "forall":
            return instantiate(f.body, universal+(f.variable,), mapping)
        value = next(witnesses)
        value = value(*universal) if callable(value) else sp.Integer(value)
        return instantiate(f.body, universal, {**(mapping or {}), f.variable: value})

    claim = instantiate(tree)
    assert not list(witnesses)
    variables = {str(x): z3.Real(str(x)) for x in free(claim)}
    solver = z3.SolverFor("QF_NRA")
    solver.set(timeout=5000)
    solver.add(z3.Not(as_z3(render(claim), **variables)))
    return solver.check()


class NashGraphTests(unittest.TestCase):
    def test_interpolation_and_repeated_nodes(self):
        self.assertIs(compatibility(5, []), True)
        self.assertIs(compatibility(2, [(0, 1), (0, 2)]), False)
        self.assertIs(compatibility(2, [(0, 1), (2, 7), (0, 1)]), True)
        x = sp.Symbol("x")
        self.assertEqual(compatibility(3, [(x, 1), (2, 0)]), Atom(x-2, "!="))

    def test_affine_graph_and_arbitrary_nodes(self):
        self.assertIs(codes(1, [1, 1], nodes=[0, 0]), False)
        self.assertIs(graph(1, [0, 1], Fraction(1, 2), 0, nodes=[-1, 2]), False)
        self.assertIs(graph(1, [0, 1], Fraction(1, 2), Fraction(1, 2), nodes=[-1, 2]), True)
        self.assertIs(compatibility(1, [(1, 2), (1, 2), (2, 3), (3, 5)]), False)
        self.assertIs(compatibility(1, [(1, 2)]*4), True)

    def test_free_parameters_and_capture(self):
        x, y = sp.symbols("nashAux0 nashAuxX2")
        vals = sp.symbols("c0:10")
        self.assertEqual(free(graph(3, vals, x, y)), {*vals, x, y})
        self.assertEqual(free(codes(3, vals)), set(vals))
        self.assertEqual(free(compatibility(4, [(i, x+i*y) for i in range(7)])), {x, y})

    def test_separators_and_specializations(self):
        cert = _Certificate(2, [])
        cert.order = sp.Integer(2)
        qe = Elimination(False, "isolate")
        # A regular polynomial may have no real roots. Existence of a chosen
        # root must then fail in the second, independent part of the formula.
        regular = lambda *p: qe.eliminate(cert.regular(tuple(map(sp.Integer, p))))
        self.assertTrue(regular(1, 0, 1))
        self.assertFalse(regular(0, 0, 1))  # repeated root
        self.assertFalse(regular(1, 1, 0))  # degree drop
        self.assertFalse(regular(0, 0, 0))
        cert.order = sp.Integer(1)
        self.assertTrue(regular(1, 1, 0))
        self.assertFalse(regular(1, 1, 1))

    def test_exact_rank_and_padding(self):
        cert = _Certificate(2, [])
        qe = Elimination(False, "isolate")

        def root(p, k, y):
            return qe.eliminate(cert.root(tuple(map(sp.Integer, p)), sp.Integer(k), sp.Integer(y)))

        self.assertTrue(root((-1, 0, 1), 2, 1))
        self.assertFalse(root((-1, 0, 1), 1, 1))
        self.assertFalse(root((1, 0, 1), 1, 0))
        self.assertTrue(root((-1, 1, 0), 1, 1))
        self.assertFalse(root((-1, 1, 0), 2, 1))

    def test_both_sides_of_odd_order_jet(self):
        qe = Elimination(False, "isolate")
        jet = tuple(map(sp.Integer, [0, 1] + [0]*8))
        for s in (sp.Rational(1, 2), sp.Rational(-1, 2)):
            test = _peano_error(jet, s, abs(s), sp.S.One)
            self.assertEqual(qe.eliminate(test), s > 0)

    def test_complete_quadratic_certificate(self):
        c = [0, 1, 4, 9, 16]  # 0,1 are separators, 2,3,4 are not
        t = sp.Symbol("t")
        formula = graph(2, c, t, t**2)
        self.assertEqual(check_parabola(formula), z3.unsat)
        self.assertEqual(check_parabola(formula, slope=0), z3.sat)
        self.assertEqual(check_parabola(graph(2, c, 0, 1)), z3.sat)
        self.assertEqual(check_parabola(graph(2, c, 4, 15)), z3.sat)

    def test_invalid_inputs(self):
        for d in (0, True, 1.5, -2):
            with self.assertRaises(ValueError):
                compatibility(d, [])
        for bad in (1.0, False, "x", sp.sqrt(2), sp.sin(sp.Symbol("t"))):
            with self.assertRaises(ValueError):
                compatibility(2, [(0, bad)])
        with self.assertRaises(ValueError):
            codes(2, [0, 1, 2, 3])
