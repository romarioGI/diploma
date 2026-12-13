"""Parametric series. All tests are in the language of ordered rings.

The angular chart is applied last. Keeping cos(theta) and sin(theta)
symbolic here lets every branch use the same polynomial identities.
"""
from dataclasses import dataclass
from functools import lru_cache

import sympy as sp

from .algebra import LimitExceeded, SIGNS
from .engine import _linear_intervals, combine, condition, negate
from .hankel import rational_graph
from .syntax import Atom, Logic, pretty, render

C, S = sp.Dummy("cos"), sp.Dummy("sin")
ZERO = sp.S.Zero


def _and(*args):
    return combine("and", args)


def _or(*args):
    return combine("or", args)


def _test(p, op="="):
    return condition(sp.expand(p), SIGNS[op])


def _at(p, i):
    return p[i] if 0 <= i < len(p) else ZERO


def _harmonic(k):
    if k == 0:
        return sp.S.One, ZERO
    return sp.chebyshevt(abs(k), C), sp.sign(k)*S*sp.chebyshevu(abs(k)-1, C)


def _project(x, y, k):
    c, s = _harmonic(k)
    return x*c + y*s


def _trim(values):
    seq = list(values)
    while len(seq) > 1 and seq[-1] == 0:
        seq.pop()
    return tuple(seq)


def validate_lists(*seqs):
    for seq in seqs:
        if not seq or len(seq) > 33:
            raise LimitExceeded("В списке требуется от 1 до 33 коэффициентов.")
        for p in seq:
            if p.has(sp.Function):
                raise ValueError("Коэффициент должен быть многочленом над ℚ.")
            if p.free_symbols:
                if len(sp.Add.make_args(p)) > 128 or sp.Poly(p, *p.free_symbols).total_degree() > 32:
                    raise LimitExceeded("Слишком большой многочлен в коэффициенте ряда.")
    if not seqs[-1][0].is_Rational or not seqs[-1][0]:
        raise ValueError("Q(0) должна быть ненулевой рациональной константой.")


def _normalize(*seqs):
    first = sp.Rational(seqs[-1][0])
    return tuple(_trim([sp.expand(x / first) for x in seq]) for seq in seqs)


@dataclass(frozen=True)
class Geometric:
    # A-iB = (a0-i b0) + (a-i b) z^d / (1-(p+i q) z^d).
    d: int
    a0: sp.Expr
    a: sp.Expr
    b: sp.Expr
    p: sp.Expr
    q: sp.Expr

    @property
    def norm(self):
        return sp.expand(self.p**2 + self.q**2)

    @property
    def dot(self):
        return sp.expand(self.a*self.p - self.b*self.q)

    @property
    def stable(self):
        return _test(self.norm - 1, "<")

    @property
    def zero(self):
        return _and(_test(self.a), _test(self.b))

    @property
    def outside_zero(self):
        # If both coefficients vanish and the ratio vanishes with them,
        # the stable branch already covers this case.
        if all(t in (0, self.a, self.b, -self.a, -self.b) for t in (self.p, self.q)):
            return False
        return self.zero

    @property
    def orthogonal(self):
        if self.dot in (self.norm, -self.norm) and self.norm != 0:
            return False  # Used only outside the open disk.
        return _test(self.dot)

    def relation(self, target):
        c, s = _harmonic(self.d)
        on_axis = _test(self.p*s + self.q*c)
        exceptional = _or(self.outside_zero, _and(self.orthogonal, on_axis))
        if target is None:
            return _or(self.stable, exceptional)
        delta = target - self.a0
        den = 1 + self.norm - 2*(self.p*c - self.q*s)
        ordinary = _test(delta*den - (self.a*c + self.b*s - self.dot))
        return _or(_and(self.stable, ordinary),
                   _and(negate(self.stable), exceptional, _test(delta)))

    def image(self, kind, target):
        """Project the whole circle only when no other test uses the angle."""
        if kind == "forall":
            if target is None:
                return _or(self.stable, self.outside_zero)
            return _and(self.zero, _test(target - self.a0))
        if target is None:
            return _or(self.stable, self.orthogonal)
        delta = target - self.a0
        radius_test = ((1 - self.norm)*delta - self.dot)**2 - self.a**2 - self.b**2
        return _or(_and(self.stable, _test(radius_test, "<=")),
                   _and(negate(self.stable), self.orthogonal, _test(delta)))

    def cases(self):
        # The second branch describes a line through the origin, rotated
        # by arg(p+iq) and pulled back under the d-th power map.
        data = []
        def case(guard, kind, text):
            guard = _linear_intervals(guard)
            if guard is not False:
                data.append(dict(condition=render(guard), kind=kind, phases=text))

        case(_or(self.stable, self.outside_zero), "all", "Вся окружность")
        pair = _and(negate(self.stable), negate(self.outside_zero), self.orthogonal)
        if self.d == 1 and self.q == 0:
            case(pair, "two", "0 и π")
        else:
            angle = "θ" if self.d == 1 else f"{self.d}θ"
            equation = f"({pretty(self.p)}) sin({angle}) + ({pretty(self.q)}) cos({angle}) = 0"
            case(pair, "formula", f"Число точек — {2*self.d}. Условие {equation}")
        case(_and(negate(self.stable), negate(self.orthogonal)), "empty", "Нет фаз сходимости")
        return data


