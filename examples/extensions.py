"""Reproduce the research examples in a single, self-contained application report."""
import argparse
from fractions import Fraction
from pathlib import Path

from examples import operators, probes, responses
from tarski.application import calculate, demonstration


def game(points=4):
    """The two-colour problem of section 7, with A the whole square."""
    def part(sign):
        region = f"g{sign}0 and h"
        return (f"(vol2({region}=1)=u and vol1({region}=2)=v and "
                f"dim0({region}=3) and chi({region}=3)={points})")
    return f"forall g. exists h. u>0 and v>0 and ({part('>=')} or {part('<')})"


SQUARE = "exists f. vol2(f=0)=1 and vol1(f>0)=24 and chi(f>0)=0 and chi(f=0)=-3 and dim0(f<0)"


def examples():
    yield ("Как растёт таблица знаков", "Главы 1 и 2",
           "При добавлении корней меняются столбцы. Пройдите по кадрам до строки тела формулы.",
           dict(formula="exists x. x^2<2 and x>1"))
    yield ("Один запрос двумя способами", "Глава 3",
           "Сравните цепочки Штурма с сигнатурами матриц Эрмита. Кратный корень учитывается один раз.",
           dict(mode="compare", p="(x^2-2)*(x-1)^2", q="x-1"))
    yield ("Две высоты и одна парабола", "Глава 4",
           "При каких c график y = ax² пересекает обе прямые y = 1 и y = c в полосе 1 < x < 2? "
           "После исключения абсцисс осталось найти общий коэффициент a.",
           dict(formula="exists a. 4*a>1 and a<1 and a<c and c<4*a"))
    yield ("Один фильтр для всех частот", "Глава 5",
           "Выбираем фильтр с коэффициентами 1, q, q², … и усилением до 2 на всей окружности. "
           "Какая верхняя граница b достижима на частоте π? После вычисления максимума "
           "в § 5.2 остаются три полиномиальных неравенства.",
           dict(formula="exists q. 2*(1-q)>=1 and 2*(1+q)>=1 and b*(1+q)>=1"))
    yield ("Параметр ряда и множество фаз", "Глава 5",
           "В каких точках сходится ряд с переменными коэффициентами? Режимы определяются до исключения фазы.",
           dict(field="real", formula="exists x. converges(x,[0,1+r*(r^2-4),-r],[0,r],[1,-r])"))
    yield ("Достижимость концов интервала", "Глава 6",
           "У двух косинусов одно вещественное время. Проверьте, симметричны ли границы множества значений.",
           dict(mode="orbit", formula="cos(x)+cos(y)=a"))
    yield ("Препятствие к элиминации", "Глава 6",
           "Требование cos(x) = 1 оставляет только целые периоды первой фазы. Что происходит со второй?",
           dict(mode="orbit", formula="cos(x)=1 and cos(y)=a"))
    yield ("Совпадение показателей", "Глава 6",
           "Теперь фазы t и s алгебраические. Соберём равные показатели и проверим суммы коэффициентов.",
           dict(mode="phase", phases="t,s", formula="exists t. c*(cos(t)-cos(s))=0 and sin(t)=b"))
    yield ("Гарантированная площадь", "Глава 7",
           "Первая функция делит квадрат по знаку. Какую площадь можно выделить внутри одной из двух частей?",
           dict(mode="functions", dimension="2",
                formula="forall f. exists g. vol2(f>0 and g=1)=u or vol2(f<=0 and g=1)=u"))
    yield ("Площадь, длина и четыре точки", "Глава 7",
           "В одной части нужны сразу область площади u, множество длины v и четыре точки. Все они попарно не пересекаются.",
           dict(mode="functions", dimension="2", formula=game()))
    yield ("Сколько точек остаётся", "Глава 7",
           "Число точек в отрицательном множестве не указано. Его можно восстановить по характеристикам двух других частей.",
           dict(mode="functions", dimension="2", formula=SQUARE))
    yield ("Разбиение квадрата в координатах", "Глава 7",
           "Построим части из предыдущей таблицы. Затем разделим двумерную часть на три равные по площади.",
           dict(mode="partition", parts="3"))
    yield ("Делимость характеристики", "Глава 7",
           "Для деления на равные по мере и определимо биективные части важен остаток от деления характеристики.",
           dict(mode="functions", integers="n", formula="exists n. 2*n=chi(f>0)"))


