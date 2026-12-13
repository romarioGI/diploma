"""QE over a ring of definable functions with exact geometric observations.

See research/function-algebras-qe.md. Pointwise real QE gives truth vectors,
then a finite partition calculation eliminates the whole function.
"""
import argparse
from dataclasses import dataclass
from itertools import product
import re

import sympy as sp

from .algebra import LimitExceeded, SIGNS
from .engine import (Elimination, _linear_intervals, combine, condition,
                     negate, polynomials, project_witness, substitute)
from .syntax import Atom, Formula, Logic, Quantifier, parse_term, parse_with_symbols, render


def _symbols(body):
    return set().union(*(p.free_symbols for p in polynomials(body)))


def _check_matrix(body):
    if isinstance(body, Quantifier):
        raise ValueError("Все кванторы должны идти перед формулой.")
    if isinstance(body, Logic):
        for arg in body.args:
            _check_matrix(arg)


@dataclass(frozen=True)
class Observation:
    event: Formula
    index: int  # positive = volume dimension, 0 = Euler characteristic, negative = count test


@dataclass
class Split:
    guard: Formula
    # (truth vector, dimension or 0, top mass, capped count) per piece
    pieces: list
    unknowns: list


_CALL = re.compile(r"\b(vol[0-9]+|many[0-9]+|dim[0-9]+|every|chi|bijection)\s*\(")
_MOD = re.compile(r"\b(mod[0-9]+)\s*\(")


