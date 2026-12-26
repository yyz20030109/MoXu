"""Local, template-independent mapping of two scan sides to static PDF pages.

Rectangles are [page, left, top, right, bottom] in fractions of the visible
page. Scan sides start at 0, while PDF page numbers start at 1. No template,
student data or image-processing model is loaded at import time.
"""

import math
import os
import re
import tempfile
import threading
import unicodedata
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DecodedStreamObject,
    DictionaryObject,
    IndirectObject,
    StreamObject,
)
from pypdf.generic import NameObject as N
from pypdf.generic import NumberObject as Num
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas

# All PDFium users in the application must share this lock. Native pages,
# bitmaps and documents are explicitly closed before leaving its scope.
pdf_lock = threading.RLock()
_MAX_PAGES = 12
_MAX_TEMPLATE = 32 * 1024 * 1024
_MAX_PIXELS = 50_000_000
_MAX_TOTAL_PIXELS = 160_000_000


def _label(value, limit):
    if not isinstance(value, str) or len(value) > limit + 8:
        raise ValueError(f"请输入 1 至 {limit} 个字符的名称")
    text = unicodedata.normalize("NFC", value.strip())
    if not 1 <= len(text) <= limit or not text.isprintable() or any(c in text for c in "<>&\"'`\\"):
        raise ValueError(f"名称须为 1 至 {limit} 个可见字符，不能包含标签或引号等特殊字符")
    return text


def _box(item, pages, source=False):
    if not isinstance(item, list) or len(item) != 5:
        raise ValueError("请完整框选区域")
    n, *coords = item
    if type(n) is not int or not (0 <= n <= 1 if source else 1 <= n <= pages):
        raise ValueError("扫描面次或模板页码不正确")
    if not all(type(v) in (float, int) and 0 <= v <= 1 for v in coords):
        raise ValueError("框选坐标应在页面范围内")
    left, top, right, bottom = map(float, coords)
    if right - left < 0.001 or bottom - top < 0.001:
        raise ValueError("选框过小或方向错误，请重新框选")
    return [n, left, top, right, bottom]


def validate_profile(profile, pages):
    """Return a fresh, JSON-compatible mapping containing only recognized keys."""
    if type(pages) is not int or not 1 <= pages <= _MAX_PAGES:
        raise ValueError("模板应为 1 至 12 页")
    if (
        not isinstance(profile, dict)
        or type(profile.get("pages")) is not int
        or profile["pages"] != pages
    ):
        raise ValueError("版式页数与模板不一致")
    name = _label(profile.get("name"), 64)
    fields = profile.get("fields")
    if not isinstance(fields, list) or not 1 <= len(fields) <= 99:
        raise ValueError("请配置 1 至 99 个答题区域")
    seen, normalized = set(), []
    for item in fields:
        tag = item.get("tag") if isinstance(item, dict) else None
        if not isinstance(tag, str) or not re.fullmatch(r"R(?:0[1-9]|[1-9][0-9])", tag):
            raise ValueError("区域编号应为 R01 至 R99")
        if tag in seen:
            raise ValueError("区域编号不能重复")
        seen.add(tag)
        normalized.append(
            {
                "tag": tag,
                "label": _label(item.get("label"), 40),
                "source": _box(item.get("source"), pages, source=True),
                "target": _box(item.get("target"), pages),
            }
        )
    student = profile.get("idBox")
    return {
        "name": name,
        "pages": pages,
        "fields": normalized,
        "idBox": None if student is None else _box(student, pages),
    }


# Traverse the actual object graph, including indirect dictionaries, instead of
# looking for byte strings which may be compressed or part of ordinary text.
_FORBIDDEN_KEYS = frozenset(
    (
        "/OpenAction",
        "/AA",
        "/AcroForm",
        "/XFA",
        "/JS",
        "/JavaScript",
        "/EmbeddedFiles",
        "/EF",
        "/AF",
        "/RichMediaContent",
        "/Collection",
    )
)
_ACTIONS = frozenset(
    (
        "/JavaScript",
        "/Launch",
        "/GoToR",
        "/GoToE",
        "/SubmitForm",
        "/ResetForm",
        "/ImportData",
        "/Rendition",
        "/Movie",
        "/Sound",
        "/URI",
        "/Named",
        "/RichMediaExecute",
        "/GoTo3DView",
        "/Hide",
    )
)


