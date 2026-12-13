"""Sharp observation bounds, symbolic convergence and exact sums in chapter 5."""
from sympy import I, Rational, expand_complex, re

from tarski import convergence_locus, reconstruct, reconstruct_pair, reconstruct_quadratic, solve


def show(formula):
    data = solve(formula, field="real")
    print(formula, "\n   ", data["result"])
    return data


def one_phase():
    # m=0, d=1. The first three scalar observations agree. A fourth is
    # necessary in the worst case, even just to decide convergence.
    u = (3+4*I)/5
    common = [1, Rational(5, 4), Rational(1, 2)]
    for rho, b, last, expected in [
        (Rational(1,2), Rational(19,8), Rational(-1,80), "13*y - 33 = 0"),
        (1, Rational(13,16), Rational(-13,20), "false"),
    ]:
        values = [re(expand_complex((1-I*b)*(rho*u)**j)) for j in range(4)]
        assert values == common + [last]
        p, q = reconstruct(values, 1, 2)
        print(f"ρ = {rho}, b = {b}, члены {values}")
        assert show(f"power_sum(1,{list(p)},{list(q)},y)")["result"] == expected


def two_coordinates():
    # P_a=0, P_b=1, Q=1-z². Constant sine coefficients have no effect.
    pair = reconstruct_pair([0]*5, [0,0,Rational(24,25),0,Rational(-336,625)], 0, 2)
    single = reconstruct_quadratic([(0,0),(0,0),(0,Rational(4,9)),(0,0),
                                    (0,Rational(-56,81))], 0, 2)
    assert pair == single == ((0,), (1,), (1,0,-1))
    phases = convergence_locus(*pair)
    assert phases["count"] == 4 and phases["rotation"] == ["1","0"]
    print(f"Две фазы и одна фаза в ℚ(√2) дают {pair}. Фаз сходимости — {phases['count']}.")


def main():
    one_phase()
    two_coordinates()
    show("power_converges(1,[1,-a],[1,-1-b,b])")
    show("exists x. power_sum(x,[1],[1,-r],a)")
    show("exists x. sum_is(x,[0],[0,r],[1,-r],a)")
    data = show("exists x. converges(x,[0,1+r*(r^2-4),-r],[0,r],[1,-r])")
    for row in data["loci"][0]["cases"]:
        print(f"    {row['condition']}   →   {row['phases']}")
    assert solve(f"forall r. ({data['result']}) <-> (r^2<1 or r^2=4)",
                 method="isolate")["result"] == "true"


if __name__ == "__main__":
    main()