@lru_cache(maxsize=128)
def geometric(a, b, q):
    """Recognize a complex geometric tail by checking a polynomial identity.

    Dividing by a coefficient to guess the ratio is safe only when the
    candidate is polynomial AND the identity is verified before specializing.
    """
    a, b, q = _normalize(a, b, q)
    n = max(map(len, (a, b, q)))
    re = [sp.expand(_at(a, i) - a[0]*_at(q, i)) for i in range(n)]
    im = [sp.expand(_at(b, i) - b[0]*_at(q, i)) for i in range(n)]
    d = next((i for i in range(1, n) if re[i] or im[i]), None)
    if d is None:
        return Geometric(1, a[0], ZERO, ZERO, ZERO, ZERO)
    x, y = re[d], im[d]
    if not _at(re, 2*d) and not _at(im, 2*d):
        p, v = -_at(q, d), ZERO
    else:
        norm = x*x + y*y
        p = sp.cancel((x*_at(re, 2*d) + y*_at(im, 2*d))/norm - _at(q, d))
        v = sp.cancel((y*_at(re, 2*d) - x*_at(im, 2*d))/norm)
        if not all(t.is_polynomial() for t in (p, v)):
            return None
    for i in range(d, n+d):
        j = i-d
        if (sp.expand(_at(re, i) - p*re[j] - v*im[j] - x*_at(q, j)) or
                sp.expand(_at(im, i) - p*im[j] + v*re[j] - y*_at(q, j))):
            return None
    return Geometric(d, a[0], x, y, p, v)


def _binomial(a, b, q, target):
    """Q=1-r z^d. Split the coefficient stream into d residue classes."""
    d, r = len(q)-1, -q[-1]
    stable = _test(r*r-1, "<")
    start = max(0, max(len(a), len(b)) - d)

    def coefficients(p):
        seq = []
        for j in range(start+d):
            seq.append(sp.expand(_at(p, j) + r*_at(seq, j-d)))
        return seq

    x, y = coefficients(a), coefficients(b)
    prefix = ZERO
    vanished = []
    terms = []
    for j in range(start+d):
        if j < start:
            prefix += _project(x[j], y[j], j)
        elif x[j] or y[j]:
            vanished.extend((_test(x[j]), _test(y[j])))
            # On sin(dθ)=0, shifts by d multiply a term only by ±1.
            terms.append(_test(_project(x[j], y[j], j % d)))
    axis = _test(_harmonic(d)[1])
    exceptional = _or(_and(*vanished), _and(axis, *terms))
    if target is None:
        return _or(stable, exceptional)
    # Multiply the regular part by |1-r exp(i dθ)|².
    den = 1 + r*r - 2*r*_harmonic(d)[0]
    value = sum(_project(_at(a,j), _at(b,j), j) - r*_project(_at(a,j), _at(b,j), j-d)
                for j in range(max(len(a), len(b))))
    return _or(_and(stable, _test(value - den*target)),
               _and(negate(stable), exceptional, _test(prefix - target)))


