"""Lossless answer snippets, PDF composition, visual template checks and proof rendering."""

import os
import re
from io import BytesIO

import numpy as np
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DecodedStreamObject,
    DictionaryObject,
)
from pypdf.generic import NameObject as N
from pypdf.generic import NumberObject as Num
from reportlab.pdfgen.canvas import Canvas

from profiles import PRIVATE as ASSETS

BLANK = ASSETS / "blank.pdf"
TAGS = (
    ["Name", "College", "Class"]
    + [f"F{i:02}" for i in range(1, 15)]
    + ["Q2", "Q3", "Q5", "Q6", "Q7"]
)
original = PdfReader(BLANK)
W, H = map(float, original.pages[0].mediabox[2:])
pattern = rb"1 0 0 1 ([0-9.]+) ([0-9.]+) cm\n1 0 0 1 0 0 cm\n1 0 0 1 0 0 cm\n0 0 m\n0 (8[.0-9]+) l\n(13[.0-9]+) "
squares = re.findall(pattern, original.pages[0].get_contents().get_data())
if len(squares) != 81:
    raise RuntimeError("内置模板不完整")
baselines = {
    1: [454.62047, 563.19522, 671.76997, 780.34472],
    4: [129.36071, 231.31647, 333.27222, 435.16991],
}


def geometry(tag, w, h):
    if tag in ["Name", "Class", "College"]:
        scale = min(0.413, 142 / w, 41 / h)
        page = 1
        x = {"Name": 131.88, "Class": 481.7, "College": 306.8}[tag] - w * scale / 2
        top = 110.6 - h * scale
    elif tag.startswith("Q"):
        page = int(tag[-1])
        scale = min(0.385, 476.57 / w, 720 / h)
        x = 62.70627
        top = 60.9645
    else:
        n = int(tag[1:]) - 1
        page, slot = (1, n) if n < 7 else (4, n - 7)
        scale = min(0.376, 209 / w, 64 / h)
        x = [91.16, 357.25][slot % 2] - min(w * scale / 2, 36.875)
        top = baselines[page][slot // 2] - 1.8 - h * scale
    return page, x, top, w * scale, h * scale


def compose(sid, folder, template, dest):
    if not re.fullmatch("[0-9]{8}", sid):
        raise ValueError("学号应为 8 位数字")
    reader = PdfReader(template)
    doc = PdfWriter()
    for page in reader.pages:
        doc.add_page(page)
    doc.add_metadata({"/Title": sid, "/Subject": "概率论与数理统计答题卡"})
    buf = BytesIO()
    c = Canvas(buf, pagesize=(W, H), invariant=1)
    c.setFont("Helvetica-Bold", 12)
    c.setFillGray(0)
    c.setStrokeGray(0)
    c.setLineWidth(0.52)
    for col, d in enumerate(sid):
        x, y, h, w = map(float, squares[10 * col + int(d)])
        c.rect(x, y, w, h, fill=1, stroke=1)
        c.drawCentredString(x + w / 2, 685.79318, d)
    c.save()
    doc.pages[0].merge_page(PdfReader(buf).pages[0])
    commands = {i: [] for i in range(1, 8)}
    audit = {}
    for tag in TAGS:
        path = folder / (tag + ".png")
        if not path.is_file():
            continue
        with Image.open(path) as im:
            raw = np.asarray(im.convert("L"))
            w, h = im.size
        if raw.min() == 255:
            continue
        if not np.all((raw == 0) | (raw == 255)):
            raise ValueError("裁片含有非黑白像素")
        page, x, y, dw, dh = geometry(tag, w, h)
        obj = DecodedStreamObject()
        bits = np.packbits(raw, axis=1).tobytes()
        obj.set_data(bits)
        obj.update(
            {
                N("/Type"): N("/XObject"),
                N("/Subtype"): N("/Image"),
                N("/BitsPerComponent"): Num(1),
                N("/ColorSpace"): N("/DeviceGray"),
                N("/Height"): Num(h),
                N("/Width"): Num(w),
                N("/Interpolate"): BooleanObject(False),
            }
        )
        key = N("/Scan" + tag)
        resources = doc.pages[page - 1]["/Resources"]
        if "/XObject" not in resources:
            resources[N("/XObject")] = DictionaryObject()
        resources["/XObject"][key] = doc._add_object(obj.flate_encode(level=6))
        commands[page].append(
            f"q\n{dw:.7f} 0 0 {dh:.7f} {x:.7f} {H - y - dh:.7f} cm\n{key} Do\nQ\n"
        )
        audit[key] = (page, bits)
    for k, cmd in commands.items():
        if not cmd:
            continue
        pg = doc.pages[k - 1]
        new = DecodedStreamObject()
        new.set_data(("\n" + "".join(cmd)).encode("ascii"))
        old = pg.get("/Contents")
        seq = list(old.get_object()) if isinstance(old.get_object(), ArrayObject) else [old]
        pg[N("/Contents")] = ArrayObject(seq + [doc._add_object(new.flate_encode())])
    tmp = dest.with_suffix(".part")
    doc.write(tmp)
    v = PdfReader(tmp)
    if len(v.pages) != 8 or sid not in "".join(v.pages[0].extract_text().split()):
        raise ValueError("学号回读失败")
    if v.pages[7].get_contents().get_data() != reader.pages[7].get_contents().get_data():
        raise ValueError("尾页检验失败")
    for key, (page, bits) in audit.items():
        if v.pages[page - 1]["/Resources"]["/XObject"][key].get_data() != bits:
            raise ValueError("裁片校验失败")
    os.replace(tmp, dest)