def draw_square(witness, params):
    """Pass the solver's three measured regions to the coordinate construction."""
    regions = {row["dimension"]: row for row in witness}
    if len(witness) != 3 or set(regions) != {0, 1, 2} or regions[2]["measure"] != "1":
        raise ArithmeticError("Для рисунка нужны область площади 1, отрезки и отдельные точки.")
    data = calculate(dict(params, length=regions[1]["measure"], chi=regions[1]["chi"],
                          points=regions[0]["measure"]))
    if data["remainder_chi"] != int(regions[2]["chi"]):
        raise ArithmeticError("Характеристика области на рисунке не совпала с таблицей.")
    return data


def response_report(dimension):
    """Construct and independently total the measured rows for the three probes."""
    volumes = (Fraction(3, 4), Fraction(1, 2), Fraction(3, 4))
    chi = (7, -3, 2)
    solution = responses.solve(volumes, chi, dimension)
    if solution is None:
        raise ArithmeticError("Не найден оператор для примера главы 8.")
    rows = [dict(bits=r.bits, volume=str(r.volume), chi=r.chi, polynomial=r.polynomial)
            for r in solution.regions]
    checks = []
    for i, (u, q) in enumerate(zip(volumes, chi)):
        selected = [r for r in solution.regions if r.bits[i] == "1"]
        volume = sum(r.volume for r in selected)
        value = sum(r.chi for r in selected)
        if (volume, value) != (u, q):
            raise ArithmeticError("Суммы по таблице не совпали с заданными откликами.")
        checks.append(dict(index=i+1, words=[r.bits for r in selected], volume=str(volume), chi=value))
    data = dict(mode="responses", dimension=dimension, degree=solution.degree, rows=rows,
                checks=checks, volumes=list(map(str, volumes)), chi=chi,
                volume_bound=str(volumes[0]-volumes[1]+volumes[2]),
                chi_bound=chi[0]-chi[1]+chi[2], result=f"Минимальная степень — {solution.degree}")
    domain = "на отрезке" if dimension == 1 else "на квадрате"
    return dict(title=f"Три отклика {domain}", chapter="Глава 8",
                question="Какова минимальная степень оператора P, при которой множества "
                         "P(i) > 0 для i = 1, 2, 3 имеют заданные меры и характеристики Эйлера?", data=data)


def response_text(data):
    lines = [f"u = ({', '.join(data['volumes'])}), q = {data['chi']}",
             data["result"], "Набор\tМера\tχ\tМногочлен"]
    lines.extend("{bits}\t{volume}\t{chi}\t{polynomial}".format(**row) for row in data["rows"])
    for check in data["checks"]:
        lines.append(f"P({check['index']}) > 0    {', '.join(check['words'])}    "
                     f"мера {check['volume']}, χ = {check['chi']}")
    return "\n".join(lines)


def run():
    reports = []
    for name, chapter, question, params in examples():
        if params.get("mode") == "partition":
            data = draw_square(reports[-1]["data"]["steps"][0]["witness"], params)
        else:
            data = calculate(params)
        reports.append(dict(title=name, chapter=chapter, question=question, data=data))
    reports.extend(operators.reports())
    reports.extend(response_report(m) for m in (1, 2))
    reports.append(probes.report())
    return reports


def main():
    parser = argparse.ArgumentParser(description="Собрать вычисления к главам работы.")
    parser.add_argument("--html", type=Path, help="единый автономный отчёт")
    args = parser.parse_args()
    reports = run()
    if args.html:
        from tarski.web import html
        args.html.write_text(html(gallery=reports), encoding="utf-8")
        print(args.html)
    else:
        render = {"responses": response_text, "probes": probes.demonstration}
        for report in reports:
            print(report["title"])
            print(report["question"])
            data = report["data"]
            print(render.get(data.get("mode"), demonstration)(data), end="\n\n")


if __name__ == "__main__":
    main()
