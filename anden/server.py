"""Interfaz HTTP local. La simulación se calcula una vez al iniciar."""

import json
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .replay import Replay


ROOT = Path(__file__).resolve().parent.parent
ASSETS = {
    "/": ("web/index.html", "text/html"),
    "/index.html": ("web/index.html", "text/html"),
    "/app.js": ("web/app.js", "text/javascript"),
    "/style.css": ("web/style.css", "text/css"),
    "/README.md": ("README.md", "text/plain"),
}


def forecast_query(query: str, replay: Replay) -> dict:
    try:
        params = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=2)
    except ValueError as exc:
        raise ValueError("Parámetros de consulta inválidos.") from exc
    if params.keys() - {"cutoff", "capacity"} or any(len(v) != 1 for v in params.values()):
        raise ValueError("Se admite un solo valor por fecha de corte y capacidad.")
    cutoff = replay.last
    if "cutoff" in params:
        raw = params["cutoff"][0]
        try:
            cutoff = date.fromisoformat(raw)
            if cutoff.isoformat() != raw:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Usá una fecha de corte válida con formato AAAA-MM-DD.") from exc
    capacity = None
    if "capacity" in params:
        raw = params["capacity"][0]
        if len(raw) > 6 or not raw.isascii() or not raw.isdecimal():
            raise ValueError("La capacidad debe ser un entero entre 0 y 100000 viajes.")
        capacity = int(raw)
    return replay.forecast(cutoff, capacity)


def make_server(replay: Replay, port: int = 8762) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def json_response(self, status: int, payload: dict) -> None:
            self.respond(status, "application/json", json.dumps(
                payload, ensure_ascii=False, allow_nan=False
            ).encode("utf-8"))

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            try:
                path = urlsplit(self.path)
                if path.path == "/api/health":
                    self.json_response(200, {"status": "ok"})
                elif path.path == "/api/evaluation":
                    self.json_response(200, replay.evaluation)
                elif path.path == "/api/forecast":
                    self.json_response(200, forecast_query(path.query, replay))
                elif path.path in ASSETS:
                    filename, mime = ASSETS[path.path]
                    self.respond(200, mime, (ROOT / filename).read_bytes())
                else:
                    self.json_response(404, {"error": "Recurso no encontrado."})
            except ValueError as exc:
                self.json_response(400, {"error": str(exc)})
            except FileNotFoundError:
                self.json_response(404, {"error": "Archivo no disponible."})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
