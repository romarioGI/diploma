"""Run from the repository root with python -m research.check_nash_extrema.

Check the signs attained by f(t) - (m*t+n) on R for 1,000 pairs of a
hyperbola branch and a line.  The reference computation uses extrema of
the *known* branch.  The routine under test sees only f(0),...,f(4).
All input and sign comparisons use exact rational arithmetic.
"""
from collections import Counter
from random import Random

from sympy import Rational as Q

from tarski.algebra import SIGNS
from tarski.nash_range import compare


# y_i = sqrt(A*i^2 + B*i + C) for i = 0,...,4.
FAMILIES = (
    ((13, 7, 3, 7, 13), (40, -160, 169)),
    ((27, 23, 31, 45, 61), (316, -516, 729)),
    ((29, 19, 17, 25, 37), (204, -684, 841)),
    ((34, 19, 16, 29, 46), (345, -1140, 1156)),
    ((37, 25, 43, 71, 101), (984, -1728, 1369)),
)


def extrema_signs(A, B, C, a, b, k, m, n):
    """Signs of (a-m)t + b-n + k sqrt(A t² + B t + C), k != 0."""
    # Multiply by s and translate to x=t+B/(2A).  This gives the convex
    # expression M*x + N + |k| sqrt(A*x² + H), H = C - B²/(4A) > 0.
    # It is unbounded above. If |M| < |k| sqrt(A), setting its derivative
    # to zero gives the attained minimum N + sqrt(H*(k²-M²/A)).
    s = 1 if k > 0 else -1
    M = s*(a-m)
    N = s*(b-n-(a-m)*Q(B, 2*A))
    if M*M > A*k*k:
        return {-1, 0, 1}
    if M*M == A*k*k:
        # The infimum N is a limit at infinity, never a value.
        return {-1, 0, 1} if N < 0 else {s}
    if N < 0:
        radicand = (C-Q(B*B, 4*A))*(k*k-M*M/A)
        if radicand == N*N:
            return {0, s}
        if radicand < N*N:
            return {-1, 0, 1}
    return {s}


def main():
    rng = Random(17017)
    counts = Counter()
    checked = 0
    for y, (A, B, C) in FAMILIES:
        if A <= 0 or 4*A*C <= B*B or any(
                v <= 0 or v*v != A*t*t+B*t+C for t, v in enumerate(y)):
            raise ValueError(f"Incorrect test family: {y}, {(A, B, C)}")
    for i in range(1000):
        y, (A, B, C) = rng.choice(FAMILIES)
        a, b, k, m, n = (Q(rng.randint(-61, 61), rng.randint(1, 11)) for _ in range(5))
        k = k or Q(3, 2)
        probes = [a*t+b+k*v for t, v in enumerate(y)]
        if i % 2 == 0:
            # Use a tangent, or translate one by a small rational amount.
            t = rng.randrange(5)
            m = a+k*Q(2*A*t+B, 2*y[t])
            n = probes[t]-m*t+rng.choice([0, 0, Q(1, 1000), Q(-1, 1000)])
        signs = extrema_signs(A, B, C, a, b, k, m, n)
        counts[tuple(sorted(signs))] += 1
        for op, allowed in SIGNS.items():
            for kind in ("exists", "forall"):
                result = compare(probes, m, n, op, kind)
                expected = bool(signs & allowed) if kind == "exists" else signs <= allowed
                if result is not expected:
                    raise AssertionError((i, probes, m, n, op, kind, signs, expected, result))
                checked += 1
    print(f"Verified {checked} comparisons for {sum(counts.values())} pairs.")
    for signs, count in sorted(counts.items()):
        print(f"Signs {signs}: {count}")


if __name__ == "__main__":
    main()
