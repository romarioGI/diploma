"""Analytic solutions of h(t)^n = q(t), with prescribed values h(r)=u."""
from itertools import combinations

import sympy as sp

from .algebra import SIGNS
from .engine import combine, condition
from .nash_finite import equal


def _positive(p):
    return condition(sp.sympify(p), SIGNS[">"])


def _quadratic(degree, q, t, pairs):
    # A positive quadratic gives two branches with fixed sign. At a real
    # double zero the sign must change so as to give an affine function.
    a, b, c = [q.coeff(t, j) for j in (2, 1, 0)]
    discr = 4*a*c-b**2
    tests = [equal(u*u, q.subs(t, r)) for r, u in pairs]
    affine = [equal(discr), condition(a, SIGNS[">="]), condition(c, SIGNS[">="])]
    affine += [equal(2*u*v, 2*a*r*s+b*(r+s)+2*c)
               for (r, u), (s, v) in combinations(pairs, 2)]
    branches = [combine("and", affine)]
    if degree >= 2:
        branches.append(combine("and", [_positive(a), _positive(discr),
                                         *[_positive(u*v) for (_, u), (_, v)
                                           in combinations(pairs, 2)]]))
    return combine("and", [*tests, combine("or", branches)])


def power(degree, n, q, t, pairs):
    """Return a QF condition or None when a general graph test is needed."""
    q = sp.expand(q)
    if n == 1:
        poly = sp.Poly(q, t)
        return combine("and", [*[equal(v) for (i,), v in poly.terms() if i > degree],
                               *[equal(u, q.subs(t, r)) for r, u in pairs]])
    if t not in q.free_symbols:
        if pairs:
            v = pairs[0][1]
            return combine("and", [equal(v**n, q), *[equal(u, v) for _, u in pairs[1:]]])
        return True if n % 2 else condition(q, SIGNS[">="])
    if n == 2 and sp.degree(q, t) <= 2:
        return _quadratic(degree, q, t, pairs)
    if q.free_symbols - {t}:
        return None
    # Factor out exact n-th powers at real zeros. For a minimal algebraic
    # degree test use gcd of ALL complex multiplicities (including nonreal
    # roots). The primitive binomial is irreducible over C(t).
    c, factors = sp.factor_list(q, t)
    from math import gcd
    g = gcd(n, *(int(k) for _, k in factors))
    if max(n, int(sp.degree(q, t))) // g > degree:
        return False
    root_factor = sp.S.One
    for p, k in factors:
        if sp.Poly(p, t).count_roots():
            if k % n:
                return False
            root_factor *= p**(k//n)
    if n % 2 == 0 and c < 0:
        return False
    tests = [equal(u**n, q.subs(t, r)) for r, u in pairs]
    if n % 2 == 0:
        signs = [u*root_factor.subs(t, r) for r, u in pairs]
        tests.extend(condition(u*v, SIGNS[">="]) for u, v in combinations(signs, 2))
    return combine("and", tests)
