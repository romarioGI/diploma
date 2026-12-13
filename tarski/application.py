"""One input format and dispatch path for terminal and local web requests."""
from sympy import Symbol

from .engine import solve
from .hermite import compare_queries
from .sturm import explain_sturm
from .syntax import parse_term


def calculate(params: dict, *, trace=True) -> dict:
    if not isinstance(params, dict) or not all(isinstance(v, str) for v in params.values()):
        raise ValueError("Ожидаются текстовые поля запроса.")
    mode = params.get("mode", "qe")
    if mode == "qe":
        if params.keys() - {"mode", "formula", "method", "field"}:
            raise ValueError("Неизвестный параметр формулы.")
        return solve(params.get("formula", ""), trace=trace, field=params.get("field", "rcf"),
                     method=params.get("method", "table"))
    if mode not in ("sturm", "compare") or params.keys() - {"mode", "p", "q", "var", "left", "right"}:
        raise ValueError("Неизвестный режим или параметр запроса.")
    x = parse_term(params.get("var", "x"))
    if not isinstance(x, Symbol):
        raise ValueError("Укажите имя переменной.")
    p, q = parse_term(params.get("p", "")), parse_term(params.get("q", "1"))
    endpoints = {k: parse_term(params[k]) if params.get(k, "").strip() else None
                 for k in ("left", "right")}
    method = compare_queries if mode == "compare" else explain_sturm
    return method(p, q, x, **endpoints)


def demonstration(data: dict) -> str:
    """Plain-text walk through each actual frame, also usable via a pipe."""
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
        for step in data["steps"]:
            lines.append(f"\n{step['quantifier']} {step['variable']}. ({step['body']})")
            for branch in step["branches"]:
                lines.append(f"При условии {branch['condition']}")
                for frame in branch["frames"]:
                    lines.append(frame["note"])
                    lines.append("  ".join(frame["columns"]))
                    for row in frame["rows"]:
                        lines.append("  ".join("0+−"[s] for s in row["signs"]) + "    " + row["polynomial"])
                lines.append("  ".join("1" if t else "0" for t in branch["truth"]) + "    тело")
            lines.append("Итог шага    " + step["result"])
        lines.extend(data["notes"])
    lines.append(f"Ответ    {data['result']}")
    return "\n".join(lines)
