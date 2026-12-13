"""Minimum degree of a local operator with prescribed responses at t=1,...,k.

A row is the part of the cube on which the signs of P(1),...,P(k)
give a particular bit string, with 1 for positive and 0 for nonpositive.
The partition lemma for definable sets realizes the table. The program does
not construct coordinates for those parts.
"""
import argparse
from dataclasses import dataclass
from fractions import Fraction
from itertools import product


@dataclass(frozen=True)
class Region:
    bits: str
    volume: Fraction
    chi: int
    polynomial: str


@dataclass(frozen=True)
class Solution:
    degree: int
    regions: tuple[Region, ...]


def _polynomial(bits):
    # At t=1 every factor is positive. Each changes sign just once,
    # between i and i+1. A bit 0 can always be realized strictly.
    factors = [f"({2*i+1}-2*t)" for i in range(1, len(bits)) if bits[i-1] != bits[i]]
    return ("" if bits[0] == "1" else "-") + ("*".join(factors) or "1")


def _trial(volumes, chi, dimension, degree):
    import z3

    solver = z3.Solver()
    solver.set(timeout=5000)
    rows = []
    for bits in map("".join, product("01", repeat=len(volumes))):
        if sum(a != b for a, b in zip(bits, bits[1:])) > degree:
            continue
        w, c = z3.Real("w" + bits), z3.Int("c" + bits)
        rows.append((bits, w, c))
        solver.add(w >= 0)
        if dimension == 1:
            solver.add(z3.Implies(w == 0, c >= 0))

    def totals(group, volume, characteristic):
        solver.add(z3.Sum([w for _, w, _ in group]) == z3.RealVal(str(volume)),
                   z3.Sum([c for _, _, c in group]) == characteristic)

    totals(rows, 1, 1)
    for i, (u, q) in enumerate(zip(volumes, chi)):
        totals([r for r in rows if r[0][i] == "1"], u, q)
    status = solver.check()
    if status == z3.unsat:
        return None
    if status != z3.sat:
        raise ArithmeticError(f"Степень {degree} не проверена. Z3: {solver.reason_unknown()}")
    model = solver.model()
    witness = []
    for bits, w, c in rows:
        weight, value = model.eval(w).as_fraction(), model.eval(c).as_long()
        if weight or value:  # Zero in both coordinates may always be the empty part.
            witness.append(Region(bits, weight, value, _polynomial(bits)))
    return Solution(degree, tuple(witness))


def _input(volumes, chi, dimension):
    if type(dimension) is not int or dimension < 1:
        raise ValueError("Размерность куба должна быть целым положительным числом.")
    if (isinstance(volumes, (str, bytes)) or isinstance(chi, (str, bytes))
            or not 1 <= len(volumes) == len(chi)):
        raise ValueError("Нужны два непустых списка одинаковой длины.")
    if any(type(x) not in (str, int, Fraction) for x in volumes):
        raise ValueError("Для объёмов используйте точные рациональные числа.")
    if any(type(q) is not int for q in chi):
        raise ValueError("Характеристики Эйлера должны быть целыми числами.")
    try:
        return tuple(Fraction(x) for x in volumes)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("Нужны рациональные объёмы, например 3/4.") from exc


def _criterion(volumes, chi, dimension):
    """Scan once. For the interval use the ordered group Q × Z, unit (1,1).

    In higher dimensions only the first coordinate matters once degree
    one is available. The constant word case must still have constant chi.
    """
    unit = int(dimension == 1)
    points = [(u, unit*q) for u, q in zip(volumes, chi)]
    start, initial = points[0]
    valid = all((0, 0) <= p <= (1, unit) for p in points)
    up = down = up_chi = down_chi = 0
    for (x, a), (y, b) in zip(points, points[1:]):
        if (x, a) < (y, b):
            up += y - x
            up_chi += b - a
        else:
            down += x - y
            down_chi += a - b

    def allowed(degree):
        if not valid or (degree == 0 and any(q != chi[0] for q in chi)):
            return False
        r, odd = divmod(degree, 2)
        if odd:
            return ((start + up, initial + up_chi) <= (r + 1, (r + 1)*unit)
                    and (down, down_chi) <= (r + start, r*unit + initial))
        return max((up, up_chi), (down, down_chi)) <= (r, r*unit)

    return allowed


def feasible(volumes, chi, degree, dimension=1) -> bool:
    """Check a degree bound by total upward and downward variation."""
    if type(degree) is not int or degree < 0:
        raise ValueError("Требуется неотрицательная целая степень.")
    return _criterion(_input(volumes, chi, dimension), chi, dimension)(degree)


def minimum_degree(volumes, chi, dimension=1) -> int | None:
    """Find the minimum in O(k) exact arithmetic operations, without Z3."""
    volumes = _input(volumes, chi, dimension)
    allowed = _criterion(volumes, chi, dimension)
    return next((d for d in range(len(volumes)) if allowed(d)), None)


def solve(volumes, chi, dimension=1) -> Solution | None:
    """Compute a certificate and check every attempted degree independently."""
    volumes = _input(volumes, chi, dimension)
    if len(volumes) > 8:
        raise ValueError("Для таблицы допустимо до 8 отсчётов. Используйте --fast.")
    allowed = _criterion(volumes, chi, dimension)
    # All words are available at k-1. Greater degrees add no new responses.
    for degree in range(len(volumes)):
        result = _trial(volumes, chi, dimension, degree)
        if allowed(degree) != (result is not None):
            raise ArithmeticError(f"Степень {degree}. Критерий и таблица дали разные ответы.")
        if result is not None:
            return result
    return None


def main():
    parser = argparse.ArgumentParser(description="Минимальная степень локального оператора.")
    parser.add_argument("--dimension", type=int, default=1, help="размерность единичного куба")
    parser.add_argument("--volumes", nargs="+", required=True, help="меры множеств P(i)>0")
    parser.add_argument("--chi", nargs="+", type=int, required=True, help="характеристики Эйлера")
    parser.add_argument("--fast", action="store_true", help="применить только критерий, без таблицы")
    args = parser.parse_args()
    try:
        if args.fast:
            result = None
            degree = minimum_degree(args.volumes, args.chi, args.dimension)
        else:
            result = solve(args.volumes, args.chi, args.dimension)
            degree = result.degree if result is not None else None
    except (ArithmeticError, ValueError) as exc:
        parser.error(str(exc))
    if degree is None:
        print("Нет решения ни при какой степени.")
        return
    print(f"Минимальная степень — {degree}.")
    if result is None:
        return
    print("Единица в позиции i означает P(i) > 0. Нумерация с 1.")
    print("Набор\tМера\tχ\tМногочлен")
    for row in result.regions:
        print(row.bits, row.volume, row.chi, row.polynomial, sep="\t")


if __name__ == "__main__":
    main()
