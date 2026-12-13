"""Saturate by derivatives and pseudo-remainders, then insert rows by degree."""
from dataclasses import dataclass

from sympy import Expr, Symbol

from .algebra import (
    Inconsistent, LimitExceeded, remainder, sign_of, specialize, univariate,
)
from .syntax import pretty


@dataclass(frozen=True)
class Row:
    polynomial: Expr
    degree: int
    leading: int
    source: str


def labels(n: int) -> list[str]:
    """n finite boundary points. The infinite ends are never point cells."""
    digits = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
    points = ["−∞", *("α" + str(i).translate(digits) for i in range(1, n + 1)), "+∞"]
    columns = []
    for left, right in zip(points, points[1:]):
        if left != "−∞":
            columns.append(left)
        columns.append(f"({left}, {right})")
    return columns


class Table:
    def __init__(self, x: Symbol, conditions: dict[Expr, int], trace: bool):
        self.x, self.conditions, self.trace = x, conditions, trace
        self.rows: dict[Expr, Row] = {}
        self.remainders: dict[tuple[Expr, Expr], tuple[Expr, int]] = {}
        self.signs: dict[Expr, list[int]] = {}
        self.roots: list[Expr] = []  # one defining polynomial per point
        self.frames: list[dict] = []
        self.splits: list[dict] = []

    def add(self, p, source):
        u, scale = specialize(p, self.x, self.conditions)
        if scale and u not in self.rows:
            a = univariate(u, self.x)
            leading = sign_of(a.LC(), self.conditions)
            if self.trace and p != u:
                relation = "противоположен знаку" if scale < 0 else "совпадает со знаком"
                source += f" · знак {relation} ({pretty(p)})"
            self.rows[u] = Row(u, a.degree(), leading, source)
        return u, scale

    def divide(self, p: Row, q: Row):
        f, g = p.polynomial, q.polynomial
        rem = remainder(f, g, self.x)
        source = f"Псевдоостаток ({pretty(f)}, {pretty(g)})" if self.trace else ""
        u, scale = self.add(rem, source)
        # At a root of g, sign(f) is sign(prem) TIMES sign(lc(g))^k.
        self.remainders[f, g] = u, scale * q.leading ** (p.degree - q.degree + 1)

    def saturate(self):
        # Every new derivative / remainder has smaller degree than its parent.
        # Constants supply signs but never define a boundary.
        done = []
        while len(done) != len(self.rows):
            batch = list(self.rows.values())[len(done):]
            for p in batch:
                if p.degree:
                    f = p.polynomial
                    source = f"Производная {pretty(f)} по {self.x}" if self.trace else ""
                    self.add(f.diff(self.x), source)
                    for q in done:
                        if q.degree and p.degree >= q.degree:
                            self.divide(p, q)
                        if q.degree >= p.degree:
                            self.divide(q, p)
                done.append(p)
                if self.trace and len(self.rows) > 160:
                    raise LimitExceeded("Слишком много строк для визуализации. Запустите CLI без --html, --demo и --json.")

    def insert(self, row: Row):
        p = row.polynomial
        self.splits = []
        if not row.degree:
            self.signs[p] = [row.leading] * (2 * len(self.roots) + 1)
            return "Постоянный по переменной многочлен имеет один знак на всей прямой."

        edges = [row.leading * (-1)**row.degree]
        for j, g in enumerate(self.roots):
            u, scale = self.remainders[p, g]
            edges.append(scale * self.signs[u][2*j + 1] if scale else 0)
        edges.append(row.leading)

        # Old rows are constant on each old open interval. Splitting one
        # copies its column three times, including the new point.
        new, indices, roots = [], [], []
        for j, (left, right) in enumerate(zip(edges, edges[1:])):
            if not left and not right:
                # A nonconstant polynomial cannot vanish at both ends of a
                # derivative-free interval (Rolle). Ignore this impossible path.
                raise Inconsistent
            if left * right < 0:
                # Zero-based column numbers in the previous and current frame.
                # Even columns are intervals, odd columns are root points.
                if self.trace:
                    self.splits.append({"interval": 2*j, "point": len(new) + 1})
                new.extend([left, 0, right])
                indices.extend([2*j] * 3)
                roots.append(p)
            else:
                new.append(left or right)
                indices.append(2*j)
            if j < len(self.roots):
                new.append(right)
                indices.append(2*j + 1)
                roots.append(self.roots[j])

        count = len(roots) - len(self.roots)
        if count:
            self.signs = {g: [s[k] for k in indices] for g, s in self.signs.items()}
        self.roots, self.signs[p] = roots, new
        if not self.trace:
            return ""
        left, right = ("+" if s > 0 else "−" for s in (edges[0], edges[-1]))
        note = f"Знаки на концах прямой {left} и {right}. "
        if len(edges) > 2:
            note += "В старых точках знак даёт остаток с поправкой на старший коэффициент. "
        return note + f"Новых корней на интервалах монотонности — {count}. Общих со старыми строками — {edges.count(0)}."

    def build(self, polynomials, budget):
        aliases = {}
        for p in polynomials:
            alias = self.add(p, "Из формулы")
            aliases[p] = alias
            if not alias[1] and self.trace:
                self.rows[alias[0]] = Row(alias[0], 0, 0, f"{pretty(p)} обращается в ноль")
        self.saturate()
        for row in sorted(self.rows.values(), key=lambda r: r.degree):
            note = self.insert(row)
            if self.trace:
                budget(len(self.signs) * (2 * len(self.roots) + 1))
                self.frames.append({
                    "columns": labels(len(self.roots)), "note": note, "splits": self.splits,
                    "rows": [{"polynomial": pretty(p), "signs": values,
                              "source": self.rows[p].source} for p, values in self.signs.items()],
                })
        if self.trace and not self.frames:
            self.frames.append({"columns": labels(0), "rows": [], "splits": [],
                                "note": "Значение формулы уже известно на всей прямой."})
        return aliases
