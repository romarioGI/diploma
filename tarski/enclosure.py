"""Conditional elimination through the certified image of a continuous generator."""
from numbers import Rational as RationalNumber

from sympy import Rational, Symbol, expand

from .engine import solve
from .syntax import Atom, Formula, Logic, Quantifier, parse, parse_term, pretty, render

_X = Symbol("x")


def _free_symbols(node: Formula) -> set[Symbol]:
    if isinstance(node, Atom):
        return node.poly.free_symbols
    if isinstance(node, Logic):
        return set().union(*map(_free_symbols, node.args))
    if isinstance(node, Quantifier):
        return _free_symbols(node.body) - {node.variable}
    return set()


def _radius(value) -> Rational:
    if isinstance(value, str):
        value = parse_term(value)
    if isinstance(value, bool) or not isinstance(value, RationalNumber) or value < 0:
        raise ValueError("Для error требуется точное неотрицательное рациональное число.")
    return Rational(value)


def _unit_interval(kind: str, symbol: Symbol, body: Formula) -> Quantifier:
    domain = Logic("and", (Atom(symbol, ">="), Atom(symbol - 1, "<=")))
    return Quantifier(kind, symbol, Logic("and" if kind == "exists" else "->", (domain, body)))


def solve_image(formula: str, *, variable: str = "u", polynomial: str, error,
                quantifier: str = "exists", trace: bool = True) -> dict:
    """Eliminate Q x in [0,1] . formula(u=f(x)) for f(x)=x+x(1-x)h(x).

    The caller must establish continuity of h and |h(x)-P(x)| <= error on
    [0,1]. These are external hypotheses, not conclusions of this routine.
    No series truncation replaces h in the formula. We prove that both
    polynomial bounds enclose f in [0,1]. The endpoints and continuity
    then imply surjectivity. Multiplicities of preimages are not preserved.

    Only the free occurrences of the image variable are quantified.
    Use another name for any free parameter distinct from the source x.
    """
    if quantifier not in ("exists", "forall"):
        raise ValueError("Выберите квантор exists или forall.")
    u = parse_term(variable)
    if not isinstance(u, Symbol) or str(u) != variable.strip():
        raise ValueError("Для variable нужно одно имя переменной образа.")
    body = parse(formula)
    free = _free_symbols(body)
    if _X != u and _X in free:
        raise ValueError("Свободный x допустим только через переменную образа.")
    p = parse_term(polynomial)
    if p.free_symbols - {_X}:
        raise ValueError("Для polynomial требуется многочлен от x с рациональными коэффициентами.")
    e = _radius(error)

    # x(1-x) is nonnegative on [0,1]. The two checks therefore suffice for
    # every continuous h in the stated enclosure, including nonmonotone ones.
    factor = _X * (1 - _X)
    bounds = {
        "lower": Atom(expand(_X + factor * (p - e)), ">="),
        "upper": Atom(expand(_X + factor * (p + e) - 1), "<="),
    }
    checks = {}
    for key, bound in bounds.items():
        check = render(_unit_interval("forall", _X, bound))
        checks[key] = solve(check, method="isolate", trace=trace)
        if checks[key]["result"] != "true":
            side = "нижняя" if key == "lower" else "верхняя"
            raise ValueError(f"Сертификат недостаточен. Не подтверждена {side} граница образа.")

    # The source x occurs only in the two closed checks. Wrapping the parsed
    # body leaves nested binders intact, even if they reuse the name u.
    query = render(_unit_interval(quantifier, u, body))
    answer = solve(query, trace=trace)
    assumptions = ["h непрерывна на [0,1]", "|h(x) − P(x)| ≤ E на всём отрезке [0,1]"]
    answer["certificate"] = {
        "conditional": True, "assumptions": assumptions,
        "polynomial": pretty(p), "error": str(e), "variable": str(u),
        "quantifier": quantifier, "body": formula, "checks": checks,
    }
    if trace:
        answer["notes"].insert(0, "Внешние предпосылки — " + " и ".join(assumptions) + ". "
                               "Обе полиномиальные границы проверены. "
                               f"{u} = f(x) = x + x(1−x)h(x) пробегает весь отрезок [0,1]. "
                               "Подсчёт относится к значениям образа, а не к их прообразам.")
    return answer
