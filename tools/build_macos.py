"""Build a local Apple Silicon ZIP from a clean CPython venv and explicit inputs.

Nothing is uploaded. No user directory, project environment or private template
is copied. Only the public demo and browser assets enter the frozen program.
"""

import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.2.0"
LABEL = f"MoXu-{VERSION}-macOS-arm64"
MODULES = ("cards", "fills", "intake", "jobs", "layout", "profiles", "regions", "server")
ASSETS = ("demo.pdf", "demo.json", "demo.zip")
WEB = ("app.css", "app.js", "editor.css", "editor.js", "folder.svg", "index.html", "logo.svg")
SHELL = "启动墨序.command"


def runtime():
    if sys.platform != "darwin" or platform.machine() != "arm64" or sys.version_info[:2] != (3, 12):
        raise SystemExit("Use arm64 macOS with Python 3.12.")
    if sys.prefix == sys.base_prefix or any(
        "codex-runtimes" in str(p) for p in (sys.base_prefix, Path(sys.executable).resolve())
    ):
        raise SystemExit("Build with a clean venv created by an independent CPython installation.")
    versions = {"CPython": platform.python_version()}
    for line in (ROOT / "requirements.txt").read_text("utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            name, pin = line.split("==")
            if metadata.version(name) != pin:
                raise SystemExit(f"Check build environment for {name}=={pin}")
            versions[name] = pin
    for name in ("PyInstaller", "packaging"):
        versions[name] = metadata.version(name)
    for name in list(versions)[1:]:
        site = Path(metadata.distribution(name).locate_file("")).resolve()
        if not site.is_relative_to(Path(sys.prefix).resolve()):
            raise SystemExit(f"Dependency outside the build environment: {name}")
    return versions


def source(name):
    src = ROOT / name
    if src.resolve() != src or not src.is_file():
        raise SystemExit(f"Missing or linked release input: {name}")
    return src


def stage_inputs(stage):
    names = [x + ".py" for x in MODULES] + ["tools/launch.py"]
    names += ["assets/" + name for name in ASSETS] + ["web/" + name for name in WEB]
    digests = {}
    for name in names:
        src = source(name)
        dest = stage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        digests[name] = hashlib.sha256(dest.read_bytes()).hexdigest()
    with zipfile.ZipFile(stage / "assets/demo.zip") as demo:
        expected = {f"{i:08}_{k}.png" for i in (1, 2, 3) for k in (1, 2)}
        if sorted(demo.namelist()) != sorted(expected) or demo.testzip():
            raise SystemExit("Unexpected demo contents. Verify the synthetic assets.")
    return digests


def licenses(folder, versions):
    folder.mkdir()
    shutil.copyfile(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", folder / "CPython.txt")
    for name in list(versions)[1:]:
        d = metadata.distribution(name)
        sections = []
        for entry in sorted(d.files or []):
            path = Path(str(entry))
            if ".." in path.parts or path.suffix.lower() not in (
                "",
                ".txt",
                ".md",
                ".apache",
                ".bsd",
            ):
                continue
            if not (
                "licenses" in path.parts
                or re.search("license|copying|notice|copyright", path.name, re.I)
            ):
                continue
            src = Path(d.locate_file(entry))
            if not src.is_file() or not src.resolve().is_relative_to(Path(sys.prefix).resolve()):
                raise SystemExit(f"Invalid license file: {entry}")
            sections.append(f"\n--- {entry} ---\n".encode() + src.read_bytes() + b"\n")
        if not sections:
            raise SystemExit(f"No license found for {name}")
        (folder / (name + ".txt")).write_bytes(b"".join(sections))
    # CPython Homebrew wheels may link these native libraries.
    for lib in ("openssl@3", "xz", "mpdecimal", "readline", "libffi", "zstd"):
        prefix = Path("/opt/homebrew/opt") / lib
        texts = [
            p
            for p in sorted(prefix.glob("*"))
            if p.is_file() and re.match("license|copying|copyright|notice", p.name, re.I)
        ]
        if texts:
            (folder / (lib + ".txt")).write_bytes(b"\n".join(x.read_bytes() for x in texts))


def freeze(stage, work, bin_dir):
    env = dict(
        os.environ,
        TMPDIR=str(work),
        PYINSTALLER_CONFIG_DIR=str(work / "config"),
        MOXU_DATA=str(work / "empty-data"),
        PYTHONDONTWRITEBYTECODE="1",
    )
    for key in (
        "PYTHONPATH",
        "PYTHONHOME",
        "VIRTUAL_ENV",
        "DYLD_LIBRARY_PATH",
        "DYLD_FRAMEWORK_PATH",
    ):
        env.pop(key, None)
    cmd = [
        sys.executable,
        "-I",
        "-B",
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--noupx",
        "--onefile",
        "--console",
        "--name",
        "MoXu",
        "--target-architecture",
        "arm64",
        "--distpath",
        str(bin_dir),
        "--workpath",
        str(work / "objects"),
        "--specpath",
        str(work),
        "--paths",
        str(stage),
        "--add-data",
        f"{stage / 'assets'}:assets",
        "--add-data",
        f"{stage / 'web'}:web",
        "--collect-data",
        "reportlab",
        # Barcode widgets and font widths use runtime imports.
        "--collect-submodules",
        "reportlab.graphics.barcode",
        "--collect-submodules",
        "reportlab.pdfbase",
        "--collect-data",
        "pypdfium2",
        "--collect-all",
        "pypdfium2_raw",
    ]
    for name in MODULES:
        cmd.extend(["--hidden-import", name])
    for name in ("tkinter", "idlelib", "test", "ensurepip", "venv", "pip", "setuptools"):
        cmd.extend(["--exclude-module", name])
    cmd.append(str(stage / "tools/launch.py"))
    subprocess.run(cmd, cwd=stage, env=env, check=True)
    for toc in (work / "objects").rglob("*.toc"):
        text = toc.read_text(encoding="utf-8")
        if any(
            s in text
            for s in (
                "/codex-runtimes/",
                "/.deps/",
                "/.moxu/",
                "/.data/",
                "fills.npz",
                "regions.npz",
                "/blank.pdf",
            )
        ):
            raise SystemExit("A private path was found in the frozen input list.")
    exe = bin_dir / "MoXu"
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(exe)], check=True)
    subprocess.run([str(exe), "--offline", "--check"], env=env, cwd=work, check=True, timeout=90)


