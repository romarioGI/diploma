"""Reproduce exact projections and both sharpness examples for series."""
from sympy import I, Rational, expand_complex, im, re

from tarski import convergence_locus, solve, solve_image


def check_projection(formula, expected):
    report = solve(formula, field="real")
    result = report["result"]
    print(f"{formula}\n    {result}")
    # Check equivalence on the entire parameter line, without sampling.
    comparison = f"forall a. ({result}) <-> ({expected})"
    assert solve(comparison, trace=False, method="isolate")["result"] == "true"
    return report


def check_bounds(m):
    q = [1] + [0]*(m-1) + [-1]
    full = convergence_locus([0], [0]*m + [1], q)
    assert full["count"] == 2*m and full["rotation"] == ["1", "0"]

    # For the second example the first 2m-1 terms vanish at u, yet the
    # next one is nonzero. Use exact powers at the rational circle point.
    u = (3 + 4*I)/5
    v = expand_complex(u**(m-1))
    a = [0]*(m-1) + [-im(v)]
    b = [0]*(m-1) + [re(v)]
    terms = [expand_complex((a[n % m] - I*b[n % m])*u**n).as_real_imag()[0]
             for n in range(2*m)]
    assert not any(terms[:-1]) and terms[-1] == im(expand_complex(u**m)) != 0
    data = convergence_locus(a, b, q)
    assert data["checks"] == 2*m
    # t = sin θ/(1+cos θ) = 1/2. Test the returned chart, not a decimal angle.
    check = f"exists t. t={Rational(1, 2)} and ({data['polynomial']})=0"
    assert solve(check, method="isolate", trace=False)["result"] == "false"
    return terms[-1]


def main():
    check_projection("exists x. exp(x)+exp(-x)=a", "a>=2")
    check_projection("exists x. fcos(x,1/2)=a", "-1/3<=a and a<=1")
    check_projection("exists x. taylor(x,[1],[1,-1/2])=a", "a=0 or (2/3<=a and a<=2)")
    paired = check_projection(
        "exists x. sum_is(x,[0,1,0,-1],[0,0,2,-1],[2,-1,-2,1],a)",
        "a=1 or a=-1/5 or a=-1/3")
    assert paired["loci"][0]["count"] == 4 and paired["loci"][0]["pole"]
    image = solve_image("u^2=a and u>1/2", error="1/4",
                        polynomial="3/4*(4*(2*x-1)^3-3*(2*x-1))")
    assert solve(f"forall a. ({image['result']}) <-> (a>1/4 and a<=1)",
                 trace=False, method="isolate")["result"] == "true"
    print("При непрерывности h и оценке |h − P| ≤ 1/4 на [0, 1]   ", image["result"])
    print("m    Число фаз в первом примере    Член с индексом 2m−1 во втором")
    for m in range(1, 13):
        print(f"{m:2}   {2*m:4}                          {check_bounds(m)}")


if __name__ == "__main__":
    main()