class _Problem:
    def __init__(self, formula, dimension, trace, integers):
        self.m = dimension
        self.rcf = Elimination(False, "isolate")
        self.tags = {}
        self.prefix = "qeAux"
        while self.prefix in formula:
            self.prefix += "X"
        self.next_id = 0
        self.functions = set()
        self.regions = {}
        self.steps = 0
        self.trace = trace
        self.frames = []
        self.integers = integers
        self.extended = bool(integers or _MOD.search(formula) or
                             re.search(r"\b(?:chi|bijection)\s*\(", formula))
        self.reading = False
        self.moduli = {}
        self.current = {}

    def fresh(self):
        self.next_id += 1
        return sp.Symbol(self.prefix + str(self.next_id))

    def observe(self, event, index):
        if index == 0:
            self.extended = True
        # Keep a type tag for constant observations until the extended
        # grammar has checked that chi and volume never share an atom.
        if not (self.reading and self.extended and index >= 0):
            if event is False:
                return sp.S.Zero
            if event is True:
                return sp.S.One if index <= 0 or index == self.m else sp.S.Zero
        obs = Observation(event, index)
        if obs not in self.tags:
            self.tags[obs] = self.fresh()
        return self.tags[obs]

    def count(self, event, n):
        if n == 0:
            return True
        return condition(self.observe(event, -n), SIGNS[">"])

    def _event(self, text):
        event, names = parse_with_symbols(text)
        _check_matrix(event)
        self.functions.update(names)
        return self.rcf.eliminate(event)

    def _dimension(self, event, d):
        if not 0 <= d <= self.m:
            raise ValueError("Размерность события должна лежать между 0 и m.")
        if d:
            return condition(self.observe(event, d), SIGNS[">"])
        if self.m > 256:
            raise LimitExceeded("Слишком много размерностей для перебора.")
        return combine("and", [self.count(event, 1)] +
                       [negate(self._dimension(event, j)) for j in range(1, self.m+1)])

    def _observation(self, name, args):
        if name == "bijection":
            if args.count(",") != 1 or self.m > 8:
                raise ValueError("Нужны два события через запятую, размерность куба до 8.")
            a, b = map(self._event, args.split(","))
            # Equating the positive dimension flags also covers finite sets,
            # including the empty set, where chi is exactly the cardinality.
            tests = [f"({self.observe(a, 0)} = {self.observe(b, 0)})"]
            for j in range(1, self.m+1):
                tests.append(f"({self.observe(a, j)} > 0 <-> {self.observe(b, j)} > 0)")
            return " and ".join(tests)
        event = self._event(args)
        if name == "every":
            return render(negate(self.count(negate(event), 1)))
        if name == "chi":
            return str(self.observe(event, 0))
        if name.startswith("many"):
            n = int(name[4:])
            if n < 1:
                raise ValueError("Для manyN требуется N ≥ 1.")
            return render(self.count(event, n))
        j = int(name[3:])
        if name.startswith("dim"):
            return render(self._dimension(event, j))
        if not 1 <= j <= self.m:
            raise ValueError("Индекс объёма должен лежать от 1 до размерности куба.")
        return str(self.observe(event, j))

    @staticmethod
    def _calls(text, pattern, replace):
        chunks, start = [], 0
        while match := pattern.search(text, start):
            chunks.append(text[start:match.start()])
            depth, end = 1, match.end()
            while depth and end < len(text):
                depth += (text[end] == "(") - (text[end] == ")")
                end += 1
            if depth:
                raise ValueError("Не закрыта скобка наблюдения.")
            chunks.append("(" + replace(match[1], text[match.end():end-1]) + ")")
            start = end
        return "".join(chunks) + text[start:]

    def _mod(self, name, arg):
        k = int(name[3:])
        if k < 2:
            raise ValueError("Для modN требуется N ≥ 2.")
        self.extended = True
        tag = self.fresh()
        # Comparing with zero retains the term as the atom's polynomial and
        # records its variables before cancellation, including in nested modN.
        inner = self._calls(arg, _MOD, self._mod)
        atom, names = parse_with_symbols(f"({inner}) = 0")
        chi = {v for obs, v in self.tags.items() if obs.index == 0}
        if names - self.integers - self.moduli.keys() - chi:
            raise ValueError("Аргумент modN должен быть целым.")
        self.moduli[tag] = (k, atom.poly)
        return str(tag)

    def read(self, text):
        self.reading = True
        text = self._calls(text, _CALL, self._observation)
        text = self._calls(text, _MOD, self._mod)
        self.reading = False
        body, scalars = parse_with_symbols(text)
        prefix = []
        while isinstance(body, Quantifier):
            prefix.append((body.kind, body.variable))
            body = body.body
        _check_matrix(body)
        if self.functions & (scalars | self.integers):
            raise ValueError("Переменная не может одновременно быть функцией и числом.")
        if len(set(v for _, v in prefix)) != len(prefix):
            raise ValueError("Используйте разные имена связанных переменных.")
        if self.extended:
            if self.m > 8:
                raise LimitExceeded("Режим с целыми числами допускает размерность до 8.")
            return prefix, body
        return prefix, self.rcf.eliminate(body)

    def simplify_event(self, event):
        """Detect empty/universal regions in the space of pointwise values."""
        if isinstance(event, bool):
            return event
        if event not in self.regions:
            reduced = event
            for sign in (False, True):
                test = event
                for x in sorted(_symbols(event), key=str):
                    test = self.rcf.project("forall" if sign else "exists", x, test)
                if test is sign:
                    reduced = sign
                    break
            self.regions[event] = reduced
        return self.regions[event]

    def partition(self, x, events):
        """Each nonempty region has the same possible bit vectors at every point."""
        regions = [(True, ())]
        for bits in product((False, True), repeat=len(events)):
            row = combine("and", (e if b else negate(e) for b, e in zip(bits, events)))
            possible = self.simplify_event(self.rcf.project("exists", x, row))
            if possible is False:
                continue
            refined = []
            for old, options in regions:
                for allowed in (False, True):
                    part = combine("and", (old, possible if allowed else negate(possible)))
                    part = self.simplify_event(part)
                    if part is not False:
                        refined.append((part, options + (bits,) if allowed else options))
            regions = refined
            if len(regions) > 256:
                raise LimitExceeded("Слишком много типов допустимых значений функции.")
        if self.trace:
            self.current["events"] = [render(e) for e in events]
            self.current["regions"] = [
                {"condition": render(region), "options": [
                    "".join("1" if b else "0" for b in bits) for bits in opts]}
                for region, opts in regions
            ]
        return regions

    def splits(self, region, options, levels, cap):
        """Enumerate all realizable observations of a partition of region."""
        if not cap and len(levels) == 1 and levels[0] == self.m:
            # Only ambient volume is visible. Zero-volume pieces can absorb
            # arbitrary null sets, so the closed simplex suffices, even if
            # the entire region is null. No need to enumerate its faces.
            unknowns = [self.fresh() for _ in options[1:]]
            rest = self.observe(region, self.m) - sum(unknowns)
            masses = [*unknowns, rest]
            guard = combine("and", (condition(v, SIGNS[">="]) for v in masses))
            yield Split(guard, [(b, self.m, v, 0) for b, v in zip(options, masses)], unknowns)
            return
        # When only counts are requested, the saturated case includes all
        # infinite sets. With volumes but no counts, level 0 also hides all
        # dimensions below the lowest observed one.
        if (cap + 1) ** len(options) > 100_000:
            raise LimitExceeded("Слишком много вариантов распределения точек.")
        small = combine("and", (condition(self.observe(region, j), SIGNS["="]) for j in levels))
        if small is not False:
            for sizes in product(range(cap + 1), repeat=len(options)):
                lower = sum(sizes)
                guard = combine("and", (small, self.count(region, lower),
                                        True if cap in sizes else negate(self.count(region, lower + 1))))
                if guard is not False:
                    yield Split(guard, [(b, 0, sp.S.Zero, n) for b, n in zip(options, sizes)], [])
        for d in levels:
            total = self.observe(region, d)
            if total == 0:
                continue
            choices = [(0, n) for n in range(cap + 1)]
            choices += [(j, cap) for j in levels if j <= d]
            if len(choices) ** len(options) > 100_000:
                raise LimitExceeded("Слишком много вариантов распределения объёмов.")
            for spec in product(choices, repeat=len(options)):
                top = [i for i, (j, _) in enumerate(spec) if j == d]
                if not top:
                    continue
                last = top[-1]
                rest = total
                pieces, unknowns = [], []
                guards = [condition(total, SIGNS[">"])]
                for i, (bits, (j, n)) in enumerate(zip(options, spec)):
                    if j == 0:
                        volume = sp.S.Zero
                    elif i == last:
                        volume = rest
                    else:
                        volume = self.fresh()
                        unknowns.append(volume)
                        if j == d:
                            rest -= volume
                    if j:
                        guards.append(condition(volume, SIGNS[">"]))
                    pieces.append((bits, j, volume, n))
                yield Split(combine("and", guards), pieces, unknowns)

    def exists(self, x, body):
        used = _symbols(body)
        active = {tag: obs for obs, tag in self.tags.items()
                  if tag in used and x in _symbols(obs.event)}
        if not active:
            return body
        if isinstance(body, Atom) and body.poly in active:
            obs = active[body.poly]
            if obs.index < 0 and body.op in (">", "<="):
                # Definable selection realizes the largest possible event,
                # or the smallest one when a cardinality bound is negated.
                largest = body.op == ">"
                self.current["shortcut"] = ("Для порога достаточно наибольшего возможного события."
                                            if largest else "Для верхней границы достаточно наименьшего события.")
                event = self.rcf.project("exists" if largest else "forall", x, obs.event)
                test = self.count(self.simplify_event(event), -obs.index)
                return test if largest else negate(test)
        events = list(dict.fromkeys(o.event for o in active.values()))
        if len(events) > 7:
            raise LimitExceeded("Для одного шага допускается не более семи разных событий.")
        levels = [o.index for o in active.values() if o.index > 0]
        cap = max([0] + [-o.index for o in active.values()])
        # If both counts and volumes are observed, even a curve inside a
        # surface differs from a finite set and must be represented.
        levels = range(1 if cap else min(levels), self.m + 1) if levels else ()
        if levels and levels.stop - levels.start > 256:
            raise LimitExceeded("Слишком много размерностей для перебора.")
        regions = self.partition(x, events)
        cases = []
        size = 1
        for region, opts in regions:
            choices = []
            for split in self.splits(region, opts, levels, cap):
                choices.append(split)
                if size * len(choices) > 40_000 - self.steps:
                    raise LimitExceeded("Превышен лимит разбиений. Ответ не вычислен.")
            if not choices:
                return False
            cases.append(choices)
            size *= len(choices)
        answers = []
        for allocation in product(*cases):
            self.steps += 1
            values = {}
            for i, event in enumerate(events):
                pieces = [(d, v, n) for part in allocation for bits, d, v, n in part.pieces
                          if bits[i]]
                dimension = max((d for d, _, _ in pieces), default=0)
                count = sum(n for _, _, n in pieces)
                mass = sum((v for d, v, _ in pieces if d == dimension), sp.S.Zero)
                for tag, obs in active.items():
                    if obs.event != event:
                        continue
                    if obs.index < 0:
                        values[tag] = sp.S.One if count >= -obs.index else sp.S.Zero
                    else:
                        values[tag] = mass if dimension == obs.index else sp.S.Zero
            test = substitute(body, values)
            if test is False:
                continue
            alternatives = test.args if isinstance(test, Logic) and test.op == "or" else (test,)
            for alternative in alternatives:
                branch = combine("and", [alternative] + [part.guard for part in allocation])
                for part in allocation:
                    for z in part.unknowns:
                        branch = project_witness(self.rcf, z, branch)
                if branch is True:
                    return True
                if branch is not False:
                    answers.append(branch)
        return combine("or", answers)

    def show(self, body, *, render_event=render):
        used = _symbols(body)
        terms = {}
        for obs, tag in self.tags.items():
            if tag not in used:
                continue
            name = "vol" + str(obs.index) if obs.index > 0 else "many" + str(-obs.index)
            terms[str(tag)] = f"{name}({render_event(obs.event)})"
        result = render(body)
        # A cardinal observation is Boolean and occurs only as a sign test.
        def replace(m):
            name, rel = m.groups()
            label = terms[name]
            if label.startswith("vol"):
                return label + (rel or "")
            if rel in (" > 0", " != 0"):
                return label
            if rel in (" <= 0", " = 0"):
                return "(not " + label + ")"
            raise ArithmeticError("Нарушена форма проверки числа точек.")
        return re.sub(r"\b(" + self.prefix + r"\d+)\b( (?:>|<=|!=|=) 0\b)?", replace, result)


