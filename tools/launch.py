"""Local launcher for the source distribution and the frozen command-line app."""

import argparse
import http.client
import json
import os
import runpy
import socket
import subprocess
import sys
import webbrowser
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
ROOT = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PYFLAGS = ["-I", "-B", "-X", "utf8"]
VERSION = "0.2.0"


def reuse(port, open_browser):
    """Open only after a direct, non-redirecting health check on loopback."""
    if os.name == "nt":
        # On Windows, connecting to a closed port can take longer than the
        # HTTP timeout. Check availability first without reusing an occupied port.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                pass  # The existing service still needs the health check below.
            else:
                return False
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", "/health")
        response = conn.getresponse()
        data = json.loads(response.read(4096))
        if (
            response.status != 200
            or not isinstance(data, dict)
            or data.get("app") != "MoXu"
            or data.get("version") != VERSION
        ):
            raise ValueError("wrong service")
    except ConnectionRefusedError:
        return False
    except (OSError, ValueError, http.client.HTTPException):
        raise SystemExit(f"本地端口 {port} 已占用或无法连接。请先关闭旧服务，或设置 MOXU_PORT。")
    finally:
        conn.close()
    url = f"http://127.0.0.1:{port}/"
    print("墨序已在运行 / Already running", url, flush=True)
    if open_browser:
        webbrowser.open(url)
    return True


def check_imports():
    if not FROZEN:
        # Only the source distribution includes the optional legacy adapter.
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        from reportlab.graphics.barcode import code128  # noqa: F401
    import pypdf
    import pypdfium2
    from PIL import Image
    from reportlab.pdfgen.canvas import Canvas

    return pypdf, pypdfium2, Image, Canvas


def setup(offline):
    """Install only inside this project's virtual environment. Return a child status if relaunched."""
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("需要 Python 3.12 / Please install Python 3.12.")
    # An existing local development setup can work completely offline.
    if (ROOT / ".deps").is_dir() and not (VENV / "pyvenv.cfg").is_file():
        sys.path.insert(0, str(ROOT / ".deps"))
        try:
            check_imports()
            return None
        except (ImportError, OSError):
            sys.path.pop(0)
    if VENV.is_symlink():
        raise SystemExit("请移除 .venv 目录的符号链接后重试。")
    if Path(sys.prefix).resolve() != VENV.resolve():
        if not PYTHON.is_file() or not (VENV / "pyvenv.cfg").is_file():
            if offline:
                raise SystemExit("未找到离线依赖。首次安装请联网启动，或使用离线版。")
            print("正在创建本项目的 Python 环境 / Creating .venv", flush=True)
            subprocess.run([sys.executable, *PYFLAGS, "-m", "venv", str(VENV)], check=True)
        if not (VENV / "pyvenv.cfg").is_file():
            raise SystemExit("无法创建 .venv，请确认安装了 Python 3.12 和 venv。")
        return subprocess.call(
            [str(PYTHON), *PYFLAGS, str(Path(__file__).resolve()), *sys.argv[1:]]
        )

    from importlib.metadata import PackageNotFoundError, version

    requirements = ROOT / "requirements.txt"

    def installed():
        for line in requirements.read_text("utf-8").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            name, pin = line.strip().split("==", 1)
            try:
                if version(name) != pin:
                    return False
            except PackageNotFoundError:
                return False
        return True

    if not installed():
        if offline:
            raise SystemExit("本地缺少指定版本的依赖，请联网启动一次或使用离线版。")
        print(
            "首次安装或更新需要联网，依赖仅安装在 .venv。\n"
            "Internet required for setup. Installing into .venv only.",
            flush=True,
        )
        subprocess.run(
            [
                sys.executable,
                *PYFLAGS,
                "-m",
                "pip",
                "--isolated",
                "install",
                "--disable-pip-version-check",
                "--only-binary=:all:",
                "--no-input",
                "--no-cache-dir",
                "-r",
                str(requirements),
            ],
            check=True,
        )
        if not installed():
            raise SystemExit("依赖版本校验失败，请检查 .venv。")
    return None


def main():
    parser = argparse.ArgumentParser(description="墨序 MoXu")
    parser.add_argument("--offline", action="store_true", help="forbid dependency downloads")
    parser.add_argument(
        "--check", action="store_true", help="test imports without starting the server"
    )
    parser.add_argument("--open", dest="open_browser", action="store_true", default=True)
    parser.add_argument("--no-open", dest="open_browser", action="store_false")
    args = parser.parse_args()
    try:
        port = int(os.environ.get("MOXU_PORT", "8797"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise SystemExit("MOXU_PORT 应为 1 至 65535 的整数。")
    if not args.check and reuse(port, args.open_browser):
        return 0
    if not FROZEN:
        try:
            status = setup(args.offline)
        except subprocess.CalledProcessError as exc:
            print(
                "安装失败，请检查网络、Python 3.12 和 venv。见 docs/INSTALL.md。", file=sys.stderr
            )
            return exc.returncode
        if status is not None:
            return status
        sys.path.insert(0, str(ROOT))
    if args.check:
        check_imports()
        print(f"MoXu {VERSION} 依赖检查通过 / Dependencies OK")
        return 0
    os.environ["MOXU_PORT"] = str(port)
    sys.argv = ["MoXu"] + (["--open"] if args.open_browser else [])
    runpy.run_module("server", run_name="__main__")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
