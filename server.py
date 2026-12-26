#!/usr/bin/env python3
"""Local MoXu HTTP service. Bind only to the loopback interface."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / ".deps"))
import errno
import json
import os
import struct
import tempfile
import threading
import time
import traceback
import webbrowser
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from urllib.parse import parse_qsl, urlsplit
from zipfile import ZipFile

from PIL import Image

import jobs as J
import profiles as P
from layout import compose, extract, render

_sample_dir = None


@lru_cache(maxsize=1)
def filled_example():
    """Rebuild the built-in preview through the same mapping engine as user jobs."""
    global _sample_dir
    with J.lock:
        if _sample_dir is None:
            tmp = tempfile.TemporaryDirectory(prefix="moxu-preview-")
            base = Path(tmp.name)
            data = P.profile("base")
            with ZipFile(J.DEMO) as z:
                for side in (1, 2):
                    path = base / f"{side}.png"
                    path.write_bytes(z.read(f"00000001_{side}.png"))
            extract(data, base / "1.png", base / "2.png", base)
            compose("00000001", base, P.pdf_for("base"), base / "proof.pdf", data)
            _sample_dir = tmp
        return Path(_sample_dir.name) / "proof.pdf"


@lru_cache(maxsize=32)
def preview(path, n, width, modified):
    buf = BytesIO()
    render(path, n, width).save(buf, "PNG", compress_level=3)
    return buf.getvalue()


PORT = int(os.environ.get("MOXU_PORT", "8797"))
URL = "http://127.0.0.1:" + str(PORT)
os.umask(0o077)
WEB = ROOT / "web"
STATIC = {
    "/": "index.html",
    "/index.html": "index.html",
    "/app.css": "app.css",
    "/editor.css": "editor.css",
    "/editor.js": "editor.js",
    "/app.js": "app.js",
    "/logo.svg": "logo.svg",
    "/folder.svg": "folder.svg",
}
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "MoXu"
    timeout = 60

    def log_message(self, format, *args):
        pass

    def send(self, data, typ="application/json; charset=utf-8", code=200, filename=None):
        if isinstance(data, (list, dict)):
            data = json.dumps(data, ensure_ascii=False).encode()
        isfile = hasattr(data, "read")
        size = os.fstat(data.fileno()).st_size if isfile else len(data)
        self.send_response(code)
        for name, value in [
            ("Content-Type", typ),
            ("Content-Length", str(size)),
            ("Cache-Control", "no-store"),
            ("Referrer-Policy", "no-referrer"),
            ("Cross-Origin-Resource-Policy", "same-origin"),
            ("X-Frame-Options", "DENY"),
            (
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'",
            ),
            ("X-Content-Type-Options", "nosniff"),
        ]:
            self.send_header(name, value)
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        # Pace large responses. On macOS a burst on lo0 can temporarily exhaust
        # socket buffers. Resume at the exact number of bytes already sent.
        stream = data if isfile else BytesIO(data)
        while chunk := stream.read(32768):
            view = memoryview(chunk)
            attempts = 0
            while view:
                try:
                    sent = self.connection.send(view)
                    if not sent:
                        raise ConnectionResetError()
                    view = view[sent:]
                    attempts = 0
                except OSError as exc:
                    if exc.errno not in (errno.ENOBUFS, errno.EAGAIN) or attempts >= 50:
                        raise
                    time.sleep(min(0.2, 0.005 * 2**attempts))
                    attempts += 1
            if size > 2**20:
                time.sleep(0.001)

    def route(self):
        if self.headers.get("Host") not in [f"127.0.0.1:{PORT}", f"localhost:{PORT}"]:
            return self.send({}, code=403)
        if self.path.split("?")[0] != "/" and self.headers.get("Sec-Fetch-Site", "none") not in (
            "none",
            "same-origin",
        ):
            return self.send({}, code=403)
        parsed = urlsplit(self.path)
        q = dict(parse_qsl(parsed.query))
        path = parsed.path
        if self.command == "POST":
            if self.headers.get("X-Moxu") != "1" or self.headers.get("Origin", URL) not in [
                URL,
                f"http://localhost:{PORT}",
            ]:
                return self.send({}, code=403)
            n = int(self.headers.get("Content-Length", "0"))
            if n <= 0 or n > 501 * 1024**2:
                raise ValueError("请选择 500 MB 以内的文件")
            if path == "/upload":
                return self.upload(n)
            if path in ("/profile", "/validate-map"):
                if n > 131072:
                    raise ValueError("配置过大")
                b = json.loads(self.rfile.read(n))
                if path == "/validate-map":
                    return self.send(P.validate_profile(b["profile"], b["pages"]))
                with J.lock:
                    return self.send(P.commit(b["id"], b["profile"]))
            if path == "/template":
                if n > 12 * 1024**2:
                    raise ValueError("模板不能超过 12 MB")
                return self.send(P.draft(self.rfile.read(n)))
            if path != "/action" or n > 4096:
                raise ValueError("请求无效")
            body = json.loads(self.rfile.read(n))
            cmd = body["cmd"]
            j = body.get("id")
            sid = body.get("sid")
            if cmd == "demo":
                return self.send(J.start([], "base", True))
            if cmd == "delete-template":
                with J.lock:
                    P.delete_template(j)
                return self.send({"ok": True})
            if cmd == "delete":
                J.delete(j)
                return self.send({"ok": True})
            if cmd == "edit":
                return self.send(J.edit(j, sid, body["tag"], body["mode"], body.get("rect")))
            return self.send(J.action(j, cmd, sid))
        if path in STATIC:
            p = WEB / STATIC[path]
            return self.send(p.read_bytes(), TYPES[p.suffix])
        if path == "/health":
            return self.send(dict(app="MoXu", version=P.VERSION))
        if path == "/list":
            return self.send(dict(jobs=J.history(), templates=P.library(), version=P.VERSION))
        if path == "/profile":
            return self.send(P.profile(q["template"]))
        if path == "/example":
            which = q.get("file")
            if which in ["front", "back"]:
                with ZipFile(J.DEMO) as z:
                    suffix = "_1.png" if which == "front" else "_2.png"
                    name = next(n for n in sorted(z.namelist()) if n.lower().endswith(suffix))
                    return self.send(z.read(name), "image/png")
            if which == "pdf":
                return self.send(
                    P.pdf_for("base").read_bytes(), "application/pdf", filename="MoXu-demo.pdf"
                )
            if which == "zip":
                return self.send(J.DEMO.read_bytes(), "application/zip", filename="MoXu-demo.zip")
            raise ValueError("示例文件不存在")
        j = q.get("id", "")
        sid = q.get("sid", "")
        tag = q.get("tag")
        if path == "/job":
            d = J.load(j)
            if d["phase"] == "reading":
                d["read"] = sum(1 for _ in (J.jdir(j) / "scans").glob(".intake-*/*.png"))
            return self.send(d)
        if path == "/page":
            n = int(q.get("page", 1))
            w = int(q.get("width", 1000))
            if not (1 <= n <= 12 and w in (150, 1000, 1500, 2000)):
                raise ValueError("页面不存在")
            if sid:
                J.getfield(j, sid)
                p = J.jdir(j) / "pdf" / (sid + ".pdf")
            elif q.get("template") == "base" and q.get("filled") == "1":
                p = filled_example()
            else:
                p = J.template(q.get("template", "base"))
            return self.send(preview(p, n, w, p.stat().st_mtime_ns), "image/png")
        if path == "/download":
            if sid:
                J.getfield(j, sid)
                with (J.jdir(j) / "pdf" / (sid + ".pdf")).open("rb") as f:
                    return self.send(f, "application/pdf", filename=sid + ".pdf")
            with J.archive(j) as f:
                return self.send(
                    f, "application/zip", filename="MoXu-" + str(len(J.load(j)["done"])) + ".zip"
                )
        if path == "/fields":
            folder, details = J.getfield(j, sid)
            details["empty"] = [t for t in details["boxes"] if not (folder / (t + ".png")).exists()]
            return self.send(details)
        if path in ("/original", "/snippet") and tag:
            if path == "/original":
                im, area, f = J.window(j, sid, tag)
            else:
                folder, f = J.getfield(j, sid, tag)
                p = folder / (tag + ".png")
                im = Image.open(p) if p.exists() else Image.new("1", (80, 25), 1)
            buf = BytesIO()
            im.save(buf, "PNG")
            im.close()
            return self.send(buf.getvalue(), "image/png")
        return self.send({"error": "未找到该页面"}, code=404)

    def upload(self, n):
        if n < 5:
            raise ValueError("导入文件无效")
        length = struct.unpack(">I", self.rfile.read(4))[0]
        if not (0 < length <= 512 * 1024 and length < n - 4):
            raise ValueError("文件列表过长")
        b = json.loads(self.rfile.read(length))
        n -= 4 + length
        if not (0 < len(b["files"]) <= 1000):
            raise ValueError("一次可选择 1 至 1000 个文件")
        with tempfile.TemporaryDirectory(dir=J.STORE) as tmp:
            files = []
            for i, (name, size) in enumerate(b["files"]):
                if (
                    not isinstance(name, str)
                    or len(name) > 255
                    or type(size) is not int
                    or not (0 < size <= n)
                ):
                    raise ValueError("有文件为空或文件大小错误")
                file = Path(tmp) / str(i)
                with file.open("wb") as f:
                    n -= size
                    while size:
                        chunk = self.rfile.read(min(size, 1024**2))
                        if not chunk:
                            raise ValueError("文件传输中断")
                        f.write(chunk)
                        size -= len(chunk)
                files.append((name, file))
            if n:
                raise ValueError("文件大小错误")
            return self.send(J.start(files, b["template"]))

    def handle_route(self):
        try:
            self.route()
        except (ConnectionResetError, BrokenPipeError):
            pass
        except FileNotFoundError:
            self.send({"error": "记录不存在，请刷新页面或重新导入"}, code=404)
        except (KeyError, TypeError, ValueError, IndexError, struct.error, AttributeError) as e:
            self.send(
                {"error": str(e) if isinstance(e, ValueError) else "文件或操作不匹配，请重试"},
                code=400,
            )
        except Exception:
            traceback.print_exc()
            self.send({"error": "处理未完成，请检查文件后重试"}, code=500)

    do_GET = do_POST = handle_route


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as server:
        P.clear_old_drafts()
        J.restore()
        print("墨序已启动  " + URL + "   按 Control + C 停止", flush=True)
        if "--open" in sys.argv:
            threading.Timer(0.3, webbrowser.open, args=(URL,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
