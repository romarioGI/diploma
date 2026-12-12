"""Generate a standalone gallery from the actual solver, with no external assets."""
from pathlib import Path

from sympy import Symbol

from tarski import solve, explain_sturm
from tarski.web import html

EXAMPLES = (
    ("Параметр", "∃x (x^2 = a ∧ x > 1)"),
    ("Штурм и Тарский", "∃x (x^2 = 2 ∧ x > 1)"),
    ("Интервал", "∃x (x^2 < 2 ∧ x > 1)"),
    ("Общий корень", "∃x ((x^2 - 2)^2 = 0 ∧ x^3 - 2*x ≠ 0)"),
    ("Падение степени", "∃x (a*x^2 + b*x + c = 0)"),
    ("Два квантора", "∀y ∃x (x^2 = y^2 + a)"),
    ("Пример из диплома", "∀x (y < 0 → x^2 > y)"),
)


def gallery():
    items = [dict(label=label, **solve(formula)) for label, formula in EXAMPLES]
    x = Symbol("x")
    items[1]["queries"] = [explain_sturm(x**2 - 2, (x - 1)**j, x) for j in (0, 1, 2)]
    return html({"gallery": items})


if __name__ == "__main__":
    Path(__file__).with_name("tarski.html").write_text(gallery(), encoding="utf-8")
