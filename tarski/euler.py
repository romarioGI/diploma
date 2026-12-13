"""QE with additive Euler characteristic and linear scalar comparisons.

A profile is (chi, vol1, ..., vol_m).  Its positive entries after chi are
either absent (finite event) or confined to exactly one dimension.  The
partition lemma is the reason these arithmetic constraints are sufficient.
Z3 receives only a linear problem after the pointwise real projections.
"""
from functools import lru_cache
import operator

import sympy as sp
import z3
from z3.z3util import get_vars

from .algebra import LimitExceeded
from .syntax import Atom, render


def _sum(profiles, m):
    """Addition in the profile monoid. No mass survives above its own dimension."""
    if not profiles:
        return (z3.IntVal(0),) + (z3.RealVal(0),)*m
    if len(profiles) == 1:
        return profiles[0]
    totals = [z3.Sum(column) for column in zip(*profiles)]
    for j in range(1, m):
        totals[j] = z3.If(z3.Or([v > 0 for v in totals[j+1:]]), 0, totals[j])
    return totals


def _valid(profile):
    chi, *volumes = profile
    # Positive dimension permits arbitrary integer chi, even negative.
    return z3.And([v >= 0 for v in volumes] +
                  [z3.Or(chi >= 0, *[v > 0 for v in volumes])] +
                  [z3.Or(v == 0, w == 0)
                   for i, v in enumerate(volumes) for w in volumes[:i]])


def _project(kind, unknowns, body):
    """Exact QE. An interrupted or incomplete projection is never a verdict."""
    if not unknowns:
        return z3.simplify(body)
    bind = z3.Exists if kind == "exists" else z3.ForAll
    query = z3.simplify(bind(unknowns, body))
    if z3.is_true(query) or z3.is_false(query):
        return query
    # qe2 keeps the integer and real constraints exact even for a
    # piecewise sum of profiles. See the empty-fibre regression tests.
    tactic = z3.TryFor(z3.Then("qe2", "simplify", "ctx-solver-simplify", "simplify"), 12000)
    result = tactic(query).as_expr()
    seen, todo = set(), [result]
    while todo:
        node = todo.pop()
        if node.get_id() in seen:
            continue
        seen.add(node.get_id())
        if z3.is_quantifier(node) or len(seen) > 4000:
            raise LimitExceeded("Не удалось получить компактный бескванторный ответ.")
        todo.extend(node.children())
    allowed = {v.get_id() for v in get_vars(body)} - {v.get_id() for v in unknowns}
    if any(v.get_id() not in allowed for v in get_vars(result)):
        raise ArithmeticError("В ответе осталась служебная переменная.")
    if not allowed:
        # A closed final step can also be decided directly on its
        # quantifier-free matrix, without projecting any variables.
        check = z3.Solver()
        check.set(timeout=5000)
        check.add(body if kind == "exists" else z3.Not(body))
        sat = check.check()
        if sat == z3.unknown:
            raise LimitExceeded("Не удалось независимо проверить замкнутую формулу.")
        expected = (sat == z3.sat) == (kind == "exists")
        if not (z3.is_true(result) if expected else z3.is_false(result)):
            raise ArithmeticError("Элиминация и прямая проверка разбиения дали разные ответы.")
    return result


def _witness(kind, test, unknowns, parts):
    """Optional exact certificate for the last closed positional choice."""
    if not unknowns or not set(get_vars(test)).issubset(unknowns):
        return []
    check = z3.Solver()
    check.set(timeout=1500)
    check.add(test if kind == "exists" else z3.Not(test))
    if check.check() != z3.sat:
        return []
    model = check.model()
    rows = []
    for bits, profile in parts:
        chi, *mass = [model.eval(x, model_completion=True) for x in profile]
        top = next((i for i, v in enumerate(mass, 1) if v.as_fraction() > 0), 0)
        rows.append({"bits": "".join("1" if bit else "0" for bit in bits),
                     "dimension": top if top or chi.as_long() else -1,
                     "measure": mass[top-1].as_string() if top else chi.as_string(),
                     "chi": chi.as_string()})
    return rows


