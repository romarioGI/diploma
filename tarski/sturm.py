"""Запросы Штурма — Тарского на открытом интервале. Арифметика в Q[x]."""

from collections.abc import Iterable
from itertools import product
from numbers import Rational as RationalNumber

from sympy import QQ, Expr, Float, Poly, Rational, Symbol, oo
from sympy.polys.polyerrors import CoercionFailed, PolynomialError

from .algebra import LimitExceeded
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


def _endpoint(value, infinity):
    if value is None or value is infinity:
        return infinity
    if isinstance(value, RationalNumber) and not isinstance(value, bool):
        return Rational(value)
    raise ValueError("Граница должна быть точным рациональным числом или бесконечностью нужного знака.")


def _chain(p: Poly, q: Poly) -> list[Poly]:
    if q.is_one:
        # SymPy строит цепочку для приведённой бесквадратной части.
        # Восстановим старший коэффициент p общим для всех строк множителем.
        chain = p.sturm()
        scale = p.LC() / chain[0].LC()
        return [f.mul_ground(scale) for f in chain] if scale != 1 else chain

    # Poly.sturm() не принимает второй полином. Нужен числитель p' q,
    # взятый по модулю p. Полиномиальная часть p' q / p не даёт скачков.
    chain = [p]
    r = (p.diff() * q.rem(p)).rem(p)
    while not r.is_zero:
        chain.append(r)
        r = -chain[-2].rem(r)
    return chain


def _side_sign(f: Poly, t, direction: int) -> int:
    """Знак ненулевого f при подходе к t изнутри интервала."""
    if t.is_infinite:
        sign = 1 if f.LC() > 0 else -1
        return -sign if t == -oo and f.degree() % 2 else sign

    # В разложении f(t ± ε) знак задаёт первая ненулевая производная.
    # Концы в интервал не входят, даже если на границе обнуляется вся цепочка.
    factor = 1
    while (value := f.eval(t)) == 0:
        f = f.diff()
        factor *= direction
    return factor if value > 0 else -factor


def _variations(signs: list[int]) -> int:
    return sum(a != b for a, b in zip(signs, signs[1:]))


def _domain(p: Expr | int, x: Symbol, left, right):
    if not isinstance(x, Symbol):
        raise ValueError("Переменная должна быть символом SymPy.")
    a, b = _endpoint(left, -oo), _endpoint(right, oo)
    if a >= b:
        raise ValueError("Левая граница должна быть строго меньше правой.")
    first = _poly(p, x)
    if first.is_zero:
        raise ValueError("У нулевого многочлена p бесконечно много корней.")
    return first, a, b


def _compute(first: Poly, weight: Poly, a, b):
    chain = _chain(first, weight)
    minus = [_side_sign(f, a, +1) for f in chain]
    plus = [_side_sign(f, b, -1) for f in chain]
    return chain, minus, plus


def _query(first: Poly, weight: Poly, a, b) -> int:
    _, minus, plus = _compute(first, weight, a, b)
    return _variations(minus) - _variations(plus)


def sturm_query(p: Expr | int, q: Expr | int, x: Symbol, *, left=None, right=None) -> int:
    """Сумма знаков q по различным корням p на (left, right).

    При q=1 считаются корни. Пропущенная граница означает бесконечный конец.
    """
    first, a, b = _domain(p, x, left, right)
    return _query(first, _poly(q, x), a, b)


def count_strict_roots(
    p: Expr | int, constraints: Iterable[Expr | int], x: Symbol, *,
    left=None, right=None, max_queries: int = 1024,
) -> int:
    """Число различных корней p на (left, right), где все q из constraints > 0.

    После удаления констант и совпадающих остатков m условий требуют
    2**m запросов Штурма — Тарского. Бюджет ограничивает число запросов,
    а не степень полиномов или длину их коэффициентов.
    """
    if type(max_queries) is not int or max_queries < 1:
        raise ValueError("max_queries должен быть положительным целым числом.")
    first, a, b = _domain(p, x, left, right)
    # На корнях p можно проводить все умножения по модулю его бесквадратной части.
    base = first.sqf_part()
    residues = dict.fromkeys(_poly(q, x).rem(base) for q in constraints)
    if base.is_ground or any(q.is_ground and q.LC() <= 0 for q in residues):
        return 0
    active = [q for q in residues if not q.is_ground]
    queries = 2 ** len(active)
    if queries > max_queries:
        raise LimitExceeded(f"Для {len(active)} условий нужны 2^{len(active)} запросов, "
                            f"заданный предел — {max_queries}.")

    # Для s = sign(q) индикатор s > 0 равен (s + s²)/2.
    # Раскрываем произведение индикаторов, см. arXiv:2411.11035, утв. 6.5.
    pairs = [(q, (q*q).rem(base)) for q in active]
    total = 0
    for terms in product(*pairs):
        weight = base.one
        for factor in terms:
            weight = (weight * factor).rem(base)
        total += _query(base, weight, a, b)
    result, remainder = divmod(total, queries)
    if remainder or not 0 <= result <= base.degree():
        raise ArithmeticError("Некорректная сумма запросов Штурма — Тарского.")
    return result


def explain_sturm(p: Expr | int, q: Expr | int, x: Symbol, *, left=None, right=None) -> dict:
    """Цепочка, знаки при left+ и right−, числа перемен знака и ответ для JSON."""
    first, a, b = _domain(p, x, left, right)
    weight = _poly(q, x)
    chain, minus, plus = _compute(first, weight, a, b)
    v_left, v_right = _variations(minus), _variations(plus)
    return {
        "p": pretty(first.as_expr()),
        "q": pretty(weight.as_expr()),
        "variable": str(x),
        "left": str(a),
        "right": str(b),
        "chain": [pretty(f.as_expr()) for f in chain],
        "minus": minus,
        "plus": plus,
        "variations_minus": v_left,
        "variations_plus": v_right,
        "result": v_left - v_right,
    }
