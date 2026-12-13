"""Compile a fragment of real analysis into the ordered ring language.

No series is truncated. Each quantified phase is represented by ONE point
of the circle, shared by every occurrence in its lexical scope.
"""
from dataclasses import dataclass
from math import comb, gcd, lcm
from functools import lru_cache

import sympy as sp

from .algebra import LimitExceeded
from .convergence import MixedRadii, convergence_locus, phase_polynomial, regular_parts
from .generating import fourier_parts, validated
from .syntax import Atom, Logic, Quantifier, pretty
from . import parametric as param

# Uninterpreted calls prevent floating-point evaluation and preserve arguments.
_CALL = {name: sp.Function(name) for name in (
    "sin", "cos", "fcos", "fsin", "exp", "taylor", "converges",
    "paired", "sum_is", "power_sum", "power_converges",
)}
_PAIRED = (_CALL["paired"], _CALL["sum_is"])
_POWER = (_CALL["power_sum"], _CALL["power_converges"])
_MAX_ORDER = 64
_MAX_COPIES = 128


def make_function(name, args):
    arg = args[0]
    if arg.has(sp.Function):
        raise ValueError("Вложенные вызовы функций пока не поддерживаются.")
    if name != "taylor":
        # Frequencies are fixed rational numbers, never symbolic parameters.
        if arg != 0 and (not arg.free_symbols or
                         sp.Poly(arg, *sorted(arg.free_symbols, key=str)).total_degree() != 1
                         or arg.as_coeff_add()[0] != 0):
            raise ValueError("Аргумент должен быть однородной линейной формой над ℚ.")
    if name == "converges":
        if len(args) != 4:
            raise ValueError("Используйте converges(x,[Pa],[Pb],[Q]).")
        param.validate_lists(*args[1:])
        seqs = [sp.Tuple(*a) for a in args[1:]]
        if any(s.free_symbols for s in seqs):
            return _CALL["paired"](arg, *seqs)
        test = _CALL[name](arg, *seqs)
        try:
            _locus_data(test)
        except MixedRadii:
            return _CALL["paired"](arg, *seqs)
        return test
    if name in ("sin", "cos", "exp"):
        if len(args) != 1:
            raise ValueError(f"{name} принимает один аргумент.")
        return _CALL[name](arg)
    if name != "taylor" and len(args) == 2:
        r = args[1]
        if not r.is_Rational or abs(r) >= 1:
            raise ValueError("Для геометрического ряда требуется рациональное |r| < 1.")
        p, q = (0, r), (1, -r)
    elif len(args) == 3:
        p, q = args[1:]
    else:
        raise ValueError(f"Используйте {name}(x,[p0,p1,...],[q0,q1,...]).")
    p, q = validated(p, q)
    if name == "taylor" and arg.free_symbols:
        degree = sp.Poly(arg, *sorted(arg.free_symbols, key=str)).total_degree()
        if degree * max(len(p)-1, len(q)-1, 2) > 4096:
            raise LimitExceeded("После подстановки в ряд степень превышает 4096.")
    if name == "taylor" and len(sp.Add.make_args(arg)) > 1:
        n = max(len(p)-1, len(q)-1, 2)
        if comb(len(sp.Add.make_args(arg)) + n, n) > 100_000:
            raise LimitExceeded("Слишком много слагаемых при подстановке в ряд.")
    return _CALL[name](arg, sp.Tuple(*p), sp.Tuple(*q))


def sum_predicate(angle, a, b, q, target):
    """Graph of the ordinary paired sum. The graph has no points at divergence."""
    if target.has(sp.Function):
        raise ValueError("Последний аргумент sum_is должен быть многочленом.")
    test = make_function("converges", (angle, a, b, q))
    if test.func == _CALL["paired"]:
        return Atom(_CALL["sum_is"](*test.args, target), "=")
    # On a convergent phase the two principal parts cancel coefficient by
    # coefficient. Evaluate just the regular remainder, even at a pole of Q.
    pa, pb, out = regular_parts(a, b, q)
    value = -target
    for name, numerator in (("fcos", pa), ("fsin", pb)):
        if any(numerator):
            value += make_function(name, (angle, numerator, out))
    return Logic("and", (Atom(test, "="), Atom(value, "=")))


def power_predicate(name, args):
    x, p, q, *target = args
    param.validate_lists(p, q)
    if x.has(sp.Function) or any(t.has(sp.Function) for t in target):
        raise ValueError("Для степенного ряда нужны полиномиальные аргументы.")
    if x.free_symbols:
        degree = sp.Poly(x, *x.free_symbols).total_degree()
        k = max(len(p)-1, 2*(len(q)-1), 1)
        if degree*k > 4096 or comb(len(sp.Add.make_args(x)) + k - 1, k) > 100_000:
            raise LimitExceeded("Слишком большой аргумент степенного ряда.")
    return Atom(_CALL[name](x, sp.Tuple(*p), sp.Tuple(*q), *target), "=")


