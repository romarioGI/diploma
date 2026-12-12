"""Exercise the real local HTTP and export interfaces."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from examples.gallery import gallery
from tarski.web import html, make_server


class ViewerTests(unittest.TestCase):
    def test_gallery_matches_checked_in_copy(self):
        page = gallery()
        self.assertEqual(page, (Path(__file__).parents[1] / "examples/tarski.html").read_text("utf-8"))
        self.assertIn("const live = false;", page)
        self.assertNotIn("/*DATA*/", page)
        content = page.split("const initial = ")[1].split(";\nconst live")[0]
        items = json.loads(content)["gallery"]
        self.assertEqual(len(items), 7)
        self.assertEqual([q["result"] for q in items[1]["queries"]], [2, 0, 2])
        self.assertEqual(len(items[0]["steps"][0]["branches"]), 5)

    def test_safe_embedding(self):
        fragment = "</script><p>unexpected</p>"
        page = html({"formula": fragment})
        self.assertNotIn(fragment, page)
        self.assertEqual(page.count("</script>"), 1)

    def test_live(self):
        with make_server(0) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}/"

            def send(formula, **headers):
                data = json.dumps({"formula": formula}, ensure_ascii=False).encode("utf-8")
                req = Request(base + "solve", data, {"Content-Type": "application/json", **headers})
                with urlopen(req, timeout=30) as resp:
                    return json.load(resp)

            try:
                with urlopen(base, timeout=10) as resp:
                    self.assertIn(b"const live = true;", resp.read())
                self.assertEqual(send("∃x (x^2 = a)")["result"], "a >= 0")
                for code, text, headers in [(400, "x/0=1", {}),
                                            (403, "x=1", {"Origin": "https://example.org"})]:
                    with self.assertRaises(HTTPError) as error:
                        send(text, **headers)
                    self.assertEqual(error.exception.code, code)
                    self.assertIn("error", json.load(error.exception))
            finally:
                server.shutdown()
                thread.join()

    def test_command_line(self):
        cmd = [sys.executable, "-m", "tarski"]
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "trace.html"
            out = subprocess.check_output([*cmd, "--html", str(page)], input=b"exists x. x^2<2")
            self.assertEqual(out.strip(), b"true")
            self.assertIn("const live = false;", page.read_text("utf-8"))
        out = subprocess.check_output([*cmd, "--sturm", "x^2-2", "--weight", "x-1", "--json"])
        self.assertEqual(json.loads(out)["result"], 0)
        out = subprocess.check_output([*cmd, "--field", "acf0", "exists x. x^2=-1"])
        self.assertEqual(out.strip(), b"true")