def _render(body, names):
    """Avoid Z3 printer truncation and the loss of exact rational constants."""
    infix = {z3.Z3_OP_AND: " and ", z3.Z3_OP_OR: " or ", z3.Z3_OP_EQ: " = ",
             z3.Z3_OP_DISTINCT: " != ", z3.Z3_OP_GE: " >= ", z3.Z3_OP_LE: " <= ",
             z3.Z3_OP_GT: " > ", z3.Z3_OP_LT: " < ", z3.Z3_OP_ADD: " + ",
             z3.Z3_OP_MUL: "*", z3.Z3_OP_SUB: " - ", z3.Z3_OP_IMPLIES: " -> "}

    @lru_cache(None)
    def show(node):
        if z3.is_true(node) or z3.is_false(node):
            return "true" if z3.is_true(node) else "false"
        if z3.is_rational_value(node) or z3.is_int_value(node):
            return node.as_string()
        if z3.is_const(node):
            return names.get(node.decl().name(), node.decl().name())
        op = node.decl().kind()
        args = [show(arg) for arg in node.children()]
        if sum(map(len, args)) > 100_000:
            raise LimitExceeded("Слишком длинная формула ответа.")
        if op == z3.Z3_OP_ITE and z3.is_bool(node):
            c, a, b = args
            return f"(({c} and {a}) or ((not {c}) and {b}))"
        if op == z3.Z3_OP_NOT:
            inv = {z3.Z3_OP_LE: " > ", z3.Z3_OP_GE: " < ",
                   z3.Z3_OP_LT: " >= ", z3.Z3_OP_GT: " <= "}
            relation = inv.get(node.arg(0).decl().kind())
            if relation:
                return "(" + relation.join(map(show, node.arg(0).children())) + ")"
            return "(not " + args[0] + ")"
        if op == z3.Z3_OP_UMINUS:
            return "(-" + args[0] + ")"
        if op == z3.Z3_OP_MOD:
            return f"mod{args[1]}({args[0]})"
        if op == z3.Z3_OP_EQ and z3.is_bool(node.arg(0)):
            return "(" + " <-> ".join(args) + ")"
        if op in infix:
            return "(" + infix[op].join(args) + ")"
        raise LimitExceeded("Не удалось записать результат в исходном языке.")

    text = show(z3.Then("blast-term-ite", "simplify", "ctx-simplify", "simplify")(body).as_expr())
    return text[1:-1] if text.startswith("(") else text


