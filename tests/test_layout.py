"""Small, fully synthetic tests for the general two-sided layout engine."""

import copy
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.actions import JavaScript
from pypdf.generic import RectangleObject
from reportlab.pdfgen.canvas import Canvas

try:
    import layout
except ModuleNotFoundError as exc:
    if exc.name != "layout":
        raise
    from MoXu import layout


def mapping():
    return {
        "name": "  合成试卷  ",
        "pages": 2,
        "idBox": [1, 0.2, 0.1, 0.8, 0.2],
        "fields": [
            {
                "tag": "R01",
                "label": " 第一题 ",
                "source": [0, 0.1, 0.2, 0.8, 0.9],
                "target": [2, 0.5, 0.25, 0.9, 0.75],
            },
            {
                "tag": "R28",
                "label": "背面",
                "source": [1, 0.5, 0.1, 1, 0.9],
                "target": [1, 0, 0.5, 0.4, 1],
            },
            {
                "tag": "R99",
                "label": "未作答",
                "source": [0, 0.8, 0, 1, 0.2],
                "target": [1, 0.5, 0.5, 1, 1],
            },
        ],
    }


class LayoutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pdf = self.root / "template.pdf"
        self.result = self.root / "output.pdf"
        self.front, self.back = self.root / "front.png", self.root / "back.png"
        self.spec = mapping()
        canvas = Canvas(str(self.pdf), pagesize=(200, 300), invariant=1)
        canvas.drawString(10, 200, "original")
        canvas.showPage()
        canvas.setPageSize((400, 200))
        canvas.setFillColorRGB(0, 0, 1)
        canvas.rect(200, 50, 160, 100, stroke=0, fill=1)
        canvas.save()
        front = Image.new("1", (100, 60), 1)
        ImageDraw.Draw(front).rectangle((20, 25, 30, 35), outline=0, width=3)
        front.save(self.front)
        back = Image.new("1", (80, 100), 1)
        ImageDraw.Draw(back).line((40, 15, 72, 70), fill=0, width=1)
        back.save(self.back)

    def extract(self):
        return layout.extract(self.spec, self.front, self.back, self.root)

    def compose(self, student="000123"):
        layout.compose(student, self.root, self.pdf, self.result, self.spec)

    def test_profile_contract(self):
        result = layout.validate_profile(self.spec, 2)
        self.assertEqual(result["name"], "合成试卷")
        self.assertEqual(result["fields"][0]["label"], "第一题")
        self.assertEqual(result, layout.validate_profile(result, 2))
        self.assertEqual(self.spec, mapping())
        for change in (
            {"fields": []},
            {"name": "<img>"},
            {"name": "x" * 65},
            {"idBox": [1, 0, 0, 0.1, float("nan")]},
            {"pages": True},
            {"idBox": [3, 0.1, 0.1, 0.3, 0.3]},
            {"pages": 3},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                layout.validate_profile({**self.spec, **change}, 2)
        for change in (
            {"tag": "R00"},
            {"tag": "R1"},
            {"tag": "R28"},
            {"tag": "../R01"},
            {"label": " "},
            {"label": "a\x00b"},
            {"target": [0, 0, 0, 1, 1]},
            {"target": [1, 0, 0, 0, 0.1]},
            {"source": [2, 0, 0, 1, 1]},
            {"source": [0, 0, -1, 0.2, 0.8]},
            {"source": [0, False, 0, 1, 1]},
            {"source": [True, 0, 0, 1, 1]},
            {"source": [0, 0, 0, 0.2, "1"]},
        ):
            bad = copy.deepcopy(self.spec)
            bad["fields"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                layout.validate_profile(bad, 2)

    def test_validate_pdf(self):
        self.assertEqual(layout.validate_pdf(self.pdf), 2)
        for kind in ("encrypted", "action", "rotation", "oversized", "many", "damaged"):
            with self.subTest(kind=kind):
                writer = PdfWriter()
                page = writer.add_blank_page(width=200, height=300)
                if kind == "encrypted":
                    writer.encrypt("test")
                elif kind == "action":
                    writer.add_open_action(JavaScript("void(0)"))
                elif kind == "rotation":
                    page.rotate(90)
                elif kind == "oversized":
                    page.mediabox = RectangleObject([0, 0, 9000, 9000])
                elif kind == "many":
                    for _ in range(12):
                        writer.add_blank_page(width=200, height=300)
                writer.write(self.pdf)
                if kind == "damaged":
                    self.pdf.write_bytes(b"broken")
                with self.assertRaises(ValueError):
                    layout.validate_pdf(self.pdf)

    def test_exact_pixels_blank_and_edge(self):
        stale = self.root / "R99.png"
        stale.write_bytes(b"stale")
        boxes, warnings = self.extract()
        self.assertEqual(
            boxes,
            {"R01": [0, 10, 12, 80, 54], "R28": [1, 40, 10, 80, 90], "R99": [0, 80, 0, 100, 12]},
        )
        self.assertEqual(set(warnings), {"R28", "R99"})
        self.assertFalse(stale.exists())
        with Image.open(self.front) as src, Image.open(self.root / "R01.png") as snippet:
            self.assertEqual(snippet.size, (11, 11))
            self.assertEqual(snippet.mode, "1")
            self.assertEqual(snippet.tobytes(), src.crop((20, 25, 31, 36)).tobytes())

    def test_mixed_pages_and_transparent_ink(self):
        original = self.pdf.read_bytes()
        self.extract()
        self.compose()
        self.assertEqual(self.pdf.read_bytes(), original)
        self.assertEqual(layout.validate_pdf(self.result), 2)
        reader = PdfReader(self.result)
        self.assertIn("000123", reader.pages[0].extract_text())
        self.assertIn("original", reader.pages[0].extract_text())
        obj = reader.pages[1]["/Resources"]["/XObject"]["/MoXuR01"]
        with Image.open(self.root / "R01.png") as snippet:
            self.assertEqual(obj.get_data(), snippet.tobytes())
        im = layout.render(self.result, 2, 400)
        self.assertEqual((im.mode, im.size), ("RGB", (400, 200)))
        # The square stays square inside a 160 x 100 rectangle. The blue
        # template remains visible in the centre and the unused sides.
        self.assertEqual(im.getpixel((240, 100)), (0, 0, 0))
        self.assertEqual(im.getpixel((280, 100)), (0, 0, 255))
        self.assertEqual(im.getpixel((210, 100)), (0, 0, 255))

    def test_crop_origin_empty_page_and_optional_student(self):
        writer = PdfWriter()
        page = writer.add_blank_page(width=260, height=370)
        page.cropbox = RectangleObject([20, 30, 220, 330])
        writer.add_blank_page(width=400, height=200)
        writer.write(self.pdf)
        self.assertEqual(layout.validate_pdf(self.pdf), 2)
        self.extract()
        self.spec["idBox"] = None
        self.compose("0000000000000012")
        self.assertEqual(PdfReader(self.result).pages[0].extract_text(), "")
        self.assertEqual(layout.render(self.result, 1, 200).size, (200, 300))
        self.spec["idBox"] = [1, 0.1, 0.1, 0.9, 0.2]
        self.compose("0001")
        im = layout.render(self.result, 1, 200)
        self.assertEqual(im.crop((0, 0, 200, 28)).getextrema()[0][0], 255)
        self.assertLess(im.crop((20, 30, 180, 60)).getextrema()[0][0], 100)

    def test_atomic_publish(self):
        self.extract()
        self.result.write_bytes(b"previous")
        for sid in ("123", "1" * 17, "１２３４", "ab12", 12345):
            with self.subTest(sid=sid), self.assertRaises(ValueError):
                self.compose(sid)
        with patch.object(layout, "_verify", side_effect=ValueError("reject")):
            with self.assertRaises(ValueError):
                self.compose()
        self.assertEqual(self.result.read_bytes(), b"previous")
        self.assertEqual(list(self.root.glob("*.part")), [])

    def test_render_bounds_and_shared_lock(self):
        for page, width in ((0, 100), (3, 100), (1, 0), (1, 100000)):
            with self.assertRaises(ValueError):
                layout.render(self.pdf, page, width)
        with ThreadPoolExecutor(max_workers=2) as pool:
            sizes = list(pool.map(lambda n: layout.render(self.pdf, n, 200).size, [1, 2] * 3))
        self.assertEqual(sizes, [(200, 300), (200, 100)] * 3)


if __name__ == "__main__":
    unittest.main()