def package(base, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix="moxu-zip-") as tmp:
        archive = Path(tmp) / (LABEL + ".zip")
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for src in sorted(base.rglob("*")):
                if not src.is_file():
                    continue
                name = src.relative_to(base).as_posix()
                if src.is_symlink() or not (
                    name in (SHELL, "bin/MoXu", "INSTALL.md", "build.json")
                    or name.startswith("licenses/")
                ):
                    raise SystemExit(f"Unexpected package item: {name}")
                z.write(
                    src,
                    LABEL + "/" + name,
                    compress_type=zipfile.ZIP_STORED
                    if name == "bin/MoXu"
                    else zipfile.ZIP_DEFLATED,
                )
        with zipfile.ZipFile(archive) as z:
            if z.testzip():
                raise SystemExit("ZIP integrity check failed")
            for name in (SHELL, "bin/MoXu"):
                if not (z.getinfo(LABEL + "/" + name).external_attr >> 16) & 0o111:
                    raise SystemExit(f"Executable permission lost: {name}")
        os.replace(archive, target)
    with target.open("rb") as fp:
        print(target, hashlib.file_digest(fp, "sha256").hexdigest())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, default=ROOT.parent / "tmp/moxu/build")
    parser.add_argument("--output", type=Path, help="destination ZIP file")
    parser.add_argument(
        "--preflight", action="store_true", help="validate environment and licenses only"
    )
    args = parser.parse_args()
    versions = runtime()
    parent = args.work_dir.resolve()
    parent.mkdir(parents=True, exist_ok=True)
    dst = args.output.absolute() if args.output else parent / (LABEL + ".zip")
    if dst.suffix.lower() != ".zip" or dst.is_symlink() or dst.is_relative_to(ROOT):
        raise SystemExit("Choose a ZIP outside the source directory.")
    with tempfile.TemporaryDirectory(dir=parent, prefix="freeze-") as tmp:
        work = Path(tmp)
        base = work / LABEL
        base.mkdir()
        licenses(base / "licenses", versions)
        shutil.copyfile(source("LICENSE"), base / "licenses/MoXu.txt")
        if args.preflight:
            print("Environment and license files OK", versions)
            return
        stage = work / "public"
        digests = stage_inputs(stage)
        shutil.copyfile(source(SHELL), base / SHELL)
        (base / SHELL).chmod(0o755)
        shutil.copyfile(source("docs/INSTALL.md"), base / "INSTALL.md")
        build = dict(
            app="MoXu", version=VERSION, architecture="arm64", versions=versions, inputs=digests
        )
        (base / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=2), "utf-8")
        freeze(stage, work, base / "bin")
        package(base, dst)


if __name__ == "__main__":
    main()
