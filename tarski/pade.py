"""Exact rational reconstruction from a degree promise and a finite prefix."""
from collections.abc import Iterable, Mapping, Set
from numbers import Integral, Rational as RationalNumber

from sympy import Matrix, Poly, QQ, Rational, S

from .algebra import LimitExceeded
from .generating import MAX_DEGREE, Coefficients, _polynomial

MAX_PREFIX = 256


def _degree(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or value < 0:
        raise ValueError("Граница степени должна быть неотрицательным целым числом.")
    if value > MAX_DEGREE:
        raise LimitExceeded(f"Допустимая степень не превосходит {MAX_DEGREE}.")
    return int(value)


def _rational(value):
    if isinstance(value, bool) or not isinstance(value, RationalNumber):
        raise ValueError("Нужны точные рациональные числа.")
    return Rational(value)


def _prefix(coefficients, minimum, convert=_rational):
    if not isinstance(coefficients, Iterable) or isinstance(coefficients, (Mapping, Set, str, bytes)):
        raise ValueError("Ожидается упорядоченная последовательность коэффициентов.")
    c = []
    for value in coefficients:
        if len(c) >= MAX_PREFIX:
            raise LimitExceeded(f"Допускается не более {MAX_PREFIX} коэффициентов.")
        c.append(convert(value))
    if len(c) < minimum:
        raise ValueError(f"Недостаточно данных. Требуется не менее {minimum} коэффициентов.")
    return c


def _coefficients(poly):
    return tuple(poly.all_coeffs()[::-1])


def reconstruct(coefficients: Iterable[RationalNumber], numerator_degree: int,
                denominator_degree: int) -> tuple[Coefficients, Coefficients]:
    """Return coprime P,Q in ascending order with Q(0)=1 and F=P/Q.

    The caller must know that the infinite sequence comes from a rational
    function with the stated degree bounds. Under this promise n+d+1 terms
    suffice. Any extra terms are checked for consistency, up to MAX_PREFIX.
    No convergence or stability of the reconstructed function is required.
    """
    n, d = _degree(numerator_degree), _degree(denominator_degree)
    c = _prefix(coefficients, n+d+1)

    # For n < k <= n+d we need [z^k](Q F) = 0. Negative indices of c
    # are zero, even when the denominator bound exceeds the numerator bound.
    terms = [S.One] + [S.Zero]*d
    if d:
        rows = [[c[k-j] if k >= j else S.Zero for j in range(1, d+1)] + [-c[k]]
                for k in range(n+1, n+d+1)]
        reduced, pivots = Matrix(rows).rref()
        if d in pivots:
            raise ValueError("Префикс несовместим с заданными границами степеней.")
        # Free variables stay zero. All solutions represent the same
        # fraction since their cross-difference has degree at most n+d.
        for i, j in enumerate(pivots):
            terms[j+1] = reduced[i, d]

    q = _polynomial(terms)
    product = Poly.from_list(c[::-1], q.gen, domain=QQ) * q
    if any(product.nth(k) for k in range(n+1, len(c))):
        raise ValueError("Дополнительные коэффициенты противоречат восстановленной дроби.")
    p = _polynomial(product.nth(k) for k in range(n+1))
    common = p.gcd(q)
    p, q = p.exquo(common), q.exquo(common)
    scale = q.TC()
    return _coefficients(p.exquo_ground(scale)), _coefficients(q.exquo_ground(scale))


def _paired(a, b, m, d):
    """Reconstruct A and T=(B-b_0)/z. The b list starts with a placeholder."""
    pa, qa = map(_polynomial, reconstruct(a, m, d))
    if not (m or d):
        if any(b[1:]):
            raise ValueError("Наблюдения несовместимы с постоянными функциями.")
        return (a[0],), (S.Zero,), (S.One,)
    pt, qt = map(_polynomial, reconstruct(b[1:], max(m, d)-1, d))
    q = qa.lcm(qt)
    q = q.exquo_ground(q.TC())
    if q.degree() > d:
        raise ValueError("Степень общего знаменателя превышает заданную границу.")
    pa *= q.exquo(qa)
    pb = pt * q.exquo(qt) * q.gen
    # B = pb/q + b_0. When deg q > m its leading term forces b_0.
    if q.degree() > m:
        pb += q.mul_ground(-pb.nth(q.degree()) / q.LC())
    if pa.degree() > m or pb.degree() > m:
        raise ValueError("Степень числителя с общим знаменателем превышает заданную границу.")
    return _coefficients(pa), _coefficients(pb), _coefficients(q)


def reconstruct_pair(first: Iterable[RationalNumber], second: Iterable[RationalNumber],
                     m: int, d: int, *, cosine=Rational(3, 5), sine=Rational(4, 5)
                     ) -> tuple[Coefficients, Coefficients, Coefficients]:
    """Recover generators A=Pa/Q, B=Pb/Q from terms at angles 0 and θ.

    The promises are deg Pa, deg Pb <= m, deg Q <= d, Q(0) != 0. Both
    sequences start at index 0 and contain at least 1+d+max(m,d) terms.
    sin(jθ) must be nonzero at indices 1 through d+max(m,d). If the
    constant b_0 is unidentifiable, use zero; it multiplies sin(0).
    """
    m, d = _degree(m), _degree(d)
    last = d + max(m, d)
    a = _prefix(first, last+1)
    values = _prefix(second, last+1)
    if len(a) != len(values):
        raise ValueError("Оба наблюдения должны содержать одинаковое число членов.")
    if a[0] != values[0]:
        raise ValueError("Начальные члены при обеих фазах должны совпадать.")
    x, y = _rational(cosine), _rational(sine)
    if x*x + y*y != 1:
        raise ValueError("Точка второй фазы должна лежать на единичной окружности.")

    b = [S.Zero]
    c, s = S.One, S.Zero
    for j in range(1, last+1):
        c, s = c*x - s*y, s*x + c*y
        if not s:
            raise ValueError(f"Вторая фаза не разделяет коэффициенты при индексе {j}.")
        b.append((values[j] - a[j]*c) / s)
    pa, pb, q = _paired(a, b, m, d)

    # Past the required prefix sin(jθ) may vanish. Verify by the recurrence,
    # without dividing by the sine at any additional index.
    for j in range(last+1, len(a)):
        c, s = c*x - s*y, s*x + c*y
        b.append(-sum((q[k]*b[j-k] for k in range(1, len(q))), S.Zero))
        if a[j]*c + b[j]*s != values[j]:
            raise ValueError("Дополнительные члены второй фазы противоречат восстановленному ряду.")
    return pa, pb, q


def reconstruct_quadratic(samples: Iterable[tuple[RationalNumber, RationalNumber]],
                          m: int, d: int) -> tuple[Coefficients, Coefficients, Coefficients]:
    """Recover both generators from terms at u=(1+2i√2)/3.

    Every pair (r,s) represents the exact value r+s√2 in the basis (1,√2).
    The degree bounds and number of indices are the same as for reconstruct_pair.
    """
    m, d = _degree(m), _degree(d)

    def pair(value):
        if not isinstance(value, (tuple, list)) or len(value) != 2:
            raise ValueError("Каждый член нужно задать парой (r, s) для числа r+s√2.")
        return _rational(value[0]), _rational(value[1])

    terms = _prefix(samples, 1+d+max(m, d), pair)
    if terms[0][1]:
        raise ValueError("При индексе 0 коэффициент перед √2 должен быть нулём.")
    a, b = [terms[0][0]], [S.Zero]
    c, h = S.One, S.Zero
    for r, s in terms[1:]:
        # u^j = c + i√2 h. Both coordinates are nonzero: otherwise
        # u would be a root of unity with nonintegral rational trace 2/3.
        c, h = (c-4*h)/3, (2*c+h)/3
        a.append(r/c)
        b.append(s/h)
    return _paired(a, b, m, d)
