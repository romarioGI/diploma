"""Exact pointwise convergence of paired trigonometric series with rational generators."""
from functools import lru_cache

from sympy import Dummy, I, Poly, QQ, QQ_I, Symbol, ZZ, chebyshevt

from .generating import Coefficients, _check_poles, _polynomial
from .syntax import pretty


def _on_circle(f: Poly) -> bool:
    """Are all roots of this irreducible rational polynomial on |z| = 1?"""
    if f.is_cyclotomic:
        return True
    # Nonreal roots on the circle occur in inverse conjugate pairs.
    # A reciprocal polynomial of degree 2m becomes a polynomial of degree m
    # in cos θ upon division by exp(imθ). The roots ±1 are covered above.
    coeffs = f.all_coeffs()
    if f.degree() % 2 or coeffs != coeffs[::-1]:
        return False
    m, c = f.degree() // 2, Dummy("c")
    r = f.nth(m) + 2 * sum(f.nth(m+j) * chebyshevt(j, c) for j in range(1, m+1))
    return Poly(r, c, domain=QQ).count_roots(-1, 1) == m


class MixedRadii(ValueError):
    """The rational split is unavailable. A Hankel test may still apply."""


def _bad_factor(f: Poly) -> bool:
    """Classify an entire irreducible factor, refusing mixed root radii."""
    error = "У неприводимого множителя смешанные радиусы корней относительно единичной окружности."
    # The ratio |f(0)/lc(f)| is the product of the root moduli.
    if abs(f.TC()) == abs(f.LC()):
        if _on_circle(f):
            return True
        raise MixedRadii(error)
    inside = abs(f.TC()) < abs(f.LC())
    candidate = Poly.from_list(f.all_coeffs()[::-1], f.gen, domain=QQ) if inside else f
    try:
        _check_poles(candidate)
    except ValueError as exc:
        raise MixedRadii(error) from exc
    return bool(inside)


def _phase_conditions(a: Poly, b: Poly, checks: int) -> tuple[Poly, bool]:
    """Common zeros of a_k cos(kθ) + b_k sin(kθ) in the half-angle chart."""
    t = Symbol("t")
    cosine, sine = Poly(1-t*t, t, domain=QQ), Poly(2*t, t, domain=QQ)
    c, s = cosine.one, cosine.zero
    g, pole = cosine.zero, True
    for k in range(checks):
        # c + i*s = (1 + i*t)^(2k), denominator (1+t²)^k is positive.
        term = c.mul_ground(a.nth(k)) + s.mul_ground(b.nth(k))
        g = g.gcd(term)
        # θ = π gives (-1)^k a_k. This is not a finite t.
        pole = pole and a.nth(k) == 0
        c, s = c*cosine - s*sine, s*cosine + c*sine

    if not g.is_zero:
        g = g.sqf_part()
        chart = Poly(1+t*t, t, domain=QQ)
        g = g.exquo(g.gcd(chart)).primitive()[1]
    return g, pole


@lru_cache(maxsize=128)
def _split(a: Poly, b: Poly, q: Poly):
    """Return pairs of numerators with their common inner/outer denominator."""
    if not q.TC():
        raise ValueError("Для определения сходимости требуется Q(0) ≠ 0.")
    common = q.gcd(a).gcd(b)
    a, b, q = a.exquo(common), b.exquo(common), q.exquo(common)
    bad = q.one
    for factor, exponent in q.factor_list()[1]:
        if _bad_factor(factor):
            bad *= factor**exponent
    good = q.exquo(bad)
    if bad.is_ground:
        return (q.zero, q.zero, bad), (a, b, good)

    # P/Q = R/bad + S/good. Taking R = P / good mod bad fixes the proper
    # part uniquely and leaves any polynomial prefix in the regular part.
    inv_good = good.invert(bad)

    def split_numerator(p):
        r = (p * inv_good).rem(bad)
        return r, (p - r*good).exquo(bad)

    ra, sa = split_numerator(a)
    rb, sb = split_numerator(b)
    return (ra, rb, bad), (sa, sb, good)


def regular_parts(a, b, q) -> tuple[Coefficients, Coefficients, Coefficients]:
    """Return the two regular numerators and Q_out, normalized at zero.

    At every phase in the convergence locus the removed *paired* series
    vanishes term by term. Elsewhere these regular parts do not define a
    sum of the input series. Check phase_polynomial before using the value.
    """
    _, (sa, sb, good) = _split(*map(_polynomial, (a, b, q)))

    def coefficients(p):
        return tuple(p.exquo_ground(good.TC()).all_coeffs()[::-1])

    return coefficients(sa), coefficients(sb), coefficients(good)


