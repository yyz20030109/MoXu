"""Local, immutable mapping profiles. Work data never goes into the source tree."""

import json
import os
import re
import secrets
import shutil
import tempfile
import time
from importlib.util import find_spec
from pathlib import Path

from layout import validate_pdf, validate_profile

VERSION = "0.2.0"
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
STORE = Path(os.getenv("MOXU_DATA") or Path.home() / ".moxu").expanduser().resolve()
LIBRARY = STORE / "templates"
PRIVATE = STORE / "precision"
RUNS = STORE / "jobs"
for directory in (STORE, LIBRARY, RUNS):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)


def uid():
    return secrets.token_hex(12)


def checked(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{24}", value):
        raise ValueError("记录不存在")
    return value


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, default=int, allow_nan=False),
        encoding="utf-8",
    )
    tmp.replace(path)


def specialist():
    return find_spec("cv2") is not None and all(
        (PRIVATE / p).is_file() for p in ("blank.pdf", "fills.npz", "regions.npz")
    )


def pdf_for(key):
    if key == "base":
        return ASSETS / "demo.pdf"
    if key == "precision" and specialist():
        return PRIVATE / "blank.pdf"
    return LIBRARY / checked(key) / "blank.pdf"


def profile(key):
    if key == "precision" and specialist():
        tags = {"Name": "姓名", "Class": "班级", "College": "学院"}
        tags.update({f"F{i:02d}": f"填空题 {i}" for i in range(1, 15)})
        tags.update({f"Q{i}": f"解答题 {i}" for i in (2, 3, 5, 6, 7)})
        return dict(
            name="概率论与数理统计",
            pages=8,
            kind="precision",
            fields=[
                dict(
                    label=label,
                    tag=tag,
                    page=int(tag[1:])
                    if tag.startswith("Q")
                    else 4
                    if tag.startswith("F") and int(tag[1:]) > 7
                    else 1,
                )
                for tag, label in tags.items()
            ],
        )
    path = ASSETS / "demo.json" if key == "base" else LIBRARY / checked(key) / "map.json"
    p = read(path)
    return {**validate_profile(p, p["pages"]), "kind": "demo" if key == "base" else "custom"}


def describe(key):
    p = profile(key)
    return dict(id=key, name=p["name"], pages=p["pages"], kind=p["kind"], count=len(p["fields"]))


def library():
    items = [describe("base")]
    if specialist():
        items.append(describe("precision"))
    for path in sorted(LIBRARY.glob("*/map.json"), key=lambda p: -p.stat().st_mtime_ns):
        try:
            items.append(describe(path.parent.name))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return items


def draft(data):
    key = uid()
    folder = LIBRARY / key
    folder.mkdir(mode=0o700)
    try:
        pdf = folder / "blank.pdf"
        pdf.write_bytes(data)
        pages = validate_pdf(pdf)
        save(folder / "draft.json", {"pages": pages})
        return dict(id=key, pages=pages)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def commit(key, body):
    if key == "precision":
        raise ValueError("专用模板不能复制为通用布局")
    original = pdf_for(key)
    if not original.is_file():
        raise ValueError("请重新选择 PDF")
    draft_file = original.parent / "draft.json"
    is_draft = draft_file.is_file()
    pages = read(draft_file)["pages"] if is_draft else profile(key)["pages"]
    spec = validate_profile(body, pages)
    new = uid()
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        d = Path(tmp) / "profile"
        d.mkdir()
        shutil.copyfile(original, d / "blank.pdf")
        save(d / "map.json", spec)
        d.replace(LIBRARY / new)
    if is_draft:
        shutil.rmtree(original.parent, ignore_errors=True)
    return describe(new)


def delete_template(key):
    folder = LIBRARY / checked(key)
    if any(read(p).get("template") == key for p in RUNS.glob("*/job.json")):
        raise ValueError("已有任务使用该模板。请先导出结果并删除关联任务。")
    shutil.rmtree(folder)


def clear_old_drafts():
    for draft_file in LIBRARY.glob("*/draft.json"):
        if time.time() - draft_file.stat().st_mtime > 86400:
            shutil.rmtree(draft_file.parent, ignore_errors=True)
