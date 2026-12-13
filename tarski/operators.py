"""Translate local polynomial operators on definable functions to coefficients.

For X = [0,1]^m, P : F(X) -> F(X) of degree at most d acts by
P(f)(x) = sum(a_i(x) f(x)^i, i=0..d).  All a_i belong to F(X).
An operator quantifier thus becomes a block of d+1 function quantifiers
in the same position. The solver works in coefficient coordinates. In
source output mode it reconstructs free coefficients from P(0), ..., P(d).

Use a prenex prefix with a period after each name. Calls to the declared
operators are unary, may be nested, and must occur inside observations.
"""
import argparse
from collections.abc import Mapping
from functools import lru_cache
import re

import sympy as sp

from . import functions
from .algebra import LimitExceeded
from .syntax import _NORMAL, Atom, Logic, parse_term, render


_BINDER = re.compile(r"(exists\b|forall\b|∃|∀)\s*([^\W\d_]\w*)\s*\.\s*")
_WORD = re.compile(r"\b[^\W\d_]\w*")
_MAX_TEXT = 32_000


def _normalize_tex(formula):
    # As in syntax._grammar, a TeX command ends before a non-ASCII letter.
    # Otherwise a word scan would hide Π_0 in \cdotΠ_0 or Π in \forallΠ.
    def replace(match):
        command = match[0]
        return f" {_NORMAL[command]} " if command in _NORMAL else command

    return re.sub(r"\\[a-zA-Z]+", replace, formula)


def coefficient_names(formula: str, degrees: Mapping[str, int], *,
                      integers: str = "") -> dict[str, tuple[str, ...]]:
    """Allocate distinct coefficient names without capturing an existing name."""
    if not isinstance(formula, str) or not isinstance(degrees, Mapping) or not degrees:
        raise ValueError("Укажите строку формулы и степени операторов.")
    if len(formula) > _MAX_TEXT:
        raise LimitExceeded("Слишком длинная формула с операторами.")
    integer_names = set(map(str, functions._integers(integers)))
    used = set(_WORD.findall(_normalize_tex(formula))) | integer_names | set(degrees)
    result = {}
    for name, degree in degrees.items():
        if (not isinstance(name, str) or not _WORD.fullmatch(name)
                or name in integer_names or functions._CALL.fullmatch(name + "(")
                or functions._MOD.fullmatch(name + "(") or not parse_term(name).is_Symbol):
            raise ValueError("Для оператора требуется отдельное имя.")
        if type(degree) is not int or not 0 <= degree <= 8:
            raise ValueError("Степень оператора должна быть целым числом от 0 до 8.")
        stem = name + "_"
        while True:
            names = tuple(stem + str(i) for i in range(degree + 1))
            if used.isdisjoint(names):
                break
            stem += "_"
        used.update(names)
        result[name] = names
    return result


def translate(formula: str, degrees: Mapping[str, int], *, integers: str = "") -> str:
    """Return a formula for the existing function solver, preserving binder order."""
    return _translate(formula, degrees, integers)[0]


