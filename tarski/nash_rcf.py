"""Small exact projections used in the reduction to real closed fields."""
import sympy as sp

from .algebra import SIGNS
from .engine import (Elimination, combine, condition, logical, negate, polynomials,
                     substitute)
from .syntax import Atom, Logic, Quantifier


def parts(body, op="and"):
    return body.args if isinstance(body, Logic) and body.op == op else (body,)


def forced(body, variables):
    """Solve an equality with nonzero rational pivot, before adding graph tests."""
    for term in parts(body):
        if not isinstance(term, Atom) or term.op != "=":
            continue
        for x in variables:
            if x not in term.poly.free_symbols:
                continue
            c = term.poly.diff(x)
            if c.is_Rational and c:
                return x, (x-term.poly/c).expand()
    return None


def _quadratic(body, x):
    """Existence of a zero, with the linear and constant specializations."""
    if not isinstance(body, Atom) or body.op != "=":
        return None
    poly = sp.Poly(body.poly, x)
    if poly.degree() != 2:
        return None
    a, b, c = poly.all_coeffs()
    eq = lambda t: condition(t, SIGNS["="])
    return combine("or", [
        combine("and", [negate(eq(a)), condition(b*b-4*a*c, SIGNS[">="])]),
        combine("and", [eq(a), combine("or", [negate(eq(b)), eq(c)])])])


class Projection:
    def __init__(self):
        self.rcf = Elimination(False, "isolate")

    def block(self, kind, variables, body):
        """Project one homogeneous block. Never commute unlike quantifiers."""
        pending = list(variables)
        if not pending or isinstance(body, bool):
            return body
        if kind == "forall":
            return negate(self.block("exists", pending, negate(body)))
        while pending and not isinstance(body, bool):
            live = set().union(*(p.free_symbols for p in polynomials(body)))
            pending = [x for x in pending if x in live]
            if not pending:
                break
            pivot = forced(body, pending)
            if pivot:
                x, value = pivot
                body = substitute(body, {x: value})
                pending.remove(x)
                continue
            if isinstance(body, Logic) and body.op == "or":
                return combine("or", (self.block("exists", pending, a) for a in body.args))
            x = pending.pop()
            reduced = _quadratic(body, x)
            body = reduced if reduced is not None else self.rcf.project("exists", x, body)
        return body

    def eliminate(self, tree):
        if isinstance(tree, bool):
            return tree
        if isinstance(tree, Atom):
            return condition(tree.poly, SIGNS[tree.op])
        if isinstance(tree, Logic):
            return logical(tree.op, tuple(self.eliminate(child) for child in tree.args))
        kind, names = tree.kind, []
        while isinstance(tree, Quantifier) and tree.kind == kind and tree.variable not in names:
            names.append(tree.variable)
            tree = tree.body
        return self.block(kind, names, self.eliminate(tree))
