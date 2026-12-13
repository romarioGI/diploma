"""Translate local polynomial operators on definable functions to coefficients.

For X = [0,1]^m, P : F(X) -> F(X) of degree at most d acts by
P(f)(x) = sum(a_i(x) f(x)^i, i=0..d).  All a_i belong to F(X).
An operator quantifier thus becomes a block of d+1 function quantifiers
in the same position. Free operators are represented by free coefficients.

Use a prenex prefix with a period after each name. Calls to the declared
operators are unary, may be nested, and must occur inside observations.
"""
from collections.abc import Mapping
import re

from . import functions
from .algebra import LimitExceeded
from .syntax import _NORMAL, parse_term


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
    return translated


def eliminate(formula: str, degrees: Mapping[str, int], *, dimension: int = 1,
              integers: str = "", demo: bool = False) -> str:
    """Eliminate operator, function, real and optionally integer quantifiers."""
    translated = translate(formula, degrees, integers=integers)
    return functions.eliminate(translated, dimension=dimension, integers=integers, demo=demo)
