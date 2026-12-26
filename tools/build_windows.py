"""Build and test the x64 portable folder in a clean Windows Python 3.12 venv."""

import hashlib
import importlib.metadata as metadata
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from build_macos import ASSETS, EXCLUDE, MODULES, PUBLIC_WHEELS, ROOT, VERSION, WEB, source, stage_inputs

LABEL = f"MoXu-{VERSION}-Windows-x64"
CONFIG = ROOT / "tools/windows"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def third_party(folder):
    folder.mkdir()
    shutil.copyfile(source("LICENSE"), folder / "MoXu.txt")
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", folder / "CPython.txt")
    versions = {"CPython": platform.python_version()}
    for name in sorted(PUBLIC_WHEELS | {"pyinstaller", "packaging"}):
        dist = metadata.distribution(name)
        versions[name] = dist.version
        parts = []
        for entry in sorted(dist.files or []):
            path = Path(str(entry))
            if ".." in path.parts or path.parts[:2] == ("reportlab", "fonts"):
                continue
            if ".dist-info/licenses/" not in path.as_posix() and not re.fullmatch(
                r"(license|copying|notice|copyright)(\..*)?", path.name, re.I
            ):
                continue
            item = Path(dist.locate_file(entry)).resolve()
            if not item.is_relative_to(Path(sys.prefix).resolve()):
                raise RuntimeError(f"Non-venv file for {name}")
            parts.append(f"\n--- {entry} ---\n".encode() + item.read_bytes())
        if not parts:
            raise RuntimeError(f"Missing license for {name}")
        (folder / f"{name}.txt").write_bytes(b"\n".join(parts))
    shutil.copyfile(CONFIG / "requirements.txt", folder / "build-wheels.txt")
    origins = [
        "MoXu " + VERSION + " • https://github.com/yyz20030109/MoXu",
        "CPython " + versions["CPython"] + " • https://www.python.org/downloads/windows/",
        "Python binary distribution notices are in CPython.txt.",
        "PDFium and dependencies are covered by pypdfium2.txt.",
        "PyInstaller's bootloader distribution exception is in pyinstaller.txt.",
        "See build-wheels.txt for SHA-256 hashes including build-only tools.",
        "",
    ]
    for name in sorted(versions.keys() - {"CPython"}):
        origins.append(f"https://pypi.org/project/{name}/{versions[name]}/")
    (folder / "SOURCES.txt").write_text("\n".join(origins) + "\n", encoding="utf-8")
    return versions


def freeze(stage, work):
    args = [
        sys.executable, "-I", "-B", "-m", "PyInstaller", "--name", "MoXu",
        "--onedir", "--console", "--noupx", "--noconfirm", "--log-level", "WARN",
        "--python-option", "X utf8", "--icon", str(CONFIG / "MoXu.ico"),
        "--distpath", str(work / "dist"), "--workpath", str(work / "objects"),
        "--specpath", str(work), "--paths", str(stage),
        "--add-data", f"{stage / 'assets'}:assets", "--add-data", f"{stage / 'web'}:web",
        "--collect-submodules", "reportlab.pdfbase",
        "--collect-data", "pypdfium2", "--collect-all", "pypdfium2_raw",
    ]
    for name in MODULES:
        args.extend(("--hidden-import", name))
    for name in EXCLUDE:
        args.extend(("--exclude-module", name))
    env = dict(os.environ, MOXU_DATA=str(work / "empty"), PYINSTALLER_CONFIG_DIR=str(work / "pyi"))
    subprocess.run(args + [str(stage / "tools/launch.py")], cwd=stage, env=env, check=True)
    return work / "dist/MoXu"


def verify(folder, inputs):
    root = folder / "_internal"
    for name in ["web/" + n for n in WEB] + ["assets/" + n for n in ASSETS]:
        if sha(root / name) != inputs[name]:
            raise RuntimeError(f"Unexpected packaged data: {name}")
    for file in [folder / "MoXu.exe", root / "python312.dll", root / "pypdfium2_raw/pdfium.dll"]:
        binary = file.read_bytes()
        offset = struct.unpack_from("<I", binary, 60)[0]
        if binary[offset:offset + 6] != b"PE\0\0\x64\x86":
            raise RuntimeError(f"Expected an x64 Windows executable: {file.name}")
    for item in folder.rglob("*"):
        name = item.relative_to(folder).as_posix().lower()
        if item.is_symlink() or re.search(
            r"(^|/)(cv2|opencv|numpy|ffmpeg|libavcodec|libavformat|reportlab/fonts/|\.moxu|\.git/)"
            r"|(\.npz|\.rar|/blank\.pdf)$", name
        ):
            raise RuntimeError(f"Unexpected package item: {name}")


def build():
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("Use x64 Windows.")
    if sys.prefix == sys.base_prefix or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise SystemExit("Use a clean x64 CPython 3.12 virtual environment.")
    for line in (CONFIG / "requirements.txt").read_text("utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            name, pin = line.split()[0].split("==")
            if metadata.version(name) != pin:
                raise RuntimeError(f"Check the build environment for {name}=={pin}")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="moxu-") as tmp:
        work = Path(tmp)
        stage = work / "public"
        inputs = stage_inputs(stage)
        folder = freeze(stage, work)
        verify(folder, inputs)
        versions = third_party(folder / "licenses")
        guide = (CONFIG / "START.txt").read_text(encoding="utf-8")
        (folder / "使用说明.txt").write_text(guide, encoding="utf-8-sig")
        manifest = dict(app="MoXu", version=VERSION, platform="Windows x64", inputs=inputs,
                        versions=versions, edition="public")
        (folder / "build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        package = work / (LABEL + ".zip")
        with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    archive.write(path, LABEL + "/" + path.relative_to(folder).as_posix())
        extracted = work / "解压 验收"
        with zipfile.ZipFile(package) as archive:
            if archive.testzip():
                raise RuntimeError("Corrupt ZIP")
            archive.extractall(extracted)
        app = extracted / LABEL
        verify(app, inputs)
        exe = str(app / "MoXu.exe")
        subprocess.run([exe, "--offline", "--check"], cwd=work, check=True, timeout=60)
        subprocess.run([sys.executable, "-B", str(ROOT / "tools/smoke_windows.py"), exe],
                       cwd=work, check=True, timeout=240)
        digest = sha(package)
        shutil.copyfile(package, dist / package.name)
        (dist / (LABEL + ".sha256")).write_bytes(f"{digest}  {package.name}\n".encode("ascii"))
        print(f"Verified {package.name} ({package.stat().st_size} bytes) SHA256 {digest}")


if __name__ == "__main__":
    build()