def _integers(value):
    if not isinstance(value, str):
        raise ValueError("Ожидается список имён целых переменных через запятую.")
    if not value.strip():
        return set()
    names = [name.strip() for name in value.split(",")]
    if any(not name.isidentifier() or not name[0].isalpha()
           or parse_term(name) != sp.Symbol(name) for name in names):
        raise ValueError("Укажите имена целых переменных через запятую.")
    return set(map(sp.Symbol, names))


def _solve(formula, dimension, integers, trace, *, render_event=render):
    if type(dimension) is not int or dimension < 1:
        raise ValueError("Размерность должна быть положительным целым числом.")
    if not isinstance(formula, str):
        raise ValueError("Ожидалась формула.")
    names = _integers(integers)
    problem = _Problem(formula + " " + integers, dimension, trace, names)
    prefix, body = problem.read(formula)
    if problem.extended:
        from .euler import solve
        result = solve(problem, prefix, body, render_event=render_event)
    else:
        for kind, x in reversed(prefix):
            start = problem.steps
            problem.current = {"quantifier": kind, "variable": str(x),
                               "sort": "функция" if x in problem.functions else "вещественное число"}
            if x in problem.functions:
                body = (problem.exists(x, body) if kind == "exists"
                        else negate(problem.exists(x, negate(body))))
            else:
                body = problem.rcf.project(kind, x, body)
            if trace:
                problem.current["cases"] = problem.steps - start
                intermediate = problem.show(_linear_intervals(body))
                problem.current["result"] = (intermediate if len(intermediate) <= 20_000 else
                    f"Различных многочленов после шага — {len(set(polynomials(body)))}")
                problem.frames.append(problem.current)
        result = problem.show(_linear_intervals(body), render_event=render_event)
    return dict(mode="functions", formula=formula, result=result, dimension=dimension,
                steps=problem.frames, euler=problem.extended, integers=sorted(map(str, names)))