def _quadratic(a, b, q, target):
    """Separate real and conjugate poles without constructing algebraic roots."""
    # The imaginary parts of the generating functions disappear on the
    # axis. Off the axis, opposite real roots are the only possible source
    # of cancellations between the two rotations of real poles.
    linear, quadratic = q[1:]
    real = _test(linear**2 - 4*quadratic, ">=")
    nonzero = _test(linear, "!=")
    opposite = False
    if nonzero is not True:
        opposite = _and(negate(nonzero), _binomial(a, b, (sp.S.One, ZERO, quadratic), target))

    def regular_value():
        if target is None:
            return True
        num = den = ZERO
        for i in range(max(len(a), len(b), len(q))):
            for j, v in enumerate(q):
                num += v*_project(_at(a,i), _at(b,i), i-j)
                den += v*_at(q,i)*_harmonic(i-j)[0]
        return _test(num - target*den)

    real_case = complex_case = False
    if real is not False:
        stable_a, stable_b = rational_graph(a, q), rational_graph(b, q)
        if target is None:
            relation = _and(stable_a, _or(stable_b, _test(S)))
        elif not any(a):
            relation = _or(_and(_test(S), _test(target)),
                           _and(_test(S, "!="), stable_b, regular_value()))
        else:
            def at_sign(sign):
                return rational_graph([v*sign**i for i,v in enumerate(a)],
                                      [v*sign**i for i,v in enumerate(q)], target)
            relation = _or(_and(_test(S, "!="), stable_a, stable_b, regular_value()),
                           _and(_test(C-1), at_sign(1)), _and(_test(C+1), at_sign(-1)))
        real_case = _and(real, nonzero, relation)
    if real is not True:
        # Nonreal roots have the same modulus. Outside strict stability,
        # the proper part can converge only if it vanishes identically.
        # Its rotated denominator has degree four, so four zeros suffice.
        start = max(0, max(len(a), len(b))-2)
        def coefficients(p):
            stream = []
            for j in range(start+4):
                stream.append(sp.expand(_at(p,j) - linear*_at(stream,j-1)
                                        - quadratic*_at(stream,j-2)))
            return stream
        x, y = coefficients(a), coefficients(b)
        terms = [_project(x[j], y[j], j) for j in range(start+4)]
        stable = _test(quadratic-1, "<")
        # A nonzero real tail has both conjugate poles. Away from the
        # axis, cancellation of both rotations would make them opposite
        # (excluded here). On the axis only the cosine stream matters.
        if not any(x[start:]):
            vanished = _or(_test(S), _and(*(_test(v) for v in y[start:start+2])))
        elif not any(y[start:]):
            vanished = _and(*(_test(v) for v in x[start:start+2]))
        else:
            vanished = _and(*(_test(v) for v in terms[start:]))
        if target is None:
            relation = _or(stable, vanished)
        else:
            relation = _or(_and(stable, regular_value()),
                           _and(vanished, _test(sum(terms[:start])-target)))
        complex_case = _and(negate(real), nonzero, relation)
    return _or(opposite, real_case, complex_case)


@lru_cache(maxsize=64)
def paired_graph(a, b, q, target=None):
    """Test the sum at the formal unit point C+iS, including cancellations."""
    geo = geometric(a, b, q)
    if geo:
        return geo.relation(target)
    a, b, q = _normalize(a, b, q)
    if len(q) == 1:
        if target is None:
            return True
        value = sum(_project(_at(a, j), _at(b, j), j) for j in range(max(len(a), len(b))))
        return _test(value - target)
    if not any(q[1:-1]):
        return _binomial(a, b, q, target)
    if len(q) > 3:
        raise LimitExceeded("Для общего парного ряда проверка Ганкеля поддерживает степень Q до 2.")
    return _quadratic(a, b, q, target)