def _atoms(node, x=None):
    if isinstance(node, Atom):
        yield node.poly
    elif isinstance(node, Logic):
        for arg in node.args:
            yield from _atoms(arg, x)
    elif isinstance(node, Quantifier) and node.variable != x:
        yield from _atoms(node.body, x)


def _functions(poly):
    return sorted(poly.atoms(sp.Function), key=sp.default_sort_key)


@dataclass(frozen=True)
class Coordinate:
    kind: str
    var: sp.Symbol
    scale: sp.Rational


def _usage(node, x):
    phases, raw = [], False
    for p in _atoms(node, x):
        calls = [f for f in _functions(p) if f.func not in (*_POWER, _CALL["taylor"])]
        # Distinct dummy values keep products like x*sin(x) visible.
        raw |= x in p.xreplace({f: sp.Dummy() for f in calls}).free_symbols
        for f in calls:
            if f.func in _PAIRED:
                raw |= any(x in t.free_symbols for t in f.args[1:])
            if x in f.args[0].free_symbols:
                phases.append((f, f.args[0].coeff(x)))
    return phases, raw


def _translate(node, shifts):
    """Remove a shared offset in an innermost binder by a bijection of R.

    Limiting this to quantifier-free bodies avoids moving a phase through
    a binder on which its offset could depend.
    """
    if isinstance(node, Logic):
        return Logic(node.op, tuple(_translate(arg, shifts) for arg in node.args))
    if not isinstance(node, Quantifier):
        return node
    x = node.variable
    body = _translate(node.body, shifts)
    rebuilt = Quantifier(node.kind, x, body)

    def has_quantifier(f):
        return isinstance(f, Quantifier) or (isinstance(f, Logic) and any(map(has_quantifier, f.args)))

    if has_quantifier(body):
        return rebuilt
    phases, raw = _usage(body, x)
    if raw or not phases:
        return rebuilt
    offsets = {sp.expand(f.args[0]/r - x) for f, r in phases}
    if len(offsets) != 1 or 0 in offsets:
        return rebuilt
    offset = offsets.pop()
    replacements = {f: f.func(r*x, *f.args[1:]) for f, r in phases}

    def replace(node):
        if isinstance(node, Atom):
            return Atom(node.poly.xreplace(replacements), node.op)
        if isinstance(node, Logic):
            return Logic(node.op, tuple(map(replace, node.args)))
        return node
    shifts.append(f"Внутри {node.kind} {x} заменяем {pretty(x + offset)} на {x}. "
                  "При фиксированных остальных переменных это сдвиг всей прямой.")
    return Quantifier(node.kind, x, replace(body))


def _coordinate(node, x, fresh):
    phases, raw = _usage(node, x)
    if not phases:
        return None
    exponential = [f.func == _CALL["exp"] for f, _ in phases]
    if raw or any(exponential) != all(exponential):
        raise ValueError(f"{x} должна встречаться только под тригонометрическими "
                         "функциями либо только под exp. Смешанные вхождения не поддерживаются.")
    scale = sp.Rational(gcd(*(int(r.p) for _, r in phases)),
                        lcm(*(int(r.q) for _, r in phases)))
    if any(abs(r / scale) > _MAX_ORDER for _, r in phases):
        raise LimitExceeded("Слишком большой порядок гармоники после приведения частот.")
    kind = "exp" if all(exponential) else "circle"
    if all(f.free_symbols == {x} and f.func in (_CALL["cos"], _CALL["fcos"]) for f, _ in phases):
        kind = "cos"
    if all(f.free_symbols == {x} and f.func == _CALL["sin"] and abs(r) == scale for f, r in phases):
        kind = "sin"
    return Coordinate(kind, fresh, scale)