def _translate(formula, degrees, integers):
    names = coefficient_names(formula, degrees, integers=integers)
    body = _normalize_tex(formula).strip()
    prefix, bound = [], set()
    while binder := _BINDER.match(body):
        kind, name = binder.groups()
        if name in bound:
            raise ValueError("Используйте разные имена связанных переменных.")
        bound.add(name)
        kind = {"∃": "exists", "∀": "forall"}.get(kind, kind)
        prefix.extend(f"{kind} {a}. " for a in names.get(name, (name,)))
        body = body[binder.end():]
    if not body or re.search(r"\b(?:forall|exists)\b|∀|∃", body):
        raise ValueError("Поместите кванторы в начало формулы, после каждого имени нужна точка.")

    calls = re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\s*\(")

    def apply(name, argument, depth=1):
        if depth > 8:
            raise LimitExceeded("Допускается до восьми вложенных вызовов операторов.")
        arg = functions._Problem._calls(argument, calls, lambda n, a: apply(n, a, depth+1))
        coefficients = names[name]
        # Bound expansion before duplicating a nested argument.
        if len(coefficients) * (len(arg) + len(coefficients[0]) + 10) > _MAX_TEXT:
            raise LimitExceeded("Слишком длинная формула при подстановке оператора.")
        parse_term(arg)
        # Even a constant operator must take a function, not a scalar.
        # Keep the argument until the base parser has recorded its variables.
        if len(coefficients) == 1:
            return f"{coefficients[0]} + 0*({arg})"
        terms = [coefficients[0], f"{coefficients[1]}*({arg})"]
        for i, a in enumerate(coefficients[2:], 2):
            terms.append(f"{a}*({arg})^{i}")
        return " + ".join(terms)

    def observation(name, argument):
        return f"{name}({functions._Problem._calls(argument, calls, apply)})"

    body = functions._Problem._calls(body, functions._CALL, observation)
    if set(_WORD.findall(body)).intersection(names):
        raise ValueError("Операторы применяются к одному аргументу внутри наблюдений.")
    translated = "".join(prefix) + body
    if len(translated) > _MAX_TEXT:
        raise LimitExceeded("Слишком длинная формула после подстановки операторов.")
    return translated, {name: cs for name, cs in names.items() if name not in bound}


@lru_cache(maxsize=9)
def _inverse_vandermonde(size):
    """Rows give coefficients in increasing order of degree, over the rationals."""
    return sp.ImmutableMatrix(size, size, lambda i, j: i**j).inv()


def _source_renderer(free):
    replacements = {}
    for name, coefficients in free.items():
        size = len(coefficients)
        # A probe is atomic in the output expression. Its spelling cannot be
        # a user variable, since parentheses are forbidden in identifiers.
        probes = sp.Matrix([sp.Symbol(f"{name}({i})") for i in range(size)])
        expressions = _inverse_vandermonde(size) * probes
        replacements.update(zip(map(sp.Symbol, coefficients), expressions))

    def restore(event):
        if isinstance(event, Atom):
            return Atom(event.poly.xreplace(replacements), event.op)
        if isinstance(event, Logic):
            return Logic(event.op, tuple(map(restore, event.args)))
        return event  # Boolean constant

    return lambda event: render(restore(event))


def calculate(formula: str, degrees: Mapping[str, int], *, dimension: int = 1,
              integers: str = "", trace: bool = True, output: str = "source") -> dict:
    """Return a functions.demonstration report, with the final answer in `result`.

    `formula` and intermediate steps are the coefficient calculation, so a
    reader can follow each quantified coefficient. The final source answer
    can be passed back with the same degrees, dimension and integers.
    Pass output="coefficients" to retain the auxiliary coordinates instead.
    """
    if output not in ("source", "coefficients"):
        raise ValueError("Формат ответа должен быть source или coefficients.")
    translated, free = _translate(formula, degrees, integers)
    renderer = _source_renderer(free) if output == "source" and free else render
    return functions._solve(translated, dimension, integers, trace, render_event=renderer)


def eliminate(formula: str, degrees: Mapping[str, int], *, dimension: int = 1,
              integers: str = "", demo: bool = False, output: str = "coefficients") -> str:
    """Eliminate a prenex prefix over operators, functions and scalars.

    For compatibility the default returns coordinates from coefficient_names().
    Use eliminate("forall f. every(P(f)=f)", {"P": 1}, output="source")
    to obtain a formula in P(0), P(1) with no auxiliary coefficient names.
    """
    data = calculate(formula, degrees, dimension=dimension, integers=integers,
                     trace=demo, output=output)
    if demo:
        print(functions.demonstration(data))
    return data["result"]


def main():
    parser = argparse.ArgumentParser(description="Элиминация для локальных операторов.")
    parser.add_argument("formula", help="формула с префиксом кванторов")
    parser.add_argument("--operator", action="append", required=True, metavar="P=D",
                        help="граница степени, по одному объявлению для каждого оператора")
    parser.add_argument("--output", choices=("source", "coefficients"), default="source",
                        help="ответ через значения операторов или их коэффициенты")
    parser.add_argument("--integers", default="", help="имена целых переменных через запятую")
    parser.add_argument("--dimension", type=int, default=1)
    parser.add_argument("--demo", action="store_true", help="показать исключение коэффициентов")
    args = parser.parse_args()
    try:
        degrees = {}
        for spec in args.operator:
            name, _, degree = spec.partition("=")
            if name in degrees or not degree.isdecimal():
                parser.error("Для каждого оператора укажите одну границу степени, например P=1.")
            degrees[name] = int(degree)
        data = calculate(args.formula, degrees, dimension=args.dimension, integers=args.integers,
                         trace=args.demo, output=args.output)
        print(functions.demonstration(data) if args.demo else data["result"])
    except (ValueError, ArithmeticError, RecursionError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
