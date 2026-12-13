"""Exercise the actual loopback server and standalone Python reports."""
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
