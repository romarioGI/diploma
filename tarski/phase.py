"""Exact equality fragment for a field and a separate space of algebraic phases.

See research/phase-field-qe.md. All coefficients are rational. Each equality
of trigonometric polynomials reduces to ordinary field equations and affine
phase equations by Lindemann–Weierstrass. No approximation to a sine, cosine
or period occurs. Phase order and mixed strict inequalities are not accepted.
"""
from functools import lru_cache
from math import prod
import re

import sympy as sp
from sympy.utilities.iterables import multiset_partitions

from .algebra import LimitExceeded, SIGNS
from .engine import (Elimination, combine, condition, logical, negate,
                     polynomials, substitute)
from .syntax import Atom, Logic, Quantifier, parse, parse_term, pretty, render


_CALL = re.compile(r"\b(sin|cos)\s*\(")


def _phase_names(text):
    names = []
    for token in text.split(","):
        token = token.strip()
        if not token.isidentifier() or not token[0].isalpha():
            raise ValueError("Перечислите имена фаз через запятую.")
        name = parse_term(token)
        if name in names:
            raise ValueError("Имена фаз должны быть различны.")
        names.append(name)
    return names


def _affine(p, phases):
    if not p.free_symbols <= phases or (p.free_symbols and
            sp.Poly(p, *sorted(p.free_symbols, key=str)).total_degree() > 1):
        raise ValueError("Нужна аффинная форма от перечисленных фаз с рациональными коэффициентами.")


def _read(text, phases):
    """Reuse the polynomial parser, keeping shifted arguments as formal phases."""
    fresh = "phaseAux"
    while fresh in text or any(str(x).startswith(fresh) for x in phases):
        fresh += "X"
    calls = {}
    chunks, start = [], 0
    while match := _CALL.search(text, start):
        chunks.append(text[start:match.start()])
        depth, end = 1, match.end()
        while depth and end < len(text):
            depth += (text[end] == "(") - (text[end] == ")")
            end += 1
        if depth:
            raise ValueError("Не закрыта скобка аргумента фазы.")
        arg = parse_term(text[match.end():end-1])
        _affine(arg, phases)
        key = (match[1], arg)
        if key not in calls:
            calls[key] = sp.Symbol(fresh + str(len(calls)))
        chunks.append(f"({calls[key]})")
        start = end
    return parse("".join(chunks) + text[start:]), {tag: key for key, tag in calls.items()}


def _frequencies(p, calls):
    """Collect c_j exp(i M_j) by *formal* equality of affine forms M_j."""
    tags = [tag for tag in calls if tag in p.free_symbols]
    size = 0
    for term in sp.Add.make_args(p):
        powers = term.as_powers_dict()
        size += prod(1 + int(powers[tag]) for tag in tags)
        if size > 4096:
            raise LimitExceeded("Слишком много слагаемых при переходе к экспонентам.")
    coords, exponents, replace = [], [], {}
    for tag in tags:
        name, arg = calls[tag]
        plus, minus = sp.Dummy(), sp.Dummy()
        coords.extend((plus, minus))
        exponents.extend((arg, -arg))
        replace[tag] = (plus + minus)/2 if name == "cos" else (plus - minus)/(2*sp.I)
    coeffs = {}
    for degrees, c in sp.Poly(p.xreplace(replace).expand(), *coords, domain="EX").terms():
        phase = sum((d*u for d, u in zip(degrees, exponents) if d), sp.S.Zero).expand()
        coeffs[phase] = coeffs.get(phase, 0) + c
    rows = []
    for phase in sorted(coeffs, key=sp.default_sort_key):
        c = coeffs[phase].expand()
        if c != 0:
            # The field variables are real. Conjugate only the imaginary unit.
            conjugate = c.xreplace({sp.I: -sp.I})
            rows.append((phase, ((c+conjugate)/2).expand(), ((c-conjugate)/(2*sp.I)).expand()))
    if len(rows) > 8:
        raise LimitExceeded("Для одного равенства допускается до восьми различных показателей.")
    return rows


