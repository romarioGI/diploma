"""One input format and dispatch path for terminal and local web requests."""
import re

from sympy import Symbol

from .engine import solve
from .hermite import compare_queries
from .sturm import explain_sturm
from .syntax import parse_term


# The browser presets and the standalone gallery submit the same two inputs.
TABLE_EXAMPLES = ("exists x. x^2=a and x>1", "exists x. x^2<=a and x>=2")


_ROOT_FIELDS = {"p", "q", "var", "left", "right"}
_INPUTS = {
    "qe": {"formula", "method", "field"},
    "sturm": _ROOT_FIELDS,
    "compare": _ROOT_FIELDS,
    "functions": {"formula", "dimension", "integers"},
    "nash": {"formula", "dimension", "integers", "operators"},
    "partition": {"length", "points", "chi", "parts"},
    "phase": {"formula", "phases"},
    "orbit": {"formula", "quantifier"},
}


def _nash_degrees(value):
    """Keep declarations distinct when converting CLI or form input to a mapping."""
    degrees = {}
    for spec in value.split(","):
        match = re.fullmatch(r"([^\W\d_]\w*)\s*=\s*([0-9]+)", spec.strip())
        if not match or int(match[2]) < 1:
            raise ValueError("Укажите для каждого оператора положительную целую границу степени, например T=2, S=1.")
        name, degree = match.groups()
        if name in degrees:
            raise ValueError(f"Оператор {name} объявлен повторно.")
        degrees[name] = int(degree)
    return degrees


def calculate(params: dict, *, trace=True) -> dict:
    if not isinstance(params, dict) or not all(isinstance(v, str) for v in params.values()):
        raise ValueError("Ожидаются текстовые поля запроса.")
    mode = params.get("mode", "qe")
    if mode not in _INPUTS or params.keys() - {"mode"} - _INPUTS[mode]:
        raise ValueError("Неизвестный режим или параметр запроса.")
    if mode == "qe":
        return solve(params.get("formula", ""), trace=trace, field=params.get("field", "rcf"),
                     method=params.get("method", "table"))
    if mode == "functions":
        from . import functions
        return functions.calculate(params, trace=trace)
    if mode == "nash":
        from . import nash_qe
        degrees = _nash_degrees(params.get("operators", ""))
        dimension = params.get("dimension", "1")
        if not re.fullmatch(r"[0-9]+", dimension) or int(dimension) < 1:
            raise ValueError("Размерность должна быть положительным целым числом.")
        return nash_qe.calculate(params.get("formula", ""), degrees, dimension=int(dimension),
                                 integers=params.get("integers", ""), trace=trace)
    if mode == "partition":
        from . import partition
        return partition.calculate(params)
    if mode == "phase":
        from . import phase
        return phase.calculate(params, trace=trace)
    if mode == "orbit":
        from .orbit import orbit
        formula = params.get("formula", "")
        result = orbit(formula, quantifier=params.get("quantifier", "exists"))
        return dict(mode=mode, formula=formula, **result)
    x = parse_term(params.get("var", "x"))
    if not isinstance(x, Symbol):
        raise ValueError("Укажите имя переменной.")
    p, q = parse_term(params.get("p", "")), parse_term(params.get("q", "1"))
    endpoints = {k: parse_term(params[k]) if params.get(k, "").strip() else None
                 for k in ("left", "right")}
    method = compare_queries if mode == "compare" else explain_sturm
    return method(p, q, x, **endpoints)


def _family_lines(locus):
    """Describe the same symbolic convergence cases as the HTML report."""
    z = locus["symbol"]
    if locus["method"] == "power":
        yield f"Степенной ряд в точке {locus['phase']}"
        yield f"F({z}) = {locus['generators'][0]}"
    else:
        label = ("Сходимость при смешанных радиусах" if locus["method"] == "mixed"
                 else "Сходимость при изменении параметров")
        yield f"{label} · θ = {locus['phase']}"
        a, b = locus["generators"]
        yield f"A({z}) = {a}    B({z}) = {b}"
    if locus["variables"]:
        name = "Параметр" if len(locus["variables"]) == 1 else "Параметры"
        yield name + " ряда — " + ", ".join(locus["variables"])
    yield locus["description"]
    if locus.get("cases"):
        yield "Условие на параметры    →    Фазы сходимости за период"
        for case in locus["cases"]:
            yield f"  {case['condition']}    →    {case['phases']}"


def _orbit_lines(data):
    universal = data["quantifier"] == "forall"
    yield f"{'∀' if universal else '∃'} t ≥ 0   x = t, y = √2·t   ({data['formula']})"
    if universal:
        yield "Ищем момент, когда условие нарушено."
    yield "Условие на алгебраические параметры    " + data["core"]
    witness = data["witness_projection"]
    if witness is None:
        yield "Объединение оставшихся конечных целей конечно."
        yield "Ответ на вещественных параметрах    " + data["result"]
    else:
        for angle, chart in witness["chart"].items():
            theta = f"{chart['scale']}·{angle}"
            if chart["kind"] == "pole":
                yield f"{theta} = π (mod 2π)"
            else:
                term = ("tan((" + theta + ")/2)" if chart["kind"] == "circle"
                        else f"{chart['kind']}({theta})")
                yield f"{chart['coordinate']} = {term}"
        yield f"Бесконечная проекция на {witness['coordinate']}    {witness['condition']}"
        yield "Множество ответов не полуалгебраично."
        qualifier = "необходимо" if universal else "достаточно"
        yield f"На произвольных вещественных параметрах полученное условие лишь {qualifier}."


