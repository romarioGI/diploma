"""Command line entry point for the solver, HTML viewer and Sturm queries."""
import argparse
import json
from pathlib import Path
import sys

from sympy import Symbol

from . import explain_sturm, solve
from .syntax import parse_term


def main():
    parser = argparse.ArgumentParser(prog="python -m tarski",
                                     description="Элиминация кванторов и таблицы знаков")
    parser.add_argument("formula", nargs="?", help="формула в кавычках или через stdin")
    parser.add_argument("--field", choices=("rcf", "acf0"), default="rcf",
                        help="вещественно замкнутое поле (rcf) или алгебраически замкнутое характеристики 0 (acf0)")
    parser.add_argument("--json", action="store_true", help="вывести вычисления в JSON")
    parser.add_argument("--html", type=Path, help="записать интерактивную таблицу в файл")
    parser.add_argument("--serve", action="store_true", help="запустить локальную визуализацию")
    parser.add_argument("--port", type=int, default=8765, help="локальный порт (8765)")
    parser.add_argument("--sturm", metavar="P", help="посчитать различные действительные корни P")
    parser.add_argument("--weight", metavar="Q", help="суммировать знаки Q в корнях P")
    parser.add_argument("--var", help="переменная для --sturm (по умолчанию x)")
    args = parser.parse_args()
    if args.sturm is None and (args.weight is not None or args.var is not None):
        parser.error("--weight и --var применимы только вместе с --sturm")
    if args.field != "rcf" and (args.serve or args.html or args.sturm is not None):
        parser.error("Таблицы знаков и запросы Штурма требуют упорядоченного поля rcf.")
    try:
        if args.serve:
            if args.formula is not None or args.sturm is not None or args.html or args.json:
                parser.error("--serve запускается отдельно от расчётов.")
            if not 0 <= args.port <= 65535:
                parser.error("Номер порта должен быть от 0 до 65535.")
            from .web import serve
            return serve(args.port)
        if args.sturm is not None:
            if args.formula is not None or args.html:
                parser.error("--sturm запускается без логической формулы и --html.")
            x = parse_term(args.var if args.var is not None else "x")
            if not isinstance(x, Symbol):
                parser.error("--var требует имени переменной.")
            q = parse_term(args.weight if args.weight is not None else "1")
            result = explain_sturm(parse_term(args.sturm), q, x)
        else:
            text = args.formula
            if text is None:
                text = input("Формула > ") if sys.stdin.isatty() else sys.stdin.read().strip()
            result = solve(text, trace=bool(args.html or args.json), field=args.field)
            if args.html:
                from .web import html
                args.html.write_text(html(result), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else result["result"])
    except (ValueError, ArithmeticError, EOFError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
