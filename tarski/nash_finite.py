"""Exact finite interpolation criteria, with the full graph test as fallback."""
from itertools import combinations

import sympy as sp

from .algebra import SIGNS
from .engine import combine, condition


def equal(a, b=0):
    return condition(sp.sympify(a-b), SIGNS["="])


def _rigid(degree, pairs):
    # More than D*e points on a graph of degree e force its equation
    # on every admissible response, even if e is smaller than D.
    known = {x: y for x, y in pairs if x.is_Rational and y.is_Rational}
    if len(known) < degree+1:
        return None
    z = sp.Dummy("z")
    for inverse in (False, True):
        data = {v: k for k, v in known.items()} if inverse else known
        if len(data) != len(known):
            continue
        p = sp.Poly(sp.interpolate(list(data.items())[:degree+1], z), z)
        e = max(1, p.degree())
        hits = sum(p.eval(x) == y for x, y in data.items())
        if hits <= degree*e:
            # One explicit polynomial witness is enough for an entirely
            # rational input. Do not extrapolate it to additional samples.
            if not inverse and hits == len(pairs):
                return True
            continue
        if inverse and (p.degree() % 2 != 1 or p.diff().count_roots()):
            # If p(h(t))=t identically then h is injective and its range
            # is all R (no finite limits at infinity), and p' never vanishes.
            return False
        return combine("and", (equal(p.eval(y), x) if inverse else equal(p.eval(x), y)
                               for x, y in pairs))
    return None


def compatible(degree, pairs, projection):
    pairs = list(dict.fromkeys((sp.sympify(x), sp.sympify(y)) for x, y in pairs))
    tests, distinct = [], {}
    for x, y in pairs:
        if x in distinct:
            tests.append(equal(y, distinct[x]))
        else:
            distinct[x] = y
    pairs = list(distinct.items())
    if False in tests:
        return False
    if len(pairs) <= degree+1:
        # Distinct arguments interpolate; equal ones must have equal values.
        for (x, y), (t, u) in combinations(pairs, 2):
            tests.append(combine("or", (condition(x-t, SIGNS["!="]), equal(y, u))))
        return combine("and", tests)
    result = _rigid(degree, pairs)
    if result is None and degree == 2:
        from .nash_quadratic import compatibility
        result = compatibility(pairs)
    if result is None:
        from .nash_graph import compatibility
        result = projection.eliminate(compatibility(degree, pairs))
    return combine("and", [*tests, result]) if tests else result