@lru_cache(maxsize=64)
def power_graph(x, p, q, target=None):
    """Ordinary sum at x on its actual domain, including the boundary."""
    p, q = _normalize(p, q)
    if len(q) == 1:
        return True if target is None else _test(sum(v*x**i for i, v in enumerate(p)) - target)
    if not any(q[1:-1]):
        d, r = len(q)-1, -q[-1]
        radius = _test((r*x**d)**2 - 1, "<")
        # A nonzero geometric tail along any residue class forces divergence
        # outside this open disk. When they all vanish the sum is polynomial.
        start = max(0, len(p)-d)
        coeffs = []
        for i in range(start+d):
            coeffs.append(sp.expand(_at(p,i) + r*_at(coeffs,i-d)))
        zero = _and(*(_test(v) for v in coeffs[start:]))
        if target is None:
            return _or(radius, zero)
        value = sum(v*x**i for i,v in enumerate(p))
        prefix = sum(v*x**i for i,v in enumerate(coeffs[:start]))
        if zero is True:
            return _test(prefix - target)
        return _or(_and(radius, _test(value - target*(1-r*x**d))),
                   _and(zero, _test(prefix - target)))
    return rational_graph([v*x**i for i,v in enumerate(p)],
                          [v*x**i for i,v in enumerate(q)], target)


def substitute(node, c, s, clear):
    if isinstance(node, Atom):
        return clear(node.poly.xreplace({C:c, S:s}), node.op, False)
    if isinstance(node, Logic):
        return Logic(node.op, tuple(substitute(a, c, s, clear) for a in node.args))
    return node


def describe(args, power):
    argument, *rest = args
    seqs = rest[:2 if power else 3]
    variables = sorted({str(x) for seq in seqs for x in seq.free_symbols})
    # Never substitute a user parameter named z for the generating variable.
    name = "z"
    while name in variables:
        name += "_"
    z = sp.Symbol(name)
    def poly(seq):
        return sp.Poly.from_list(list(seq)[::-1], z).as_expr()

    den = poly(seqs[-1])
    fractions = [pretty(sp.cancel(poly(s)/den)) for s in seqs[:-1]]
    data = dict(kind="parametric", phase=pretty(argument), variables=variables,
                generators=fractions, cases=[], symbol=name)
    if power:
        return dict(data, method="power", description=(
            "Степенной ряд проверяется в указанном аргументе. Сначала устанавливается сходимость, "
            "затем равенство суммы заданному значению, если оно требуется."))
    geo = geometric(*seqs)
    if geo:
        return dict(data, method="geometric", cases=geo.cases(), description=(
            f"Начиная с частоты {geo.d}, ненулевые гармоники идут с шагом {geo.d}. "
            f"Квадрат модуля множителя прогрессии равен {pretty(geo.norm)}. "
            "При значениях меньше единицы ряд сходится при любой фазе. "
            "При остальных значениях проверяется обращение каждого члена хвоста в нуль."))
    if len(_trim(seqs[-1])) == 2:
        # After the finite prefix, all coefficients are geometric. The
        # prefix changes the sum but cannot change the convergence set.
        a, b, q = _normalize(*seqs)
        r = -q[1]
        k = max(len(a), len(b)) - 1
        def last(seq):
            return sp.expand(sum(t*r**(k-j) for j,t in enumerate(seq)))
        tail = Geometric(1, ZERO, last(a), last(b), r, ZERO)
        data["cases"] = tail.cases()
    if not any(_trim(seqs[-1])[1:-1]):
        return dict(data, method="linear", description=(
            "Коэффициенты разбиты по остаткам индексов. На каждой подпоследовательности "
            "проверяются убывание геометрического хвоста или его обнуление в данной фазе."))
    return dict(data, method="hankel" if variables else "mixed", description=(
        "Для вещественных корней проверяется сходимость каждой составляющей вне оси "
        "с учётом возможной пары противоположных корней. Для сопряжённых невещественных "
        "корней проверяются модуль и четыре члена хвоста."))
