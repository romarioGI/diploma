"""QE for local Nash operators on the cube, in the observational syntax.

A finite history can replace a bound operator only when its input terms are
fixed before the operator is chosen (or computed from its own earlier calls).
Otherwise we use the operator's complete tuple of probes. Free operators are
never quantified. All projections are exact, subject to resource limits.
"""
from collections.abc import Mapping
from functools import lru_cache
import re

import sympy as sp

from . import functions, operators
from .algebra import LimitExceeded, SIGNS
from .engine import combine, negate, substitute, polynomials
from .nash_finite import compatible
from .nash_identity import power
from .nash_rcf import Projection, forced, parts
from .syntax import Atom, Logic, parse_term, parse_with_symbols, pretty, render

_CALLS = functions._Problem._calls


class _Reduction:
    def __init__(self, formula, degrees, integers):
        if not isinstance(formula, str) or not isinstance(degrees, Mapping) or not degrees:
            raise ValueError("Нужны формула и объявления операторов.")
        if any(type(d) is not int or d < 1 for d in degrees.values()):
            raise ValueError("Граница полной степени должна быть положительным целым числом.")
        operators.coefficient_names(formula, {name: 0 for name in degrees}, integers=integers)
        self.degrees = dict(degrees)
        self.proj = Projection()
        self.formula = formula
        self.integers = integers
        self.stem = "qeNash"
        taken = " ".join([formula, integers, *degrees])
        while self.stem in taken:
            self.stem += "X"
        self.calls, self.names, self.arguments = {}, {}, set()
        self.prefix = []
        self.position = {}
        tail = operators._normalize_tex(formula).strip()
        while binder := operators._BINDER.match(tail):
            kind, name = binder.groups()
            if name in self.position or not parse_term(name).is_Symbol:
                raise ValueError("Используйте разные имена связанных переменных.")
            self.position[name] = len(self.prefix)
            self.prefix.append(({"∃": "exists", "∀": "forall"}.get(kind, kind), name))
            tail = tail[binder.end():]
        if not tail or re.search(r"\b(?:forall|exists)\b|∀|∃", tail):
            raise ValueError("Кванторы ставятся в начале формулы, после каждого имени нужна точка.")
        # Within a homogeneous block move ordinary variables to the
        # outside. Their values then serve as known interpolation nodes.
        start = 0
        while start < len(self.prefix):
            end = start+1
            while end < len(self.prefix) and self.prefix[end][0] == self.prefix[start][0]:
                end += 1
            self.prefix[start:end] = sorted(self.prefix[start:end], key=lambda q: q[1] in degrees)
            start = end
        self.position = {name: i for i, (_, name) in enumerate(self.prefix)}
        pattern = re.compile(r"\b("+"|".join(map(re.escape, degrees))+r")\s*\(")

        def apply(name, text, depth=0):
            if depth >= 8:
                raise LimitExceeded("Допускается до восьми вложенных вызовов.")
            arg = _CALLS(text, pattern, lambda n, a: apply(n, a, depth+1))
            _, used = parse_with_symbols("("+arg+")=0")
            self.arguments.update(used)
            if set(map(str, used)) & degrees.keys():
                raise ValueError("Для оператора требуется один аргумент.")
            return str(self.call(name, parse_term(arg)))

        observations = []
        def observe(name, text):
            arg = _CALLS(text, pattern, apply)
            observations.append((name, arg))
            return name+"("+arg+")"
        self.body = _CALLS(tail, functions._CALL, observe)
        if degrees.keys() & set(operators._WORD.findall(self.body)):
            raise ValueError("Оператор допустим только внутри наблюдения.")
        # Validate even letters lost to cancellation inside arguments.
        skeleton = _CALLS(self.body, functions._CALL, lambda n, a: "1")
        if self.arguments & (functions._integers(integers) |
                {sp.Symbol(n) for n in operators._WORD.findall(skeleton)}):
            raise ValueError("Переменная не может одновременно быть функцией и числом.")
        self.point = None
        if len(observations) == 1:
            name, arg = observations[0]
            if ((name == "every" or re.fullmatch("many[1-9][0-9]*", name))
                    and self.body.strip() == f"({name}({arg}))"):
                event, used = parse_with_symbols(arg)
                functions._check_matrix(event)
                if used & functions._integers(integers):
                    raise ValueError("В поточечном условии нельзя использовать целую переменную.")
                self.point = name, self.proj.eliminate(event)

    def call(self, name, arg):
        key = name, arg
        if key not in self.names:
            z = sp.Symbol(self.stem+str(len(self.names)))
            self.names[key] = z
            self.calls[z] = key
        return self.names[key]

    def probes(self, name):
        size = self.degrees[name]**2+1
        if size > 4096:
            raise LimitExceeded("Слишком много проб для полного кода оператора.")
        return [self.call(name, sp.Integer(i)) for i in range(size)]

    def level(self, z):
        if z not in self.calls:
            return self.position.get(str(z), -1)
        name, arg = self.calls[z]
        return max([self.position.get(name, -1), *map(self.level, arg.free_symbols)])

    def live(self, event):
        seen = set()
        def visit(z):
            if z in seen or z not in self.calls:
                return
            seen.add(z)
            for x in self.calls[z][1].free_symbols:
                visit(x)
        for p in polynomials(event):
            for z in p.free_symbols:
                visit(z)
        return [z for z in self.calls if z in seen]

    def source(self, text):
        @lru_cache(None)
        def term(z):
            name, arg = self.calls[z]
            args = {v: sp.Symbol(term(v)) for v in arg.free_symbols if v in self.calls}
            if name in self.position or self.level(z) >= 0:
                raise ArithmeticError("В ответ попала связанная переменная.")
            return name+"("+pretty(arg.xreplace(args))+")"
        return re.sub(r"\b"+self.stem+r"[0-9]+\b", lambda m: term(sp.Symbol(m[0])), text)

    def eliminate_values(self, kind, event, name, values):
        # The dual formula quantifies a *compatible* counterexample.
        matrix = event if kind == "exists" else negate(event)
        pairs = [(self.calls[v][1], v) for v in values]
        while pivot := forced(matrix, values):
            x, value = pivot
            matrix = substitute(matrix, {x: value})
            pairs = [(a.xreplace({x: value}).expand(), b.xreplace({x: value}).expand())
                     for a, b in pairs]
            values.remove(x)
        if matrix is not False:
            guard = compatible(self.degrees[name], pairs, self.proj)
            matrix = guard if matrix is True else combine("and", (matrix, guard))
            matrix = self.proj.block("exists", values, matrix)
        return matrix if kind == "exists" else negate(matrix)

    def identity(self, event, name, x, y):
        """Try ∃T ∀x (T(x)^n=q(x) and T(r_i)=u_i and independent conditions)."""
        others = [v for v in self.live(event) if self.calls[v][0] == name and v != y]
        forbidden = {x, y, *others}
        if any(self.calls[v][1].free_symbols & forbidden for v in others):
            return None
        pairs, residual, main = [], [], None
        for atom in parts(event):
            involved = functions._symbols(atom) & forbidden
            if involved <= {x}:
                residual.append(self.proj.block("forall", [x], atom))
                continue
            if not isinstance(atom, Atom) or atom.op != "=":
                return None
            if y in involved and main is None and not involved.intersection(others):
                p = sp.Poly(atom.poly, y)
                if not p.LC().is_Rational or any(p.nth(i) for i in range(1, p.degree())):
                    return None
                main = p.degree(), -p.TC()/p.LC()
            elif len(involved) == 1 and next(iter(involved)) in others:
                v, = involved
                pivot = forced(atom, [v])
                if not pivot:
                    return None
                pairs.append((self.calls[v][1], pivot[1]))
            else:
                return None
        if main is None:
            return None
        test = power(self.degrees[name], *main, x, pairs)
        return None if test is None else combine("and", [test, *residual])

    def argument(self, kind, x, event, i, affected):
        """Eliminate an argument in a universal identity or a line comparison."""
        if len(affected) != 1:
            return None
        y, = affected
        name, arg = self.calls[y]
        if arg != x:
            return None
        d = self.degrees[name]
        if (kind == "forall" and i and self.prefix[i-1] == ("exists", name)
                and all(self.calls[z][0] == name or self.level(z) < i-1
                        for z in self.live(event))):
            ans = self.identity(event, name, x, y)
            if ans is not None:
                return ans, 2, "Условие существования аналитического корня с заданными значениями."
        if kind == "forall" and all(isinstance(a, Atom) and a.op == "=" for a in parts(event)):
            tests = []
            for a in parts(event):
                n = sp.Poly(a.poly, x, y).total_degree()
                if d*n > 4096:
                    raise LimitExceeded("Слишком много узлов для проверки тождества.")
                for j in range(d*n+1):
                    r = sp.Integer(j)
                    tests.append(substitute(a, {x: r, y: self.call(name, r)}))
            return combine("and", tests), 1, "Тождество проверено в числе узлов, превышающем степень результанта."
        if d == 1:
            p, q = self.probes(name)
            linear = substitute(event, {y: p+(q-p)*x})
            return self.proj.block(kind, [x], linear), 1, "Отклик первой степени аффинен."
        if d == 2 and isinstance(event, Atom):
            c = event.poly.diff(y)
            if c.is_Rational and c:
                line = (y-event.poly/c).expand()
                if not line.diff(x, 2):
                    from .nash_range import compare
                    op = event.op if c > 0 else {"<":">", ">":"<", "<=":">=", ">=":"<="}.get(event.op, event.op)
                    ans = compare(self.probes(name), line.diff(x), line.subs(x, 0), op, kind)
                    if ans is not None:
                        return ans, 1, "Сравнение с прямой на ветви, заданной пятью пробами."
        return None

    def pointwise(self, dimension, trace):
        observation, event = self.point
        steps = []
        i = len(self.prefix)-1
        while i >= 0:
            kind, name = self.prefix[i]
            x = sp.Symbol(name)
            operator = name in self.degrees
            affected = [v for v in self.live(event) if self.level(v) == i]
            delta = 1
            if operator and all(self.calls[v][0] == name for v in affected):
                if affected:
                    event = self.eliminate_values(kind, event, name, affected)
                note = "Для всех вызовов требуется один совместимый отклик."
            elif not affected:
                event = self.proj.block(kind, [x], event)
                note = "Поточечная проекция по вещественному аргументу."
            elif not operator and (answer := self.argument(kind, x, event, i, affected)):
                event, delta, note = answer
            else:
                return None
            if trace:
                if delta == 2:
                    kind, name = "exists", self.prefix[i-1][1]+" ∀"+name
                    sort = "оператор Нэша и функция"
                else:
                    sort = "оператор Нэша" if operator else "функция"
                steps.append(dict(quantifier=kind, variable=name, sort=sort,
                                  shortcut=note, result=render(event), cases=0))
            i -= delta
        result = render(event) if isinstance(event, bool) else observation+"("+self.source(render(event))+")"
        if trace and steps:
            steps[-1]["result"] = result
        return dict(formula=self.formula, dimension=dimension, steps=steps, result=result,
                    integers=sorted(map(str, functions._integers(self.integers))), euler=False, mode="nash")

    def global_formula(self, dimension, trace):
        """Reduce to ordinary function observations, including volume and Euler."""
        bound = {n for _, n in self.prefix if n in self.degrees}
        active = {name: [] for name in bound}
        complete = set()
        for v, (name, arg) in list(self.calls.items()):
            if name in bound:
                active[name].append(v)
                if any(self.level(z) >= self.position[name] or
                       (z in self.calls and self.level(z) >= 0) for z in arg.free_symbols):
                    complete.add(name)
            elif self.level(v) >= 0:
                complete.add(name)
        codes = {name: self.probes(name) for name in sorted(complete)}
        dynamic = {z for z, (owner, _) in self.calls.items() if owner in codes
                   and z not in codes[owner] and self.level(z) >= 0}

        def event(text):
            original, used = parse_with_symbols(text)
            functions._check_matrix(original)
            if not (used & dynamic):
                return text
            matrix = self.proj.eliminate(original)
            live = [z for z in self.live(matrix) if z in dynamic]
            tests = [matrix]
            for owner, probes in codes.items():
                extra = [v for v in live if self.calls[v][0] == owner]
                if extra:
                    pairs = [(self.calls[v][1], v) for v in probes + extra]
                    tests.append(compatible(self.degrees[owner], pairs, self.proj))
            return render(self.proj.block("exists", live, combine("and", tests)))

        def observe(name, arg):
            return name+"("+",".join(event(s) for s in arg.split(","))+")"
        body = _CALLS(self.body, functions._CALL, observe)
        prefix = []
        guards = []
        for kind, name in self.prefix:
            if name not in bound:
                prefix.append((kind, name))
                continue
            values = codes.get(name, active[name])
            pairs = [(self.calls[v][1], v) for v in values]
            guard = compatible(self.degrees[name], pairs, self.proj)
            prefix.extend((kind, str(v)) for v in values)
            if guard is not True:
                guards.append((kind, render(guard)))
        for kind, test in reversed(guards):
            op = "and" if kind == "exists" else "->"
            body = f"every({test}) {op} ({body})"
        translated = "".join(f"{kind} {v}. " for kind, v in prefix)+body
        data = functions._solve(translated, dimension, self.integers, trace)
        data["result"] = self.source(data["result"])
        return data