def _check_resources(reader):
    stack = [reader.root_object]
    visited = set()
    count = pixels = decoded = 0
    while stack:
        obj = stack.pop()
        if isinstance(obj, IndirectObject):
            key = (obj.idnum, obj.generation)
            if key in visited:
                continue
            visited.add(key)
            obj = obj.get_object()
        count += 1
        if count > 300_000 or len(visited) > 30_000:
            raise ValueError("模板包含过多对象，请先简化模板")
        if isinstance(obj, ArrayObject):
            stack.extend(obj)
            continue
        if not isinstance(obj, DictionaryObject):
            continue
        kind = str(obj["/Type"]) if "/Type" in obj else ""
        subtype = str(obj["/Subtype"]) if "/Subtype" in obj else ""
        if (
            _FORBIDDEN_KEYS.intersection(obj)
            or ("/Annots" in obj and obj["/Annots"])
            or ("/S" in obj and str(obj["/S"]) in _ACTIONS)
            or kind in ("/Action", "/Filespec", "/EmbeddedFile")
            or subtype in ("/Widget", "/RichMedia", "/FileAttachment")
            or (isinstance(obj, StreamObject) and "/F" in obj)
        ):
            raise ValueError("模板含有交互内容、批注或附件，请先导出静态 PDF")
        if subtype == "/Image":
            w, h = int(obj["/Width"]), int(obj["/Height"])
            pixels += w * h
            if (
                min(w, h) < 1
                or max(w, h) > 32_768
                or w * h > _MAX_PIXELS
                or pixels > _MAX_TOTAL_PIXELS
            ):
                raise ValueError("模板内的图片过大，请降低图片分辨率")
        elif isinstance(obj, StreamObject):
            # Bound content, fonts, form XObjects and metadata independently
            # from the pixel budget. The decoder also imposes its own limit.
            size = len(obj.get_data())
            decoded += size
            if size > 32 * 1024**2 or decoded > 96 * 1024**2:
                raise ValueError("模板展开后过大，请压缩或简化模板")
        stack.extend(obj.values())


def _check_page(page):
    if page.rotation or float(page.get("/UserUnit", 1)) != 1:
        raise ValueError("请先将旋转或自定义比例的页面导出为正常方向和比例")
    for box in (page.mediabox, page.cropbox):
        width, height = float(box.width), float(box.height)
        if (
            not all(math.isfinite(float(v)) and abs(float(v)) <= 32_768 for v in box)
            or not 36 <= min(width, height) <= max(width, height) <= 3_600
            or max(width, height) > min(width, height) * 8
        ):
            raise ValueError("模板页面尺寸异常，请使用常见纸张尺寸")
    x, y, r, b = map(float, page.cropbox)
    l0, t0, r0, b0 = map(float, page.mediabox)
    if x < l0 - 0.01 or y < t0 - 0.01 or r > r0 + 0.01 or b > b0 + 0.01:
        raise ValueError("模板裁剪框超出纸张范围，请重新导出 PDF")


def _read_template(path):
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise ValueError("请选择本地 PDF 模板")
    with path.open("rb") as f:
        data = f.read(_MAX_TEMPLATE + 1)
    if len(data) > _MAX_TEMPLATE:
        raise ValueError("模板大小不能超过 32 MB")
    if not data.startswith(b"%PDF-"):
        raise ValueError("请选择有效的 PDF 模板")
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise ValueError("请使用不带密码的 PDF 模板")
        advertised = int(reader.root_object["/Pages"]["/Count"])
        if not 1 <= advertised <= _MAX_PAGES:
            raise ValueError("模板应为 1 至 12 页")
        _check_resources(reader)
        if len(reader.pages) != advertised:
            raise ValueError("模板页数异常")
        for page in reader.pages:
            _check_page(page)
        return reader, data
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("无法读取模板，请重新导出静态 PDF") from exc


def validate_pdf(path):
    """Accept only a bounded, static template with consistent visible pages."""
    reader, data = _read_template(path)
    try:
        with pdf_lock, pdfium.PdfDocument(data) as doc:
            if len(doc) != len(reader.pages):
                raise ValueError("模板页数异常")
            for i, page in enumerate(reader.pages):
                w, h = doc.get_page_size(i)
                if (
                    abs(w - float(page.cropbox.width)) > 0.1
                    or abs(h - float(page.cropbox.height)) > 0.1
                ):
                    raise ValueError("模板的可见页面尺寸不一致")
    except Exception as exc:
        raise ValueError("无法确认模板尺寸，请重新导出静态 PDF") from exc
    return len(reader.pages)