class _Euler:
    def __init__(self, problem):
        self.p = problem
        self.m = problem.m
        self.tags = {tag: obs for obs, tag in problem.tags.items()}
        self.moduli = {}
        for tag, (k, expr) in problem.moduli.items():
            value = self.linear(expr)
            if not z3.is_int(value):
                raise ValueError("Аргумент modN должен быть целым.")
            self.moduli[tag] = value % k

    def scalar(self, x):
        if x in self.moduli:
            return self.moduli[x]
        obs = self.tags.get(x)
        if obs is not None and obs.index < 0:
            raise ValueError("Порог числа точек допускается только как предикат.")
        if obs is not None and isinstance(obs.event, bool):
            return self.observe(obs.event, obs.index)
        if x in self.p.integers or (obs is not None and obs.index == 0):
            return z3.Int(str(x))
        return z3.Real(str(x))

    def observe(self, event, j):
        tag = self.p.observe(event, j)
        if tag.is_Integer:
            return z3.IntVal(int(tag)) if not j else z3.RealVal(int(tag))
        if tag not in self.tags:
            from .functions import Observation
            self.tags[tag] = Observation(event, j)
        return self.scalar(tag)

    def profile(self, event):
        return tuple(self.observe(event, j) for j in range(self.m + 1))

    def linear(self, poly):
        if not poly.free_symbols:
            return z3.IntVal(int(poly)) if poly.is_Integer else z3.RealVal(str(poly))
        variables = sorted(poly.free_symbols, key=str)
        expr = sp.Poly(poly, *variables, domain=sp.QQ)
        if expr.total_degree() > 1:
            raise ValueError("В режиме Эйлера внешние сравнения должны быть линейными.")
        args = list(map(self.scalar, variables))
        integer = z3.is_int(args[0])
        if any(z3.is_int(v) != integer for v in args):
            raise ValueError("Нельзя смешивать вещественные измерения и целые числа в одном сравнении.")
        if integer and any(not c.is_Integer for c in expr.coeffs()):
            raise ValueError("При целых переменных нужны целые коэффициенты.")
        cast = (lambda c: z3.IntVal(int(c))) if integer else (lambda c: z3.RealVal(str(c)))
        return sum((cast(expr.coeff_monomial(x))*a for x, a in zip(variables, args)),
                   cast(expr.TC()))

    def translate(self, f):
        if isinstance(f, bool):
            return z3.BoolVal(f)
        if isinstance(f, Atom):
            obs = self.tags.get(f.poly)
            if obs is not None and obs.index < 0 and f.op in (">", "<="):
                chi, *mass = self.profile(obs.event)
                test = z3.Or(chi >= -obs.index, *[v > 0 for v in mass])
                return test if f.op == ">" else z3.Not(test)
            relation = {"<": operator.lt, "=": operator.eq, ">": operator.gt,
                        "<=": operator.le, ">=": operator.ge, "!=": operator.ne}
            return relation[f.op](self.linear(f.poly), 0)
        connect = {"not": z3.Not, "and": z3.And, "or": z3.Or,
                   "->": z3.Implies, "<->": operator.eq}
        return connect[f.op](*(self.translate(a) for a in f.args))

    def function(self, kind, x, body):
        from .functions import _symbols
        used = {v.decl().name() for v in get_vars(body)}
        active = {tag: obs for tag, obs in self.tags.items()
                  if str(tag) in used and x in _symbols(obs.event)}
        if not active:
            return body
        events = list(dict.fromkeys(o.event for o in active.values()))
        if len(events) > 7:
            raise LimitExceeded("Для одного шага допускается не более семи разных событий.")
        regions = self.p.partition(x, events)
        unknowns, guards, pieces = [], [], []
        for region, options in regions:
            whole = self.profile(region)
            if len(options) == 1:
                pieces.append((options[0], whole))
                continue
            if len(unknowns) + len(options)*(self.m+1) > 128:
                raise LimitExceeded("Для одного шага требуется более 128 числовых переменных.")
            parts = []
            for bits in options:
                part = (z3.Int(str(self.p.fresh())),) + tuple(
                    z3.Real(str(self.p.fresh())) for _ in range(self.m))
                parts.append(part)
                pieces.append((bits, part))
                unknowns.extend(part)
                guards.append(_valid(part))
            guards.extend(v == w for v, w in zip(_sum(parts, self.m), whole))
        self.p.current["profiles"] = len(unknowns)//(self.m+1)
        totals = {event: _sum([p for bits, p in pieces if bits[i]], self.m)
                  for i, event in enumerate(events)}
        replacements = [(self.scalar(tag), totals[obs.event][obs.index])
                        for tag, obs in active.items()]
        test = z3.substitute(body, *replacements)
        # Universal choice ranges over precisely the feasible partitions.
        if guards:
            valid = z3.And(guards)
            test = z3.And(valid, test) if kind == "exists" else z3.Implies(valid, test)
        result = _project(kind, unknowns, test)
        if self.p.trace and len(regions) == 1 and regions[0][0] is True and (
                z3.is_true(result) if kind == "exists" else z3.is_false(result)):
            self.p.current["witness"] = _witness(kind, test, unknowns, pieces)
        return result

    def show(self, body, *, render_event=render):
        used = {v.decl().name() for v in get_vars(body)}
        labels = {str(tag): ("chi" if not obs.index else f"vol{obs.index}") +
                  "(" + render_event(obs.event) + ")" for tag, obs in self.tags.items()
                  if obs.index >= 0 and str(tag) in used}
        return _render(body, labels)


def solve(problem, prefix, matrix, *, render_event=render):
    try:
        job = _Euler(problem)
        body = z3.simplify(job.translate(matrix))
        for kind, x in reversed(prefix):
            sort = ("функция" if x in problem.functions else
                    "целое число" if x in problem.integers else "вещественное число")
            problem.current = {"quantifier": kind, "variable": str(x), "sort": sort}
            if x in problem.functions:
                body = job.function(kind, x, body)
            else:
                body = _project(kind, [job.scalar(x)], body)
            if problem.trace:
                try:
                    text = job.show(body)
                except LimitExceeded:
                    text = "Промежуточное выражение слишком сложно для вывода."
                problem.current["result"] = (text if len(text) <= 20_000 else
                                             f"Длина формулы после шага — {len(text)} знаков")
                problem.frames.append(problem.current)
        return job.show(body, render_event=render_event)
    except z3.Z3Exception as error:
        raise LimitExceeded("Z3 не завершил элиминацию. Упростите формулу.") from error
