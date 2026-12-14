"""Finite samples of a global real Nash function of bounded total degree.

The general case returns a first-order formula over the reals. Quantifier
elimination is a separate, potentially much more expensive operation.
All unknown polynomial coefficients, separators and ranks are shared by
all samples. Neither a different curve per sample nor a change of analytic
branch at a singularity is allowed. See text/k2.tex and text/nash-graph.tex.
"""

from itertools import combinations, count
from numbers import Rational

import sympy as sp

from .algebra import SIGNS
from .engine import combine, condition
from .syntax import Atom, Formula, Logic, Quantifier


def _degree(d):
    if type(d) is not int or d < 1:
        raise ValueError("Граница полной степени должна быть положительным целым числом.")


def _term(value):
    # No string evaluation or implicit conversion of floating-point numbers.
    if isinstance(value, Rational) and not isinstance(value, bool):
        return sp.Rational(value)
    if isinstance(value, sp.Expr) and all(
        a.is_Symbol or a.is_Rational or a.is_Add or a.is_Mul
        or (a.is_Pow and a.exp.is_Integer and a.exp >= 0)
        for a in sp.preorder_traversal(value)
    ):
        return value
    raise ValueError("Координаты проб должны быть многочленами над Q.")


def _bind(kind, variables, body):
    for v in reversed(variables):
        body = Quantifier(kind, v, body)
    return body


def _and(*args):
    return combine("and", args, ordered=False)


def _or(*args):
    return combine("or", args, ordered=False)


def _implies(p, q):
    return Logic("->", (p, q))


def _poly(coeffs, x):
    return sum(c*x**j for j, c in enumerate(coeffs))


def _peano_error(coeffs, s, y, epsilon):
    # Squaring is equivalent for epsilon > 0 and s != 0, including odd M.
    m = len(coeffs) - 1
    return Atom((y - _poly(coeffs, s))**2 - epsilon**2*s**(2*m), "<")


class _Certificate:
    def __init__(self, degree, samples):
        self.d = degree
        self.samples = samples
        names = {str(x) for pair in samples for p in pair for x in p.free_symbols}
        prefix = "nashAux"
        while any(name.startswith(prefix) for name in names):
            prefix += "X"
        self.ids = (sp.Symbol(prefix + str(i)) for i in count())
        # P(T,Y) = sum_j p_j(T) Y^j, deg p_j <= d-j.
        self.coeffs = [self.new(degree-j+1) for j in range(degree+1)]
        self.order = next(self.ids)
        self.cuts = self.new(degree**2)
        self.ranks = self.new(degree**2 + 1)

    def new(self, n):
        return tuple(next(self.ids) for _ in range(n))

    def polynomial(self, t):
        return tuple(_poly(row, t) for row in self.coeffs)

    def regular(self, p):
        """Degree in Y is constant and gcd(P, P_Y) = 1 off the separators."""
        d = self.d
        degree = _or(*(
            _and(Atom(self.order - m, "="), Atom(p[m], "!="),
                 *(Atom(c, "=") for c in p[m+1:]))
            for m in range(1, d+1)
        ))
        # A local Bezout certificate saves expanding a symbolic resultant.
        # The multipliers V, W have degrees at most d-2 and d-1.
        v, w = self.new(d-1), self.new(d)
        coeffs = [sp.S.Zero] * (2*d-1)
        for i, b in enumerate(v):
            for j, c in enumerate(p):
                coeffs[i+j] += b*c
        for i, b in enumerate(w):
            for j, c in enumerate(p[1:]):
                coeffs[i+j] += b*(j+1)*c
        coeffs[0] -= 1
        identity = _and(*(Atom(c, "=") for c in coeffs))
        return _and(degree, _bind("exists", v+w, identity))

    def rank(self, t, k):
        """k is the single index chosen for the open interval containing t."""
        cuts = self.cuts
        clauses = []
        for i, rank in enumerate(self.ranks):
            interval = [Atom(k-rank, "=")]
            if i:
                interval.append(Atom(t-cuts[i-1], ">"))
            if i < len(cuts):
                interval.append(Atom(t-cuts[i], "<"))
            clauses.append(_and(*interval))
        return _or(*clauses)

    def root(self, p, k, y):
        """y is the kth distinct real root in increasing order (one-based)."""
        roots = self.new(self.d)
        z = next(self.ids)
        # Pad the complete list by copies of its largest element. The index
        # may select only the first occurrence of an element.
        valid = [Atom(_poly(p, r), "=") for r in roots]
        for r, s in zip(roots, roots[1:]):
            valid.append(_or(Atom(r-s, "<"), _and(Atom(r-s, "="), Atom(r-roots[-1], "="))))
        valid.append(Quantifier("forall", z, _implies(
            Atom(_poly(p, z), "="), _or(*(Atom(z-r, "=") for r in roots)))))
        choices = []
        for i, r in enumerate(roots):
            tests = [Atom(k-(i+1), "="), Atom(y-r, "=")]
            if i:
                tests.append(Atom(roots[i-1]-r, "<"))
            choices.append(_and(*tests))
        return _bind("exists", roots, _and(*valid, _or(*choices)))

    def off_cuts(self, t):
        return _and(*(Atom(t-c, "!=") for c in self.cuts))

    def match(self, t, y):
        return _and(*(_or(Atom(t-r, "!="), Atom(y-u, "=")) for r, u in self.samples))

    def intervals(self):
        t, k, y = self.new(3)
        p = self.polynomial(t)
        values = _bind("exists", (k, y), _and(
            self.rank(t, k), self.root(p, k, y), self.match(t, y)))
        return Quantifier("forall", t, _implies(
            self.off_cuts(t), _and(self.regular(p), values)))

    def separators(self):
        # Quantify one generic separator a. Its constant term U(0) is its
        # graph value. One jet must work on BOTH sides of this separator.
        a, eps, delta, s, t, k, y = self.new(7)
        jet = self.new(self.d**2 + 1)
        nearby = _and(Atom(s, "!="), Atom(s-delta, "<"), Atom(s+delta, ">"),
                      Atom(t-a-s, "="), self.off_cuts(t))
        close = _bind("exists", (k, y), _and(
            self.rank(t, k), self.root(self.polynomial(t), k, y),
            _peano_error(jet, s, y, eps)))
        punctured = _bind("forall", (s, t), _implies(nearby, close))
        limit = Quantifier("forall", eps, _implies(
            Atom(eps, ">"), Quantifier("exists", delta, _and(Atom(delta, ">"), punctured))))
        extension = _bind("exists", jet, _and(
            Atom(_poly(self.polynomial(a), jet[0]), "="), self.match(a, jet[0]), limit))
        return Quantifier("forall", a, _implies(
            _or(*(Atom(a-c, "=") for c in self.cuts)), extension))

    def formula(self):
        parameters = tuple(c for row in self.coeffs for c in row)
        ordered = _and(*(Atom(a-b, "<") for a, b in zip(self.cuts, self.cuts[1:])))
        return _bind("exists", parameters + (self.order,) + self.cuts + self.ranks,
                     _and(ordered, self.intervals(), self.separators()))