def calculate(formula, degrees, *, dimension=1, integers="", trace=True):
    """Eliminate all binders in a prenex formula; leave free calls in source syntax."""
    if type(dimension) is not int or dimension < 1:
        raise ValueError("Размерность должна быть положительным целым числом.")
    task = _Reduction(formula, degrees, integers)
    if all(d == 1 for d in degrees.values()):
        data = operators.calculate(formula, degrees, dimension=dimension, integers=integers,
                                   trace=trace, output="source")
    else:
        data = task.pointwise(dimension, trace) if task.point is not None else None
        if data is None:
            data = task.global_formula(dimension, trace)
    uses = set(re.findall(r"\b"+task.stem+r"[0-9]+\b", data["formula"]+" "+str(data["steps"])))
    calls = {}
    for z, (owner, arg) in reversed(list(task.calls.items())):
        if str(z) in uses:
            calls[str(z)] = owner+"("+pretty(arg)+")"
            uses.update(map(str, arg.free_symbols))
    return dict(data, mode="nash", source_formula=formula, degrees=dict(degrees),
                calls=dict(reversed(list(calls.items()))))


def eliminate(formula, degrees, *, dimension=1, integers="", demo=False):
    data = calculate(formula, degrees, dimension=dimension, integers=integers, trace=demo)
    if demo:
        from .application import demonstration
        print(demonstration(data))
    return data["result"]
