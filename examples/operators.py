"""Reproduce the local operator examples of chapter 8."""
import argparse
from pathlib import Path

from tarski import functions
from tarski.operators import translate


def examples():
    identity = "every(P(f)^2=f^2+1)"
    yield "Один оператор для всех функций", "exists P. forall f. " + identity, {"P": 1}, ""
    yield "Свой оператор для каждой функции", "forall f. exists P. " + identity, {"P": 1}, ""
    yield ("Композиция аффинных операторов",
           "forall P. exists Q. forall f. every(Q(f)=P(P(f)))", {"P": 1, "Q": 1}, "")
    lengths = "exists P. vol1(P(0)>0)=u and vol1(P(1)>0)=v"
    yield "Две длины для постоянного по аргументу оператора", lengths, {"P": 0}, ""
    yield "Две длины для аффинного оператора", lengths, {"P": 1}, ""
    yield ("Длина и характеристика множества смены знака",
           "exists P. vol1(P(0)>0 and P(1)<0)=u and chi(P(0)>0 and P(1)<0)=n",
           {"P": 1}, "n")


def report(title, formula, degrees, integers="", dimension=1):
    bounds = ", ".join(f"deg {name} ≤ {d}" for name, d in degrees.items())
    data = functions.calculate(dict(formula=translate(formula, degrees, integers=integers),
                                    integers=integers, dimension=str(dimension)))
    return dict(title=title, chapter="Глава 8", question=f"{bounds}. {formula}", data=data)


def reports():
    return [report(*args) for args in examples()]


def main():
    parser = argparse.ArgumentParser(description="Кванторы по локальным полиномиальным операторам.")
    parser.add_argument("formula", nargs="?", help="формула в кавычках, без неё выполняются примеры")
    parser.add_argument("--operator", action="append", default=[], metavar="P=D",
                        help="верхняя граница степени, можно указать несколько операторов")
    parser.add_argument("--dimension", type=int, default=1, help="размерность единичного куба")
    parser.add_argument("--integers", default="", help="имена целых переменных через запятую")
    parser.add_argument("--demo", action="store_true", help="показать ход исключения коэффициентов")
    parser.add_argument("--html", type=Path, help="сохранить отчёт с вычислениями")
    args = parser.parse_args()
    try:
        if args.formula is None:
            if args.operator or args.integers or args.dimension != 1:
                parser.error("Укажите формулу для заданных параметров.")
            results = reports()
        else:
            degrees = {}
            for spec in args.operator:
                name, _, degree = spec.partition("=")
                if name in degrees or not degree.isdecimal():
                    parser.error("Для каждого оператора укажите одну границу степени, например P=1.")
                degrees[name] = int(degree)
            results = [report("Локальные операторы", args.formula, degrees,
                              args.integers, args.dimension)]
        for item in results:
            print(item["title"])
            print(item["question"])
            data = item["data"]
            if args.demo:
                print(functions.demonstration(data))
            else:
                print(data["formula"])
                print(data["result"])
            print()
        if args.html:
            from tarski.web import html
            args.html.write_text(html(gallery=results), encoding="utf-8")
    except (ValueError, ArithmeticError, RecursionError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
