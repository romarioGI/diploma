"""Таблица знаков над Q[x] через изоляцию корней и проверку по Штурму."""
from functools import reduce

from sympy import Expr, Poly, Rational, Symbol, intervals

from .algebra import number_sign
from .sturm import _poly
from .syntax import pretty
from .table import labels


def _checked_intervals(polys: list[Poly]):
    """Проверить полноту, единственность, совпадения и кратности корней."""
    if all(p.is_ground for p in polys):
        return []
    roots = intervals(polys, strict=True)
    # F[i,m] бесквадратен, его корни имеют кратность ровно m в строке i.
    factors = {(i, m): f for i, p in enumerate(polys) for f, m in p.sqf_list()[1]}
    # Один подсчёт по Штурму на множитель, независимо от числа интервалов.
    remaining = {key: int(f.count_roots()) for key, f in factors.items()}
    previous = None
    for (a, b), orders in roots:
        if not (isinstance(a, Rational) and isinstance(b, Rational) and a <= b
                and (previous is None or previous < a)):
            raise ArithmeticError("Нарушена строгая разделённость изолирующих интервалов.")
        previous = b
        if not orders or any(type(i) is not int or type(m) is not int or (i, m) not in factors
                             for i, m in orders.items()):
            raise ArithmeticError("Не подтверждена принадлежность корня или его кратность.")
        # У разных строк в одном интервале могли оказаться разные корни.
        # Требуем корень общего делителя всех заявленных множителей.
        common = reduce(Poly.gcd, (factors[key] for key in orders.items()))
        found = common.eval(a) == 0 if a == b else common.eval(a) * common.eval(b) < 0
        if not found:
            raise ArithmeticError("Не подтверждён общий корень в изолирующем интервале.")
        for key in orders.items():
            remaining[key] -= 1

    # Для каждого множителя в каждом заявленном интервале есть хотя бы
    # один корень. Если число интервалов совпало с числом корней, то в
    # каждом ровно один корень, а вне их корней этого множителя нет.
    if any(remaining.values()):
        raise ArithmeticError("Число изолированных корней не совпало с подсчётом по Штурму.")
    return roots


class IsolationTable:
    """Числовой шаг RCF с точными рациональными границами."""

    def __init__(self, x: Symbol, conditions: dict[Expr, int], trace: bool):
        self.x, self.conditions, self.trace = x, conditions, trace
        self.signs: dict[Expr, list[int]] = {}
        self.roots: list[Expr] = []
        self.frames: list[dict] = []

    def build(self, polynomials, budget):
        inputs = list(dict.fromkeys(polynomials))
        polys = [_poly(p, self.x) for p in inputs]
        roots = _checked_intervals(polys)
        self.roots = [inputs[next(iter(orders))] for _, orders in roots]
        if self.trace:
            budget(len(polys) * (2 * len(roots) + 1))

        for i, (p, f) in enumerate(zip(inputs, polys)):
            sign = number_sign(f.LC())
            if not f.is_zero and f.degree() % 2:
                sign = -sign
            signs = [sign]
            for _, orders in roots:
                m = orders.get(i, 0)
                signs.append(0 if m else sign)
                if m % 2:
                    sign = -sign
                signs.append(sign)
            self.signs[p] = signs
        if self.trace:
            self.frames.append(self._frame(roots))
        return {p: (p, 0 if f.is_zero else 1) for p, f in zip(inputs, polys)}

    def _frame(self, roots):
        columns = labels(len(roots))
        points = columns[1::2]
        locations = [f"{point} = {a}" if a == b else f"{point} ∈ ({a}, {b})"
                     for point, ((a, b), _) in zip(points, roots)]
        note = ("Изоляция корней с проверкой по Штурму. "
                + (", ".join(locations) or "Вещественных границ нет")
                + ". Знак меняется только при нечётной кратности.")
        rows = []
        for i, (p, signs) in enumerate(self.signs.items()):
            info = [f"{point} (кратность {orders[i]})"
                    for point, (_, orders) in zip(points, roots) if i in orders]
            source = ", ".join(info) or ("Нет вещественных корней" if signs[0] else "Тождественный нуль")
            rows.append({"polynomial": pretty(p), "signs": signs, "source": source})
        return {"columns": columns, "note": note, "rows": rows}