def compatibility(degree: int, pairs: list[tuple[sp.Expr, sp.Expr]]) -> Formula:
    """A single f in N_degree must interpolate the entire list, repeats allowed."""
    _degree(degree)
    samples = [(_term(r), _term(u)) for r, u in pairs]
    if len(samples) <= degree+1 or degree == 1:
        # Lagrange interpolation through up to d+1 distinct samples.
        consistent = _and(*(
            _or(condition(r-s, SIGNS["!="]), condition(u-v, SIGNS["="]))
            for (r, u), (s, v) in combinations(samples, 2)
        ))
        if len(samples) <= degree+1 or consistent is False:
            return consistent
        # For lines all differences from the first point must be parallel.
        a, b = samples[0]
        return _and(consistent, *(
            condition((r-a)*(v-b)-(s-a)*(u-b), SIGNS["="])
            for (r, u), (s, v) in combinations(samples[1:], 2)
        ))
    return _Certificate(degree, samples).formula()


def _code(degree, values, nodes, extra):
    _degree(degree)
    n = degree**2+1
    xs = tuple(map(_term, range(n) if nodes is None else nodes))
    ys = tuple(map(_term, values))
    if len(xs) != n or len(ys) != n:
        raise ValueError("Для кода нужно ровно D²+1 узлов и столько же значений.")
    if len(set(xs)) != n:
        return False
    distinct = True
    if not all(x.is_Rational for x in xs):
        distinct = _and(*(condition(a-b, SIGNS["!="]) for a, b in combinations(xs, 2)))
        if distinct is False:
            return False
    return _and(distinct, compatibility(degree, list(zip(xs, ys)) + extra))


def codes(degree: int, values, nodes=None) -> Formula:
    """Membership in C_D. The D²+1 nodes must be distinct, by default 0,...,D²."""
    return _code(degree, values, nodes, [])


def graph(degree: int, values, t, y, nodes=None) -> Formula:
    """The graph relation y = H_D(values, t), including validity of the code."""
    return _code(degree, values, nodes, [(_term(t), _term(y))])
