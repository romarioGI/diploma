"""Loopback-only FastAPI front end. All computation and rendering run in Python."""
import json
from pathlib import Path
import subprocess
import sys
from threading import BoundedSemaphore
from urllib.parse import parse_qsl

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse
from jinja2 import Environment, FileSystemLoader, StrictUndefined
import uvicorn

from .application import TABLE_EXAMPLES

MAX_BYTES = 16_384
TIMEOUT = 20
WORKERS = BoundedSemaphore(2)
TEMPLATE = Environment(
    loader=FileSystemLoader(Path(__file__).parent), autoescape=True, undefined=StrictUndefined,
    trim_blocks=True, lstrip_blocks=True,
).get_template("report.jinja")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def html(result=None, *, live=False, params=None, error=None, gallery=None):
    return TEMPLATE.render(data=result, live=live, params=params or {}, error=error, gallery=gallery,
                           table_examples=TABLE_EXAMPLES)


def _calculate(params):
    try:
        job = subprocess.run(
            [sys.executable, "-m", "tarski.worker"], input=json.dumps(params).encode(),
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


@app.middleware("http")
async def local(request: Request, call_next):
    port = request.scope["server"][1]
    host = request.headers.get("host", "")
    origin = "http://" + host
    if (host not in (f"127.0.0.1:{port}", f"localhost:{port}")
            or request.headers.get("origin", origin) != origin):
        return JSONResponse({"error": "Доступен только локальный адрес."}, 403)
    response = await call_next(request)
    response.headers.update({
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                   "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
    })
    return response


@app.get("/")
def index():
    return HTMLResponse(html(live=True))


@app.post("/solve")
@app.post("/")
@app.post("/export")
async def submit(request: Request):
    api = request.url.path == "/solve"
    expected = "application/json" if api else "application/x-www-form-urlencoded"
    if request.headers.get("content-type", "").split(";")[0] != expected:
        return JSONResponse({"error": f"Ожидается {expected}."}, 415)
    if not WORKERS.acquire(blocking=False):
        return JSONResponse({"error": "Оба процесса заняты. Повторите запрос позже."}, 503)
    params = {}
    try:
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > MAX_BYTES:
                return JSONResponse({"error": "Ожидается до 16 КиБ данных."}, 413)
            raw.extend(part)
        if api:
            params = json.loads(raw)
        else:
            params = dict(parse_qsl(raw.decode(), keep_blank_values=True, max_num_fields=12))
        answer = await run_in_threadpool(_calculate, params)
        if api:
            return JSONResponse(answer)
        download = request.url.path == "/export"
        page = await run_in_threadpool(html, answer, live=not download, params=params)
        headers = {"Content-Disposition": 'attachment; filename="tarski.html"'} if download else {}
        return HTMLResponse(page, headers=headers)
    except (ValueError, RecursionError) as exc:
        if api:
            return JSONResponse({"error": str(exc)}, 400)
        return HTMLResponse(html(live=True, params=params, error=str(exc)), 400)
    finally:
        WORKERS.release()


def serve(port):
    uvicorn.run(app, host="127.0.0.1", port=port, proxy_headers=False)
