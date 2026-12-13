"""Verify the four intersections of two quadratic Nash graphs, then add a fifth node."""

from sympy import Matrix, Poly, Rational, chebyshevt, cos, pi, resultant, simplify, sqrt, symbols


def main():
    t, y = symbols("t y", real=True)
    f = chebyshevt(2, t)
    h = y + Rational(1, 10) * chebyshevt(2, y)
    g = (sqrt(7 + 40*t**2) - 5) / 2
    if simplify(h.subs(y, g) - f) != 0:
        raise ArithmeticError("Ветвь g не удовлетворяет уравнению.")

    p = Poly(10 * resultant(y - f, h - f, y), t)
    if p != Poly(chebyshevt(4, t), t) or p.count_roots(-1, 1) != 4:
        raise ArithmeticError("Не подтверждены четыре корня T₄.")
    print("10 Res =", p.as_expr())

    rows = []
    for k in range(4):
        r = cos((2*k + 1) * pi / 8)
        u = f.subs(t, r)
        if p.eval(r) != 0 or simplify(g.subs(t, r) - u) != 0:
            raise ArithmeticError(f"Нет совпадения в узле {r}.")
        rows.append([1, r, u, r**2, r*u, u**2])
        print(f"t = {r.evalf(7)}, f(t) = g(t) = {u}")

    # Append (1, f(1)). The columns are 1, t, y, t², ty, y².
    ranks = Matrix(rows).rank(), Matrix(rows + [[1]*6]).rank()
    if ranks != (4, 5) or f.subs(t, 1) != 1 or not g.subs(t, 1) < 1:
        raise ArithmeticError("Проверка пятого узла не прошла.")
    print(f"f(1) = 1, g(1) = {g.subs(t, 1).evalf(7)}")
    print("Ранги матриц для четырёх и пяти узлов", *ranks)


if __name__ == "__main__":
    main()
