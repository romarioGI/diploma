"""Identify a member of two polynomial families by exactly d+1 oracle calls."""
import argparse

import sympy as sp

from tarski.syntax import parse_term, pretty


T = sp.Symbol("t")
EXAMPLE = "t^4-10*t^3+35*t^2"


def _dimension(d):
    if type(d) is not int or not 1 <= d <= 8:
        raise ValueError("Размерность семейства должна быть целым числом от 1 до 8.")


def identify(d, probe):
    """Assume the promise h=p or h=t^(2d)+t^d*q, with deg(p), deg(q)<d."""
    _dimension(d)
    samples = []
    for i in range(1, d+1):
        y = sp.Rational(probe(i))
        samples.append((i, y, (y-i**(2*d))/i**d))
    p = sp.Poly(sp.interpolate([(i, y) for i, y, _ in samples], T), T)
    q = sp.interpolate([(i, z) for i, _, z in samples], T)
    h = sp.Poly(T**(2*d) + T**d*q, T)
    comparisons = []
    for i in range(d+1, 2*d+2):
        a, b = p(i), h(i)
        comparisons.append((i, str(a), str(b)))
        if a != b:
            # Previously skipped arguments were used only to compare predictions.
            answer = sp.Rational(probe(i))
            if answer not in (a, b):
                raise ValueError("Ответ не совпал ни с одним из двух прогнозов.")
            family = int(answer == b)
            return dict(mode="probes", dimension=d, samples=[(i, str(y), str(z)) for i, y, z in samples],
                        p=pretty(p.as_expr()), q=pretty(q), h=pretty(h.as_expr()),
                        comparisons=comparisons, answer=str(answer), family=family,
                        result=pretty((p, h)[family].as_expr()))
    raise ArithmeticError("Разные многочлены совпали более чем в 2d точках.")


def calculate(dimension, polynomial):
    """Validate the promise separately. Identification only receives a callable."""
    _dimension(dimension)
    term = parse_term(polynomial)
    if term.free_symbols - {T}:
        raise ValueError("Допустима только переменная t.")
    h = sp.Poly(term, T, domain=sp.QQ)
    if h.degree() >= dimension and not (
            h.degree() == 2*dimension and h.LC() == 1
            and all(h.nth(j) == 0 for j in range(dimension))):
        raise ValueError("Многочлен не принадлежит ни одному из двух семейств.")
    return identify(dimension, h)


def demonstration(data):
    d = data["dimension"]
    lines = [f"h(t) = p(t) или t^{2*d} + t^{d} q(t), обе степени p и q меньше {d}.",
             "t\th(t)\t(h(t) − t^(2d)) / t^d"]
    lines.extend("\t".join(map(str, row)) for row in data["samples"])
    lines.extend([f"p(t) = {data['p']}", f"q(t) = {data['q']}",
                  f"h₀(t) = {data['p']}", f"h₁(t) = {data['h']}", "t\th₀(t)\th₁(t)\tЗапрос"])
    for i, a, b in data["comparisons"]:
        lines.append(f"{i}\t{a}\t{b}\t" + ("пропуск" if a == b else data["answer"]))
    lines.append(f"Восстановлен h(t) = {data['result']}. Проб — {d+1}.")
    return "\n".join(lines)


def report():
    return dict(title="Адаптивная идентификация многочлена", chapter="Глава 10",
                question="Как восстановить неизвестный многочлен из двух семейств, "
                         "если следующий аргумент можно выбирать по предыдущим ответам?",
                data=calculate(2, EXAMPLE))


def main():
    parser = argparse.ArgumentParser(description="Адаптивная идентификация многочлена.")
    parser.add_argument("--dimension", type=int, default=2, help="число коэффициентов в p или q")
    parser.add_argument("--polynomial", default=EXAMPLE, help="неизвестный многочлен от t")
    args = parser.parse_args()
    try:
        print(demonstration(calculate(args.dimension, args.polynomial)))
    except (ValueError, ArithmeticError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