def calculate(params, *, trace=True):
    if params.keys() - {"mode", "formula", "dimension", "integers"}:
        raise ValueError("Неизвестный параметр кольца функций.")
    dim = params.get("dimension", "1")
    if not re.fullmatch(r"[0-9]+", dim):
        raise ValueError("Размерность должна быть положительным целым числом.")
    return _solve(params.get("formula", ""), int(dim), params.get("integers", ""), trace)


def demonstration(data):
    lines = [data["formula"], f"Куб [0,1] в размерности {data['dimension']}"]
    for step in data["steps"]:
        lines.append("Исключаем {quantifier} {variable} ({sort})".format(**step))
        if step.get("events"):
            lines.append("  Поточечные события по порядку")
            lines.extend(f"    {i}. {e}" for i, e in enumerate(step["events"], 1))
            lines.append("  Условие на точку | Допустимые наборы истинности")
            for row in step["regions"]:
                lines.append(f"    {row['condition']} | {', '.join(row['options'])}")
        if step.get("cases"):
            lines.append(f"  Рассмотрено разбиений — {step['cases']}")
        if step.get("profiles"):
            lines.append(f"  Частей с неизвестными мерами и характеристикой — {step['profiles']}")
        if step.get("witness"):
            lines.append("  " + ("Пример" if step["quantifier"] == "exists" else "Контрпример"))
            lines.append("  Набор | Размерность | Мера или число точек | χ")
            for row in step["witness"]:
                lines.append("  {bits} | {dimension} | {measure} | {chi}".format(**row))
        if step.get("shortcut"):
            lines.append("  " + step["shortcut"])
        lines.append("  После шага — " + step["result"])
    return "\n".join([*lines, "Ответ    " + data["result"]])


def eliminate(formula: str, *, dimension: int = 1, demo: bool = False, integers: str = "") -> str:
    """Eliminate a prenex prefix over functions, real and optionally integer scalars."""
    data = _solve(formula, dimension, integers, demo)
    if demo:
        print(demonstration(data))
    return data["result"]


def main():
    parser = argparse.ArgumentParser(description="Кванторы по определимым функциям на кубе.")
    parser.add_argument("formula")
    parser.add_argument("--dimension", type=int, default=1)
    parser.add_argument("--integers", default="", help="имена целых переменных через запятую")
    parser.add_argument("--demo", action="store_true", help="показать таблицы и шаги элиминации")
    args = parser.parse_args()
    try:
        data = _solve(args.formula, args.dimension, args.integers, args.demo)
        print(demonstration(data) if args.demo else data["result"])
    except (ValueError, ArithmeticError, RecursionError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