def demonstration(data: dict) -> str:
    """Plain-text walk through each actual frame, also usable via a pipe."""
    mode = data.get("mode")
    if mode in ("functions", "nash"):
        from . import functions
        report = functions.demonstration(data)
        if mode == "nash":
            operators = ", ".join(f"{k}={v}" for k, v in data["degrees"].items())
            intro = f"Операторы Нэша и границы степеней — {operators}"
            if data["source_formula"] != data["formula"]:
                intro += "\n" + data["source_formula"]
            if data.get("calls"):
                intro += "\nОбозначения в вычислении"
                for name, value in data["calls"].items():
                    intro += f"\n  {name} = {value}"
            elif max(data["degrees"].values()) == 1:
                intro += "\nАффинный отклик. Индексы 0 и 1 обозначают свободный член и коэффициент при аргументе."
            if data["source_formula"] != data["formula"]:
                intro += "\nСведение к функциям"
            return intro + "\n" + report
        return report
    if mode == "partition":
        from . import partition
        return partition.demonstration(data)
    if mode == "phase":
        from . import phase
        return phase.demonstration(data)
    if mode == "orbit":
        return "\n".join(_orbit_lines(data))
    lines = []
    if "chain" in data:
        lines.append(f"p = {data['p']}    q = {data['q']}    ({data['left']}, {data['right']})")
        for p, l, r in zip(data["chain"], data["minus"], data["plus"]):
            lines.append(f"{l:+}   {r:+}    {p}")
        lines.append(f"V(a+) − V(b−) = {data['variations_minus']} − {data['variations_plus']}")
        for query in data.get("queries", []):
            lines.append(f"Вес {query['label']}    Штурм {query['sturm']['result']}"
                         f"    Эрмит {query['hermite']}")
            for form in query["forms"]:
                lines.append(f"H({form['q']})    сигнатура {form['result']}")
                lines.extend("  ".join(row) for row in form["matrix"])
        if "counts" in data:
            lines.append("Число корней    q<0 {negative}    q=0 {zero}    q>0 {positive}".format(**data["counts"]))
    else:
        lines.append(data["formula"])
        if "reduction" in data:
            lines.extend(data["shifts"])
            for locus in data["loci"]:
                if locus["kind"] == "parametric":
                    lines.extend(_family_lines(locus))
                    continue
                lines.append(f"A(z) = {locus['generators'][0]}    B(z) = {locus['generators'][1]}")
                count = "вся окружность" if locus["kind"] == "all" else locus["count"]
                lines.append(f"Фаза {locus['phase']}. Сходимость за период — {count}. "
                             f"g(t) = {locus['polynomial']}. Точка π — {'да' if locus['pole'] else 'нет'}.")
                if "regular" in locus:
                    a, b = locus["regular"]
                    lines.append(f"z = exp(iθ), z^{count} = {locus['orientation']}. "
                                 f"На этих фазах сумма равна Re({a}) + Im({b}).")
            lines.extend(c["description"] for c in data["charts"])
            lines.append("Сведение к многочленам    " + data["reduction"])
        for step in data["steps"]:
            lines.append(f"\n{step['quantifier']} {step['variable']}. ({step['body']})")
            for branch in step["branches"]:
                lines.append(f"При условии {branch['condition']}")
                before = ["(−∞, +∞)"]
                for frame in branch["frames"]:
                    if step["method"] == "table" and frame["rows"]:
                        row = frame["rows"][-1]
                        lines.append(f"{row['polynomial']} · {row['source']}")
                    lines.append(frame["note"])
                    columns = frame["columns"]
                    for split in frame.get("splits", []):
                        i = split["point"]
                        lines.append(before[split["interval"]] + " → " + "  ".join(columns[i-1:i+2]))
                    lines.append("  ".join(columns))
                    for row in frame["rows"]:
                        lines.append("  ".join("0+−"[s] for s in row["signs"]) + "    " + row["polynomial"])
                    before = columns
                lines.append("  ".join("1" if t else "0" for t in branch["truth"]) + "    тело")
                count = "∞" if branch["solutions"] == "infinite" else branch["solutions"]
                symbol = "∃" if step["quantifier"] == "exists" else "∀"
                lines.append(f"Решений тела — {count}. {symbol}{step['variable']} "
                             f"→ {'истина' if branch['result'] else 'ложь'}")
            lines.append("Итог шага    " + step["result"])
        lines.extend(data["notes"])
    lines.append(f"Ответ    {data['result']}")
    return "\n".join(lines)