def _phase_data(a, b, q):
    """Polynomial certificate plus the exact prefix used to construct it."""
    (ra, rb, bad), _ = _split(*map(_polynomial, (a, b, q)))
    if bad.is_ground:
        return Poly(0, Symbol("t"), domain=QQ), True, 0, 0, ra, rb

    # After rotation by exp(±iθ) the bad part is proper with denominator
    # degree ≤ 2d. Its coefficients can tend to zero only if there are no
    # poles, hence it must vanish. The first 2d coefficients decide this.
    degree = bad.degree()
    checks = 2 * degree
    modulus = Poly(bad.gen**checks, bad.gen, domain=QQ)
    inv_bad = bad.invert(modulus)
    a, b = (ra * inv_bad).rem(modulus), (rb * inv_bad).rem(modulus)
    g, pole = _phase_conditions(a, b, checks)
    if g.is_zero:
        raise ArithmeticError("У несократимой плохой части все фазовые условия тождественно нулевые.")
    return g, pole, degree, checks, a, b


def phase_polynomial(a, b, q) -> tuple[Poly, bool, int, int]:
    """Return g(t), inclusion of π, bad denominator degree and coefficient count.

    The zero polynomial denotes the whole chart. All other polynomials are
    squarefree with no factor 1 + t². Input coefficients start at degree zero.
    """
    return _phase_data(a, b, q)[:4]


def _polygon(a: Poly, b: Poly, checks: int):
    """Find the unit-circle rotation independently using arithmetic in Q(i)."""
    if a.TC():
        return 0, None

    g, w = 0, QQ_I.one
    for n in range(1, checks):
        x, y = a.nth(n), b.nth(n)
        if not (x or y):
            continue
        target = -QQ_I(x, y) / QQ_I(x, -y)
        # Intersect u^(2g) = w with u^(2n) = target. Bézout gives a
        # necessary equation of smaller exponent. Check both converses.
        j, k, d = map(int, ZZ.gcdex(g, n))
        candidate = w**j * target**k
        if candidate**(g//d) != w or candidate**(n//d) != target:
            return 0, None
        g, w = d, candidate
    if not g:
        raise ArithmeticError("Нет ненулевой гармоники в несократимой части ряда.")
    return 2*g, w


def convergence_locus(a, b, q) -> dict:
    """Find all phases modulo 2π where Σ(a_n cos(nθ) + b_n sin(nθ)) converges.

    a, b and q are the coefficient lists of P_a, P_b and Q, constant first,
    with Q(0) ≠ 0. The sequences are generated by P_a/Q and P_b/Q. After
    common cancellation each irreducible denominator factor must have all
    its roots strictly inside, on, or strictly outside the unit circle.

    Finite chart coordinates t = tan(θ/2) are real roots of 'polynomial'.
    The separate flag 'pole' includes the phase π. 'degree' counts poles
    of the common reduced denominator in the closed disk with multiplicity.
    For a finite nonempty result, 'rotation' lists the rational real and
    imaginary parts of w in exp(iθ)^count = w as exact strings.
    """
    g, pole, degree, checks, prefix_a, prefix_b = _phase_data(a, b, q)
    if g.is_zero:
        return {"kind": "all", "polynomial": "0", "pole": True, "count": "infinite",
                "degree": degree, "checks": checks}
    count = int(g.count_roots()) + int(pole)
    size, w = _polygon(prefix_a, prefix_b, checks)
    if count != size or pole != (w == QQ_I.one):
        raise ArithmeticError("Не совпадают число фаз или включение точки π.")
    if not count:
        return {"kind": "empty", "polynomial": "1", "pole": False, "count": 0,
                "degree": degree, "checks": checks}

    # Also check the orientation, not just the number of vertices. Pull
    # u^size = w back via u = (1 + it)/(1 - it) and compare up to scale.
    t = g.gen
    plus = Poly(1 + I*t, t, domain=QQ_I)
    minus = Poly(1 - I*t, t, domain=QQ_I)
    chart = plus**size - (minus**size).mul_ground(w)
    if chart.monic() != g.set_domain(QQ_I).monic():
        raise ArithmeticError("Уравнение поворота не согласуется с НОД фазовых условий.")
    return {"kind": "finite", "polynomial": pretty(g.as_expr()), "pole": pole,
            "count": count, "degree": degree, "checks": checks,
            "rotation": [str(w.x), str(w.y)]}
