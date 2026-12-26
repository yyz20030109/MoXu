"""End-to-end tests using only the shipped synthetic demo and generated PNGs."""

import functools
import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageOps
from pypdf import PdfReader

HERE = Path(__file__).resolve()
APP = HERE.parents[1]
_CHILD = False


def isolated(test):
    """Load the real application modules only in a process with a private store."""

    @functools.wraps(test)
    def run(self):
        if _CHILD:
            return test(self)
        result = subprocess.run(
            [sys.executable, "-B", str(HERE), "--private", f"WorkflowTests.{test.__name__}"],
            cwd=APP,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(
            result.returncode, 0, (result.stdout + result.stderr).decode("utf-8", errors="replace")
        )

    return run


def scan(side):
    image = Image.new("1", (240, 300), 1)
    draw = ImageDraw.Draw(image)
    draw.line((35, 45, 100, 120 if side == 1 else 60, 190, 100), fill=0, width=4)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


class WorkflowTests(unittest.TestCase):
    def wait_for(self, key, phase):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            with jobs.lock:
                state = jobs.load(key)
                if key not in jobs.active and not (jobs.jdir(key) / "upload").exists():
                    self.assertEqual(state["phase"], phase, state)
                    self.assertFalse(state["errors"], state)
                    return state
            time.sleep(0.02)
        self.fail(f"Job did not reach {phase}: {jobs.load(key)}")

    def check_export(self, key, ids):
        with jobs.archive(key) as stream, zipfile.ZipFile(stream) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(sorted(archive.namelist()), sorted(f"{s}.pdf" for s in ids))
            for sid in ids:
                pdf = PdfReader(io.BytesIO(archive.read(f"{sid}.pdf")), strict=True)
                self.assertEqual(len(pdf.pages), jobs.load(key)["pages"])
                self.assertIn(sid, "".join(pdf.pages[0].extract_text().split()))

    @isolated
    def test_public_build_preserves_unavailable_legacy_jobs(self):
        profiles.PRIVATE.mkdir()
        for name in ("blank.pdf", "fills.npz", "regions.npz"):
            (profiles.PRIVATE / name).touch()
        key = profiles.uid()
        jobs.jdir(key).mkdir()
        entry = {"id": key, "template": "precision", "phase": "running"}
        jobs.put(entry)
        with patch.object(profiles, "find_spec", return_value=None):
            jobs.restore()
            self.assertEqual(jobs.load(key), entry)
            self.assertEqual(jobs.history(), [])
            self.assertEqual([p["id"] for p in profiles.library()], ["base"])
        with patch.object(profiles, "find_spec", return_value=object()):
            self.assertTrue(profiles.specialist())
            jobs.restore()
            self.assertEqual(jobs.load(key)["phase"], "paused")

    @isolated
    def test_demo_sample_review_and_export(self):
        self.assertEqual(jobs.history(), [])
        self.assertEqual([t["id"] for t in profiles.library()], ["base"])
        key = jobs.start([], "base", demo=True)["id"]
        sample = self.wait_for(key, "sample")
        with zipfile.ZipFile(jobs.DEMO) as demo:
            ids = sorted(name[:-6] for name in demo.namelist() if name.endswith("_1.png"))
        self.assertGreater(len(ids), 1)
        self.assertEqual(sample["ids"], ids)
        self.assertEqual(list(sample["done"]), ids[:1])
        self.assertEqual(sample["issues"], [])
        with self.assertRaises(ValueError):
            jobs.archive(key)

        sid = ids[0]
        folder, fields = jobs.getfield(key, sid)
        snippets = sorted(folder.glob("R*.png"))
        self.assertGreater(len(snippets), 1)
        original = {p: p.read_bytes() for p in snippets}
        path = snippets[0]
        tag = path.stem
        source, area, _ = jobs.window(key, sid, tag)
        side, x, y, r, b = fields["auto"][tag]
        left, top = x - area[0], y - area[1]
        region = source.crop((left, top, r - area[0], b - area[1]))
        a, c, d, e = ImageOps.invert(region.convert("L")).getbbox()
        rect = [left + a, top + c, left + a + max(1, (d - a) // 2), top + e]
        with self.assertRaises(ValueError):
            jobs.edit(key, sid, tag, "crop", [-1, 0, 20, 30])
        self.assertEqual(path.read_bytes(), original[path])
        jobs.edit(key, sid, tag, "crop", rect)
        _, edited = jobs.getfield(key, sid, tag)
        self.assertEqual(edited["edits"][tag], "crop")
        self.assertEqual(
            edited["boxes"][tag], [side, x + a, y + c, x + a + max(1, (d - a) // 2), y + e]
        )
        self.assertNotEqual(path.read_bytes(), original[path])
        self.assertTrue(all(p.read_bytes() == original[p] for p in snippets[1:]))
        jobs.edit(key, sid, tag, "blank", None)
        self.assertFalse(path.exists())
        jobs.edit(key, sid, tag, "restore", None)
        self.assertEqual(path.read_bytes(), original[path])
        self.assertEqual(jobs.getfield(key, sid, tag)[1], fields)
        self.assertEqual(jobs.load(key)["rev"][sid], sample["rev"][sid] + 3)
        self.assertEqual(jobs.action(key, "confirm", sid)["done"][sid], [])

        jobs.action(key, "run")
        complete = self.wait_for(key, "complete")
        self.assertCountEqual(complete["done"], ids)
        self.assertEqual(complete["rev"][sid], sample["rev"][sid] + 3)
        self.check_export(key, ids)
        jobs.delete(key)
        self.assertFalse(jobs.jdir(key).exists())
        self.assertEqual(jobs.history(), [])

    @isolated
    def test_mapping_copy_and_custom_png_job(self):
        demo = profiles.profile("base")
        original = profiles.pdf_for("base").read_bytes()
        draft = profiles.draft(original)
        spec = dict(
            demo,
            name="样例副本",
            fields=[
                dict(field, source=[i, 0.1, 0.1, 0.9, 0.5])
                for i, field in enumerate(demo["fields"][:2])
            ],
        )
        first = profiles.commit(draft["id"], spec)["id"]
        self.assertFalse(profiles.pdf_for(draft["id"]).exists())
        second = profiles.commit(first, dict(spec, name="另存的版式"))["id"]
        self.assertNotEqual(first, second)
        self.assertEqual(profiles.profile(first)["name"], spec["name"])
        self.assertEqual(profiles.profile(second)["name"], "另存的版式")
        self.assertEqual(profiles.profile("base"), demo)
        self.assertEqual(profiles.pdf_for(second).read_bytes(), original)

        ids = ["0007", "0000000000000007"]
        uploads = []
        for sid in ids:
            for side in (2, 1):
                path = profiles.STORE / f"{sid}_00_{side}_{side - 1}.PNG"
                path.write_bytes(scan(side))
                uploads.append((path.name, path))
        key = jobs.start(uploads, second)["id"]
        sample = self.wait_for(key, "sample")
        self.assertCountEqual(sample["ids"], ids)
        self.assertEqual(sample["templateName"], "另存的版式")
        with self.assertRaises(ValueError):
            profiles.delete_template(second)
        jobs.action(key, "run")
        self.wait_for(key, "complete")
        self.check_export(key, ids)
        jobs.delete(key)
        for template in (first, second):
            profiles.delete_template(template)
        self.assertEqual([t["id"] for t in profiles.library()], ["base"])

    @isolated
    def test_zip_and_loose_png_pairing(self):
        ids = [str(n).zfill(n) for n in range(4, 17)]
        images = {s: scan(s) for s in (1, 2)}
        files = [(f"{sid}_{side}.png", images[side]) for sid in ids for side in (2, 1)]
        files.extend(
            [
                ("0700_正面.png", images[1]),  # missing back
                ("0800_front.png", images[1]),
                ("0800_1.png", images[1]),
                ("0800_back.png", images[2]),  # duplicate front
                ("003_1.png", images[1]),
                ("0" * 17 + "_2.png", images[2]),
            ]
        )
        for packed in (False, True):
            with self.subTest(packed=packed):
                folder = profiles.STORE / ("zip" if packed else "loose")
                out = folder / "paired"
                out.mkdir(parents=True)
                inputs = []
                if packed:
                    archive = folder / "答题卡.zip"
                    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                        for name, data in files:
                            z.writestr("练习/" + name, data)
                        z.writestr("__MACOSX/._ignored.png", b"ignored")
                    inputs.append((archive.name, archive))
                else:
                    for name, data in files:
                        path = folder / name
                        path.write_bytes(data)
                        inputs.append((name, path))
                report = jobs.intake(inputs, out)
                self.assertCountEqual(report["ids"], ids)
                self.assertEqual(report["count"], len(files))
                issues = " ".join(report["issues"])
                self.assertIn("0700", issues)
                self.assertIn("缺失", issues)
                self.assertIn("0800", issues)
                self.assertIn("重复", issues)
                expected = {f"{sid}_{s}.png": images[s] for sid in ids for s in (1, 2)}
                self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, expected)

    @isolated
    def test_unsafe_zip_does_not_publish_partial_pairs(self):
        folder = profiles.STORE / "incoming"
        out = folder / "scans"
        out.mkdir(parents=True)
        archive = folder / "input.zip"
        outside = folder / "escaped.png"
        for entry in ("../escaped.png", "..\\escaped.png", "dir/../../escaped.png", str(outside)):
            with self.subTest(entry=entry):
                with zipfile.ZipFile(archive, "w") as z:
                    z.writestr("0001_1.png", scan(1))
                    z.writestr("0001_2.png", scan(2))
                    z.writestr(entry, scan(1))
                with self.assertRaises(ValueError):
                    jobs.intake([(archive.name, archive)], out)
                self.assertEqual(list(out.iterdir()), [])
                self.assertFalse(outside.exists())


if __name__ == "__main__":
    if sys.argv[1:2] == ["--private"]:
        del sys.argv[1]
        _CHILD = True
        sys.path.insert(0, str(APP))
        with tempfile.TemporaryDirectory(prefix="moxu-tests-") as store:
            os.environ["MOXU_DATA"] = store
            import jobs
            import profiles

            try:
                unittest.main()
            finally:
                jobs.pool.shutdown(wait=True)
    else:
        unittest.main()
