"""Convergence and graph of an ordinary rational series with real parameters.

All polynomial identities here specialize over the reals. In particular,
a symbolic cancellation does not rule out more cancellations on exceptional
parameter sets. The Hankel ranks account for those specializations.
"""
from math import comb

import sympy as sp
from sympy.polys.matrices import DomainMatrix

from .algebra import LimitExceeded, SIGNS
from .engine import combine, condition, negate
from .syntax import Formula

MAX_DENOMINATOR = 4
MAX_NUMERATOR = 34


def _coefficients(values, bound):
    out = []
    for value in values:
        if len(out) > bound:
            raise LimitExceeded(f"Степень многочлена в проверке Ганкеля превышает {bound}.")
        if not isinstance(value, (int, sp.Expr)) or isinstance(value, bool):
            raise ValueError("Коэффициенты должны быть точными многочленами над ℚ.")
        p = sp.sympify(value)
        if p.has(sp.Float) or not p.is_polynomial():
            raise ValueError("Коэффициенты должны быть точными многочленами над ℚ.")
        out.append(p)
    if not out:
        raise ValueError("Требуется непустой список коэффициентов.")
    return out


def _budget(domain, p):
    if domain.is_PolynomialRing and len(p) > 1024:
        raise LimitExceeded("Слишком много одночленов в проверке Ганкеля.")
    return p


def _test(domain, p, relation):
    """Remove repeated powers without mistaking a zero square for positive."""
    _budget(domain, p)
    if domain.is_QQ or p.is_ground:
        return condition(domain.to_sympy(p), SIGNS[relation])
    if relation == "=":
        return condition(domain.to_sympy(p.sqf_part()), SIGNS["="])
    # Strict positivity. Odd multiplicities determine the sign, but every
    # even-multiplicity factor still has to be nonzero.
    scale, factors = p.sqf_list()
    odd = domain.one if scale > 0 else -domain.one
    even = domain.one
    for factor, power in factors:
        if power % 2:
            odd *= factor
        else:
            even *= factor
    return combine("and", (condition(domain.to_sympy(odd), SIGNS[">"]),
                           condition(domain.to_sympy(even), SIGNS["!="])))


def _stable(domain, q):
    """Strict Schur test, also valid for trailing zeros after specialization."""
    tests = []
    while len(q) > 1:
        # q[0] is nonzero on entry: initially a nonzero constant or the
        # guarded determinant, subsequently the previous strict inequality.
        common = q[0]
        for c in q[1:]:
            if domain.is_QQ or common.is_ground:
                break
            common = domain.gcd(common, c)
        if not domain.is_QQ and not common.is_ground:
            q = [domain.exquo(c, common) for c in q]
        a, b = q[0], q[-1]
        q = [_budget(domain, a*x - b*y) for x, y in zip(q[:-1], reversed(q))]
        test = _test(domain, q[0], ">")
        if test is False:
            return False
        tests.append(test)
    return combine("and", tests)


def _tail(domain, p, q):
    """Return 2d coefficients after the numerator, d = deg D and D(0) = 1."""
    d = len(q) - 1
    coeffs = []
    for n in range(len(p) + 2*d):
        c = p[n] if n < len(p) else domain.zero
        for j in range(1, min(n, d) + 1):
            c -= q[j] * coeffs[n-j]
        coeffs.append(_budget(domain, c))
    return coeffs[len(p):]


def _conjugate_pair(domain, q):
    """Prove 4*q[2] - q[1]**2 >= 0 by a rational multiple of a square."""
    if len(q) != 3:
        return False
    gap = _budget(domain, 4*q[2] - q[1]**2)
    if domain.is_QQ or gap.is_ground:
        return domain.to_sympy(gap) >= 0
    scale, factors = gap.sqf_list()
    return scale > 0 and all(power % 2 == 0 for _, power in factors)


