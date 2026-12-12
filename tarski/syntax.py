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
_QUANTIFIERS = ("forall", "exists")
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
_TOKEN = re.compile(
    r"\s+|\\[a-zA-Z]+|[0-9]+(?:\.[0-9]+)?|[^\W\d_]\w*|"
    r"<->|<=>|->|=>|==|!=|<=|>=|&&|\|\||\*\*|."
)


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


class _Parser:
    def __init__(self, text: str):
        self.tokens = [(_NORMAL.get(m[0], m[0]), m.start() + 1)
                       for m in _TOKEN.finditer(text) if not m[0].isspace()]
        self.tokens.append(("", len(text) + 1))
        self.index = 0

    @property
    def current(self) -> str:
        return self.tokens[self.index][0]

    def error(self, message: str) -> ValueError:
        token, pos = self.tokens[self.index]
        found = f"«{token}»" if token else "конец ввода"
        return ValueError(f"{message} (позиция {pos}, получено {found})")

    def formula(self, value: Formula | _Term) -> Formula:
        if isinstance(value, _Term):
            raise self.error("Ожидалось сравнение многочленов")
        return value

    def term(self, value: Formula | _Term) -> _Term:
        if not isinstance(value, _Term):
            raise self.error("Ожидался многочлен, получена логическая формула")
        return value

    def prefix(self) -> Formula | _Term:
        token = self.current
        # The original console accepted (\exists x) as a single binder.
        # Distinguish it from an ordinary group such as (exists x. x=0).
        binder = (token == "(" and self.tokens[self.index + 1][0] in _QUANTIFIERS
                  and self.index + 3 < len(self.tokens)
                  and self.tokens[self.index + 3][0] == ")")
        if binder:
            self.index += 1
            token = self.current
        if token in _QUANTIFIERS:
            self.index += 1
            name = self.current
            if not _variable(name):
                raise self.error("После квантора требуется имя переменной")
            self.index += 1
            if binder:
                self.index += 1
            elif self.current in (".", ":", ","):
                self.index += 1
            return Quantifier(token, sp.Symbol(name), self.formula(self.expression()))
        if token == "(":
            self.index += 1
            value = self.expression()
            if self.current != ")":
                raise self.error("Ожидалась закрывающая скобка")
            self.index += 1
            return value
        if token in ("+", "-"):
            self.index += 1
            arg = self.term(self.expression(_UNARY))
            return arg if token == "+" else _Term(-arg.value, arg.degree, arg.bits, arg.den_bits)
        if token == "not":
            self.index += 1
            return Logic("not", (self.formula(self.expression(_NOT)),))
        if token in ("true", "false"):
            self.index += 1
            return token == "true"
        if token and token[0] in "0123456789":
            whole, _, frac = token.partition(".")
            if len(whole + frac) > 3600:
                raise self.error("Слишком длинное число")
            self.index += 1
            number = sp.Rational(int(whole + frac), 10 ** len(frac))
            return _Term(number, 0, number.p.bit_length(), (number.q - 1).bit_length())
        if _variable(token):
            self.index += 1
            return _Term(sp.Symbol(token), 1, 0)
        raise self.error("Ожидалось выражение")

    def expression(self, minimum: int = 0) -> Formula | _Term:
        """Precedence climbing, with types checked at each operator."""
        left = self.prefix()
        while (level := _PRECEDENCE.get(self.current, -1)) >= minimum:
            op = self.current
            self.index += 1
            right = self.expression(level if op in ("^", "->") else level + 1)
            if op in ("and", "or", "->", "<->"):
                args = [self.formula(left), self.formula(right)]
                while op in ("and", "or") and self.current == op:
                    self.index += 1
                    args.append(self.formula(self.expression(level + 1)))
                left = Logic(op, tuple(args))
            elif op in _COMPARISONS:
                poly = _calculate(self.term(left), "-", self.term(right))
                left = Atom(poly.value, op)
            else:
                left = _calculate(self.term(left), op, self.term(right))
        return left


def _parse(text: str) -> Formula | _Term:
    if not isinstance(text, str):
        raise ValueError("Ожидалась строка с выражением")
    parser = _Parser(text)
    try:
        result = parser.expression()
    except RecursionError as err:
        raise ValueError("Слишком глубокая вложенность выражений") from err
    if parser.current:
        raise parser.error("Лишний символ после формулы")
    return result


def parse(text: str) -> Formula:
    """Parse one complete formula. Unsupported syntax raises ValueError."""
    result = _parse(text)
    if isinstance(result, _Term):
        raise ValueError("Ожидалось сравнение многочленов")
    return result


def parse_term(text: str) -> sp.Expr:
    """Read an arithmetic polynomial, e.g. for the Sturm comparison."""
    result = _parse(text)
    if not isinstance(result, _Term):
        raise ValueError("Ожидался многочлен, получена логическая формула")
    return result.value


def pretty(p: sp.Expr) -> str:
    """Print an exact polynomial in the input notation."""
    return str(p).replace("**", "^")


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