def _harmonic(coordinate, k):
    """cos(kθ), sin(kθ) on a chart. Unused components on interval charts are zero."""
    t, kind = coordinate.var, coordinate.kind
    if kind == "cos":
        return sp.chebyshevt(abs(k), t), sp.S.Zero
    if kind == "sin":
        return sp.S.Zero, k * t
    if kind == "pole":
        return sp.Integer(-1)**k, sp.S.Zero
    n = abs(k)
    # ((1+it)^2/(1+t²))^n, expanded in Q[t].
    real = sum((-1)**(j//2) * comb(2*n, j) * t**j for j in range(0, 2*n+1, 2))
    imag = sum((-1)**(j//2) * comb(2*n, j) * t**j for j in range(1, 2*n, 2))
    d = (1 + t**2)**n
    return real/d, (imag if k > 0 else -imag)/d


def _value(f, env):
    arg, *coeffs = f.args
    if f.func in _PAIRED:
        coeffs = coeffs[:3]
    c, s, e = sp.S.One, sp.S.Zero, sp.S.One
    order = 0
    for x in sorted(arg.free_symbols, key=str):
        if x not in env:
            raise ValueError(f"Переменная {x} в фазе или экспоненте должна быть связана квантором.")
        coord = env[x]
        k = int(arg.coeff(x) / coord.scale)
        order += abs(k)
        if order * (max(map(len, coeffs)) - 1 if coeffs else 1) > _MAX_ORDER:
            raise LimitExceeded("Суммарный порядок гармоник превышает 64.")
        if coord.kind == "exp":
            e *= coord.var**k
        else:
            a, b = _harmonic(coord, k)
            c, s = c*a - s*b, c*b + s*a
    if f.func in (*_PAIRED, _CALL["converges"]):
        return c, s
    if not coeffs:
        return {"exp": e, "sin": s, "cos": c}[f.func.__name__]
    re, im, denominator = fourier_parts(*coeffs, c, s)
    return sp.cancel((re if f.func == _CALL["fcos"] else im) / denominator)


def _junction(op, *parts):
    return Logic(op, tuple(parts))


def _clear(expr, relation, restricted):
    """Return a polynomial comparison valid wherever the rational term is defined."""
    num, den = sp.fraction(sp.cancel(expr))
    if not den.is_Rational and relation not in ("=", "!="):
        if restricted:
            # The Taylor branch certifies den != 0 only on its guard.
            num *= den
        else:
            # Product of intervals, lines and positive rays is connected. All
            # original denominators are nonzero there, as is every divisor.
            # The point with all coordinates equal to 1 is in the domain.
            sample = den.xreplace(dict.fromkeys(den.free_symbols, sp.S.One))
            if not sample.is_Rational or sample == 0:
                raise ArithmeticError("Не удалось определить знак знаменателя.")
            if sample < 0:
                num = -num
    elif den.is_Rational and den < 0:
        num = -num
    return Atom(sp.expand(num), relation)


@lru_cache(maxsize=64)
def _locus_data(f):
    return phase_polynomial(*f.args[1:])


def _convergence_test(f, env):
    c, s = _value(f, env)
    g, pole, _, _ = _locus_data(f)
    if g.is_zero:
        return True
    # Test the point at infinity before forming s/(1+c). If the phase
    # is a sum, it can equal π even in finite charts of every argument.
    edge = sp.cancel(1 + c)
    if edge == 0:
        return pole
    chart = sp.cancel(s/edge)
    test = _clear(g.as_expr().xreplace({g.gen: chart}), "=", False)
    if sp.fraction(edge)[0].is_Rational:
        return test
    if pole:
        return _junction("or", _clear(edge, "=", False), test)
    return _junction("and", _clear(edge, "!=", False), test)


def _locus_info(f):
    result = convergence_locus(*f.args[1:])
    result["phase"] = pretty(f.args[0])
    z = sp.Symbol("z")

    def fractions(a, b, q):
        def poly(coeffs):
            return sp.Poly.from_list(list(coeffs)[::-1], z).as_expr()
        return [pretty(sp.cancel(poly(p) / poly(q))) for p in (a, b)]

    result["generators"] = fractions(*f.args[1:])
    if result["kind"] == "finite":
        result["regular"] = fractions(*regular_parts(*f.args[1:]))
        real, imag = map(sp.Rational, result["rotation"])
        result["orientation"] = pretty(real + sp.I*imag).replace("I", "i")
    result["points"] = []
    if result["kind"] == "finite":
        g, pole, _, _ = _locus_data(f)
        # Rational isolating intervals are used only for the SVG. The
        # decision and the certificate use the exact polynomial and pole.
        for (lo, hi), _ in g.intervals(eps=sp.Rational(1, 10**8)):
            t = (lo + hi) / 2
            result["points"].append([float((1 - t*t)/(1 + t*t)), float(2*t/(1 + t*t))])
        if pole:
            result["points"].append([-1.0, 0.0])
    return result


def _atom(node, env):
    if node.poly.func in _POWER:
        return param.power_graph(*node.poly.args)
    if node.poly.func in _PAIRED:
        c, s = _value(node.poly, env)
        return param.substitute(param.paired_graph(*node.poly.args[1:]), c, s, _clear)
    if node.poly.func == _CALL["converges"]:
        return _convergence_test(node.poly, env)
    calls = _functions(node.poly)
    if not calls:
        return node
    restricted = [f for f in calls if f.func == _CALL["taylor"]]
    if len(restricted) > 6:
        raise LimitExceeded("В одном сравнении допускается до шести ограниченных рядов.")
    for power in node.poly.atoms(sp.Pow):
        if power.base.has(sp.Function) and power.exp > 64:
            raise LimitExceeded("Степень функции превышает 64.")
    values = {f: _value(f, env) for f in calls if f not in restricted}

    def split(i):
        if i == len(restricted):
            return _clear(node.poly.xreplace(values), node.op, bool(restricted))
        f = restricted[i]
        arg, p, q = f.args
        cut = sp.expand(arg**2 - 1)
        # Within the guard Q is nonzero. Outside, the restricted function
        # is defined to be zero, even at a pole of its rational continuation.
        z = sp.Dummy()
        values[f] = (sp.Poly.from_list(list(p)[::-1], z).eval(arg)
                     / sp.Poly.from_list(list(q)[::-1], z).eval(arg))
        inside = split(i+1) if not cut.is_number or cut <= 0 else False
        values[f] = sp.S.Zero
        outside = split(i+1) if not cut.is_number or cut > 0 else False
        if cut.is_number:
            return inside if cut <= 0 else outside
        return _junction("or", _junction("and", Atom(cut, "<="), inside),
                         _junction("and", Atom(cut, ">"), outside))

    return split(0)


def reduce_real(tree, trace=True):
    """Return a pure RCF formula and a record of the surjections used."""
    names = {str(v) for p in _atoms(tree) for v in p.free_symbols}
    charts, copies = [], 0

    def reserve(node):
        if isinstance(node, Quantifier):
            names.add(str(node.variable))
            reserve(node.body)
        if isinstance(node, Logic):
            for arg in node.args:
                reserve(arg)
    reserve(tree)
    shifts = []
    tree = _translate(tree, shifts)

    def visit(node, env):
        nonlocal copies
        if isinstance(node, bool):
            return node
        if isinstance(node, Atom):
            return _atom(node, env)
        if isinstance(node, Logic):
            return Logic(node.op, tuple(visit(a, env) for a in node.args))
        x = node.variable
        new = sp.Symbol("u" + str(len(charts) + 1))
        while str(new) in names:
            new = sp.Symbol(str(new) + "_")
        coord = _coordinate(node.body, x, new)
        if coord is None:
            local = env.copy()
            local.pop(x, None)
            return Quantifier(node.kind, x, visit(node.body, local))
        names.add(str(new))
        copies += 1
        if copies > _MAX_COPIES:
            raise LimitExceeded("Слишком много копий формулы при разбиении на карты.")
        if isinstance(node.body, Atom) and node.body.poly.func in _PAIRED:
            f = node.body.poly
            if f.args[0].free_symbols == {x}:
                geo = param.geometric(*f.args[1:4])
                if geo:
                    if trace:
                        shifts.append(f"Для {node.kind} {x} взят точный образ суммы по всей окружности. "
                                      "Проверка условий сходимости входит в результат.")
                    return geo.image(node.kind, f.args[4] if len(f.args) == 5 else None)
        kind = coord.kind
        phase = pretty(coord.scale * x)
        choice = "or" if node.kind == "exists" else "and"
        charts.append({"variable": str(x), "coordinate": str(new), "kind": kind,
                       "scale": str(coord.scale), "phase": phase, "quantifier": node.kind})
        details = charts[-1]
        if kind == "circle":
            join = "или" if choice == "or" else "и"
            details["description"] = (f"θ = {phase}. На окружности {new} = tan(θ/2). "
                                      f"Квантор по {new} {join} отдельная проверка в точке (−1, 0).")
        elif kind == "exp":
            details["description"] = f"{new} = exp({phase}) пробегает все положительные числа."
        else:
            details["description"] = f"{new} = {kind}({phase}) пробегает отрезок [−1, 1]."
        local = {**env, x: coord}
        body = visit(node.body, local)
        if kind == "circle":
            local[x] = Coordinate("pole", new, coord.scale)
            pole = visit(node.body, local)
            return _junction(choice, Quantifier(node.kind, new, body), pole)
        if kind == "exp":
            guard = Atom(new, ">")
        else:
            guard = _junction("and", Atom(new + 1, ">="), Atom(new - 1, "<="))
        guarded = (_junction("and", guard, body) if node.kind == "exists"
                   else _junction("->", guard, body))
        return Quantifier(node.kind, new, guarded)

    result = visit(tree, {})
    loci = []
    if trace:
        for f in dict.fromkeys(_atoms(tree)):
            if f.func == _CALL["converges"]:
                loci.append(_locus_info(f))
            elif f.func in _PAIRED:
                loci.append(param.describe(f.args, power=False))
            elif f.func in _POWER:
                loci.append(param.describe(f.args, power=True))
    return result, charts, loci, shifts