def render(path, n, width):
    """Render one 1-based PDF page as an independent RGB image."""
    if type(n) is not int or type(width) is not int or not 1 <= width <= 4096:
        raise ValueError("预览页码或宽度不正确")
    try:
        with pdf_lock, pdfium.PdfDocument(str(path)) as doc:
            if not 1 <= n <= len(doc) <= _MAX_PAGES:
                raise ValueError("预览页码超出范围")
            page = doc[n - 1]
            try:
                w, h = page.get_size()
                if min(w, h) <= 0 or not math.isfinite(w + h):
                    raise ValueError("预览页面尺寸异常")
                scale = math.nextafter(width / w, 0)
                height = math.ceil(h * scale)
                if height > 8192 or width * height > 20_000_000:
                    raise ValueError("页面过大，请降低预览分辨率")
                bitmap = page.render(scale=scale, draw_annots=False, limit_image_cache=True)
                try:
                    return bitmap.to_pil().convert("RGB")
                finally:
                    bitmap.close()
            finally:
                page.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("无法生成页面预览") from exc


def _scan(path):
    with Image.open(path, formats=["PNG"]) as im:
        w, h = im.size
        if (
            max(w, h) > 32_768
            or w * h > _MAX_PIXELS
            or im.n_frames != 1
            or "transparency" in im.info
        ):
            raise ValueError("扫描图片过大或含有透明、多帧内容")
        if im.mode == "1":
            return im.copy()
        if im.mode == "L" and not any(im.histogram()[1:-1]):
            return im.convert("1", dither=Image.Dither.NONE)
        raise ValueError("请选择黑白扫描图片")


def _pixels(box, width, height):
    # Include every selected pixel, snapping near-integer products to prevent
    # floating point noise from adding a neighbour at the far edge.
    side, x, y, r, b = box
    left, top = math.floor(x * width + 1e-8), math.floor(y * height + 1e-8)
    right, bottom = math.ceil(r * width - 1e-8), math.ceil(b * height - 1e-8)
    return [side, left, top, right, bottom]


def extract(profile, front, back, out):
    """Copy original black ink, removing only the outer white margins."""
    profile = validate_profile(profile, profile.get("pages") if isinstance(profile, dict) else None)
    out = Path(out)
    boxes, warnings = {}, {}
    used = 0
    for side, path in enumerate((front, back)):
        selected = [f for f in profile["fields"] if f["source"][0] == side]
        if not selected:
            continue
        with _scan(path) as scan:
            for field in selected:
                tag, label = field["tag"], field["label"]
                box = boxes[tag] = _pixels(field["source"], *scan.size)
                _, l, t, r, b = box
                used += (r - l) * (b - t)
                if used > _MAX_TOTAL_PIXELS:
                    raise ValueError("框选总面积过大，请减少重复框选")
                crop = scan.crop((l, t, r, b))
                rect = ImageOps.invert(crop).getbbox()
                dest = out / f"{tag}.png"
                if rect is None:
                    dest.unlink(missing_ok=True)
                    warnings[tag] = f"{label}未检测到笔迹"
                    continue
                x1, y1, x2, y2 = rect
                if min(x1, y1, crop.width - x2, crop.height - y2) <= 2:
                    warnings[tag] = f"{label}笔迹靠近选框边缘，请核对"
                crop.crop(rect).save(dest, format="PNG", compress_level=2)
    return boxes, warnings


def _area(page, box):
    """Return a bottom-left PDF rectangle in unscaled user space."""
    _, x, y, r, b = box
    crop = page.cropbox
    w, h = float(crop.width), float(crop.height)
    return (float(crop.left) + x * w, float(crop.bottom) + (1 - b) * h, (r - x) * w, (b - y) * h)


def _student_id(page, sid, box):
    x, y, w, h = _area(page, box)
    crop = page.cropbox
    left, bottom = float(crop.left), float(crop.bottom)
    buf = BytesIO()
    canvas = Canvas(buf, pagesize=(float(crop.width), float(crop.height)), invariant=1)
    font = "Helvetica-Bold"
    ascent = pdfmetrics.getAscent(font, 1)
    size = min(0.94 * w / pdfmetrics.stringWidth(sid, font, 1), 0.90 * h / ascent)
    canvas.setFont(font, size)
    canvas.drawCentredString(x - left + w / 2, y - bottom + (h - size * ascent) / 2, sid)
    canvas.save()
    page.merge_translated_page(PdfReader(buf).pages[0], left, bottom)


