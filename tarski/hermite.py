"""Exact Hermite trace forms and independent checks of Sturm–Tarski queries."""
from sympy import Matrix, Symbol, eye, oo, zeros

from .algebra import LimitExceeded, number_sign
from .sturm import _endpoint, _poly, _variations, explain_sturm
from .syntax import pretty


def explain_hermite(p, q, x: Symbol) -> dict:
    """Trace form of q in Q[x]/rad(p), in the basis 1, x, ..., x^(d-1)."""
    if not isinstance(x, Symbol):
        raise ValueError("Переменная должна быть символом SymPy.")
    first, weight = _poly(p, x), _poly(q, x)
    if first.is_zero:
        raise ValueError("Нулевой p не задаёт конечное множество корней.")
    f = first.sqf_part().monic()
    d = f.degree()
    if d > 32:
        raise LimitExceeded("Для сравнения по Эрмиту степень бесквадратной части должна быть ≤ 32.")
    h = zeros(d)
    if d:
        c = Matrix.companion(f)
        ident = eye(d)
        # Horner evaluation of q(C); reduce before building matrix powers.
        for coefficient in weight.rem(f).all_coeffs():
            h = h * c + coefficient * ident
        traces = []
        for _ in range(2 * d - 1):
            traces.append(h.trace())
            h = h * c
        h = Matrix(d, d, lambda i, j: traces[i + j])
    # A symmetric rational matrix has real spectrum. Descartes' rule is
    # exact for a real-rooted polynomial. Zeros contribute to neither count.
    coefficients = h.charpoly().all_coeffs()
    positive, negative = (
        _variations([number_sign(a) * sign**i for i, a in enumerate(coefficients) if a])
        for sign in (1, -1)
    )
    return {"p": pretty(first.as_expr()), "q": pretty(weight.as_expr()),
            "squarefree": pretty(f.as_expr()), "matrix": [list(map(str, row)) for row in h.tolist()],
            "characteristic": list(map(str, coefficients)),
            "positive": positive, "negative": negative, "nullity": d - positive - negative,
            "result": positive - negative}


def compare_queries(p, q, x: Symbol, *, left=None, right=None) -> dict:
    """Check all three queries and recover root counts by sign of q."""
    primary = explain_sturm(p, q, x, left=left, right=right)
    a, b = _endpoint(left, -oo), _endpoint(right, oo)
    w = (x - a if a != -oo else 1) * (b - x if b != oo else 1)
    weights = [1] if a == -oo and b == oo else [w, w**2]
    queries = []
    for label, weight in (("1", 1), ("q", q), ("q²", q**2)):
        sturm = primary if label == "q" else explain_sturm(p, weight, x, left=left, right=right)
        # 1_(a,b) = (sgn(w) + sgn(w)^2) / 2, including both endpoints.
        forms = [explain_hermite(p, weight * factor, x) for factor in weights]
        total = sum(form["result"] for form in forms)
        if total != len(forms) * sturm["result"]:
            raise ArithmeticError("Результаты запросов Штурма и Эрмита расходятся.")
        queries.append({"label": label, "sturm": sturm, "forms": forms,
                        "hermite": total // len(forms)})
    n, s, t = (item["hermite"] for item in queries)
    if n < t or abs(s) > t or (t - s) % 2:
        raise ArithmeticError("Некорректное распределение знаков.")
    return {**primary, "queries": queries, "window": pretty(w) if len(weights) > 1 else None,
            "counts": {"negative": (t - s) // 2, "zero": n - t, "positive": (t + s) // 2}}