def _linear_system(equations):
    """Canonical affine conditions for coincident frequencies, or False."""
    names = sorted(set().union(*(p.free_symbols for p in equations)), key=str)
    if not names:
        return all(p == 0 for p in equations)
    matrix, rhs = sp.linear_eq_to_matrix(equations, names)
    reduced, pivots = matrix.row_join(rhs).rref()
    if len(names) in pivots:
        return False
    return combine("and", (condition(sum(reduced[i, j] * x for j, x in enumerate(names))
                                     - reduced[i, -1], SIGNS["="])
                           for i in range(len(pivots))))


def _collisions(rows):
    """List sufficient block cancellations, starting with the finest partitions.

    Different blocks need not have distinct phase values. A refinement with
    identical or weaker coefficient constraints therefore covers a coarsening.
    """
    @lru_cache(maxsize=None)
    def zero_block(block):
        return combine("and", (condition(sum(rows[j][k] for j in block), SIGNS["="])
                               for k in (1, 2)))

    if not rows:
        return [], 0
    cases, covered, seen = [], [], 0
    for n in range(len(rows), 0, -1):
        for blocks in multiset_partitions(list(range(len(rows))), n):
            seen += 1
            fields = combine("and", (zero_block(tuple(block)) for block in blocks))
            if fields is False:
                continue
            links = {(i, j) for b in blocks for i in b for j in b if i < j}
            if any(prev <= links and (test is True or test == fields) for prev, test in covered):
                continue
            phases = _linear_system([rows[j][0] - rows[b[0]][0]
                                     for b in blocks for j in b[1:]])
            if phases is False:
                continue
            covered.append((links, fields))
            guard = combine("and", (fields, phases))
            if not any(prev == guard for _, prev in cases):
                cases.append((blocks, guard))
                if len(cases) > 256:
                    raise LimitExceeded("Слишком много условий совпадения показателей.")
    return cases, seen


class _Reduction:
    def __init__(self, phases, calls, trace):
        self.phases = phases
        self.calls = calls
        self.trace = trace
        self.atoms = []
        self.steps = []
        self.rcf = Elimination(False, "isolate")
        self.splits = 0

    def translate(self, f):
        if isinstance(f, bool):
            return f
        if isinstance(f, Quantifier):
            return Quantifier(f.kind, f.variable, self.translate(f.body))
        if isinstance(f, Logic):
            return Logic(f.op, tuple(self.translate(a) for a in f.args))
        p = f.poly
        if p.free_symbols & self.phases:
            _affine(p, self.phases)
            if f.op not in ("=", "!="):
                raise ValueError("Вне sin и cos фазы сравниваются только по = и !=.")
        if not p.free_symbols.intersection(self.calls):
            return condition(p, SIGNS[f.op])
        if f.op not in ("=", "!="):
            raise ValueError("Для выражений с sin и cos доступны только = и !=.")
        rows = _frequencies(p, self.calls)
        cases, seen = _collisions(rows)
        equality = combine("or", (guard for _, guard in cases)) if rows else True
        result = equality if f.op == "=" else negate(equality)
        if self.trace:
            labels = {tag: sp.Function(name)(arg) for tag, (name, arg) in self.calls.items()}
            self.atoms.append({
                "input": render(Atom(p.xreplace(labels), f.op)),
                "terms": [[pretty(z) for z in row] for row in rows],
                "partitions": seen,
                "cases": [{"blocks": [[i+1 for i in block] for block in blocks],
                           "condition": render(test)} for blocks, test in cases],
                "result": render(result),
            })
        return result

    @staticmethod
    def _assign(f, tests, equal):
        """Specialize affine phase tests, retaining field comparisons."""
        if isinstance(f, bool):
            return f
        if isinstance(f, Atom):
            return (f.op == "=") == equal if f.poly in tests else f
        return logical(f.op, tuple(_Reduction._assign(a, tests, equal) for a in f.args))

    def _field(self, kind, x, f):
        # Split on Boolean phase tests so that the real solver never introduces
        # order predicates on the vector-space sort.
        polys = list(polynomials(f))
        if not any(x in p.free_symbols for p in polys):
            return f
        phase = next((p for p in polys if p.free_symbols & self.phases), None)
        if phase is None:
            return self.rcf.project(kind, x, f)
        self.splits += 1
        if self.splits > 512:
            raise LimitExceeded("Слишком много сочетаний фазовых условий при исключении числа.")
        yes, no = (self._field(kind, x, self._assign(f, {phase}, b)) for b in (True, False))
        if yes == no:
            return yes
        test = Atom(phase, "=")
        return combine("or", (combine("and", (test, yes)), combine("and", (negate(test), no))))

    def eliminate(self, f):
        if isinstance(f, (bool, Atom)):
            return f
        if isinstance(f, Logic):
            return logical(f.op, tuple(self.eliminate(a) for a in f.args))
        body = self.eliminate(f.body)
        x = f.variable
        roots = []
        forced = False
        if x in self.phases:
            active = list(dict.fromkeys(p for p in polynomials(body) if x in p.free_symbols))
            # A required equality (or a failed disequality in a universal
            # disjunction) singles out the only point we need to check.
            op, rel = ("and", "=") if f.kind == "exists" else ("or", "!=")
            if isinstance(body, Logic) and body.op == op:
                for clause in body.args:
                    if isinstance(clause, Atom) and clause.op == rel and clause.poly in active:
                        active = [clause.poly]
                        forced = True
                        break
            for p in active:
                roots.append((-p.xreplace({x: sp.S.Zero}) / p.coeff(x)).expand())
            # Besides these finitely many possible equalities there is always
            # a phase outside their union. The vector space is infinite.
            values = [] if forced else [self._assign(body, set(active), False)]
            values.extend(substitute(body, {x: t}) for t in roots)
            result = combine("or" if f.kind == "exists" else "and", values)
        else:
            result = self._field(f.kind, x, body)
        if self.trace:
            self.steps.append({"variable": str(x), "kind": f.kind, "phase": x in self.phases,
                               "body": render(body), "roots": [pretty(t) for t in roots],
                               "forced": forced, "result": render(result)})
        return result