def _convergence(domain, p, q):
    paired = _conjugate_pair(domain, q)
    full = _test(domain, domain.one - q[2], ">") if paired else _stable(domain, q)
    if full is True:
        return True
    # A nonzero monomial cannot cancel any pole since D(0) = 1.
    nonzero = [c for c in p if c]
    if len(nonzero) == 1:
        return combine("or", (full, _test(domain, nonzero[0], "=")))
    d = len(q) - 1
    h = _tail(domain, p, q)
    if paired:
        # A conjugate pair or double real root has one modulus. If D
        # fails the strict test, the entire tail has to vanish.
        empty = combine("and", (_test(domain, c, "=") for c in h[:2]))
        return combine("or", (full, empty))

    def visit(k):
        # Higher leading minors were zero. The first nonzero minor in
        # descending order gives the degree after all cancellations.
        if k == 0:
            return True
        hankel = DomainMatrix([h[i:i+k] for i in range(k)], (k, k), domain)
        det = _budget(domain, hankel.det())
        if not det:
            return visit(k - 1)
        if k == d:
            # No cancellation or degree drop at full rank. Stability
            # of the original D is sufficient at all lower ranks too.
            current = full
        else:
            # Cramer's numerators, division-free even at rank drops.
            reduced = [det]
            for j in reversed(range(k)):
                rows = hankel.to_list()
                for i in range(k):
                    rows[i][j] = -h[k+i]
                reduced.append(_budget(domain, DomainMatrix(rows, (k, k), domain).det()))
            current = _stable(domain, reduced)
        zero = _test(domain, det, "=")
        if zero is False:
            return current
        lower = visit(k - 1)
        if current == lower:
            return current
        if k < d and lower is not True:
            current = combine("and", (negate(zero), current))
        return combine("or", (current, combine("and", (zero, lower))))

    return visit(d)


def _value(domain, p, q, target):
    """Use the first nonzero derivative of D at 1, including removable poles."""
    def coefficient(seq, j):
        return sum((comb(i, j) * seq[i] for i in range(j, len(seq))), domain.zero)

    def visit(j):
        if j == len(q):
            return False
        den = coefficient(q, j)
        if not den:
            return visit(j + 1)
        numerator = coefficient(p, j)
        equal = _test(domain, numerator - target * den, "=")
        zero = _test(domain, den, "=")
        if zero is False:
            return equal
        return combine("or", (combine("and", (negate(zero), equal)),
                              combine("and", (zero, visit(j + 1)))))

    return visit(0)


def _strip_endpoints(domain, p, q):
    """Cancel identically present roots ±1, guarding each numerator division."""
    def divide(seq, sign):
        # Divide from the constant term. The final coefficient multiplies
        # z**n in the remainder and equals sign**n * P(sign).
        out = [seq[0]]
        for coefficient in seq[1:]:
            out.append(coefficient + sign*out[-1])
        return out[:-1] or [domain.zero], out[-1]

    tests = []
    for sign in (1, -1):
        while len(q) > 1:
            quotient, remainder = divide(q, sign)
            if remainder:
                break
            q = quotient
            p, remainder = divide(p, sign)
            tests.append(_test(domain, remainder, "="))
    return combine("and", tests), p, q


def rational_graph(numerator, denominator, target=None) -> Formula:
    """Return a quantifier-free convergence or sum test for N(z)/D(z) at 1.

    Inputs list coefficients in ascending order, polynomials over QQ in
    arbitrary real parameters. D(0) must be a nonzero rational constant.
    The optional polynomial target requires convergence AND equality to it.
    """
    p = _coefficients(numerator, MAX_NUMERATOR)
    q = _coefficients(denominator, MAX_DENOMINATOR)
    if not q[0].is_Rational or not q[0]:
        raise ValueError("Для проверки Ганкеля D(0) должна быть ненулевой рациональной константой.")
    y = _coefficients([target], 0) if target is not None else []
    variables = sorted(set().union(*(c.free_symbols for c in p + q + y)), key=str)
    domain = sp.QQ.poly_ring(*variables) if variables else sp.QQ
    z = sp.Dummy("z")
    try:
        n = sp.Poly.from_list(p[::-1], z, domain=domain)
        d = sp.Poly.from_list(q[::-1], z, domain=domain)
        if y:
            target = domain.from_sympy(y[0])
    except (sp.CoercionFailed, sp.PolynomialError) as exc:
        raise ValueError("Коэффициенты должны быть точными многочленами над ℚ.") from exc

    # Every divisor of D has a nonzero constant at z=0. This preliminary
    # cancellation is therefore valid even where the specialized degree falls.
    gcd = n.gcd(d)
    n, d = n.exquo(gcd), d.exquo(gcd)
    scale = domain.from_sympy(d.TC())
    p = [domain.exquo(c, scale) for c in n.rep.to_list()[::-1]] or [domain.zero]
    q = [domain.exquo(c, scale) for c in d.rep.to_list()[::-1]]
    guard, p, q = _strip_endpoints(domain, p, q)
    if guard is False:
        return False
    convergence = combine("and", (guard, _convergence(domain, p, q)))
    if target is None or convergence is False:
        return convergence
    return combine("and", (convergence, _value(domain, p, q, target)))
