"""One shared clock x=t, y=√2 t, t≥0. See research/irrational-flow.md.

The slope is not used numerically. The same semialgebraicity decision and
the same algebraic core work for every irrational real algebraic slope.
"""
import argparse
from itertools import product
import json

import sympy as sp

from .algebra import SIGNS, univariate
from .engine import (
    Elimination, _linear_intervals, combine, project_witness, substitute,
    condition, logical, negate, polynomials,
)
from .series import Coordinate, _atom, _coordinate, _usage
from .syntax import Atom, Logic, Quantifier, parse_real, render


def _compile(node, env, session):
    if isinstance(node, bool):
        return node
    if isinstance(node, Atom):
        return session.eliminate(_atom(node, env))
    if isinstance(node, Quantifier):
        raise ValueError("Введите тело без кванторов. Время связывается автоматически.")
    return logical(node.op, tuple(_compile(arg, env, session) for arg in node.args))


def _symbols(body):
    return set().union(*(p.free_symbols for p in polynomials(body)))


def _charts(tree):
    """Use only finite-to-one phase maps, including the omitted circle points."""
    names = _symbols(tree)
    options = {}
    for angle in sp.symbols("x y"):
        if _usage(tree, angle)[1]:
            raise ValueError(f"{angle} разрешена только в аргументе фазы.")
        z = sp.Symbol("orbit" + str(angle).upper())
        while z in names:
            z = sp.Symbol(str(z) + "_")
        coord = _coordinate(tree, angle, z)
        if coord is None:
            continue
        if coord.kind == "exp":
            raise ValueError("Экспонента времени не входит в модель двух фаз.")
        choices = [coord]
        if coord.kind == "circle":
            choices.append(Coordinate("pole", z, coord.scale))
        options[angle] = choices
    for coords in product(*options.values()):
        yield dict(zip(options, coords))


def _infinite(session, z, projection):
    """A semialgebraic subset of the line is infinite iff it has an open cell.

    Avoid roots of every nonzero specialized polynomial. It is essential
    to test coefficients as a polynomial may vanish on an entire fibre.
    """
    guards = [projection]
    for p in dict.fromkeys(polynomials(projection)):
        if z in p.free_symbols:
            zero = combine("and", (condition(c, SIGNS["="])
                                   for c in univariate(p, z).all_coeffs()))
            guards.append(combine("or", (condition(p, SIGNS["!="]), zero)))
    return project_witness(session, z, combine("and", guards))


def _core(tree, universal, session):
    guaranteed, projections = [], []
    for env in _charts(tree):
        body = _compile(tree, env, session)
        if universal:
            body = negate(body)  # search for a counterexample
        coordinates = [c.var for c in env.values() if c.kind != "pole"]
        for c in env.values():
            if c.kind in ("cos", "sin"):
                body = combine("and", (body, Atom(c.var + 1, ">="), Atom(c.var - 1, "<=")))
        if len(env) < 2:
            # One unused circle makes every nonempty target infinite.
            for z in coordinates:
                body = project_witness(session, z, body)
            guaranteed.append(body)
            continue
        if len(coordinates) == 2:
            origin = body
            for c in env.values():
                value = sp.S.One if c.kind == "cos" else sp.S.Zero
                origin = substitute(origin, {c.var: value})
            guaranteed.append(origin)
        for z in coordinates:
            projected = body
            for other in coordinates:
                if other != z:
                    projected = project_witness(session, other, projected)
            projections.append((z, projected, env))
            guaranteed.append(_infinite(session, z, projected))
    return _linear_intervals(combine("or", guaranteed)), projections


def _obstruction(core, projections, session):
    """Look for an infinite coordinate projection of the union outside G."""
    if core is True:
        return None
    for z, projection, env in projections:
        # A fixed projection is either finite or already forces G everywhere.
        symbols = _symbols(projection)
        if z not in symbols or not symbols - {z}:
            continue
        outside = combine("and", (projection, negate(core)))
        for parameter in sorted(_symbols(outside) - {z}, key=str):
            outside = project_witness(session, parameter, outside)
        outside = _linear_intervals(outside)
        infinite = _infinite(session, z, outside)
        if not isinstance(infinite, bool):
            raise ArithmeticError("После элиминации остались свободные переменные.")
        if infinite:
            return {"coordinate": str(z), "condition": render(outside),
                    "chart": {str(angle): {"kind": c.kind, "scale": str(c.scale),
                                            "coordinate": None if c.kind == "pole" else str(c.var)}
                              for angle, c in env.items()}}
    return None


def orbit(formula: str, *, quantifier: str = "exists") -> dict:
    """Decide whether the answer is semialgebraic. Never treat failure as false.

    For ∃, core is sufficient. For ∀ it is necessary. It is exact for all
    algebraic parameters in either case. Only result is an answer over R.
    """
    if quantifier not in ("exists", "forall"):
        raise ValueError("Допустимы только exists и forall.")
    tree = parse_real(formula)
    universal = quantifier == "forall"
    session = Elimination(False, "isolate")
    core, projections = _core(tree, universal, session)
    witness = _obstruction(core, projections, session)
    answer = render(_linear_intervals(negate(core)) if universal else core)
    return {"status": "nonsemialgebraic" if witness else "semialgebraic",
            "result": None if witness else answer, "core": answer,
            "quantifier": quantifier, "witness_projection": witness}


def main():
    parser = argparse.ArgumentParser(description="Две фазы одного времени x=t, y=√2·t, t≥0.")
    parser.add_argument("formula", help="тело формулы, например cos(x)+cos(y)=a")
    parser.add_argument("--forall", action="store_true", help="для всех t≥0")
    parser.add_argument("--json", action="store_true", help="показать также проекцию препятствия")
    args = parser.parse_args()
    try:
        data = orbit(args.formula, quantifier="forall" if args.forall else "exists")
    except (ValueError, ArithmeticError, RecursionError) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif data["result"] is not None:
        print(data["result"])
    else:
        print("Множество ответов не полуалгебраично.")
        print("Точный ответ для алгебраических параметров —", data["core"])


if __name__ == "__main__":
    main()
