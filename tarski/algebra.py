"""Exact polynomial arithmetic on one branch of a sign decision tree."""
from functools import lru_cache

from sympy import Expr, Poly, QQ, S, Symbol, expand, factor_list

# Signs of a polynomial in the ordered field, indexed by the relation to zero.
SIGNS = {"<": {-1}, "=": {0}, ">": {1}, "<=": {-1, 0}, ">=": {0, 1}, "!=": {-1, 1}}
RELATION = {frozenset(s): op for op, s in SIGNS.items()}


class Split(Exception):
    """The computation needs the sign of a parameter polynomial."""


class Inconsistent(Exception):
    """A necessary condition on signs failed. No parameter realizes this path."""


class LimitExceeded(ValueError):
    """A resource limit was hit. This is never interpreted as a truth value."""


def number_sign(n: Expr) -> int:
    return 0 if n == 0 else (1 if n > 0 else -1)


@lru_cache(maxsize=4096)
def primitive(p: Expr, x: Symbol | None = None) -> tuple[Expr, int]:
    """Remove rational content. Return (u, s) with sign(p) = s * sign(u)."""
    if p.is_Rational:
        return (S.One if p else S.Zero), number_sign(p)
    variables = sorted(p.free_symbols - {x}, key=str)
    if x is not None:
        variables.insert(0, x)
    poly = Poly(p, *variables, domain=QQ)
    _, u = poly.primitive()
    # Prefer the highest power of x. For parameters, prefer a pure power,
    # for example b² in the discriminant b² - 4ac.
    if x is None:
        _, coeff = max(u.terms(), key=lambda t: (sum(t[0]), max(t[0]), t[0]))
    else:
        coeff = u.LC()
    s = number_sign(coeff)
    return (s * u).as_expr(), s


@lru_cache(maxsize=4096)
def factors(p: Expr) -> tuple[int, tuple]:
    """Factor over Q, so dependent products need no new sign guesses."""
    constant, parts = factor_list(p)
    s = number_sign(constant)
    out = []
    for f, m in parts:
        u, sign = primitive(f)
        s *= sign ** int(m)
        out.append((u, int(m)))
    return s, tuple(out)


@lru_cache(maxsize=4096)
def linear_bound(p: Expr):
    """Represent a rational cut by (variable, endpoint) for primitive p."""
    if len(p.free_symbols) == 1:
        x, = p.free_symbols
        a = Poly(p, x)
        if a.degree() == 1 and a.LC() > 0:
            return x, -a.nth(0) / a.LC()
    return None


@lru_cache(maxsize=2048)
def fixed_sign(p: Expr) -> int | None:
    """A sufficient test over real closed fields only. p is a primitive factor."""
    variables = sorted(p.free_symbols, key=str)
    poly = Poly(p, *variables, domain=QQ)
    if len(variables) == 1:
        if poly.degree() % 2 == 0 and poly.count_roots() == 0:
            return number_sign(poly.LC())
    elif poly.TC():
        # A nonzero constant plus even monomials of the same sign.
        sign = number_sign(poly.TC())
        if all(number_sign(c) == sign and all(e % 2 == 0 for e in powers)
               for powers, c in poly.terms()):
            return sign
    return None


def known_sign(p: Expr, conditions: dict[Expr, int]) -> int | None:
    if p in conditions:
        return conditions[p]
    fixed = fixed_sign(p)
    if fixed is not None:
        return fixed
    bound = linear_bound(p)
    if bound:
        x, r = bound
        for g, sign in conditions.items():
            cut = linear_bound(g)
            if cut and cut[0] == x:
                if cut[1] > r and sign >= 0:
                    return 1
                if cut[1] < r and sign <= 0:
                    return -1
    return None


def consistent_signs(conditions: dict[Expr, int]) -> bool:
    """Reject impossible monomial signs. A positive sum needs a positive term.

    Only use signs of individual parameters already fixed on this branch.
    Unknown odd powers leave both signs possible. This is a necessary test.
    """
    for p, required in conditions.items():
        if p.is_Symbol:
            continue
        variables = sorted(p.free_symbols, key=str)
        possible = set()
        has_nonzero = False
        for powers, coefficient in Poly(p, *variables, domain=QQ).terms():
            sign = number_sign(coefficient)
            unknown = uncertain_zero = False
            for v, exponent in zip(variables, powers):
                if not exponent:
                    continue
                if v in conditions:
                    sign *= conditions[v] ** exponent
                else:
                    uncertain_zero = True
                    unknown |= bool(exponent % 2)
            if sign:
                possible.add(sign)
                has_nonzero |= not uncertain_zero
                if unknown:
                    possible.add(-sign)
        if required and required not in possible:
            return False
        if not required and has_nonzero and len(possible) == 1:
            return False
    return True


def sign_of(p: Expr, conditions: dict[Expr, int]) -> int:
    if p.is_Rational:
        return number_sign(p)
    s, terms = factors(p)
    missing = None
    for term, power in terms:
        a = known_sign(term, conditions)
        if a == 0:
            return 0
        if a is None:
            if missing is None:
                missing = term
        else:
            s *= a ** power
    if missing is not None:
        raise Split(missing)
    return int(s)


@lru_cache(maxsize=4096)
def univariate(p: Expr, x: Symbol) -> Poly:
    return Poly(p, x)


def specialize(p: Expr, x: Symbol, conditions: dict[Expr, int]) -> tuple[Expr, int]:
    """Drop vanishing leading terms *before* taking derivatives or dividing."""
    a = univariate(p, x)
    for (degree,), c in a.terms():
        if sign_of(c, conditions):
            return primitive(p, x)
        p = expand(p - c * x**degree)
    return S.Zero, 0


@lru_cache(maxsize=4096)
def remainder(p: Expr, q: Expr, x: Symbol) -> Expr:
    # No inverses of parameters. prem = lc(q) ** (deg(p) - deg(q) + 1) * rem.
    return univariate(p, x).prem(univariate(q, x)).as_expr()
