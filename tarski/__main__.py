"""Command line entry point for the solver and live demonstration."""
import argparse
import json
from pathlib import Path
import sys

from .application import calculate, demonstration


def _arguments(args):
    """Treat a leading minus in a quoted polynomial as part of the expression."""
    i = 0
    while i < len(args):
        token = args[i]
        i += 1
        if token in {"--weight", "--sturm", "--left", "--right", "--html"} and i < len(args):
            if args[i].startswith("-") and not args[i].startswith("--"):
                token += "=" + args[i]
                i += 1
        elif token.startswith("-") and not token.startswith("--") and token != "-h":
            token = " " + token
        yield token


def main():
    parser = argparse.ArgumentParser(prog="python -m tarski",
                                     description="Элиминация кванторов и таблицы знаков")
    parser.add_argument("formula", nargs="?", help="формула в кавычках или через stdin")
    parser.add_argument("--field", choices=("rcf", "real", "acf0"), default="rcf", help="real для рядов и тригонометрии над ℝ, rcf по умолчанию")
    parser.add_argument("--method", choices=("table", "isolate"), default="table",
                        help="таблицы или изоляция корней на шагах без параметров")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="вернуть подробный JSON")
    output.add_argument("--demo", action="store_true", help="показать ход решения в терминале")
    parser.add_argument("--html", type=Path, help="сохранить пошаговую демонстрацию в файл")
    parser.add_argument("--serve", action="store_true", help="открыть локальный сервер демонстрации")
    parser.add_argument("--port", type=int, default=8765, help="локальный порт (8765)")
    parser.add_argument("--sturm", metavar="P", help="сосчитать различные вещественные корни P")
    parser.add_argument("--weight", metavar="Q", help="суммировать знаки Q в корнях P")
    parser.add_argument("--var", help="переменная для --sturm (по умолчанию x)")
    parser.add_argument("--left", help="левая граница открытого интервала")
    parser.add_argument("--right", help="правая граница открытого интервала")
    parser.add_argument("--compare", action="store_true", help="сверить три запроса с матрицами Эрмита")
    args = parser.parse_args(list(_arguments(sys.argv[1:])))
    options = dict(q=args.weight, var=args.var, left=args.left, right=args.right)
    if args.sturm is None and (args.compare or any(v is not None for v in options.values())):
        parser.error("--weight, --var, --left, --right и --compare применимы вместе с --sturm")
    if (args.sturm is not None or args.serve) and (args.field != "rcf" or args.method != "table"):
        parser.error("--field и --method относятся к элиминации кванторов.")
    try:
        if args.serve:
            if args.formula is not None or args.sturm is not None or args.html or args.json or args.demo:
                parser.error("--serve запускается отдельно от расчётов.")
            if not 0 <= args.port <= 65535:
                parser.error("Номер порта должен быть от 0 до 65535.")
            from .web import serve
            return serve(args.port)
        if args.sturm is not None:
            if args.formula is not None:
                parser.error("--sturm запускается без логической формулы.")
            params = {k: v.strip() for k, v in options.items() if v is not None}
            params.update(mode="compare" if args.compare else "sturm", p=args.sturm.strip())
        else:
            text = args.formula
            if text is None:
                text = input("Формула > ") if sys.stdin.isatty() else sys.stdin.read()
            params = dict(formula=text.strip(), field=args.field, method=args.method)
        result = calculate(params, trace=bool(args.html or args.json or args.demo))
        if args.html:
            from .web import html
            args.html.write_text(html(result), encoding="utf-8")
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.demo or args.compare:
            print(demonstration(result))
        else:
            print(result["result"])
    except (ValueError, ArithmeticError, EOFError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
