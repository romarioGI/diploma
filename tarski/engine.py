"""Quantifier elimination over real closed fields, from the inside out."""
from collections import defaultdict
import re

from .algebra import (
    SIGNS, RELATION, Inconsistent, LimitExceeded, Split, consistent_signs, linear_bound, number_sign,
    primitive, univariate,
)
from .syntax import Atom, Formula, Logic, Quantifier, parse, render
from .table import Table

ALL = frozenset((-1, 0, 1))


def condition(p, signs) -> Formula:
    if not signs or signs == ALL:
        return bool(signs)
    if p.is_Rational:
        return number_sign(p) in signs
    u, scale = primitive(p)
    return Atom(u, RELATION[frozenset(s * scale for s in signs)])


def negate(f: Formula) -> Formula:
    if isinstance(f, bool):
        return not f
    if isinstance(f, Atom):
        return condition(f.poly, ALL - SIGNS[f.op])
    if isinstance(f, Logic) and f.op == "not":
        return f.args[0]
    return Logic("not", (f,))


def combine(op, args, *, ordered=True) -> Formula:
    """Fold constants, flatten and merge tests on the same polynomial."""
    conjunction = op == "and"
    neutral = conjunction
    other = {}
    constraints = {}
    for arg in args:
        items = arg.args if isinstance(arg, Logic) and arg.op == op else (arg,)
        for f in items:
            if isinstance(f, bool):
                if f != neutral:
                    return f
            elif isinstance(f, Atom):
                signs = SIGNS[f.op]
                if f.poly in constraints:
                    prior = constraints[f.poly]
                    signs = prior & signs if conjunction else prior | signs
                    if not signs or signs == ALL:
                        return not neutral
                constraints[f.poly] = signs
            else:
                other[f] = None

    # Discard redundant rational bounds. For r < s, y > s entails y > r,
    # and y < r entails y < s. Dualize via complements for disjunction.
    bounds = [(p, linear_bound(p), s if conjunction else ALL - s)
              for p, s in constraints.items() if ordered and linear_bound(p)]
    for p, (x, r), s in bounds:
        for q, (y, t), h in bounds:
            if x != y or r == t:
                continue
            if (r < t and -1 not in h) or (r > t and 1 not in h):
                if (1 if r < t else -1) not in s:
                    return not neutral
                constraints.pop(p, None)
                break

    parts = [Atom(p, RELATION[frozenset(s)]) for p, s in constraints.items()] + list(other)
    if not parts:
        return neutral
    return parts[0] if len(parts) == 1 else Logic(op, tuple(parts))


def logical(op, args) -> Formula:
    if op == "not":
        return negate(args[0])
    if op == "->":
        return combine("or", (negate(args[0]), args[1]))
    if op == "<->":
        a, b = args
        if a == b:
            return True
        if isinstance(a, bool):
            return b if a else negate(b)
        if isinstance(b, bool):
            return a if b else negate(a)
    else:
        return combine(op, args)
    return Logic(op, args)


def polynomials(f):
    if isinstance(f, Atom):
        yield f.poly
    elif isinstance(f, Logic):
        for arg in f.args:
            yield from polynomials(arg)


def evaluate(f, signs) -> bool:
    if isinstance(f, bool):
        return f
    if isinstance(f, Atom):
        return signs[f.poly] in SIGNS[f.op]
    if f.op == "and":
        return all(evaluate(a, signs) for a in f.args)
    if f.op == "or":
        return any(evaluate(a, signs) for a in f.args)
    if f.op == "not":
        return not evaluate(f.args[0], signs)
    a, b = (evaluate(arg, signs) for arg in f.args)
    return a == b if f.op == "<->" else not a or b


def merge_cases(p, children):
    """Compile the ternary sign decision tree, sharing equal outcomes."""
    valid = {s: f for s, f in children.items() if f is not None}
    if not valid:
        return None
    groups = defaultdict(set)
    for s, f in valid.items():
        groups[f].add(s)
    if len(groups) == 1:
        return next(iter(groups))
    if len(groups) == 2 and True in groups:
        # A or (not A and F) = A or F, modulo infeasible paths.
        other = next(f for f in groups if f is not True)
        return combine("or", (condition(p, groups[True]), other))
    return combine("or", (combine("and", (condition(p, signs), f))
                          for f, signs in groups.items() if f is not False))


