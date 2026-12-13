"""Compare the amount of data built for ∃x (x^n = 2 ∧ x > 1)."""
from sympy import Symbol

from tarski import compare_queries, solve


def compare(n):
    x = Symbol("x")
    branch = solve(f"exists x. (x^{n}=2 and x>1)")["steps"][0]["branches"][0]
    table = branch["frames"][-1]
    check = compare_queries(x**n - 2, x - 1, x)
    queries = [item["sturm"] for item in check["queries"]]
    isolated = solve(f"exists x. (x^{n}=2 and x>1)", method="isolate")
    numeric = isolated["steps"][0]["branches"][0]
    roots, signed, nonzero = [q["result"] for q in queries]
    positive = (nonzero + signed) // 2
    if (roots != 1 + (n % 2 == 0) or positive != 1
            or branch["solutions"] != numeric["solutions"] or numeric["solutions"] != positive
            or check["counts"]["positive"] != positive or not branch["result"]):
        raise AssertionError(f"Расхождение при n={n}")
    return (n, len(table["rows"]), len(table["columns"]),
            *(len(q["chain"]) for q in queries), roots, positive)


if __name__ == "__main__":
    print("n\trows\tcells\tS(1)\tS(q)\tS(q²)\troots\tx>1")
    for degree in (2, 3, 4, 8, 16):
        print(*compare(degree), sep="\t")
