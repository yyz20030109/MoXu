"""Exercise the portable app without a browser. Run with Python and pypdf.

    python tools/smoke_windows.py "path to/MoXu.exe"

All requests go directly to a temporary loopback port. The application runs
from an empty working directory with no Python installation on its PATH.
"""

import argparse
import http.client
import io
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from pypdf import PdfReader

HOST = "127.0.0.1"
IDS = ["00000001", "00000002", "00000003"]


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify_export(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        check(archive.testzip() is None, "ZIP checksum failed")
        check(sorted(archive.namelist()) == [s + ".pdf" for s in IDS], archive.namelist())
        for sid in IDS:
            reader = PdfReader(io.BytesIO(archive.read(sid + ".pdf")), strict=True)
            check(len(reader.pages) == 2, f"{sid}: expected two pages")
            check(sid in "".join(reader.pages[0].extract_text().split()), f"{sid}: wrong ID")
            for i, page in enumerate(reader.pages, 1):
                check(b"/MoXuR" in page.get_contents().get_data(), f"{sid} page {i}: no ink")


class Smoke:
    def __init__(self, process, port):
        self.process = process
        self.port = port

    def request(self, path, body=None, timeout=20):
        code = self.process.poll()
        check(code is None, f"App exited with status {code} before {path}")
        conn = http.client.HTTPConnection(HOST, self.port, timeout=timeout)
        headers = {"X-Moxu": "1", "Origin": f"http://{HOST}:{self.port}"}
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        try:
            conn.request("GET" if body is None else "POST", path, body, headers)
            response = conn.getresponse()
            data = response.read()
            if response.status != 200:
                detail = data[:500].decode(errors="replace")
                raise RuntimeError(f"{path}: HTTP {response.status}: {detail}")
            if response.getheader("Content-Type", "").startswith("application/json"):
                return json.loads(data)
            return data
        except (OSError, http.client.HTTPException) as exc:
            raise ConnectionError(f"{path}: {exc}") from exc
        finally:
            conn.close()

    def ready(self, store):
        deadline = time.monotonic() + 60
        while True:
            try:
                health = self.request("/health", timeout=2)
                break
            except ConnectionError as exc:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Startup timeout on {HOST}:{self.port}: {exc}") from exc
                time.sleep(0.2)
        check(health == {"app": "MoXu", "version": "0.2.0"}, f"Unexpected service: {health}")
        check((store / "jobs").is_dir(), "Application ignored the private MOXU_DATA")
        check(self.request("/list")["jobs"] == [], "Expected an empty temporary library")
        check(b"<html" in self.request("/").lower(), "Missing web app")
        print(f"MoXu {health['version']} ready on {HOST}:{self.port}", flush=True)

    def preview(self, query):
        data = self.request("/page?width=1000&" + query)
        check(
            data.startswith(b"\x89PNG\r\n\x1a\n")
            and len(data) > 1024
            and struct.unpack(">I", data[16:20])[0] == 1000
            and b"IEND" in data[-12:],
            f"Invalid preview: {query}",
        )
        return data

    def wait(self, key, expected):
        deadline = time.monotonic() + 60
        while True:
            state = self.request("/job?id=" + key)
            if state["errors"] or state["issues"] or state["phase"] in ("paused", "failed"):
                raise RuntimeError(f"Job failed waiting for {expected}: {state}")
            if state["phase"] == expected:
                return state
            if time.monotonic() > deadline:
                raise TimeoutError(f"Job timeout waiting for {expected}: {state}")
            time.sleep(0.15)

    def batch(self, job):
        key = job["id"]
        sample = self.wait(key, "sample")
        check(sample["ids"] == IDS and list(sample["done"]) == IDS[:1], sample)
        self.preview(f"id={key}&sid={IDS[0]}&page=1")
        self.request("/action", {"cmd": "run", "id": key})
        complete = self.wait(key, "complete")
        check(sorted(complete["done"]) == IDS, complete)
        verify_export(self.request("/download?id=" + key))
        self.request("/action", {"cmd": "delete", "id": key})
        source = "Demo" if job["demo"] else "Custom template and ZIP upload"
        print(f"{source}: preview OK, ZIP verified (3 PDFs, 6 pages, IDs and ink)", flush=True)

    def exercise(self):
        blank = self.preview("template=base&page=1")
        filled = self.preview("template=base&page=1&filled=1")
        check(blank != filled, "Filled preview is identical to the blank template")
        self.batch(self.request("/action", {"cmd": "demo"}))

        # Exercise the ordinary import path too, using only bundled synthetic data.
        draft = self.request("/template", self.request("/example?file=pdf"))
        spec = self.request("/profile?template=base")
        spec["name"] = "验收 模板"
        saved = self.request("/profile", {"id": draft["id"], "profile": spec})
        archive = self.request("/example?file=zip")
        header = json.dumps(
            {"files": [["测试 样卷.zip", len(archive)]], "template": saved["id"]},
            ensure_ascii=False,
        ).encode()
        job = self.request("/upload", struct.pack(">I", len(header)) + header + archive)
        check(job["template"] == saved["id"] and not job["demo"], job)
        self.batch(job)
        self.request("/action", {"cmd": "delete-template", "id": saved["id"]})
        state = self.request("/list")
        check(not state["jobs"] and [t["id"] for t in state["templates"]] == ["base"], state)


def run(command):
    with tempfile.TemporaryDirectory(prefix="墨序 smoke ") as tmp:
        root = Path(tmp)
        store = root / "数据 目录"
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(("PYTHON", "_PYI_", "VIRTUAL_ENV", "CONDA_"))
        }
        env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32" if os.name == "nt" else root)
        with socket.socket() as probe:
            probe.bind((HOST, 0))
            port = probe.getsockname()[1]
        env.update(MOXU_DATA=str(store), MOXU_PORT=str(port), TMP=tmp, TMPDIR=tmp, TEMP=tmp)
        with tempfile.TemporaryFile(dir=tmp) as log:
            process = subprocess.Popen(
                [*command, "--no-open", "--offline"],
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                smoke = Smoke(process, port)
                smoke.ready(store)
                # A second launch must recognize the existing MoXu service and exit.
                again = subprocess.run(
                    [*command, "--no-open", "--offline"], cwd=root, env=env,
                    capture_output=True, timeout=20,
                )
                check(again.returncode == 0 and b"Already running" in again.stdout,
                      f"Second launch failed: {again.stdout!r} {again.stderr!r}")
                print("Second launch reused the running server", flush=True)
                smoke.exercise()
            except BaseException:
                log.seek(max(0, log.seek(0, os.SEEK_END) - 12000))
                print("MoXu output:", log.read().decode(errors="replace"), file=sys.stderr)
                raise
            finally:
                # The onedir console executable hosts the server itself. With
                # --no-open there is no browser or separate server process.
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    run([str(args.executable.resolve(strict=True))])
