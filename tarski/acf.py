"""Equality-only elimination in algebraically closed fields of characteristic 0.

See Harrison, Handbook of Practical Logic and Automated Reasoning, §5.8,
and N. Ford, A Model-Theoretic Proof of Hilbert's Nullstellensatz, §4.
"""
from sympy import Expr, S, Symbol, expand, gcd_list

from .algebra import LimitExceeded, Split, factors, primitive, remainder, univariate
from .engine import combine, negate, polynomials
from .syntax import Atom, Formula, Logic, Quantifier, render

MAX_CLAUSES = 4096
MAX_SPLITS = 4096


def _and(args):
    return combine("and", args, ordered=False)


def _or(args):
    return combine("or", args, ordered=False)


def _dnf(f: Formula, invert=False) -> list[tuple[Atom, ...]]:
    """Negate on the way down. Bound the size before forming products."""
    if isinstance(f, bool):
        return [()] if f != invert else []
    if isinstance(f, Atom):
        return [(negate(f) if invert else f,)]
    assert isinstance(f, Logic)
    if f.op == "not":
        return _dnf(f.args[0], not invert)
    if f.op == "<->":
        a, b = f.args
        parts = [_and((a, b)), _and((negate(a), negate(b)))]
        return _dnf(_or(parts), invert)
    assert f.op in ("and", "or")
    product = (f.op == "and") != invert
    clauses = [()] if product else []
    for arg in f.args:
        sub = _dnf(arg, invert)
        size = len(clauses) * len(sub) if product else len(clauses) + len(sub)
        if size > MAX_CLAUSES:
            raise LimitExceeded(f"Слишком большая ДНФ для ACF₀ (предел {MAX_CLAUSES}).")
        if product:
            clauses = [a + b for a in clauses for b in sub]
        else:
            clauses.extend(sub)
    return clauses


def _nonzero(c, zeros):
    """Test a parameter polynomial under partial zero/nonzero assumptions."""
    if c.is_Rational:
        return c != 0
    return _and(not zeros[u] if u in zeros else Atom(u, "!=")
                for u, _ in factors(c)[1])


def _trim(p: Expr, x: Symbol, zeros: dict[Expr, bool]) -> Expr:
    for (degree,), c in univariate(p, x).terms():
        test = _nonzero(c, zeros)
        if test is True:
            return primitive(p, x)[0]
        if test is not False:
            raise Split(next(polynomials(test)))
        p = expand(p - c * x**degree)
    return S.Zero


def _gcd(equations, x, zeros):
    # For rational coefficients delegate the complete calculation to SymPy.
    # A symbolic gcd in Q(a)[x] alone would lose exceptional values of a.
    if equations and all(p.free_symbols <= {x} for p in equations):
        return univariate(gcd_list(equations, x), x).monic().as_expr()
    h = S.Zero
    for p in equations:
        r = _trim(p, x, zeros)
        while r != 0:
            if x not in r.free_symbols:
                return S.One
            # The divisor has known nonzero leading coefficient on this branch.
            h, r = r, _trim(remainder(h, r, x), x, zeros)
    return h


def _witness(h, exclusions, x, zeros):
    def nonzero_polynomial(p):
        return _or(_nonzero(c, zeros) for c in univariate(p, x).all_coeffs())

    if h == 0:
        # Only finitely many forbidden roots, unless some q vanishes identically.
        return _and(nonzero_polynomial(q) for q in exclusions)
    if h == 1 or not exclusions:
        return h != 1

    # A root of h survives iff h does not divide (product q)^deg(h).
    # All pseudo-reductions multiply by units after specialization. Reduce
    # after each multiplication, including inside binary exponentiation.
    base = S.One
    for q in exclusions:
        base = remainder(base * q, h, x)
    power = univariate(h, x).degree()
    result = S.One
    while power:
        if power % 2:
            result = remainder(result * base, h, x)
        power //= 2
        if power:
            base = remainder(base**2, h, x)
    return nonzero_polynomial(result)


def _project(clause, x):
    fixed, equations, exclusions = [], [], []
    for atom in clause:
        if x not in atom.poly.free_symbols:
            fixed.append(atom)
        elif atom.op == "=":
            equations.append(atom.poly)
        else:
            exclusions.append(atom.poly)

    splits = 0

    def visit(zeros):
        nonlocal splits
        try:
            h = _gcd(equations, x, zeros)
        except Split as request:
            test = request.args[0]
        else:
            return _witness(h, exclusions, x, zeros)
        splits += 1
        if splits > MAX_SPLITS:
            raise LimitExceeded(f"Слишком много разветвлений ACF₀ (предел {MAX_SPLITS}).")
        yes = visit({**zeros, test: True})
        no = visit({**zeros, test: False})
        if yes == no:
            return yes
        if yes is True:
            return _or((Atom(test, "="), no))
        if no is True:
            return _or((Atom(test, "!="), yes))
        return _or((_and((Atom(test, "="), yes)), _and((Atom(test, "!="), no))))

    return _and((*fixed, visit({})))


def _eliminate(f, notes):
    if isinstance(f, bool):
        return f
    if isinstance(f, Atom):
        if f.op not in ("=", "!="):
            raise ValueError("В ACF₀ допустимы только сравнения = и !=.")
        if f.poly.is_Rational:
            return (f.poly == 0) == (f.op == "=")
        return Atom(primitive(f.poly)[0], f.op)
    if isinstance(f, Logic):
        # Validate all operands, including those in dead branches.
        args = tuple(_eliminate(a, notes) for a in f.args)
        if f.op == "not":
            return negate(args[0])
        if f.op == "->":
            return _or((negate(args[0]), args[1]))
        if f.op == "<->":
            a, b = args
            if isinstance(a, bool):
                return b if a else negate(b)
            if isinstance(b, bool):
                return a if b else negate(a)
            return True if a == b else Logic(f.op, args)
        return combine(f.op, args, ordered=False)

    assert isinstance(f, Quantifier)
    body = _eliminate(f.body, notes)
    if all(f.variable not in p.free_symbols for p in polynomials(body)):
        if notes is not None:
            notes.append(f'После упрощения тело не зависит от {f.variable}. Квантор снят.')
        return body
    universal = f.kind == "forall"
    clauses = _dnf(body, universal)
    result = _or(_project(c, f.variable) for c in clauses)
    if universal:
        result = negate(result)
    if notes is not None:
        mode = "отрицания тела" if universal else "тела"
        notes.append(f"{f.kind} {f.variable}. ({render(body)}). В ДНФ {mode} "
                     f"конъюнкций — {len(clauses)}. После проверки общих корней "
                     f"и исключений получаем {render(result)}.")
    return result


def eliminate_acf(f: Formula, notes=None) -> Formula:
    """Return an equivalent quantifier-free formula in the language of rings."""
    try:
        return _eliminate(f, notes)
    except RecursionError as exc:
        raise LimitExceeded("Слишком глубокое дерево разбора случаев ACF₀.") from exc
