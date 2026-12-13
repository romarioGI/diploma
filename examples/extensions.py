"""Reproduce the research examples in a single, self-contained application report."""
import argparse
from pathlib import Path

from examples import landmarks, operators, probes, responses
from tarski.application import TABLE_EXAMPLES, calculate, demonstration


def game(points=4):
    """The two-colour problem for definable functions on the whole square."""
    def part(sign):
        region = f"g{sign}0 and h"
        return (f"(vol2({region}=1)=u and vol1({region}=2)=v and "
                f"dim0({region}=3) and chi({region}=3)={points})")
    return f"forall g. exists h. u>0 and v>0 and ({part('>=')} or {part('<')})"


SQUARE = "exists f. vol2(f=0)=1 and vol1(f>0)=24 and chi(f>0)=0 and chi(f=0)=-3 and dim0(f<0)"


def examples():
    yield ("Как растёт таблица знаков", "Главы 1 и 11",
           "Где одновременно выполняются два неравенства? Проверьте по последней строке, "
           "что подходит ровно один интервал между 1 и √2.",
           dict(formula="exists x. x^2<2 and x>1"))
    yield ("Квадрат с параметром · одна точка", "Глава 11",
           "При каких a уравнение x² = a имеет корень правее 1? "
           "Сравните ветви с a = 1 и a > 1. При a = 1 корень совпадает с исключённой границей.",
           dict(formula=TABLE_EXAMPLES[0]))
    yield ("Меняем условие · от точки к отрезку", "Глава 11",
           "Заменим равенство на x² ≤ a и потребуем x ≥ 2. "
           "При a = 4 подходит только точка 2, а при a > 4 подходит весь отрезок [2, √a].",
           dict(formula=TABLE_EXAMPLES[1]))
    yield ("Два квантора и два метода", "Глава 11",
           "Для каждого ли y найдётся x? Сначала таблицы по x дают условие на y. "
           "Изолируйте его границы на втором шаге и проверьте контрпример y = 0.",
           dict(formula="forall y. exists x. x^2=y^2-1", method="isolate"))
    yield ("Парабола в открытой полосе", "Главы 1 и 2",
           "При каких a, b выполнено ax² = b для некоторого 1 < x < 2? "
           "При a ≠ 0 число b должно лежать строго между a и 4a. "
           "При a = b = 0 подходит вся полоса.",
           dict(formula="exists x. 1<x and x<2 and a*x^2=b"))
    yield ("Один запрос двумя способами", "Глава 2",
           "Сравните цепочки Штурма с сигнатурами матриц Эрмита. Кратный корень учитывается один раз.",
           dict(mode="compare", p="(x^2-2)*(x-1)^2", q="x-1"))
    yield ("Когда квадратное уравнение вырождается", "Главы 1 и 11",
           "При a ≠ 0 сравните число корней со знаком дискриминанта b² − 4ac. "
           "При a = b = 0 проверьте, где уравнение превращается в тождество.",
           dict(formula=landmarks.QUADRATIC))
    yield ("Сколько корней у кубического уравнения", "Главы 2 и 11",
           "Вещественный корень есть всегда. Сравните числа различных корней в ветвях "
           "при 27a² < 4, 27a² = 4 и 27a² > 4. Экстремумы x³ − x достигаются при x = ±1/√3. "
           "Запрос проверяет существование, числа корней видны в таблицах.",
           dict(formula=landmarks.CUBIC))
    yield ("Квадратный корень из −1 над ℝ", "Главы 1 и 11",
           "Может ли квадрат вещественного числа быть отрицательным? Сравните со следующим запуском.",
           dict(formula=landmarks.FIELDS, field="rcf"))
    yield ("Та же формула над ℂ", "Главы 2 и 11",
           "Переходим к алгебраически замкнутому полю характеристики нуль. "
           "Проверка по НОД учитывает существование корня. Над ℂ подходят i и −i.",
           dict(formula=landmarks.FIELDS, field="acf0"))
    yield ("Две высоты и одна парабола", "Глава 3",
           "При каких c график y = ax² пересекает обе прямые y = 1 и y = c в полосе 1 < x < 2? "
           "После исключения абсцисс осталось найти общий коэффициент a.",
           dict(formula="exists a. 4*a>1 and a<1 and a<c and c<4*a"))
    yield ("Корень уравнения пятой степени при a = 1", "Главы 4 и 11",
           "На интервале (1, 2) функция x⁵ − x строго возрастает от 0 до 30. "
           "Подставим a = 1 и найдём рациональные границы для единственного решения.",
           dict(formula=landmarks.QUINTIC.replace("=a", "=1"), method="isolate"))
    yield ("Неравенство Коши — Буняковского", "Глава 11",
           "Проверим неравенство для векторов (a, b) и (c, d). "
           "Правая часть минус левая равна (ad − bc)². Равенство достигается при ad = bc.",
           dict(formula=landmarks.CAUCHY))
    yield ("Пересечение высот треугольника", "Глава 11",
           "Для вершин (0, 0), (1, 0), (u, v) запишем три высоты в координатах. "
           "При v ≠ 0 они проходят через точку (u, u(1 − u)/v). "
           "При v = 0 и u = 2 общая точка невозможна.",
           dict(formula=landmarks.ALTITUDES))
    yield ("Один фильтр для всех частот", "Глава 6",
           "Выбираем фильтр с коэффициентами 1, q, q², … и усилением до 2 на всей окружности. "
           "Какая верхняя граница b достижима на частоте π? "
           "В разделе о синтезе фильтра задача сведена к трём неравенствам. Программа исключает q.",
           dict(formula="exists q. 2*(1-q)>=1 and 2*(1+q)>=1 and b*(1+q)>=1"))
    yield ("Параметр ряда и множество фаз", "Глава 6",
           "В каких точках сходится ряд с переменными коэффициентами? Режимы определяются до исключения фазы.",
           dict(field="real", formula="exists x. converges(x,[0,1+r*(r^2-4),-r],[0,r],[1,-r])"))
    yield ("Достижимость концов интервала", "Глава 7",
           "У двух косинусов одно вещественное время. Проверьте, симметричны ли границы множества значений.",
           dict(mode="orbit", formula="cos(x)+cos(y)=a"))
    yield ("Препятствие к элиминации", "Глава 7",
           "Требование cos(x) = 1 оставляет только целые периоды первой фазы. Что происходит со второй?",
           dict(mode="orbit", formula="cos(x)=1 and cos(y)=a"))
    yield ("Совпадение показателей", "Глава 7",
           "Теперь фазы t и s алгебраические. Соберём равные показатели и проверим суммы коэффициентов.",
           dict(mode="phase", phases="t,s", formula="exists t. c*(cos(t)-cos(s))=0 and sin(t)=b"))
    yield ("Гарантированная площадь", "Глава 9",
           "Первая функция делит квадрат по знаку. Какую площадь можно выделить внутри одной из двух частей?",
           dict(mode="functions", dimension="2",
                formula="forall f. exists g. vol2(f>0 and g=1)=u or vol2(f<=0 and g=1)=u"))
    yield ("Площадь, длина и четыре точки", "Глава 9",
           "В одной части нужны сразу область площади u, множество длины v и четыре точки. Все они попарно не пересекаются.",
           dict(mode="functions", dimension="2", formula=game()))
    yield ("Сколько точек остаётся", "Глава 9",
           "Число точек в отрицательном множестве не указано. Его можно восстановить по характеристикам двух других частей.",
           dict(mode="functions", dimension="2", formula=SQUARE))
    yield ("Разбиение квадрата в координатах", "Глава 9",
           "Построим части из предыдущей таблицы. Затем разделим двумерную часть на три равные по площади.",
           dict(mode="partition", parts="3"))
    yield ("Делимость характеристики", "Глава 9",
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
    volumes, chi = landmarks.VOLUMES, landmarks.CHI
    solution = responses.solve(volumes, chi, dimension)
    if solution is None:
        raise ArithmeticError("Не найден оператор с заданными тремя откликами.")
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
    return dict(title=f"Три отклика {domain}", chapter="Глава 10",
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
