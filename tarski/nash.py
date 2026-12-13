"""Reconstruct a global real analytic graph of total degree at most two."""

import re
import sys
from collections.abc import Iterable, Mapping, Set
from fractions import Fraction
from numbers import Rational as RationalNumber

from sympy import Expr, Matrix, Rational, Symbol, sqrt

t = Symbol("t", real=True)
y = Symbol("y", real=True)


class NoNashBranch(ValueError):
    """Valid samples that cannot lie on a single graph in N₂."""


def _validate(samples):
    if not isinstance(samples, Iterable) or isinstance(samples, (Mapping, str, bytes)):
        raise ValueError("Ожидается последовательность пар (узел, значение).")
    points = {}
    for pair in samples:
        if isinstance(pair, (Mapping, Set, str, bytes)):
            raise ValueError("Нужна упорядоченная пара (узел, значение).")
        try:
            r, u = pair
        except (TypeError, ValueError):
            raise ValueError("Нужна пара (узел, значение).") from None
        if any(isinstance(v, bool) or not isinstance(v, RationalNumber) for v in (r, u)):
            raise ValueError("Узлы и значения должны быть точными рациональными числами.")
        r = Rational(r)
        if r in points:
            raise ValueError(f"Узел {r} повторяется.")
        points[r] = Rational(u)
    if len(points) < 5:
        raise ValueError("Нужно не менее пяти различных узлов.")
    return points.items()


def _positive_discriminant(delta, equation):
    """Check strict positivity on the whole line, including between samples."""
    a, b, c = (delta.coeff(t, i) for i in (2, 1, 0))
    if a < 0 or (a == 0 and b != 0):
        raise NoNashBranch(f"{equation} Дискриминант {delta} не ограничен снизу.")
    vertex = -b / (2*a) if a else 0
    minimum = delta.subs(t, vertex)
    if minimum < 0:
        raise NoNashBranch(f"{equation} При t = {vertex} дискриминант равен {minimum} < 0.")
    if minimum == 0:
        raise NoNashBranch(
            f"{equation} Дискриминант {delta} — квадрат линейной функции. "
            "Аналитическая ветвь должна быть прямой, общей прямой нет."
        )


def reconstruct_nash(samples: Iterable[tuple[RationalNumber, RationalNumber]]) -> Expr:
    """Return f(t) in N₂ through all samples, with t the real symbol of this module.

    Raise NoNashBranch if no global branch exists. Malformed input, duplicate
    nodes and fewer than five nodes raise an ordinary ValueError instead.
    """
    points = _validate(samples)
    matrix = Matrix([[1, r, u, r*r, r*u, u*u] for r, u in points])
    line = matrix[:, :3].nullspace()
    if line:
        c, b, a = line[0]
        return -(c + b*t) / a

    # Five distinct nodes force every quadratic relation to be a multiple
    # of the minimal equation, which now has degree exactly two.
    basis = matrix.nullspace()
    if not basis:
        raise NoNashBranch("Ранг матрицы равен 6. Ненулевого уравнения степени до двух нет.")
    if len(basis) != 1:
        raise NoNashBranch(
            f"Ранг матрицы равен {6 - len(basis)}. Общей прямой нет, "
            "а для неприводимой кривой второй степени ранг должен быть 5."
        )
    c0, c1, b0, c2, b1, a = basis[0]
    b = b0 + b1*t
    c = c0 + c1*t + c2*t**2
    equation = f"Точки задают уравнение {a*y**2 + b*y + c} = 0."
    if not a:
        # A nonzero polynomial in t alone cannot vanish at all five nodes.
        if not b1:
            return -c / b0
        pole = -b0 / b1
        if c.subs(t, pole) == 0:
            raise NoNashBranch(f"{equation} После сокращения остаётся прямая, общей прямой нет.")
        raise NoNashBranch(f"{equation} У функции -C/B полюс при t = {pole}.")

    delta = (b**2 - 4*a*c).expand()
    _positive_discriminant(delta, equation)
    # The sign of 2a f(t) + b(t) cannot change on the connected real line.
    r0, u0 = next(iter(points))
    sign = 1 if 2*a*u0 + b0 + b1*r0 > 0 else -1
    for r, u in points:
        if sign * (2*a*u + b0 + b1*r) < 0:
            raise NoNashBranch(
                f"{equation} При t = {r0} и t = {r} нужны разные знаки корня, "
                f"хотя дискриминант {delta} всюду положителен."
            )
    return (-b/2 + sign*sqrt(delta/4)) / a


def _parse(text):
    for token in text.split():
        parts = token.split(",")
        if len(parts) != 2 or not all(re.fullmatch(r"[+-]?[0-9]+(?:/[0-9]+)?", v)
                                      for v in parts):
            raise ValueError(f"Неверная пара {token!r}. Запишите её в виде -3/4,5/4.")
        try:
            yield Fraction(parts[0]), Fraction(parts[1])
        except ZeroDivisionError:
            raise ValueError(f"Нулевой знаменатель в паре {token!r}.") from None


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        print("python -m tarski.nash -2,13 -1,7 1,7 2,13 0,3\n"
              "Укажите хотя бы пять пар узел,значение через пробел или через stdin.\n"
              "Числа целые или p/q. Все узлы должны быть различны.")
        return 0
    text = " ".join(args) if args else sys.stdin.read()
    try:
        function = reconstruct_nash(_parse(text))
    except NoNashBranch as error:
        print(f"Нет аналитической ветви в N₂. {error}")
        return 1
    except ValueError as error:
        print(f"Ошибка ввода. {error}", file=sys.stderr)
        return 2
    print(f"f(t) = {function}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
