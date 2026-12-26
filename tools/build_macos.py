"""Build a public Apple Silicon ZIP from a clean CPython venv and explicit inputs.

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
MODULES = ("intake", "jobs", "layout", "profiles", "server")
PUBLIC_WHEELS = {"pillow", "pypdf", "pypdfium2", "reportlab", "charset-normalizer"}
EXCLUDE = (
    "cards", "fills", "regions", "cv2", "numpy", "ffmpeg", "av", "imageio",
    "readline", "tkinter", "idlelib", "test", "ensurepip", "venv", "pip", "setuptools",
    "reportlab.graphics.barcode", "PIL.AvifImagePlugin", "PIL._avif",
    "PIL.WebPImagePlugin", "PIL._webp",
)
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
            if name.lower() not in PUBLIC_WHEELS:
                continue
            if metadata.version(name) != pin:
                raise SystemExit(f"Check build environment for {name}=={pin}")
            versions[name] = pin
    missing = PUBLIC_WHEELS - {name.lower() for name in versions}
    if missing:
        raise SystemExit(f"Missing dependency pins: {sorted(missing)}")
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


def licenses(folder, versions, report):
    folder.mkdir()
    shutil.copyfile(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", folder / "CPython.txt")
    for name in list(versions)[1:]:
        d = metadata.distribution(name)
        sections = []
        for entry in sorted(d.files or []):
            path = Path(str(entry))
            if ".." in path.parts or path.parts[0:2] == ("reportlab", "fonts"):
                continue
            # Preserve all wheel notices, including PDFium's .ijg and .md files.
            if ".dist-info/licenses/" not in path.as_posix() and not re.match(
                r"^(license|copying|notice|copyright)(\..*)?$", path.name, re.I
            ):
                continue
            src = Path(d.locate_file(entry))
            if not src.is_file() or not src.resolve().is_relative_to(Path(sys.prefix).resolve()):
                raise SystemExit(f"Invalid license file: {entry}")
            sections.append(f"\n--- {entry} ---\n".encode() + src.read_bytes() + b"\n")
        if not sections:
            raise SystemExit(f"No license found for {name}")
        (folder / (name + ".txt")).write_bytes(b"".join(sections))
    sources = [
        "MoXu 0.2.0 • Apple Silicon • macOS 15+",
        "MoXu's own code and synthetic demo use the MIT terms in MoXu.txt.",
        "The files beside this notice contain third-party authors' license terms.",
        "No third-party Python packages are installed on the end user's system.",
        "The application uses standard PDF Helvetica-Bold metrics. No ReportLab font files are included.",
        "System libarchive is optional and is supplied by macOS.",
        "",
        f"CPython {versions['CPython']} • https://www.python.org/ftp/python/{versions['CPython']}/",
        "https://formulae.brew.sh/formula/python@3.12",
    ]
    # Read only public wheel names and checksums, never export pip environment metadata.
    installed = {}
    if report:
        for row in json.loads(report.read_text("utf-8"))["install"]:
            info = row["metadata"]
            installed[info["name"].lower(), info["version"]] = row["download_info"]
    for name, version in list(versions.items())[1:]:
        sources.append(f"\n{name} {version} • https://pypi.org/project/{name}/{version}/")
        if report:
            wheel = installed[name.lower(), version]
            url = wheel["url"]
            digest = wheel["archive_info"]["hashes"]["sha256"]
            if not re.fullmatch(r"https://files\.pythonhosted\.org/packages/[\w./+-]+\.whl", url):
                raise SystemExit(f"Unexpected distribution channel for {name}")
            if not re.fullmatch(r"[a-f0-9]{64}", digest):
                raise SystemExit(f"Missing wheel checksum for {name}")
            sources.extend([url, "SHA-256 " + digest])
    manifest = metadata.distribution("pypdfium2").locate_file("pypdfium2_raw/version.json")
    pdfium = json.loads(Path(manifest).read_text("utf-8"))
    sources.extend([
        f"\nPDFium build {pdfium['build']} • https://pdfium.googlesource.com/pdfium/",
        "PDFium and its dependency notices are in pypdfium2.txt.",
        "PyInstaller supplies the bootloader. Its license includes a distribution exception.",
    ])
    # Only liblzma is used from XZ. The command-line programs are not packaged.
    for lib, names in {
        "openssl@3": ("LICENSE.txt",),
        "xz": ("COPYING", "COPYING.0BSD"),
        "mpdecimal": ("COPYRIGHT.txt",),
    }.items():
        prefix = Path("/opt/homebrew/opt") / lib
        texts = [(prefix / filename).read_bytes() for filename in names]
        (folder / (lib + ".txt")).write_bytes(b"\n".join(texts))
        sources.append(f"{lib} {prefix.resolve().name} • https://formulae.brew.sh/formula/{lib}")
    (folder / "SOURCES.txt").write_text("\n".join(sources) + "\n", "utf-8")


def audit_executable(exe, stage):
    """Reject optional adapters, multimedia binaries and unexpected application data."""
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(exe))
    files = set(archive.toc)
    modules = set(archive.open_embedded_archive("PYZ.pyz").toc)
    forbidden = {
        name for name in modules
        if any(name == package or name.startswith(package + ".") for package in EXCLUDE)
    }
    pattern = re.compile(
        r"(^|/)(cv2|opencv|numpy|ffmpeg|libav(codec|format|device|filter|util)|libsw(scale|resample)"
        r"|libx26[45]|libxvid|libpostproc|libreadline|readline\.|reportlab/fonts/)", re.I
    )
    forbidden.update(n for n in files if pattern.search(n))
    if forbidden or not set(MODULES) <= modules:
        raise SystemExit(f"Unexpected frozen module selection: {sorted(forbidden)}")
    expected = {"web/" + name for name in WEB} | {"assets/" + name for name in ASSETS}
    embedded = {n for n in files if n.startswith(("web/", "assets/"))}
    if embedded != expected or any(archive.extract(n) != (stage / n).read_bytes() for n in expected):
        raise SystemExit("Unexpected frozen data files")
    for n in files:
        if n.endswith((".dylib", ".so")):
            data = archive.extract(n)
            if data and (b"--enable-gpl" in data or b"libavcodec." in data):
                raise SystemExit(f"Multimedia library detected: {n}")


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
        # Standard PDF fonts need metrics modules, not bundled font files.
        "--collect-submodules",
        "reportlab.pdfbase",
        "--collect-data",
        "pypdfium2",
        "--collect-all",
        "pypdfium2_raw",
    ]
    for name in MODULES:
        cmd.extend(["--hidden-import", name])
    for name in EXCLUDE:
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
    audit_executable(exe, stage)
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
    parser.add_argument("--work-dir", type=Path, default=ROOT.parent / "tmp/moxu-public-build")
    parser.add_argument("--pip-report", type=Path, help="pip install --report JSON for wheel provenance")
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
        licenses(base / "licenses", versions, args.pip_report)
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
            app="MoXu", version=VERSION, architecture="arm64", minimum_macos="15.0",
            edition="public", versions=versions, inputs=digests
        )
        (base / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=2), "utf-8")
        freeze(stage, work, base / "bin")
        package(base, dst)


if __name__ == "__main__":
    main()
