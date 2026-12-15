"""Элиминация для {0,h} над R в языке упорядоченных колец без деления.

Запуск из корня проекта: python -m research.probe_decision
Лист дерева — целое число или многочлен, например {(0, 0): 1, (1,): -1}
задаёт x₀²−x₁. У внутреннего узла вид ("min", h₁, ..., hₖ) или ("max", ...).
"""

from dataclasses import dataclass
from itertools import product
from math import prod
from typing import Literal

import z3

Polynomial = dict[tuple[int, ...], int]
Expr = int | Polynomial | tuple


@dataclass(frozen=True)
class Result:
    status: Literal["YES", "NO", "UNKNOWN"]
    reason: str
    witness: tuple[int, ...] | None = None


def _degree(m: int, h: Expr) -> int:
    """Проверить всё дерево и найти максимальную степень листа."""
    if type(h) is int:
        return 0
    if type(h) is dict:
        degree = 0
        for indices, c in h.items():
            if type(c) is not int:
                raise TypeError("Коэффициент должен иметь тип int")
            if (type(indices) is not tuple or len(indices) > 2
                    or any(type(i) is not int or not 0 <= i < m for i in indices)
                    or indices != tuple(sorted(indices))):
                raise ValueError(f"Недопустимый одночлен {indices!r}")
            if c:
                degree = max(degree, len(indices))
        return degree
    if (type(h) is tuple and len(h) >= 2 and type(h[0]) is str
            and h[0] in ("min", "max")):
        return max(_degree(m, arg) for arg in h[1:])
    raise TypeError("Ожидается int, многочлен или непустой узел min/max")


def _value(h, x, *, symbolic=False):
    """Точное вычисление над целыми или построение терма Z3."""
    if type(h) is int:
        return h
    if type(h) is dict:
        return sum(c * prod(x[i] for i in indices) for indices, c in h.items() if c)
    args = [_value(arg, x, symbolic=symbolic) for arg in h[1:]]
    if not symbolic:
        return min(args) if h[0] == "min" else max(args)
    result = args[0]
    for arg in args[1:]:
        take = arg <= result if h[0] == "min" else arg >= result
        if type(take) is bool:
            result = arg if take else result
        else:
            result = z3.If(take, arg, result)
    return result


def decide(m: int, h: Expr, *, bound: int = 4) -> Result:
    """Искать различающую пробу. Ограничение относится только к степени 2."""
    if type(m) is not int or m < 1:
        raise ValueError("Размерность должна быть положительным целым числом")
    if type(bound) is not int or bound < 0:
        raise ValueError("Радиус должен быть неотрицательным целым числом")
    degree = _degree(m, h)
    real = z3.SolverFor("QF_NRA" if degree == 2 else "QF_LRA")
    real.add(_value(h, [z3.Real(f"x{i}") for i in range(m)], symbolic=True) != 0)
    nonzero = real.check()
    if nonzero == z3.unsat:
        return Result("YES", "h ≡ 0")

    if degree == 2:
        axis = sorted(range(-bound, bound + 1), key=abs)
        for point in product(axis, repeat=m):
            if _value(h, point) != 0:
                return Result("YES", "целая проба", point)
        return Result("UNKNOWN", f"проба не найдена при |xᵢ| ≤ {bound}")

    variables = [z3.Int(f"a{i}") for i in range(m)]
    integers = z3.SolverFor("QF_LIA")
    integers.add(_value(h, variables, symbolic=True) != 0)
    answer = integers.check()
    if answer == z3.sat:
        model = integers.model()
        point = tuple(model.eval(v, model_completion=True).as_long() for v in variables)
        if _value(h, point) == 0:
            raise ArithmeticError("Модель Z3 не прошла проверку")
        return Result("YES", "целая проба", point)
    if nonzero == z3.sat and answer == z3.unsat:
        return Result("NO", "h ≢ 0, но h = 0 на всей целой решётке")
    return Result("UNKNOWN", "неопределённый ответ Z3")


def from_residuals(m: int, *residuals: Polynomial) -> Expr:
    """Построить h(x,t) для системы q₁(x) = ... = qₖ(x) = 0 в m переменных."""
    if type(m) is not int or m < 1 or not residuals:
        raise ValueError("Нужна непустая система в положительной размерности")
    parts = []
    for q in residuals:
        if type(q) is not dict:
            raise TypeError("Невязка должна быть многочленом")
        _degree(m, q)  # До арифметики, в том числе до умножения bool на ±1.
        for sign in (-1, 1):
            p = {indices: sign * c for indices, c in q.items()}
            p[()] = 1 + p.get((), 0)
            parts.append(p)
    # Дополнительный аргумент t = x_m. При t = 1/2 функция равна 1.
    tent = ("min", {(m,): 2}, {(): 2, (m,): -2})
    return ("max", 0, ("min", *parts), tent)


def main():
    square = {(0, 0): 1, (1,): -1}
    between = ("max", 0, ("min", {(0,): 2}, {(): 2, (0,): -2}))
    at_one = ("max", 0, ("min", {(): -1, (0,): 2}, {(): 3, (0,): -2}))
    cases = [
        ("max(0, 1−|2x−1|)", 1, between),
        ("max(0, 1−|2x−2|)", 1, at_one),
        ("max(0, −x²)", 1, ("max", 0, {(0, 0): -1})),
        ("x² = y, y = 4", 3, from_residuals(2, square, {(1,): 1, (): -4})),
        ("x² = y, y = 2", 3, from_residuals(2, square, {(1,): 1, (): -2})),
    ]
    for name, m, h in cases:
        result = decide(m, h)
        witness = "" if result.witness is None else f" {result.witness}"
        print(f"{name:<21} {result.status:<8} {result.reason}{witness}")


if __name__ == "__main__":
    main()
