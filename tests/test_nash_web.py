"""Use the browser's own presets, request decoder and isolated web worker."""
from html import escape, unescape
import json
import re
import unittest
from urllib.parse import urlencode

from fastapi import Request

from tarski import application, web


async def post(path, params):
    if path == "/solve":
        mime, body = b"application/json", json.dumps(params).encode()
    else:
        mime, body = b"application/x-www-form-urlencoded", urlencode(params).encode()

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    request = Request({"type": "http", "method": "POST", "path": path,
                       "headers": [(b"content-type", mime)]}, receive)
    return await web.submit(request)


def presets():
    page = web.html(live=True)
    forms = re.findall(r'<form id="(nash-[^"]+)"[^>]*>(.*?)</form>', page, re.S)
    return {name: {k: unescape(v) for k, v in re.findall(r'name="(\w+)" value="([^"]*)"', body)}
            for name, body in forms}


class NashWebTests(unittest.IsolatedAsyncioTestCase):
    async def test_presets(self):
        examples = presets()
        expected = {
            "nash-root": "every(b^2 - 1 = 0)",
            "nash-free": "every(" + " and ".join(f"T({i})^2 - {1+i*i} = 0" for i in range(5)) + ")",
            "nash-coincidence": "every(a - c != 0 or b - d = 0)",
            "nash-values": "true", "nash-order": "true", "nash-reverse": "false",
            "nash-length": "a >= 0 and a - 1 <= 0",
            "nash-curve": "a > 0", "nash-count": "n >= 1",
        }
        self.assertTrue(expected.keys() <= examples.keys())
        page = web.html(live=True)
        self.assertIn('for="nash">Операторы Нэша', page)
        self.assertIn('#nash:checked~.nash', page)
        for name, params in examples.items():
            with self.subTest(preset=name):
                self.assertIn(f'form="{name}"', page)
                response = await post("/solve", params)
                data = json.loads(response.body)
                self.assertEqual(response.status_code, 200, data)
                self.assertEqual(data["mode"], "nash")
                self.assertEqual(data["source_formula"], params["formula"])
                self.assertEqual(data["degrees"], {"T": 2})
                self.assertEqual(data["dimension"], int(params.get("dimension", "1")))
                self.assertEqual(data["integers"], params.get("integers", "").split())
                self.assertNotRegex(data["result"], r"\b(forall|exists)\b|qeNash")
                if name == "nash-free":
                    replay = application.calculate(dict(params, formula=data["result"]))
                    self.assertEqual(replay["result"], data["result"])
                else:
                    self.assertNotIn("T(", data["result"])
                self.assertIn(escape(data["result"]), web.html(data))
                if name in expected:
                    self.assertEqual(data["result"], expected[name])
                if name in ("nash-length", "nash-curve", "nash-count"):
                    self.assertEqual(list(data["calls"].values()), ["T(0)"])
                    self.assertIn("Обозначения в вычислении", web.html(data))
                    self.assertIn(" = T(0)", application.demonstration(data))

    async def test_edit_and_export(self):
        params = presets()["nash-root"]
        params.update(operators="T=1", dimension="2")
        for path in ("/", "/export"):
            response = await post(path, params)
            page = response.body.decode()
            self.assertEqual(response.status_code, 200)
            self.assertIn("<code>false</code>", page)
            self.assertIn("T=1", page)
            self.assertIn("каждый оператор аффинен", page)
            self.assertIn("Операторы Нэша на [0, 1]<sup>2</sup>", page)
            self.assertIn(escape(params["formula"]), page)
            self.assertNotIn("<script", page)
            self.assertEqual('id="nash" checked' in page, path == "/")
            self.assertEqual('name="operators"' in page, path == "/")
            self.assertEqual("content-disposition" in response.headers, path == "/export")

    async def test_errors(self):
        params = dict(mode="nash", formula="exists T. every(T(0)=1)")
        for spec in ("", "T", "2=1", "T=0", "T=-1", "T=1.5", "T=2,", "T=1, T=2"):
            with self.subTest(operators=spec), self.assertRaises(ValueError):
                application.calculate(dict(params, operators=spec))
        for dimension in ("0", "1.5", "-2"):
            with self.subTest(dimension=dimension), self.assertRaises(ValueError):
                application.calculate(dict(params, dimension=dimension, operators="T=1"))
        response = await post("/solve", dict(params, operators="T=1,T=2"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("повторно", json.loads(response.body)["error"])
        response = await post("/", dict(params, operators='"><script>'))
        self.assertEqual(response.status_code, 400)
        self.assertNotIn(b"<script>", response.body)
        self.assertIn(b'id="nash" checked', response.body)

    async def test_multiple_operators(self):
        data = application.calculate(dict(mode="nash", operators=" T = 2 , S=1 ",
            formula="exists T. exists S. every(T(0)=1 and S(1)=0)"))
        self.assertEqual(data["degrees"], {"T": 2, "S": 1})
        self.assertEqual(data["result"], "true")
        self.assertIn("T=2, S=1", application.demonstration(data))
        self.assertIn("T=2, S=1", web.html(data))
