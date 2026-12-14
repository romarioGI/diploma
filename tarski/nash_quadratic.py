"""Finite samples of a real analytic function of total degree at most two.

All formulae are polynomial, also on the loci where nodes coalesce.  No
coefficient of a fitted conic is divided out.  See text/nash-quadratic.tex.
"""
from itertools import combinations

import sympy as sp

from .algebra import SIGNS
from .engine import combine, condition
from .syntax import Atom, Formula


def _and(*args):
    return combine("and", args, ordered=False)


def _or(*args):
    return combine("or", args, ordered=False)


def _test(p, op="="):
    # Keeping products intact matters. One expanded test of a discriminant
    # can be much larger than the entire original factored formula.
    if p.is_Rational:
        return condition(p, SIGNS[op])
    if sp.count_ops(p) <= 6 or len(p.free_symbols) <= 1:
        return condition(p.expand(), SIGNS[op])
    return Atom(p, op)


def _difference(a, b, c):
    """Sign of the second divided difference at three distinct nodes."""
    (x, u), (y, v), (z, w) = a, b, c
    return ((y - x)*(w - u) - (z - x)*(v - u)) * (y - x)*(z - x)*(z - y)


def _four(points):
    """Assume equal values at equal nodes; a repeated node leaves <=3."""
    if len(points) < 4:
        return True
    if all(x.is_Rational for x, _ in points):
        points = sorted(points, key=lambda p: p[0])
        dd = [_difference(*points[i:i+3]) for i in range(2)]
        if len(set(x for x, _ in points)) < 4:
            return True
    else:
        dd = [_difference(*triple) for triple in combinations(points, 3)]
        repeats = _or(*(_test(a[0] - b[0]) for a, b in combinations(points, 2)))
        if repeats is not False:
            return _or(repeats, _same_curvature(dd))
    return _same_curvature(dd)


def _same_curvature(dd):
    return _or(*(_and(*(_test(p, op) for p in dd)) for op in ("=", ">", "<")))


def _cofactors(rows):
    """Kernel vector of [z², s z, z, s(s-h)] on the last three nodes."""
    def minor(i, j, k):
        a, b, c = rows
        return (a[i]*(b[j]*c[k] - c[j]*b[k])
                - a[j]*(b[i]*c[k] - c[i]*b[k])
                + a[k]*(b[i]*c[j] - c[i]*b[j]))

    return minor(1, 2, 3), -minor(0, 2, 3), minor(0, 1, 3), -minor(0, 1, 2)


def _coordinates(points):
    """Put the first two points at (0,0), (h,0) by an affine map."""
    (x, u), (y, v) = points[:2]
    h = y - x
    # Use the same coordinates for every further evaluation, including
    # points whose abscissa might specialize to x or y.
    coords = [(t - x, h*(w - u) - (v - u)*(t - x)) for t, w in points[2:]]
    return h, coords


def _five(points):
    """First five abscissae are distinct; further points need not be."""
    h, coords = _coordinates(points)
    affine = _and(*(_test(z) for _, z in coords))
    if affine is True:
        return True
    A, b, c, d = _cofactors([(z*z, s*z, z, s*(s-h)) for s, z in coords[:3]])
    # First five equations vanish by construction. A non-affine admissible
    # graph forces rank three after the change of coordinates, and c != 0.
    extra = _and(*(_test(A*z*z + (b*s+c)*z + d*s*(s-h)) for s, z in coords[3:]))
    if extra is False or c == 0:
        return affine
    poly = _and(_test(A), _test(b))
    # For A != 0 the discriminant must be strictly positive on all of R.
    # A positive constant would split the conic into two parallel lines.
    positive = _test(A*d*(c*(c+b*h)+A*d*h*h), "<")
    if positive is False:
        branch = False
    else:
        deriv = [c + b*h] + [2*A*z+b*s+c for s, z in coords]
        branch = _and(positive, *(_test(c*j, ">") for j in deriv))
    return _or(affine, _and(extra, _test(c, "!="), _or(poly, branch)))


def compatibility(pairs) -> Formula | None:
    """Quantifier-free compatibility, or None to request the generic builder.

    Any number of extra calls is supported after five distinct rational
    abscissae.  For up to five calls all abscissae may be parameters.
    Inputs are pairs of rational numbers or polynomial SymPy expressions.
    """
    distinct, guard = {}, True
    for t, y in pairs:
        t, y = sp.sympify(t), sp.sympify(y)
        if t in distinct:
            guard = _and(guard, _test(y - distinct[t]))
            if guard is False:
                return False
        else:
            distinct[t] = y
    points = sorted(distinct.items(), key=lambda p: not p[0].is_Rational)
    if len(points) >= 5 and points[4][0].is_Rational:
        return _and(guard, _five(points))
    if len(points) > 5:
        return None

    # Stratify by coincidences. On a diagonal five calls reduce to four.
    diagonals = []
    for i, j in combinations(range(len(points)), 2):
        x, u = points[i]
        y, v = points[j]
        eq = _test(x-y)
        if eq is not False:
            guard = _and(guard, _or(_test(x-y, "!="), _test(u-v)))
            diagonals.append((eq, j))
    if len(points) <= 4:
        return _and(guard, _four(points))
    separate = _and(*(_test(a[0]-b[0], "!=") for a, b in combinations(points, 2)))
    merged = [_and(eq, _four(points[:j]+points[j+1:])) for eq, j in diagonals]
    return _and(guard, _or(_and(separate, _five(points)), *merged))
