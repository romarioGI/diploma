"""Portable, offline HTML and a loopback-only interactive viewer."""
import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore

from .engine import solve

EXAMPLE = "exists x. (x^2 = a and x > 1)"
MAX_BYTES = 16_384
TIMEOUT = 20
WORKERS = BoundedSemaphore(2)


def html(result: dict, *, live: bool = False) -> str:
    template = Path(__file__).with_name("view.html").read_text(encoding="utf-8")
    # JSON inside a script element must never contain a literal closing tag.
    data = json.dumps(result, ensure_ascii=True).replace("<", r"\u003c")
    return template.replace("/*LIVE*/false", json.dumps(live)).replace("/*DATA*/null", data)


def _calculate(formula: str):
    """Run each submitted formula in a separate process with a deadline."""
    try:
        job = subprocess.run(
            [sys.executable, "-m", "tarski.web"], input=formula.encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"Вычисление заняло больше {TIMEOUT} с. Упростите формулу.") from exc
    if job.returncode:
        raise ValueError("Расчёт прерван. Проверьте ресурсы и сложность формулы.")
    response = json.loads(job.stdout)
    if "error" in response:
        raise ValueError(response["error"])
    return response


class Viewer(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def send(self, code, payload):
        page = isinstance(payload, str)
        mime = "text/html" if page else "application/json"
        data = (payload if page else json.dumps(payload)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        host = self.headers.get("Host", "")
        port = self.server.server_port
        return (host in (f"127.0.0.1:{port}", f"localhost:{port}")
                and self.headers.get("Origin", "http://" + host) == "http://" + host)

    def do_GET(self):
        if not self.local():
            return self.send(403, {"error": "Доступен только локальный адрес."})
        if self.path != "/":
            return self.send(404, {"error": "Страница не найдена."})
        self.send(200, self.server.page)

    def do_POST(self):
        if not self.local():
            return self.send(403, {"error": "Доступен только локальный адрес."})
        if self.path != "/solve":
            return self.send(404, {"error": "Страница не найдена."})
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "Ожидается JSON."})
        if not WORKERS.acquire(blocking=False):
            return self.send(503, {"error": "Оба процесса заняты. Повторите запрос позже."})
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= MAX_BYTES:
                return self.send(413, {"error": "Ожидается до 16 КиБ данных."})
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict) or not isinstance(request.get("formula"), str):
                raise ValueError("Ожидается строка formula.")
            result = _calculate(request["formula"])
        except (ValueError, RecursionError) as exc:
            return self.send(400, {"error": str(exc)})
        finally:
            WORKERS.release()
        self.send(200, result)


def make_server(port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Viewer)
    server.page = html(solve(EXAMPLE), live=True)
    return server


def serve(port):
    with make_server(port) as server:
        print(f"Откройте http://127.0.0.1:{server.server_port}/  ·  Для выхода нажмите Ctrl+C", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        limit = 768 * 1024**2
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        resource.setrlimit(resource.RLIMIT_AS, (min(limit, hard) if hard > 0 else limit, hard))
    try:
        answer = solve(sys.stdin.buffer.read().decode("utf-8"))
    except (ValueError, ArithmeticError) as err:
        answer = {"error": str(err)}
    print(json.dumps(answer))
