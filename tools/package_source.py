"""Produce a local, explicitly enumerated source ZIP. Never crawl the work directory."""

import argparse
import hashlib
import os
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = "MoXu-0.2.0"
FILES = """
.github/workflows/tests.yml .gitignore LICENSE NOTICE.md README.md README.en.md
CONTRIBUTING.md SECURITY.md CHANGELOG.md requirements.txt pyproject.toml
启动墨序.bat 启动墨序.command 启动墨序.sh
cards.py fills.py intake.py jobs.py layout.py profiles.py regions.py server.py
assets/demo.json assets/demo.pdf assets/demo.zip
docs/GUIDE.md docs/INSTALL.md docs/workbench.png docs/editor.png docs/workflow.gif
tests/test_layout.py tests/test_workflow.py
tools/generate_demo.py tools/generate_workflow.py tools/launch.py tools/start.sh
tools/build_macos.py tools/package_source.py
web/index.html web/app.js web/app.css web/editor.js web/editor.css web/folder.svg web/logo.svg
""".split()


def package(destination):
    destination = Path(destination).absolute()
    if (
        destination.suffix != ".zip"
        or destination.is_symlink()
        or destination.resolve() in [ROOT / f for f in FILES]
    ):
        raise ValueError("Choose a dedicated output ZIP")
    destination.parent.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        file = ROOT / name
        if not file.is_file() or file.resolve() != file:
            raise ValueError("Missing or linked source file: " + name)
    with zipfile.ZipFile(ROOT / "assets/demo.zip") as z:
        expected = [f"{sid:08}_{side}.png" for sid in range(1, 4) for side in (1, 2)]
        if sorted(z.namelist()) != expected or z.testzip():
            raise ValueError("Unexpected demo contents")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        output = Path(temporary) / "source.zip"
        with zipfile.ZipFile(
            output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as archive:
            for name in sorted(FILES):
                entry = zipfile.ZipInfo(f"{LABEL}/{name}", (2026, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = (
                    0o100755 if name.endswith((".command", ".sh")) else 0o100644
                ) << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(entry, (ROOT / name).read_bytes())
        with zipfile.ZipFile(output) as archive:
            if archive.testzip() or len(archive.namelist()) != len(set(FILES)):
                raise ValueError("Release check failed")
        os.replace(output, destination)
    print(hashlib.sha256(destination.read_bytes()).hexdigest(), destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / f"{LABEL}-source.zip")
    package(parser.parse_args().output)
