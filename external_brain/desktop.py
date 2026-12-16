"""Loopback-only desktop workspace. The MCP server and web UI share the same transactions."""

import json
import secrets
import sqlite3
import tempfile
import threading
import webbrowser
from contextlib import ExitStack, closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import management, packages
from . import storage as store

ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui.css": ("ui.css", "text/css"),
    "/ui.js": ("ui.js", "text/javascript"),
}
WEB = Path(__file__).parent / "web"


def execute(folder, data, *, demo=False):
    op = data["op"]
    if op == "projects":
        return [
            {k: p[k] for k in ("id", "name", "root", "version")}
            for p in packages.catalog(folder)
            if p["bound"]
        ]
    if op == "guide":
        return {"command": "external-brain-mcp", "args": []}
    if op in ("create", "edit", "delete", "remove_project"):
        return management.apply(folder, data)
    if op not in ("watch", "snapshot", "list", "history"):
        raise ValueError("未知操作")
    db = store.connect(packages.by_id(folder, data["pid"]), readonly=True)
    if db is None:
        raise ValueError("未找到项目包")
    with closing(db), db:
        db.execute("BEGIN")
        pid = data["pid"]
        store.project(db, pid)
        if db.legacy:
            raise ValueError("请先使用旧版工具迁移项目记忆")
        if op in ("watch", "snapshot"):
            # Include IDs so that deleting one row and creating another is visible.
            revision = db.execute(
                "SELECT group_concat(seq || ':' || json_extract(data,'$.version')) FROM records"
            ).fetchone()[0]
            revision = revision or ""
            if op == "watch":
                return revision
            return {"revision": revision, "rows": store.records(db, pid)}
        if op == "list":
            return store.records(db, pid)
        return store.history(db, pid, data["id"])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def reply(self, status, value, mime="application/json"):
        if mime == "application/json":
            value = store.encode(value)
        blob = value.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(blob)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host or self.path not in ASSETS:
            return self.reply(404, {"error": "找不到页面"})
        name, mime = ASSETS[self.path]
        value = (WEB / name).read_text(encoding="utf-8")
        if name == "index.html":
            value = value.replace("__KEY__", self.server.key).replace("__MODE__", self.server.mode)
        self.reply(200, value, mime)

    def do_POST(self):
        if (
            self.path != "/api"
            or self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get("X-EB-Key") != self.server.key
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply(403, {"error": "请从本机工作台重新打开"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2_000_000:
                raise ValueError("请求长度超出限制")
            body = json.loads(self.rfile.read(length))
            result = execute(self.server.folder, body, demo=self.server.mode == "demo")
        except store.Conflict as exc:
            return self.reply(409, {"error": str(exc), "current": exc.current})
        except (ValueError, OSError, sqlite3.Error) as exc:
            return self.reply(400, {"error": str(exc)})
        except (KeyError, AttributeError, TypeError):
            return self.reply(400, {"error": "请核对表单内容"})
        self.reply(200, result)


def server(folder, port=0, demo=False):
    if not 0 <= port <= 65535:
        raise ValueError("端口应在 0 到 65535 之间")
    app = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    app.host = f"127.0.0.1:{app.server_port}"
    app.folder = folder
    app.mode = "demo" if demo else "local"
    app.key = secrets.token_urlsafe(32)
    return app


def serve(args):
    with ExitStack() as stack:
        if args.demo:
            from .sample import seed

            root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="eb-ui-")))
            folder = seed(root)
        else:
            folder = store.home()
        app = stack.enter_context(server(folder, args.port, args.demo))
        url = f"http://{app.host}/"
        if not args.desktop:
            print(url, flush=True)
        if args.desktop:
            from .native import launch

            worker = threading.Thread(target=app.serve_forever, daemon=True)
            worker.start()
            try:
                launch(url, folder, demo=args.demo)
            finally:
                app.shutdown()
            return
        if not args.no_browser:
            webbrowser.open(url)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