def calculate(params, *, trace=True):
    """Return a parseable formula and, optionally, the exact reduction steps."""
    if (not isinstance(params, dict) or params.keys() - {"mode", "formula", "phases"}
            or params.get("mode", "phase") != "phase"
            or not all(isinstance(v, str) for v in params.values())):
        raise ValueError("Ожидаются формула и имена алгебраических фаз.")
    formula = params.get("formula", "")
    names = _phase_names(params.get("phases", "t,s"))
    phases = set(names)
    try:
        tree, calls = _read(formula, phases)
        reduction = _Reduction(phases, calls, trace)
        translated = reduction.translate(tree)
        result = render(reduction.eliminate(translated))
        return {"mode": "phase", "formula": formula, "phases": list(map(str, names)),
                "atoms": reduction.atoms, "steps": reduction.steps, "result": result,
                "translated": render(translated) if trace else None}
    except RecursionError as exc:
        raise LimitExceeded("Слишком глубокое дерево разбора фаз.") from exc


def demonstration(data):
    lines = [data["formula"], "Алгебраические фазы — " + ", ".join(data["phases"])]
    for atom in data["atoms"]:
        lines += [atom["input"], "№    M    Re c    Im c"]
        lines.extend(f"{i}    " + "    ".join(row) for i, row in enumerate(atom["terms"], 1))
        lines.append(f"Проверено разбиений — {atom['partitions']}")
        for case in atom["cases"]:
            blocks = " | ".join(",".join(map(str, b)) for b in case["blocks"])
            lines.append(f"{blocks}    →    {case['condition']}")
        lines.append("Условие    " + atom["result"])
    if data["translated"] is not None:
        lines.append("После разделения равенств    " + data["translated"])
    for step in data["steps"]:
        lines.append(f"{step['kind']} {step['variable']}. ({step['body']})")
        if step["phase"] and step["roots"]:
            label = "Вынужденная подстановка" if step["forced"] else "Подстановки и все прочие фазы"
            lines.append(label + "    " + ", ".join(step["roots"]))
        lines.append("Итог шага    " + step["result"])
    lines.append("Ответ    " + data["result"])
    return "\n".join(lines)
