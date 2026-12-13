"""Convergent Fourier series from F(z) = P(z)/Q(z) over the rationals.

Both coefficient lists start at degree zero. On the unit circle the cosine
and sine series are the real and imaginary parts of F, with no truncation.
"""
from collections.abc import Iterable
from functools import lru_cache
from numbers import Rational as RationalNumber

from sympy import Dummy, Expr, Float, Poly, QQ, Rational, S, chebyshevt, chebyshevu

from .algebra import LimitExceeded

MAX_DEGREE = 32
_Z = Dummy("z")
Coefficients = tuple[Rational, ...]


def _polynomial(values: Iterable[RationalNumber]) -> Poly:
    if not isinstance(values, Iterable):
        raise ValueError("Ожидается список коэффициентов производящей функции.")
    coeffs = []
    for value in values:
        if len(coeffs) > MAX_DEGREE:
            raise LimitExceeded(f"Для производящей функции допускается до {MAX_DEGREE + 1} коэффициентов.")
        if isinstance(value, bool) or not isinstance(value, RationalNumber):
            raise ValueError("Коэффициенты производящей функции должны быть точными рациональными числами.")
        coeffs.append(Rational(value))
    if not coeffs:
        raise ValueError("Пустой список коэффициентов производящей функции.")
    return Poly.from_list(coeffs[::-1], _Z, domain=QQ)


def _check_poles(q: Poly) -> None:
    """Schur–Cohn test for absence of zeros on the *closed* unit disk."""
    _, q = q.clear_denoms(convert=True)
    while not q.is_ground:
        a, b = q.TC(), q.LC()
        # Product of the root moduli must be > 1. On |z| = 1, |q*| = |q|.
        # Hence q and a*q - b*q* have the same boundary zeros and, absent
        # those, the same number of interior zeros by Rouché's theorem.
        if abs(a) <= abs(b):
            raise ValueError("После сокращения у производящей функции есть полюс в |z| ≤ 1.")
        rev = Poly.from_list(q.all_coeffs()[::-1], _Z, domain=q.domain)
        reduced = q.mul_ground(a) - rev.mul_ground(b)
        # Discard common content at each step to keep integer sizes small.
        q = reduced.primitive()[1]


@lru_cache(maxsize=256)
def _reduced(p: Poly, q: Poly) -> tuple[Coefficients, Coefficients]:
    if q.is_zero:
        raise ValueError("Знаменатель производящей функции не может быть нулевым многочленом.")
    gcd = p.gcd(q)
    p, q = p.exquo(gcd), q.exquo(gcd)
    _check_poles(q)
    scale = q.TC()
    return (tuple(p.exquo_ground(scale).all_coeffs()[::-1]),
            tuple(q.exquo_ground(scale).all_coeffs()[::-1]))


def validated(p, q) -> tuple[Coefficients, Coefficients]:
    """Cancel removable factors, certify convergence and normalize Q(0) = 1."""
    return _reduced(_polynomial(p), _polynomial(q))


def _coordinate(value) -> Expr:
    if isinstance(value, RationalNumber) and not isinstance(value, bool):
        return Rational(value)
    if isinstance(value, Expr) and not value.has(Float) and value.is_real is not False:
        return value
    raise ValueError("Ожидается точная вещественная координата окружности.")


def fourier_parts(p, q, c, s) -> tuple[Expr, Expr, Expr]:
    """Return real numerator, imaginary numerator, positive denominator.

    The caller supplies c = cos(θ), s = sin(θ), possibly symbolically.
    The identities below require c² + s² = 1. Both series start at n = 0.
    """
    p, q = validated(p, q)
    c, s = _coordinate(c), _coordinate(s)
    if c.is_Rational and s.is_Rational and c*c + s*s != 1:
        raise ValueError("Координаты не лежат на единичной окружности.")

    # For |z|=1 the conjugate of Q(z) is Q(1/z). Multiplication by z^m
    # stores the Laurent coefficient for harmonic j at index m+j.
    m = len(q) - 1
    rev = Poly.from_list(q, _Z, domain=QQ)
    a = _polynomial(p) * rev
    b = _polynomial(q) * rev
    real, imag, den = a.nth(m), S.Zero, b.nth(m)
    for j in range(1, max(len(p), len(q))):
        pos, neg = a.nth(m + j), a.nth(m - j) if j <= m else S.Zero
        cos_j = chebyshevt(j, c)
        real += (pos + neg) * cos_j
        imag += (pos - neg) * chebyshevu(j - 1, c)
        # b is reciprocal, so its two matching coefficients coincide.
        den += 2 * b.nth(m + j) * cos_j
    return real, s * imag, den
