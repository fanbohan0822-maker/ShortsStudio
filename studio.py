"""Loopback-only ShortsStudio workspace."""
import json
import sqlite3
import sys
import webbrowser
import re
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from writer import generate
from publishing import publish
from season_queue import SeasonQueue
from finishing import finish
from production import LOCK, batch
from providers import discover
from seasons import Store

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 1242


class Handler(BaseHTTPRequestHandler):
    def reply(self, value, status=200, mime="application/json"):
        raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def allowed(self):
        return self.headers.get("Host") == f"{HOST}:{self.server.server_port}"

    def do_GET(self):
        if self.allowed() and re.fullmatch("/media/[0-9a-f]{64}", self.path):
            with closing(self.server.store.connect()) as db:
                row = db.execute("SELECT body,mime FROM media WHERE id=?", (self.path[7:],)).fetchone()
            if row:
                return self.reply(row[0], mime=row[1])
            return self.reply({}, 404)
        files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                 "/planner.js": ("planner.js", "text/javascript"),
                 "/cast.js": ("cast.js", "text/javascript"),
                 "/continuity.js": ("continuity.js", "text/javascript"),
                 "/memory.js": ("memory.js", "text/javascript"),
                 "/publish.js": ("publish.js", "text/javascript"),
                 "/queue.js": ("queue.js", "text/javascript"),
                 "/production.js": ("production.js", "text/javascript"),
                 "/writer.js": ("writer.js", "text/javascript"),
                 "/providers.js": ("providers.js", "text/javascript"),
                 "/pricing.js": ("pricing.js", "text/javascript"),
                 "/roles.js": ("roles.js", "text/javascript"),
                 "/style.css": ("style.css", "text/css")}
        if not self.allowed() or self.path not in files:
            return self.reply({}, 404)
        name, mime = files[self.path]
        self.reply((ROOT/"studio_ui"/name).read_bytes(), mime=mime)

    def do_POST(self):
        if (not self.allowed() or self.path != "/api" or
                self.headers.get("Origin") != "http://"+self.headers["Host"] or
                self.headers.get_content_type() != "application/json"):
            return self.reply({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 32_000_000:
                raise ValueError("请检查文件大小")
            request = json.loads(self.rfile.read(size))
            if request.get("op") == "youtube":
                result = publish(self.server.queue, request)
            elif request.get("op") == "seasonQueue":
                result = self.server.queue.request(request)
            elif request.get("op") in ("production","finishEpisode"):
                with LOCK:
                    season = self.server.store.request(dict(op="open", id=request["id"]))
                    if season["rev"] != request["rev"]:
                        raise ValueError("项目已更新，请重新打开")
                    if request["op"] == "finishEpisode":
                        result = finish(ROOT/"projects"/"production", season, request["episode"], request.get("language","auto"))
                    else:
                        result = batch(ROOT/"projects"/"production", season, request)
            elif request.get("op") == "writeEpisode":
                result = generate(request["context"],request.get("engine","http"))
            elif request.get("op") in ("catalog", "describe"):
                result = discover(request)
            else:
                result = self.server.store.request(request)
        except (KeyError, TypeError, AttributeError, OverflowError, sqlite3.ProgrammingError):
            return self.reply({"error":"请求格式有误，请检查角色和素材"}, 400)
        except ValueError as exc:
            return self.reply({"error": str(exc)}, 400)
        except sqlite3.Error:
            return self.reply({"error": "本机数据库不可用，请检查磁盘后重试"}, 503)
        self.reply(result)


if __name__ == "__main__":
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        from http.client import HTTPConnection
        probe = HTTPConnection(HOST, PORT, timeout=2)
        probe.request("GET", "/")
        if "--open" in sys.argv and b"ShortsStudio" in probe.getresponse().read(2048):
            webbrowser.open(f"http://{HOST}:{PORT}/")
            sys.exit(0)
        raise
    server.store = Store(ROOT/"projects"/"studio.sqlite")
    server.queue = SeasonQueue(ROOT/"projects"/"production",server.store)
    print(f"http://{HOST}:{PORT}/", flush=True)
    if "--open" in sys.argv:
        webbrowser.open(f"http://{HOST}:{PORT}/")
    server.serve_forever()
