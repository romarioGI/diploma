"""Compare a free N₂ branch with an affine function, using five probes."""
import sympy as sp

from .algebra import SIGNS
from .engine import negate
from .nash_quadratic import _and, _cofactors, _coordinates, _or, _test
from .syntax import Formula


_COMPLEMENT = {"<": ">=", ">": "<=", "<=": ">", ">=": "<", "=": "!=", "!=": "="}


def compare(probes, slope, intercept, op, kind) -> Formula:
    """Eliminate kind t. f(t) op (slope*t+intercept) given f(0),...,f(4).

    Assumption: probes come from an actual f in N₂. Check arbitrary samples
    with nash_quadratic.compatibility first. Returned atoms retain products
    to avoid expanding large multivariate polynomials.
    """
    probes = tuple(map(sp.sympify, probes))
    if len(probes) != 5 or op not in SIGNS or kind not in ("exists", "forall"):
        raise ValueError("Нужны пять проб, знак сравнения и квантор exists или forall.")
    if kind == "forall":
        return negate(compare(probes, slope, intercept, _COMPLEMENT[op], "exists"))

    _, coords = _coordinates(list(enumerate(probes)))
    m = sp.sympify(slope) - (probes[1] - probes[0])
    n = sp.sympify(intercept) - probes[0]
    # A non-affine N₂ graph is strictly convex or strictly concave.
    r = coords[0][1]
    line = _or(_test(m, "!="), _test(-n, op))
    if r == 0:
        return line
    if op == "!=":
        return _or(_test(r, "!="), line)

    A, b, c, d = _cofactors([(z*z, s*z, z, s*(s-1)) for s, z in coords])
    # After removing the secant, the conic is A z² + (bt+c)z + d t(t-1).
    # Substituting z=mt+n gives Q=u t²+v t+w. A*u > 0 forces crossings
    # of both branches. Otherwise we must also check which branch is hit.
    u = A*m*m + b*m + d
    v = 2*A*m*n + b*n + c*m - d
    w = A*n*n + c*n
    disc = v*v - 4*u*w
    selector = 2*(2*A*n+c)*u - (2*A*m+b)*v
    # For an upper (lower) branch selector must be negative (positive).
    # This test remains valid for a linear Q and excludes an asymptote.
    meet = _or(_test(A*u, ">"),
               _and(_test(disc, ">" if op in ("<", ">") else ">="),
                    _or(_test(A), _test(r*selector, "<"))))
    if op != "=":
        # A non-affine convex graph minus any line is unbounded above,
        # and a non-affine concave one is unbounded below.
        meet = _or(_test(r, op[0]), meet)
    return _or(_and(_test(r), line), _and(_test(r, "!="), meet))
