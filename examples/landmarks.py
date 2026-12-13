"""Reproduce the benchmark inputs and print the solver's actual answers."""
import argparse
from fractions import Fraction

from examples import responses
from tarski.application import calculate

VECTORS = "forall a. forall b. forall c. forall d. "
CAUCHY = VECTORS + "(a*c+b*d)^2 <= (a^2+b^2)*(c^2+d^2)"
EQUALITY = VECTORS + "((a*c+b*d)^2 = (a^2+b^2)*(c^2+d^2) <-> a*d=b*c)"
LINES = "(u-1)*x+v*y=0 and u*(x-1)+v*y=0 and x=u"
INCIDENCE = "exists x. exists y. " + LINES
ALTITUDES = f"forall u. forall v. (v!=0 -> ({INCIDENCE}))"
QUADRATIC = "exists x. a*x^2+b*x+c=0"
CUBIC = "exists x. x^3-x-a=0"
FIELDS = "exists x. x^2+1=0"
QUINTIC = "exists x. x>1 and x<2 and x^5-x=a"

VOLUMES = (Fraction(3, 4), Fraction(1, 2), Fraction(3, 4))
CHI = (7, -3, 2)


def colours(m):
    def part(sign):
        event = f"g{sign}0 and h=1"
        return f"(vol{m}({event})=u and chi({event})=q)"

    return dict(mode="functions", dimension=str(m), integers="q",
                formula=f"forall g. exists h. u>0 and ({part('>=')} or {part('<')})")


def show(formula, *, counts=False, **options):
    data = calculate(dict(formula=formula, **options), trace=counts)
    print(formula, "→", data["result"])
    if counts:
        # Only for a single equation with one binder, no independent conjuncts.
        step, = data["steps"]
        for branch in step["branches"]:
            print("  ", branch["condition"], "→", branch["solutions"])


def geometry():
    for formula in (CAUCHY, EQUALITY, ALTITUDES, INCIDENCE, "forall u. forall v. " + INCIDENCE):
        show(formula)


def roots():
    for formula in (QUADRATIC, CUBIC):
        show(formula, counts=True)
    for p in ("(x+1)^2*(x-2)", "(x-1)^2*(x+2)"):
        query = calculate(dict(mode="compare", p=p, q="3*x^2-3"))
        print(p, "при весе 3*x^2-3 →", query["counts"])


def fields():
    for field in ("rcf", "acf0"):
        print(field, end="  ")
        show(FIELDS, field=field)


def quintic():
    show(QUINTIC)
    for a in (0, 1, 30):
        show(QUINTIC.replace("=a", f"={a}"))
    p = "x^5-x-1"
    result = calculate(dict(formula=f"exists x. {p}=0", method="isolate"))
    print(p, result["steps"][0]["branches"][0]["frames"][0]["note"])
    print("Корней в (1, 2) →", calculate(dict(mode="sturm", p=p, left="1", right="2"))["result"])


def measures():
    print("Меры", *VOLUMES, "   χ", *CHI)
    for m in (1, 2):
        print(f"Размерность {m}, q целое")
        show(**colours(m))
        witness = responses.solve(VOLUMES, CHI, m)
        if witness is None:
            raise ArithmeticError("Не найден оператор для трёх заданных откликов.")
        print("Минимальная степень", witness.degree)
        print("Слово\tМера\tχ\tМногочлен")
        for r in witness.regions:
            print(r.bits, r.volume, r.chi, r.polynomial, sep="\t")


def main():
    groups = dict(geometry=geometry, roots=roots, fields=fields,
                  quintic=quintic, measures=measures)
    parser = argparse.ArgumentParser(description="Эталонные задачи с ответами программы.")
    parser.add_argument("group", nargs="?", choices=groups, help="по умолчанию все группы")
    group = parser.parse_args().group
    for name in ([group] if group else groups):
        print(f"\n[{name}]")
        groups[name]()


if __name__ == "__main__":
    main()
