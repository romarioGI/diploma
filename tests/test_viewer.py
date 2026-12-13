"""Exercise the actual loopback server and standalone Python reports."""
from html import escape, unescape
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import time
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import uvicorn

from examples import landmarks
from examples.extensions import SQUARE, run
from tarski import solve
from tarski.web import app, html


class ViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.base = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        cls.server = uvicorn.Server(uvicorn.Config(app, log_level="error", proxy_headers=False))
        cls.thread = Thread(target=cls.server.run, kwargs={"sockets": [sock]}, daemon=True)
        cls.thread.start()
        for _ in range(500):
            if cls.server.started:
                return
            time.sleep(.01)
        raise RuntimeError("Server startup failed")

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=10)

    def send(self, path, values=None, **headers):
        if values is None:
            data = None
        elif path == "solve":
            data = json.dumps(values, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        else:
            data = urlencode(values).encode()
        with urlopen(Request(self.base + path, data, headers), timeout=30) as resp:
            body = resp.read().decode()
            return json.loads(body) if path == "solve" else body

    def test_api(self):
        for params, expected in [
            (dict(formula="∃x (x^2=a)"), "a >= 0"),
            (dict(formula="exists x. x^2=-1", field="acf0"), "true"),
            (dict(mode="sturm", p="(x-1)*(x+2)^2", left="-2"), 1),
        ]:
            self.assertEqual(self.send("solve", params)["result"], expected)

    def test_reject_invalid(self):
        for code, values, headers in [(400, {"formula": "x/0=1"}, {}),
                                      (400, {"formula": []}, {}),
                                      (400, {"mode": "bad"}, {}),
                                      (413, {"formula": "x" * 17000}, {}),
                                      (403, {"formula": "x=1"}, {"Origin": "https://example.org"})]:
            with self.assertRaises(HTTPError) as err:
                self.send("solve", values, **headers)
            self.assertEqual(err.exception.code, code)
            self.assertIn("error", json.load(err.exception))
        with self.assertRaises(HTTPError) as err:
            self.send("", dict(formula='"><script>alert(1)</script>'))
        self.assertNotIn(b"<script>", err.exception.read())

    def test_live_and_download(self):
        start = self.send("")
        self.assertIn('name="formula"', start)
        self.assertNotIn("<table>", start)
        text = "exists y. y^2=37 and y>6"
        live = self.send("", dict(formula=text))
        for page in [live, self.send("export", dict(formula=text))]:
            self.assertIn("y^2 - 37", page)
            self.assertIn("<code>true</code>", page)
            self.assertIn("Кадр 1 /", page)
            self.assertNotIn("<script", page)
            self.assertEqual('name="formula"' in page, page == live)
            ids = re.findall(r' id="([^"]+)"', page)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue(set(re.findall(r' for="([^"]+)"', page)) <= set(ids))
        self.assertIn("кратность 2", self.send("", dict(formula="exists x. (x+3)^2=0", method="isolate")))
        page = self.send("", dict(mode="compare", p="x^2-2", q="x-1", right="2"))
        self.assertIn("Матрица Эрмита", page)
        self.assertIn("Штурм 0 · Эрмит 0", page)

    def test_report_for_each_frame(self):
        data = solve("exists x. a*x^2+b*x+c=0")
        page = html(data)
        frames = sum(len(b["frames"]) for step in data["steps"] for b in step["branches"])
        self.assertEqual(page.count("<table>"), frames)
        self.assertIn("совместимость", page)

    def test_edit_formula_updates_table_and_projection(self):
        start = self.send("")
        for name, formula, result, hits, poly in [
                ("table-point", "exists x. x^2=a and x>1", "a - 1 > 0", [7], "x - 1"),
                ("table-range", "exists x. x^2<=a and x>=2", "a - 4 >= 0", [5, 6, 7], "x - 2"),
                (None, "exists t. t^2<=p and t>=5", "p - 25 >= 0", [5, 6, 7], "t - 5")]:
            with self.subTest(formula=formula):
                if name:
                    self.assertIn(f'form="{name}"', start)
                    form = re.search(fr'<form id="{name}"[^>]*>(.*?)</form>', start, re.S)[1]
                    params = {k: unescape(v) for k, v in re.findall(r'name="(\w+)" value="([^"]*)"', form)}
                    self.assertEqual(params, dict(formula=formula))
                else:
                    params = dict(formula=formula)
                data = self.send("solve", params)
                self.assertEqual(data["result"], result)
                best = data["steps"][0]["branches"][-1]
                self.assertEqual([i for i, t in enumerate(best["truth"]) if t], hits)
                for path in ("", "export"):
                    page = self.send(path, params)
                    self.assertEqual('href="#inputs"' in page, path == "")
                    self.assertIn(f'<code>{escape(result)}</code>', page)
                    self.assertIn(f'<td>{poly}</td>', page)
                    final = page.rsplit('<div class="frame">', 1)[1]
                    headers = re.findall(r'class="axis ([^"]+)"', final)
                    self.assertEqual([i for i, h in enumerate(headers) if "solution" in h], hits)
                    self.assertEqual([i for i, h in enumerate(headers) if "fresh" in h], [1, 7])
                    self.assertEqual(final.count('class="hit">да'), len(hits))
                    self.assertIn(escape(best["condition"]), final)
                    self.assertIn(escape(best["frames"][-1]["columns"][hits[0]]), final)

    def test_new_roots_and_counterexample(self):
        for bound, result, columns in [(2, "true", 9), (1, "false", 7)]:
            page = html(solve(f"exists x. x^2<{bound} and x>1"))
            final = page.rsplit('<div class="frame">', 1)[1]
            self.assertIn(f'<code>{result}</code>', page)
            self.assertIn(f'Столбцов · {columns}', final)
            self.assertEqual(final.count('class="fresh-label"'), bound)
            self.assertEqual('class="axis interval solution"' in final, bound == 2)
        nested = html(solve("forall y. exists x. x^2=y^2-1", method="isolate"))
        final = nested.rsplit('<div class="frame">', 1)[1]
        self.assertIn("Контрпример в столбце", final)
        self.assertIn("<code>(α₁, α₂)</code>", final)
        self.assertIn("α₁ = -1, α₂ = 1", final)
        self.assertNotIn("fresh-label", final)

    def test_real_series_api_and_export(self):
        params = dict(field="real",
                      formula="exists x. converges(x,[0],[0,0,1],[1,0,-1]) and cos(x)=a")
        data = self.send("solve", params)
        self.assertEqual(data["loci"][0]["count"], 4)
        self.assertEqual(data["result"], "a + 1 = 0 or a = 0 or a - 1 = 0")
        for path in ("", "export"):
            page = self.send(path, params)
            self.assertIn("Переход к многочленам", page)
            self.assertIn("<svg", page)
            self.assertIn("t^3 - t = 0", page)
        params["formula"] = "exists x. sum_is(x,[0,1,0,-1],[0,0,2,-1],[2,-1,-2,1],a)"
        report = self.send("solve", params)
        self.assertEqual(report["result"], "3*a + 1 = 0 or 5*a + 1 = 0 or a - 1 = 0")
        # z²/(1−z²) = −1 + 1/(1−z²). The constant has imaginary part zero.
        self.assertEqual(report["loci"][0]["regular"][1], "-1")
        page = self.send("export", params)
        self.assertIn("z^4 = 1", page)
        self.assertIn(report["result"], page)
        with self.assertRaises(HTTPError) as err:
            self.send("solve", dict(field="real", formula="exists x. fcos(x,1)=0"))
        self.assertEqual(err.exception.code, 400)

    def test_thesis_examples_in_server_and_export(self):
        examples = [
            (dict(mode="phase", phases="t,s",
                  formula="exists t. c*(cos(t)-cos(s))=0 and sin(t)=b"), "Проверено разбиений"),
            (dict(mode="orbit", formula="cos(x)=1 and cos(y)=a", quantifier="exists"),
             "Множество ответов не полуалгебраично"),
            (dict(mode="functions", dimension="2", formula=SQUARE), "Пример допустимого разбиения"),
            (dict(mode="functions", integers="n", formula="exists n. 2*n=chi(f>0)"), "Целые переменные"),
            (dict(mode="partition", length="7/2", points="3", chi="-3", parts="4"), "(1/12, 2/3)"),
        ]
        for params, label in examples:
            with self.subTest(params=params):
                data = self.send("solve", params)
                self.assertEqual(data["mode"], params["mode"])
                if params["mode"] == "orbit":
                    self.assertIsNone(data["result"])
                    self.assertEqual(data["status"], "nonsemialgebraic")
                if params.get("formula") == SQUARE:
                    self.assertEqual(len(data["steps"][0]["witness"]), 3)
                for path in ("", "export"):
                    report = self.send(path, params)
                    self.assertIn(label, report)
                    self.assertNotIn("<script", report)
                    self.assertEqual('name="formula"' in report, path == "")

    def test_gallery(self):
        examples = run()
        self.assertEqual(len(examples), 34)
        results = {r["title"]: r["data"]["result"] for r in examples}
        self.assertEqual(results["Две высоты и одна парабола"], "4*c - 1 > 0 and c - 4 < 0")
        self.assertEqual(results["Один фильтр для всех частот"], "3*b - 2 >= 0")
        fields = {r["data"]["field"]: r["data"]["result"] for r in examples
                  if r["data"].get("formula") == landmarks.FIELDS}
        self.assertEqual(fields, {"rcf": "false", "acf0": "true"})
        for formula in [landmarks.CAUCHY, landmarks.ALTITUDES, landmarks.CUBIC]:
            data, = [r["data"] for r in examples if r["data"].get("formula") == formula]
            self.assertEqual(data["result"], "true")
            self.assertTrue(data["steps"])
        report = html(gallery=examples)
        self.assertIn("От таблиц знаков к кванторам по операторам", report)
        self.assertNotIn("<script", report)
        ids = re.findall(r' id="([^"]+)"', report)
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(set(re.findall(r' (?:for="|href="#)([^"]+)"', report)) <= set(ids))
        chapters = report.split('<div class="chapter"')[1:]
        self.assertEqual(len(chapters), len(examples))
        for i, (example, chapter) in enumerate(zip(examples, chapters), 1):
            self.assertIn(f'ex{i}', ids)
            self.assertIn(f'href="#ex{i}"', report)
            self.assertIn(f'id="result{i}"', chapter)
            self.assertIn(example["title"], chapter)
        self.assertIn('(7/10, 2/3)', report)
        self.assertIn('href="#ex3">Сравнить с', chapters[1])
        self.assertIn('href="#ex2">Сравнить с', chapters[2])
        self.assertIn("a - 1 &gt; 0", chapters[1])
        self.assertIn("a - 4 &gt;= 0", chapters[2])
        for i in range(len(examples)-10, len(examples)-3):
            entry = examples[i]
            self.assertEqual(entry["data"]["mode"], "functions")
            self.assertEqual(entry["output"], "source")
            self.assertIn(escape(entry["question"]), chapters[i])
            self.assertIn(escape(entry["data"]["formula"]), chapters[i])
            self.assertIn(escape(entry["data"]["result"]), chapters[i])
        for i, (m, degree) in enumerate(((1, 2), (2, 1)), len(examples)-3):
            data = examples[i]["data"]
            self.assertEqual((data["mode"], data["dimension"], data["degree"]), ("responses", m, degree))
            self.assertEqual([r["volume"] for r in data["checks"]], ["3/4", "1/2", "3/4"])
            self.assertEqual([r["chi"] for r in data["checks"]], [7, -3, 2])
            self.assertIn(f"Минимальная степень — {degree}", chapters[i])
            self.assertIn(f"--dimension {m} --volumes 3/4 1/2 3/4 --chi 7 -3 2", chapters[i])
            for row in data["rows"]:
                self.assertIn("<tr><td>{bits}</td><td>{volume}</td><td>{chi}</td>"
                              "<td>{polynomial}</td></tr>".format(**row), chapters[i])
        probe = examples[-1]["data"]
        self.assertEqual((probe["mode"], probe["dimension"], probe["family"]), ("probes", 2, 1))
        self.assertEqual(chapters[-1].count('class="miss">Пропуск'), 2)
        self.assertIn('<td class="hit">250</td>', chapters[-1])
        self.assertIn(f"h(t) = {probe['result']}", chapters[-1])
        for t, a, b in probe["samples"] + probe["comparisons"]:
            self.assertIn(f"<tr><td>{t}</td><td>{a}</td><td>{b}</td>", chapters[-1])

    def test_command_line(self):
        cmd = [sys.executable, "-m", "tarski"]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "trace.html"
            out = subprocess.check_output([*cmd, "--html", str(page)], input=b"exists x. x^2<2")
            self.assertEqual(out.strip(), b"true")
            self.assertIn("<table>", page.read_text("utf-8"))
        out = subprocess.check_output([*cmd, "--sturm", "-h", "--var", "h", "--json"])
        self.assertEqual(json.loads(out)["result"], 1)
        out = subprocess.check_output([*cmd, "--demo", "exists x. x^2=2"], text=True)
        self.assertIn("α₁", out)
        self.assertIn("x^2 - 2", out)
        self.assertIn("Производная x^2 - 2 по x", out)
        self.assertIn("(−∞, +∞) → (−∞, α₁)  α₁  (α₁, +∞)", out)
        self.assertIn("Решений тела — 2. ∃x → истина", out)
