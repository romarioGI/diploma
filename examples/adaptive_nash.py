"""Adaptive probes for a Nash graph of total degree at most D.

The node selector uses only rational sample pairs. It does not check the
promise, reconstruct a branch, or perform quantifier elimination.
"""
from numbers import Integral, Rational

from sympy import Matrix, Poly, QQ, Rational as Q, oo, symbols


T, Y = symbols("T Y")


def _rational(value):
    if isinstance(value, bool) or not isinstance(value, Rational):
        raise ValueError("Нужны точные рациональные координаты.")
    return Q(value)


def _has_common_real_root(polynomials):
    """Test polynomials in Q[Y], including an empty or all-zero system."""
    gcd = Poly(0, Y, domain=QQ)
    for expr in polynomials:
        p = Poly(expr, Y, domain=QQ)
        if p.is_zero:
            continue
        gcd = gcd.gcd(p)
        if gcd.degree() == 0:
            return False
    # Every real number solves the all-zero system. count_roots(0) won't
    # express this case, and nonconstant gcds may have only complex roots.
    return gcd.is_zero or gcd.count_roots(-oo, oo) > 0


def _kernel(degree, points):
    powers = [(d-j, j) for d in range(degree+1) for j in range(d+1)]
    matrix = Matrix(len(points), len(powers),
                    [t**i * u**j for t, u in points for i, j in powers])
    return [sum(c*T**i*Y**j for c, (i, j) in zip(v, powers) if c)
            for v in matrix.nullspace()]


def next_node(degree, history):
    """Return the least eligible node, or None on early stop or budget limit.

    The rule is defined even for inconsistent histories. Only under the
    promise of a valid response do the probes distinguish a unique graph.
    """
    if isinstance(degree, bool) or not isinstance(degree, Integral) or degree < 1:
        raise ValueError("Граница степени должна быть целым числом от 1.")
    degree = int(degree)
    points = [(_rational(t), _rational(u)) for t, u in history]
    if len(points) >= degree*(degree+3)//2:
        return None

    basis = _kernel(degree, points)
    sampled = {t for t, _ in points}
    for t in range(degree**2 + 1):
        if t in sampled:
            continue  # The observed value is a common root.
        if not _has_common_real_root(p.subs(T, t) for p in basis):
            return t
    return None


def probe(degree, oracle):
    """Collect actual calls, omitting any padding queries at zero."""
    history = []
    while (t := next_node(degree, history)) is not None:
        history.append((t, _rational(oracle(t))))
    return history


def main():
    for b in (-12, -11):
        history = probe(3, lambda t: t**3 + b*t**2)
        print(f"b = {b}, узлы", *(t for t, _ in history))


if __name__ == "__main__":
    main()