class Elimination:
    def __init__(self, trace, method):
        self.method = method
        self.trace = trace
        self.steps = []
        self.notes = []
        self.cells = 0

    def budget(self, cells):
        self.cells += cells
        if self.cells > 500_000:
            raise LimitExceeded("Слишком много ячеек для показа. Запустите CLI без --html, --demo и --json.")

    def eliminate(self, f: Formula) -> Formula:
        if isinstance(f, bool):
            return f
        if isinstance(f, Atom):
            return condition(f.poly, SIGNS[f.op])
        if isinstance(f, Logic):
            return logical(f.op, tuple(self.eliminate(a) for a in f.args))
        assert isinstance(f, Quantifier)
        body = self.eliminate(f.body)
        return self.project(f.kind, f.variable, body)

    def project(self, kind, x, body):
        """Remove vacuous binders and avoid branching on independent tests."""
        inputs = list(dict.fromkeys(polynomials(body)))
        if not any(x in p.free_symbols for p in inputs):
            if self.trace:
                self.notes.append(f"После упрощения тело не зависит от {x}. Квантор снят.")
            return body

        if isinstance(body, Logic) and body.op in ("and", "or"):
            independent, active = [], []
            for part in body.args:
                depends = any(x in p.free_symbols for p in polynomials(part))
                (active if depends else independent).append(part)
            if independent:
                fixed = combine(body.op, independent)
                if self.trace:
                    self.notes.append(f"За квантор по {x} вынесено условие ({render(fixed)}). "
                                      f"Связка сохраняется ({body.op}).")
                inner = self.project(kind, x, combine(body.op, active))
                return combine(body.op, (fixed, inner))

            # A finite union of finite root sets cannot cover an infinite
            # field. For a disjunction of equations at least one polynomial
            # must vanish identically. Dualize for a conjunction of !=.
            universal = kind == "forall"
            op, relation = ("or", "=") if universal else ("and", "!=")
            if body.op == op and all(isinstance(a, Atom) and a.op == relation
                                     for a in body.args):
                tests = (combine("and" if universal else "or",
                                 (condition(c, SIGNS[relation])
                                  for c in univariate(p, x).all_coeffs()))
                         for p in inputs)
                result = combine(op, tests)
                if self.trace:
                    self.notes.append(f"Для {kind} {x}. ({render(body)}) проверены коэффициенты. "
                                      "Конечное объединение множеств корней ненулевых "
                                      f"многочленов не покрывает поле. Ответ — {render(result)}.")
                return result
        # Numerical projection is only valid after all other variables
        # disappear. Inner parametric steps still need the sign decision tree.
        builder = Table
        if self.method == "isolate" and all(p.free_symbols <= {x} for p in inputs):
            from .isolate import IsolationTable
            builder = IsolationTable
        branches = []

        def visit(assumptions):
            if not consistent_signs(assumptions):
                return None
            table = builder(x, assumptions, self.trace)
            try:
                aliases = table.build(inputs, self.budget)
            except Split as request:
                test = request.args[0]
            except Inconsistent:
                return None
            else:
                truth = []
                for i in range(2 * len(table.roots) + 1):
                    signs = {p: k * table.signs[u][i] if k else 0
                             for p, (u, k) in aliases.items()}
                    truth.append(evaluate(body, signs))
                outcome = (any if kind == "exists" else all)(truth)
                if self.trace:
                    path = combine("and", (condition(p, {s}) for p, s in assumptions.items()))
                    branches.append({"condition": render(path), "result": outcome,
                                     "frames": table.frames, "truth": truth,
                                     "solutions": "infinite" if any(truth[::2]) else sum(truth[1::2])})
                return outcome
            # Re-run with the specialized degree and signs on each path.
            return merge_cases(test, {s: visit({**assumptions, test: s}) for s in (-1, 0, 1)})

        result = visit({})
        if result is None:
            raise ArithmeticError("Не осталось ни одной допустимой ветви.")
        if self.trace:
            self.steps.append({"quantifier": kind, "variable": str(x),
                               "method": "table" if builder is Table else "isolate",
                               "body": render(body), "branches": branches, "result": render(result)})
        return result


def solve(formula: str, *, trace: bool = True, field: str = "rcf",
          method: str = "table") -> dict:
    """Return a parseable quantifier-free result and optionally its sign tables."""
    if method not in ("table", "isolate") or (field != "rcf" and method != "table"):
        raise ValueError("Для RCF выберите table или isolate. В ACF₀ доступен только метод НОД.")
    session = Elimination(trace, method)
    try:
        tree = parse(formula)
        if field == "rcf":
            answer = session.eliminate(tree)
        elif field == "acf0":
            from .acf import eliminate_acf
            answer = eliminate_acf(tree, session.notes if trace else None)
        else:
            raise ValueError("Поле должно быть rcf или acf0.")
        result = render(answer)
        if re.search(r"[0-9]{3601}", result):
            raise LimitExceeded("Коэффициент результата превышает предел в 3600 цифр.")
        return {"formula": formula, "field": field, "result": result,
                "steps": session.steps, "notes": session.notes}
    except RecursionError as exc:
        raise LimitExceeded("Слишком глубокое дерево разбора случаев.") from exc
