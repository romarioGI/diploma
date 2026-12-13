"""Parse first-order formulae over Q[X] without executing input as Python.

Quantifiers bind up to the end of the enclosing expression. Precedence,
from weak to strong: <->, ->, or, and, not, comparisons, +/-, */, unary
sign, ^. Implication and exponentiation associate to the right.

This is an educational parser. To catch accidental expansion bombs before
computing a power/product, we bound its degree and exponent by 4096, the
number of candidate monomials by 100000 and a conservative estimate of
coefficient size by 12000 bits. These checks are not a process sandbox.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from math import comb
from typing import TypeAlias

import pyparsing as pp
import sympy as sp


@dataclass(frozen=True)
class Atom:
    poly: sp.Expr  # left - right, compared with zero
    op: str


@dataclass(frozen=True)
class Logic:
    op: str
    args: tuple[Formula, ...]


@dataclass(frozen=True)
class Quantifier:
    kind: str
    variable: sp.Symbol
    body: Formula


Formula: TypeAlias = bool | Atom | Logic | Quantifier

_COMPARISONS = ("=", "!=", "<", ">", "<=", ">=")
_PRECEDENCE = {
    "<->": 1, "->": 2, "or": 3, "and": 4,
    **{op: 6 for op in _COMPARISONS},
    "+": 7, "-": 7, "*": 8, "/": 8, "^": 10,
}
_NOT, _UNARY = 5, 9
_ALIASES = {
    "exists": ("∃", r"\exists"),
    "forall": ("∀", r"\forall"),
    "true": ("⊤", "True", r"\true", r"\top"),
    "false": ("⊥", "False", r"\false", r"\bot"),
    "not": ("¬", "!", r"\lnot", r"\neg"),
    "and": ("∧", "&", "&&", r"\land", r"\wedge"),
    "or": ("∨", "|", "||", r"\lor", r"\vee"),
    "->": ("→", "⇒", "=>", r"\to", r"\rightarrow", r"\implies"),
    "<->": ("↔", "⇔", "<=>", r"\leftrightarrow", r"\iff"),
    "=": ("==",),
    "!=": ("≠", r"\ne", r"\neq"),
    "<=": ("≤", r"\le", r"\leq"),
    ">=": ("≥", r"\ge", r"\geq"),
    "-": ("−",),
    "*": ("·", "×", r"\cdot", r"\times"),
    "/": (r"\over",),
    "^": ("**",),
}
_NORMAL = {alias: key for key, aliases in _ALIASES.items() for alias in aliases}


def _variable(word: str) -> bool:
    return (word.isidentifier() and word[0].isalpha()
            and word not in _ALIASES and word not in _PRECEDENCE)


@dataclass(frozen=True)
class _Term:
    value: sp.Expr
    degree: int
    # Bounds for P / d: ||P||₁ <= 2^bits and d <= 2^den_bits. Tracking d
    # separately avoids charging for all digits of every integer addend.
    bits: int
    den_bits: int = 0


def _calculate(left: _Term, op: str, right: _Term) -> _Term:
    a, b = left.value, right.value
    degree = max(left.degree, right.degree)
    den_bits = left.den_bits + right.den_bits
    count = len(sp.Add.make_args(a))
    if op == "^":
        if not b.is_Integer or not 0 <= b <= 4096:
            raise ValueError("Нужна целая степень от 0 до 4096")
        n = int(b)
        degree, bits = left.degree * n, left.bits * n
        den_bits = left.den_bits * n
        count = comb(count + n - 1, n)
    elif op == "*":
        degree = left.degree + right.degree
        bits = left.bits + right.bits
        count *= len(sp.Add.make_args(b))
    elif op == "/":
        if not b.is_Rational or b == 0:
            raise ValueError("Делить можно только на ненулевую рациональную константу")
        den_bits = left.den_bits + (abs(b.p) - 1).bit_length()
        bits = left.bits + (b.q - 1).bit_length()
    else:
        bits = 1 + max(left.bits + right.den_bits, right.bits + left.den_bits)
        count += len(sp.Add.make_args(b))

    if degree > 4096 or max(bits, den_bits) > 12000 or count > 100_000:
        raise ValueError("Слишком большой многочлен при раскрытии скобок")
    if op == "+":
        value = a + b
    elif op == "-":
        value = a - b
    elif op == "*":
        value = sp.expand(a * b)
    elif op == "/":
        value = a / b
    else:
        value = sp.expand(a ** b)
    return _Term(value, degree, bits, den_bits)


def _as_term(value):
    if not isinstance(value, _Term):
        raise ValueError("Ожидался многочлен, получена логическая формула")
    return value


def _as_formula(value):
    if isinstance(value, _Term):
        raise ValueError("Ожидалось сравнение многочленов")
    return value


def _number(t):
    whole, _, frac = t[0].partition(".")
    if len(whole + frac) > 3600:
        raise ValueError("Слишком длинное число")
    value = sp.Rational(int(whole + frac), 10 ** len(frac))
    return _Term(value, 0, value.p.bit_length(), (value.q - 1).bit_length())


def _fold(t):
    """Fold one precedence level; preserve grouping and right-associative powers."""
    if len(t) == 1:
        return t[0]
    op = t[1]
    if op in ("and", "or"):
        return Logic(op, tuple(map(_as_formula, t[::2])))
    value = t[0]
    for operator, right in zip(t[1::2], t[2::2]):
        if operator in _COMPARISONS:
            diff = _calculate(_as_term(value), "-", _as_term(right))
            value = Atom(diff.value, operator)
        elif operator in ("<->", "->"):
            value = Logic(operator, (_as_formula(value), _as_formula(right)))
        else:
            value = _calculate(_as_term(value), operator, _as_term(right))
    return value


def _prefix(t):
    value = t[-1]
    for op in reversed(t[:-1]):
        if op == "not":
            value = Logic(op, (_as_formula(value),))
        else:
            term = _as_term(value)
            if op == "-":
                value = _Term(-term.value, term.degree, term.bits, term.den_bits)
    return value


def _grammar(analytic=False, term_symbols=None):
    # Keep one grammar for terms and formulae: only a complete parenthesized
    # subexpression determines whether (x + 1) or (x = 1) was intended.
    expr, signed, implication = pp.Forward(), pp.Forward(), pp.Forward()
    lp, rp = map(pp.Suppress, "()")

    def tokens(*keys):
        choices = {name: key for key in keys for name in (key, *_ALIASES.get(key, ()))}
        def pattern(name):
            suffix = r"(?!\w)" if name.isalpha() and name.isascii() else ""
            if name.startswith("\\"):
                suffix = "(?![a-zA-Z])"
            return re.escape(name) + suffix
        regex = "|".join(pattern(name) for name in sorted(choices, key=len, reverse=True))
        return pp.Regex(regex).set_parse_action(lambda t: choices[t[0]])

    def level(child, operator):
        return (child + pp.ZeroOrMore(operator + child)).set_parse_action(_fold)

    name = pp.Regex(r"[^\W\d_]\w*").add_condition(
        lambda t: _variable(t[0]) and t[0] not in _NORMAL, message="нужно имя переменной")

    def variable_term(t):
        symbol = sp.Symbol(t[0])
        if term_symbols is not None:
            term_symbols.add(symbol)
        return _Term(symbol, 1, 0)

    variable = name.copy().add_parse_action(variable_term)
    number = pp.Regex(r"[0-9]+(?:\.[0-9]+)?").set_parse_action(_number)
    truth = tokens("true", "false").add_parse_action(lambda t: [t[0] == "true"])
    quant = tokens("exists", "forall") + name
    # (\exists x) is a binder, whereas (exists x. x=0) is a group.
    binder = (lp + quant + rp) | (quant + pp.Opt(pp.Suppress(pp.one_of(". , :"))))
    scope = (binder + expr).set_parse_action(
        lambda t: Quantifier(t[0], sp.Symbol(t[1]), _as_formula(t[2])))
    primary = variable
    if analytic:
        from .series import make_function, sum_predicate, power_predicate
        comma = pp.Suppress(",")
        coeffs = (pp.Suppress("[") + pp.Group(expr + pp.ZeroOrMore(comma + expr))
                  + pp.Suppress("]"))
        call = (pp.one_of("sin cos exp taylor fcos fsin converges", as_keyword=True)
                + lp + expr + pp.Opt(comma + ((coeffs + comma + coeffs + pp.Opt(comma + coeffs)) | expr)) + rp)
        paired = (pp.Keyword("sum_is") + lp + expr + comma + coeffs + comma + coeffs
                  + comma + coeffs + comma + expr + rp)

        series = (pp.Keyword("power_converges") + lp + expr + comma + coeffs + comma + coeffs + rp
                  | pp.Keyword("power_sum") + lp + expr + comma + coeffs + comma + coeffs
                  + comma + expr + rp)

        def function(t):
            args = []
            for part in t[1:]:
                if isinstance(part, pp.ParseResults):
                    args.append(tuple(_as_term(c).value for c in part))
                else:
                    args.append(_as_term(part).value)
            if t[0] in ("power_sum", "power_converges"):
                return power_predicate(t[0], args)
            if t[0] == "sum_is":
                return sum_predicate(*args)
            value = make_function(t[0], args)
            if t[0] == "converges":
                return Atom(value, "=")
            return _Term(value, 1, 0)
        primary = (series | paired | call).set_parse_action(function) | variable
    atom = scope | (lp + expr + rp) | truth | number | primary
    plusminus = pp.Regex(r"-(?!>)|[+−]").set_parse_action(lambda t: _NORMAL.get(t[0], t[0]))
    power = (atom + pp.Opt(tokens("^") + signed)).set_parse_action(_fold)
    signed <<= (pp.ZeroOrMore(plusminus) + power).set_parse_action(_prefix)
    product = level(signed, tokens("*", "/"))
    total = level(product, plusminus)
    rel = ~(pp.Literal("=>") | "<->" | "<=>") + tokens(*_COMPARISONS)
    comparison = (total + pp.Opt(rel + total)).set_parse_action(_fold)
    negated = (pp.ZeroOrMore(tokens("not")) + comparison).set_parse_action(_prefix)
    disjunction = level(level(negated, tokens("and")), tokens("or"))
    implication <<= (disjunction + pp.Opt(tokens("->") + implication)).set_parse_action(_fold)
    expr <<= level(implication, tokens("<->"))
    return expr


_GRAMMAR = _grammar()


def _parse(text: str, grammar=_GRAMMAR):
    if not isinstance(text, str):
        raise ValueError("Ожидалась строка с выражением")
    try:
        return grammar.parse_string(text, parse_all=True)[0]
    except pp.ParseBaseException as exc:
        raise ValueError(f"Ошибка записи в позиции {exc.loc + 1}. Проверьте скобки и операторы.") from exc
    except RecursionError as exc:
        raise ValueError("Слишком глубокая вложенность выражений") from exc


def parse(text: str) -> Formula:
    """Parse one complete formula. Unsupported syntax raises ValueError."""
    return _as_formula(_parse(text))


def parse_with_symbols(text: str) -> tuple[Formula, set[sp.Symbol]]:
    """Track term variables before cancellation. Binder names alone do not count."""
    names = set()
    tree = _as_formula(_parse(text, _grammar(term_symbols=names)))
    return tree, names


def parse_real(text: str) -> Formula:
    """Parse the real analytic fragment separately from the language of rings."""
    return _as_formula(_parse(text, _grammar(analytic=True)))


def parse_term(text: str) -> sp.Expr:
    """Read an arithmetic polynomial, for instance for a Sturm query."""
    return _as_term(_parse(text)).value


def pretty(p: sp.Expr) -> str:
    """Print an exact polynomial in the input notation."""
    try:
        return str(p).replace("**", "^")
    except ValueError as exc:
        raise ValueError("Слишком большой коэффициент для десятичной записи.") from exc


def render(f: Formula) -> str:
    """Render a formula, preserving grouping and binder scope on reparse."""
    def show(node: Formula, minimum: int = 0) -> str:
        if isinstance(node, bool):
            return "true" if node else "false"
        if isinstance(node, Atom):
            return f"{pretty(node.poly)} {node.op} 0"
        if isinstance(node, Quantifier):
            level = 0
            text = f"{node.kind} {node.variable}. {show(node.body)}"
        elif node.op == "not":
            level = _NOT
            text = "not " + show(node.args[0], level)
        else:
            level = _PRECEDENCE[node.op]
            text = f" {node.op} ".join(show(arg, level + 1) for arg in node.args)
        return f"({text})" if level < minimum else text

    return show(f)
