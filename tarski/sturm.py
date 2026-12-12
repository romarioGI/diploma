"""Запросы Штурма — Тарского на всей прямой, арифметика в Q[x]."""

from sympy import QQ, Expr, Float, Poly, Symbol
from sympy.polys.polyerrors import CoercionFailed, PolynomialError

from .syntax import pretty


def _poly(value: Expr | int, x: Symbol) -> Poly:
    error = f"Ожидается многочлен от {x} с точными рациональными коэффициентами."
    if type(value) is not int and (not isinstance(value, Expr) or value.has(Float)):
        # Poly(..., domain=QQ) может неявно аппроксимировать Float дробью.
        raise ValueError(error)
    try:
        return Poly(value, x, domain=QQ)
    except (CoercionFailed, PolynomialError) as exc:
        raise ValueError(error) from exc


def _variations(signs: list[int]) -> int:
    return sum(a != b for a, b in zip(signs, signs[1:]))


def _compute(p: Expr | int, q: Expr | int, x: Symbol):
    if not isinstance(x, Symbol):
        raise ValueError("Переменная должна быть символом SymPy.")
    first, weight = _poly(p, x), _poly(q, x)
    if first.is_zero:
        raise ValueError("У нулевого многочлена p бесконечно много корней.")

    # Полиномиальная часть p' q / p не влияет на скачки в конечных точках.
    # Кратность m корня p даёт положительный множитель m в вычете.
    chain = [first]
    r = (first.diff() * weight).rem(first)
    while not r.is_zero:
        chain.append(r)
        r = -chain[-2].rem(r)

    # В цепочке нет нулевого многочлена, поэтому знаки на концах ненулевые.
    plus = [1 if f.LC() > 0 else -1 for f in chain]
    minus = [-s if f.degree() % 2 else s for f, s in zip(chain, plus)]
    return weight, chain, minus, plus


def sturm_query(p: Expr | int, q: Expr | int, x: Symbol) -> int:
    """Сумма знаков q по различным действительным корням p. При q=1 их число."""
    _, _, minus, plus = _compute(p, q, x)
    return _variations(minus) - _variations(plus)


def explain_sturm(p: Expr | int, q: Expr | int, x: Symbol) -> dict:
    """Цепочка, знаки на ±∞, числа перемен знака и ответ в формате для JSON."""
    weight, chain, minus, plus = _compute(p, q, x)
    left, right = _variations(minus), _variations(plus)
    terms = [pretty(f.as_expr()) for f in chain]
    return {
        "p": terms[0],
        "q": pretty(weight.as_expr()),
        "variable": str(x),
        "chain": terms,
        "minus": minus,
        "plus": plus,
        "variations_minus": left,
        "variations_plus": right,
        "result": left - right,
    }
