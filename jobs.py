"""Each local job owns immutable sources, editable snippets and atomically written proofs."""

import re
import shutil
import tempfile
import time
import traceback
import zipfile
from concurrent.futures import ThreadPoolExecutor
from threading import RLock, Thread

from PIL import Image, ImageOps

import layout
from intake import intake
from profiles import ASSETS, checked, profile, read, save, specialist, uid
from profiles import RUNS as STORE
from profiles import pdf_for as template

DEMO = ASSETS / "demo.zip"
pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="card")
lock = RLock()
active = set()


def jdir(j):
    return STORE / checked(j)


def load(j):
    return read(jdir(j) / "job.json")


def put(d):
    save(jdir(d["id"]) / "job.json", d)


def restore():
    for p in STORE.glob("*/job.json"):
        d = read(p)
        if d["template"] == "precision" and not specialist():
            continue
        if d["phase"] == "reading":
            d.update(phase="failed", message="上次导入被中断，请重新导入")
        elif d["phase"] in ("running", "stopping", "sampling"):
            d.update(phase="paused")
        put(d)


def summary(d):
    return {
        **{
            k: d[k]
            for k in ["id", "name", "phase", "created", "count", "templateName", "template", "demo"]
        },
        "total": len(d["ids"]),
        "done": len(d["done"]),
        "review": sum(bool(x) for x in d["done"].values()),
    }


def history():
    with lock:
        return sorted(
            [
                summary(d)
                for d in map(read, STORE.glob("*/job.json"))
                if d["template"] != "precision" or specialist()
            ],
            key=lambda d: -d["created"],
        )


def delete(j):
    with lock:
        if j in active:
            raise ValueError("请先等待本次操作完成或暂停任务")
        load(j)
        shutil.rmtree(jdir(j))


def start(files, t, demo=False):
    with lock:
        if any(load(j)["phase"] == "reading" for j in active):
            raise ValueError("请等上一批导入完成")
        if demo:
            t = "base"
        spec = profile(t)
        if not template(t).is_file():
            raise ValueError("请重新选择模板")
        j = uid()
        root = jdir(j)
        root.mkdir(mode=0o700)
        for sub in ("scans", "upload", "pdf", "fields"):
            (root / sub).mkdir()
        if demo:
            if not DEMO.is_file():
                raise ValueError("未找到本机样例")
            incoming = [(DEMO.name, DEMO)]
        else:
            incoming = []
            for i, (name, file) in enumerate(files):
                path = root / "upload" / str(i)
                shutil.move(file, path)
                incoming.append((name, path))
        d = dict(
            id=j,
            created=int(time.time() * 1000),
            name="合成样卷"
            if demo
            else incoming[0][0]
            if len(incoming) == 1
            else f"{len(incoming)} 张扫描件",
            phase="reading",
            template=t,
            templateName=spec["name"],
            demo=demo,
            pages=spec["pages"],
            fields=[
                {
                    "tag": f["tag"],
                    "label": f["label"],
                    "page": f["page"] if "page" in f else f["target"][0],
                }
                for f in spec["fields"]
            ],
            ids=[],
            issues=[],
            count=0,
            done={},
            errors={},
            rev={},
        )
        put(d)
        active.add(j)
        Thread(target=ingest, args=(j, incoming), daemon=True).start()
        return d


def ingest(j, files):
    root = jdir(j)
    try:
        info = intake(files, root / "scans", load(j)["template"] == "precision")
        with lock:
            d = load(j)
            d.update(info)
            if not d["ids"]:
                d.update(phase="failed", message="没有可配对的试卷，请检查文件名和页面尺寸。")
                put(d)
                active.discard(j)
                return
            d["phase"] = "sampling"
            put(d)
        run(j, True)
    except Exception as e:
        traceback.print_exc()
        with lock:
            d = load(j)
            d.update(
                phase="failed",
                message=str(e) if isinstance(e, ValueError) else "导入失败，请检查文件或压缩格式。",
            )
            put(d)
            active.discard(j)
    finally:
        shutil.rmtree(root / "upload", ignore_errors=True)


def render_card(sid, out, t, dest):
    if t == "precision":
        from cards import compose

        compose(sid, out, template(t), dest)
    else:
        layout.compose(sid, out, template(t), dest, profile(t))