def _embed(writer, page, field, image):
    """Create a stencil. A zero bit paints black and a one bit leaves the PDF intact."""
    w, h = image.size
    bits = image.tobytes()
    stream = DecodedStreamObject()
    stream.set_data(bits)
    stream.update(
        {
            N("/Type"): N("/XObject"),
            N("/Subtype"): N("/Image"),
            N("/Width"): Num(w),
            N("/Height"): Num(h),
            N("/BitsPerComponent"): Num(1),
            N("/ImageMask"): BooleanObject(True),
            N("/Interpolate"): BooleanObject(False),
        }
    )
    # Templates may share the same resource dictionary across several pages.
    resources = DictionaryObject(page["/Resources"]) if "/Resources" in page else DictionaryObject()
    objects = (
        DictionaryObject(resources["/XObject"]) if "/XObject" in resources else DictionaryObject()
    )
    name = N("/MoXu" + field["tag"])
    while name in objects:
        name = N(str(name) + "_")
    objects[name] = writer._add_object(stream.flate_encode(level=6))
    resources[N("/XObject")] = objects
    page[N("/Resources")] = resources
    x, y, width, height = _area(page, field["target"])
    scale = min(width / w, height / h)
    dw, dh = scale * w, scale * h
    x, y = x + (width - dw) / 2, y + (height - dh) / 2
    command = f"q\n0 g\n{dw:.8f} 0 0 {dh:.8f} {x:.8f} {y:.8f} cm\n{name} Do\nQ\n"
    return command.encode("ascii"), (name, w, h, bits)


def _overlay(writer, page, data):
    # Wrap the original content without decoding or re-encoding its drawing
    # instructions. This also isolates any inherited transform and clipping.
    def stream(raw):
        obj = DecodedStreamObject()
        obj.set_data(raw)
        return writer._add_object(obj.flate_encode())

    contents = ArrayObject()
    if "/Contents" in page:
        old = page.raw_get("/Contents")
        decoded = old.get_object()
        if isinstance(decoded, ArrayObject):
            contents.extend(decoded)
        elif isinstance(decoded, StreamObject):
            contents.append(old)
    if contents:
        contents.insert(0, stream(b"q\n"))
        data = b"\nQ\n" + data
    contents.append(stream(data))
    page[N("/Contents")] = contents


def _verify(path, profile, sid, audit):
    reader = PdfReader(path, strict=True)
    if len(reader.pages) != profile["pages"]:
        raise ValueError("生成文件页数校验失败")
    if profile["idBox"]:
        page = reader.pages[profile["idBox"][0] - 1]
        if sid not in "".join(page.extract_text().split()):
            raise ValueError("生成文件学号校验失败")
    for n, snippets in audit.items():
        page = reader.pages[n - 1]
        contents = page.get_contents().get_data()
        objects = page["/Resources"]["/XObject"]
        for key, w, h, bits in snippets:
            obj = objects[key]
            if (
                obj["/Width"] != w
                or obj["/Height"] != h
                or not obj["/ImageMask"]
                or obj["/BitsPerComponent"] != 1
                or obj.get_data() != bits
                or f"{key} Do".encode("ascii") not in contents
            ):
                raise ValueError("生成文件笔迹校验失败")


def compose(sid, folder, template, dest, profile):
    """Place lossless answer stencils and optionally the ID, then publish atomically."""
    if not isinstance(sid, str) or not re.fullmatch(r"[0-9]{4,16}", sid):
        raise ValueError("学号应为 4 至 16 位数字")
    folder, template, dest = Path(folder), Path(template), Path(dest)
    if dest.resolve() == template.resolve():
        raise ValueError("输出文件不能覆盖模板")
    reader, _ = _read_template(template)
    profile = validate_profile(profile, len(reader.pages))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_metadata({"/Title": sid, "/Subject": profile["name"]})
    if profile["idBox"]:
        box = profile["idBox"]
        _student_id(writer.pages[box[0] - 1], sid, box)
    commands, audit = {}, {}
    total = 0
    for field in profile["fields"]:
        path = folder / (field["tag"] + ".png")
        if not path.is_file():
            continue
        with _scan(path) as image:
            total += image.width * image.height
            if total > _MAX_TOTAL_PIXELS:
                raise ValueError("裁片总面积过大，请检查选框")
            if image.getextrema()[0] == 255:
                continue
            n = field["target"][0]
            command, entry = _embed(writer, writer.pages[n - 1], field, image)
            commands.setdefault(n, []).append(command)
            audit.setdefault(n, []).append(entry)
    for n, chunks in commands.items():
        _overlay(writer, writer.pages[n - 1], b"".join(chunks))

    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".part", delete=False) as fh:
            tmp = Path(fh.name)
            writer.write(fh)
        _verify(tmp, profile, sid, audit)
        os.replace(tmp, dest)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
