"""Exact witnesses for the square partition and the Euler remainder theorem.

The strips are left-closed, right-open, except that the last includes x = 1.
Each has its own vertical line for isolated points. Coordinates and lengths
are rational throughout. Only the SVG positions are rounded for display.
"""
from fractions import Fraction
from math import ceil
import re


def _read(params):
    if not isinstance(params, dict) or params.keys() - {"mode", "length", "points", "chi", "parts"}:
        raise ValueError("Неизвестный параметр разбиения.")
    if params.get("mode", "partition") != "partition" or not all(
            isinstance(v, str) for v in params.values()):
        raise ValueError("Укажите текстовые параметры разбиения квадрата.")

    def integer(key, label, default, low, high):
        value = params.get(key, default).strip()
        if re.fullmatch(r"[+-]?[0-9]{1,6}", value) and low <= int(value) <= high:
            return int(value)
        raise ValueError(f"{label} должно быть целым числом от {low} до {high}.")

    raw = params.get("length", "24").strip().replace(",", ".")
    try:
        if len(raw) > 30 or not re.fullmatch(r"[+]?(?:[0-9]+(?:/[0-9]+)?|[0-9]*\.[0-9]+)", raw):
            raise ValueError
        length = Fraction(raw)
        if length > 32:
            raise ValueError
    except (ValueError, ZeroDivisionError) as err:
        raise ValueError("Длина должна быть от 0 до 32. Допустимы 3, 7/2 и 0,25.") from err
    points = integer("points", "Число точек", "4", 0, 24)
    chi = integer("chi", "Значение χ", "0", -16, 16)
    parts = integer("parts", "Число частей", "3", 2, 8)
    if not length and chi:
        raise ValueError("При нулевой длине B пусто. Укажите χ(B) = 0.")
    return length, points, chi, parts


def _position(x, y, source):
    return dict(x=str(x), y=str(y), source=source + 1,
                px=round(float(352 * x), 6), py=round(float(352 * (1 - y)), 6))


def calculate(params):
    """Partition a unit square, then equidistribute its 2-dimensional rest A."""
    length, points, chi, k = _read(params)
    remainder_chi = 1 - points - chi
    target, r = divmod(remainder_chi, k)
    segments, holes = [], []
    n = ceil(length)
    # Reserve the first slot in each strip for a vertical line of points.
    slots = [len(range(i, n, k)) + 2 for i in range(k)]
    rails = [Fraction(i * slots[i] + 1, k * slots[i]) for i in range(k)]
    initial = [int(i == k - 1) for i in range(k)]
    for j in range(n):
        i = j % k
        x = rails[i] + Fraction(1 + j // k, k * slots[i])
        h = min(Fraction(1), length - j)
        segments.append(_position(x, h, i))
        # A half-open segment has χ = 0. Removing one point adds it to A.
        missing = len(range(j, -chi, n))
        initial[i] += missing
        for t in range(1, missing + 1):
            holes.append(_position(x, h * t / (missing + 1), i))

    # Allocate the disjoint sets of points first, then assign exact coordinates
    # on the reserved lines once the number of transfers is known.
    isolated, added, removed, transfers = [], [], [], []
    tasks = [[] for _ in range(k)]
    for group, size in ((isolated, points), (added, chi)):
        for j in range(size):
            tasks[j % k].append((group, None))
            initial[j % k] -= 1
    for i in range(r):
        tasks[i].append((removed, None))
    after = [initial[i] - (i < r) for i in range(k)]
    need = [i for i in range(k) for _ in range(target - after[i])]
    for i in range(k):
        for _ in range(after[i] - target):
            tasks[i].append((transfers, need.pop()))
    for i, queue in enumerate(tasks):
        for j, (group, to) in enumerate(queue, 1):
            point = _position(rails[i], Fraction(j, len(queue) + 1), i)
            if to is not None:
                point["to"] = to + 1
            group.append(point)

    strips = []
    for i in range(k):
        incoming = sum(p["to"] == i + 1 for p in transfers)
        outgoing = sum(p["source"] == i + 1 for p in transfers)
        strips.append(dict(index=i + 1, left=str(Fraction(i, k)), right=str(Fraction(i + 1, k)),
                           before=initial[i], deleted=int(i < r), outgoing=outgoing,
                           incoming=incoming, final=after[i] + incoming - outgoing))
    area = Fraction(1, k)
    if (sum(Fraction(s["y"]) for s in segments) != length or len(added) - len(holes) != chi
            or sum(initial) != remainder_chi or len(removed) != r or need
            or any(s["final"] != target for s in strips) or len(strips) * area != 1):
        raise ArithmeticError("Не выполнены условия разбиения квадрата.")
    return dict(mode="partition", length=str(length), points=points, chi=chi, parts=k,
                segments=segments, holes=holes, added=added, isolated=isolated,
                removed=removed, transfers=transfers, strips=strips,
                remainder_chi=remainder_chi, removed_count=r, target_chi=target, area=str(area),
                result=f"Минимум удаляемых точек — {r}. Площадь каждой части — {area}, χ = {target}.")


def demonstration(data):
    """Render the computed witness, including exact coordinates, for the CLI."""
    lines = ["Замкнутый единичный квадрат = A ⊔ B ⊔ C",
             f"Площадь A = 1, длина B = {data['length']}, число точек C = {data['points']}",
             f"χ(A) = 1 − ({data['chi']}) − {data['points']} = {data['remainder_chi']}",
             f"χ(A) mod {data['parts']} = {data['removed_count']}"]
    for seg in data["segments"]:
        lines.append(f"B    x = {seg['x']}, 0 ≤ y < {seg['y']}")
    for field, label in (("holes", "Из B в A"), ("added", "Из A в B"),
                         ("isolated", "C"), ("removed", "Удалить из A"),
                         ("transfers", "Перенос")):
        for p in data[field]:
            route = f" {p['source']} → {p['to']}" if "to" in p else ""
            lines.append(f"{label}{route}    ({p['x']}, {p['y']})")
    lines.append("Полоса    проекция на x    χ до удаления    удалено    отдано    получено    χ итог")
    for s in data["strips"]:
        end = "]" if s["right"] == "1" else ")"
        lines.append(f"{s['index']}    [{s['left']}, {s['right']}{end}    {s['before']}"
                     f"    {s['deleted']}    {s['outgoing']}    {s['incoming']}    {s['final']}")
    lines.append(data["result"])
    return "\n".join(lines)
