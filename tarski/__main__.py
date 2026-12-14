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
        if token in {"--weight", "--sturm", "--left", "--right", "--html", "--chi",
                     "--dimension", "--length", "--points", "--parts"} and i < len(args):
            if args[i].startswith("-") and not args[i].startswith("--"):
                token += "=" + args[i]
                i += 1
        elif token.startswith("-") and not token.startswith("--") and token != "-h":
            token = " " + token
        yield token


def _request(args, parser):
    """Translate a validated set of mode-specific flags into the web request shape."""
    mode = args.mode
    if args.sturm is not None:
        mode = "compare" if args.compare else "sturm"
    elif args.nash:
        mode = "nash"
    elif args.orbit is not None:
        mode = "orbit"
    if args.compare and args.sturm is None:
        parser.error("--compare применяется вместе с --sturm.")
    groups = {
        "qe": ("field", "method"),
        "sturm": ("weight", "var", "left", "right"),
        "partition": ("length", "points", "chi", "parts"),
        "functions": ("dimension", "integers"),
        "phase": ("phases",),
        "serve": ("port",),
    }
    params = {"mode": mode}
    if mode == "nash":
        params["operators"] = ",".join(args.nash)
        groups[mode] = groups.pop("functions")
    for owner, names in groups.items():
        for name in names:
            value = getattr(args, name)
            if value is None:
                continue
            if mode != owner and not (mode == "compare" and owner == "sturm"):
                target = "кванторов над полем" if owner == "qe" else "--" + owner
                parser.error(f"--{name} применяется только для {target}.")
            params["q" if name == "weight" else name] = str(value).strip()
    if mode in ("serve", "sturm", "compare", "partition"):
        if args.formula is not None:
            parser.error("В этом режиме логическая формула не требуется.")
        if args.sturm is not None:
            params["p"] = args.sturm.strip()
        return params
    if mode == "orbit":
        params["quantifier"] = args.orbit
    text = args.formula
    if text is None:
        text = input("Формула > ") if sys.stdin.isatty() else sys.stdin.read()
    params["formula"] = text.strip()
    return params


def main():
    parser = argparse.ArgumentParser(prog="python -m tarski",
                                     description="Элиминация кванторов и таблицы знаков")
    parser.add_argument("formula", nargs="?", help="формула в кавычках или через stdin")
    parser.set_defaults(mode="qe")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--serve", action="store_const", const="serve", dest="mode",
                       help="открыть локальный сервер демонстрации")
    modes.add_argument("--sturm", metavar="P", help="сосчитать различные вещественные корни P")
    modes.add_argument("--nash", metavar="T=D", action="append",
                       help="оператор Нэша с границей полной степени D (ключ можно повторять)")
    modes.add_argument("--functions", action="store_const", const="functions", dest="mode",
                       help="исключить кванторы по определимым функциям на кубе")
    modes.add_argument("--partition", action="store_const", const="partition", dest="mode",
                       help="построить разбиение квадрата с заданными мерами и характеристиками")
    modes.add_argument("--phase", action="store_const", const="phase", dest="mode",
                       help="решить задачу с алгебраическими фазами")
    modes.add_argument("--orbit", choices=("exists", "forall"),
                       help="связать x=t и y=√2·t одним квантором по t≥0")
    parser.add_argument("--port", type=int, help="локальный порт для --serve (8765)")
    parser.add_argument("--field", choices=("rcf", "real", "acf0"),
                        help="real для рядов и тригонометрии над ℝ, rcf по умолчанию")
    parser.add_argument("--method", choices=("table", "isolate"),
                        help="таблицы или изоляция корней на шагах без параметров")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="вернуть подробный JSON")
    output.add_argument("--demo", action="store_true", help="показать ход решения в терминале")
    parser.add_argument("--html", type=Path, help="сохранить пошаговую демонстрацию в файл")
    parser.add_argument("--weight", metavar="Q", help="суммировать знаки Q в корнях P")
    parser.add_argument("--var", help="переменная для --sturm (по умолчанию x)")
    parser.add_argument("--left", help="левая граница открытого интервала")
    parser.add_argument("--right", help="правая граница открытого интервала")
    parser.add_argument("--compare", action="store_true", help="сверить три запроса с матрицами Эрмита")
    parser.add_argument("--dimension", help="для --functions и --nash, размерность куба")
    parser.add_argument("--integers", help="для --functions и --nash, имена целых переменных через запятую")
    parser.add_argument("--length", help="для --partition, сумма длин (24)")
    parser.add_argument("--points", help="для --partition, число отдельных точек (4)")
    parser.add_argument("--chi", help="для --partition, характеристика линейной части (0)")
    parser.add_argument("--parts", help="для --partition, число полос (3)")
    parser.add_argument("--phases", help="для --phase, имена фаз через запятую (t,s)")
    args = parser.parse_args(list(_arguments(sys.argv[1:])))
    try:
        params = _request(args, parser)
        if params["mode"] == "serve":
            if args.html or args.json or args.demo:
                parser.error("--serve запускается отдельно от расчётов.")
            port = 8765 if args.port is None else args.port
            if not 0 <= port <= 65535:
                parser.error("Номер порта должен быть от 0 до 65535.")
            from .web import serve
            return serve(port)
        result = calculate(params, trace=bool(args.html or args.json or args.demo))
        if args.html:
            from .web import html
            args.html.write_text(html(result), encoding="utf-8")
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.demo or args.compare or result["result"] is None:
            print(demonstration(result))
        else:
            print(result["result"])
    except (ValueError, ArithmeticError, EOFError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