def create(j, sid, t):
    spec = profile(t)
    root = jdir(j)
    src = root / "scans"
    out = root / "fields" / sid
    out.mkdir(exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    args = (sid, src / f"{sid}_1.png", src / f"{sid}_2.png", out)
    if t == "precision":
        from fills import fills
        from regions import regions

        b, w = fills(*args)
        b2, w2 = regions(*args)
        b.update(b2)
        w.update(w2)
    else:
        b, w = layout.extract(spec, *args[1:])
    if set(b) != {f["tag"] for f in spec["fields"]}:
        raise ValueError("缺少题目位置，请核对扫描版式")
    if not any(out.glob("*.png")):
        w["整卷"] = "未检测到作答，请检查扫描件"
    info = dict(boxes=b, auto=b, edits={}, warnings=w)
    save(out / "fields.json", info)
    render_card(sid, out, t, root / "pdf" / (sid + ".pdf"))
    return list(w.values())


def run(j, sample=False):
    pending = {}
    try:
        with lock:
            d = load(j)
            t = d["template"]
            ids = [s for s in d["ids"] if s not in d["done"]]
        while ids or pending:
            with lock:
                d = load(j)
                if d["phase"] == "stopping":
                    ids = []
                while ids and len(pending) < (1 if sample else 2):
                    s = ids.pop(0)
                    pending[s] = pool.submit(create, j, s, t)
            if not pending:
                break
            sid = next(iter(pending))
            try:
                warnings = pending.pop(sid).result()
                with lock:
                    d = load(j)
                    d["done"][sid] = warnings
                    d["errors"].pop(sid, None)
                    d["rev"][sid] = 1
                    put(d)
                if sample:
                    break
            except Exception as e:
                traceback.print_exc()
                with lock:
                    d = load(j)
                    d["errors"][sid] = (
                        str(e)[:96] if isinstance(e, ValueError) else "题框识别失败，请检查版式"
                    )
                    put(d)
                if sample and len(d["errors"]) >= 3:
                    break
    finally:
        with lock:
            d = load(j)
            d["phase"] = (
                "paused"
                if d["phase"] == "stopping"
                else "sample"
                if sample and d["done"]
                else "failed"
                if sample
                else "complete"
            )
            if d["phase"] == "failed":
                d["message"] = "样卷定位失败，请确认扫描件为相同版式、方向正确且纸面完整。"
            put(d)
            active.discard(j)


def action(j, cmd, sid=None):
    with lock:
        d = load(j)
        if cmd == "pause":
            if d["phase"] == "running":
                d["phase"] = "stopping"
                put(d)
        elif cmd == "run":
            if j in active or d["phase"] not in ("sample", "complete", "paused"):
                raise ValueError("此任务暂时不能启动")
            d.update(phase="running", errors={})
            put(d)
            active.add(j)
            Thread(target=run, args=(j,), daemon=True).start()
        elif cmd == "confirm":
            if sid not in d["done"]:
                raise ValueError("样卷尚未完成")
            d["done"][sid] = []
            put(d)
        else:
            raise ValueError("无法执行此操作")
        return d


def getfield(j, sid, tag=None):
    root = jdir(j)
    if not re.fullmatch("[0-9]{4,16}", sid) or sid not in load(j)["done"]:
        raise ValueError("请先生成试卷")
    if tag is not None and tag not in {f["tag"] for f in load(j)["fields"]}:
        raise ValueError("题号不存在")
    folder = root / "fields" / sid
    return folder, read(folder / "fields.json")


def window(j, sid, tag):
    folder, f = getfield(j, sid, tag)
    side, x, y, r, b = f["auto"][tag]
    src = jdir(j) / "scans" / f"{sid}_{side + 1}.png"
    with Image.open(src) as im:
        mx, my = (240, 175) if tag[0] == "F" else (140, 110)
        area = [max(0, x - mx), max(0, y - my), min(im.width, r + mx), min(im.height, b + my)]
        return im.crop(area), area, f


def edit(j, sid, tag, mode, rect):
    with lock:
        root = jdir(j)
        d = load(j)
        folder, f = getfield(j, sid, tag)
        img, area, _ = window(j, sid, tag)
        p = folder / (tag + ".png")
        orig = folder / (tag + ".original")
        if tag not in f["edits"] and p.exists():
            shutil.copyfile(p, orig)
        prev = p.read_bytes() if p.exists() else None
        try:
            if mode == "restore":
                if orig.exists():
                    shutil.copyfile(orig, p)
                else:
                    p.unlink(missing_ok=True)
                f["edits"].pop(tag, None)
                f["boxes"][tag] = f["auto"][tag]
            elif mode == "blank":
                p.unlink(missing_ok=True)
                f["edits"][tag] = "blank"
            elif mode == "crop":
                x, y, r, b = map(int, rect)
                if not (0 <= x < r <= img.width and 0 <= y < b <= img.height):
                    raise ValueError("请在原图内选择范围")
                snippet = img.crop((x, y, r, b))
                bounds = ImageOps.invert(snippet.convert("L")).getbbox()
                if not bounds:
                    raise ValueError("选框内没有笔迹，可使用「设为空白」")
                snippet.crop(bounds).save(p)
                f["boxes"][tag] = [
                    f["auto"][tag][0],
                    x + area[0],
                    y + area[1],
                    r + area[0],
                    b + area[1],
                ]
                f["edits"][tag] = "crop"
            else:
                raise ValueError("请选择有效的裁剪方式")
            render_card(sid, folder, d["template"], root / "pdf" / (sid + ".pdf"))
        except Exception:
            if prev is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(prev)
            raise
        save(folder / "fields.json", f)
        d["rev"][sid] += 1
        d["done"][sid] = [msg for k, msg in f["warnings"].items() if k not in f["edits"]]
        put(d)
        return d


def archive(j):
    with lock:
        d = load(j)
        root = jdir(j)
        if not d["done"] or d["phase"] != "complete":
            raise ValueError("请先完成批量生成")
        f = tempfile.TemporaryFile(dir=root)
        with zipfile.ZipFile(f, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
            for sid in sorted(d["done"]):
                z.write(root / "pdf" / f"{sid}.pdf", f"{sid}.pdf")
        f.seek(0)
        return f
