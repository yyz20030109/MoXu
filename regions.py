"""Extract the original pixels of the identity and long-answer fields.

Coordinates use [side, left, top, right, bottom] with exclusive right/bottom.
Only the supplied images and the five generic printed question numbers are used.
"""

from collections import Counter
from itertools import combinations
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from reportlab.graphics.barcode import code128

from profiles import PRIVATE

cv2.setNumThreads(1)
with np.load(PRIVATE / "regions.npz", allow_pickle=False) as tmpl:
    refs = {q: tmpl[f"Q{q}"] for q in (2, 3, 5, 6, 7)}
blocks = {
    2: (1669, 3204, 217, 3379),
    3: (3219, 4734, 220, 2333),
    5: (170, 1653, 230, 3159),
    6: (1666, 3164, 232, 3159),
    7: (3176, 4670, 233, 3161),
}
BAR = {tuple(ord(i) - 96 for i in word.lower()): key for key, word in code128._patterns.items()}


class LocateError(ValueError):
    """A printed feature does not match the expected source sheet."""


def _barcode(ink, sx, sy, compensate=False):
    """Require a consistent Code 128C start, stop, checksum and several rows."""
    part = ink[round(455 * sy) : round(970 * sy), round(840 * sx) : round(1680 * sx)]
    sums = part.sum(axis=1)
    rows = np.flatnonzero((sums >= 90 * sx) & (sums < 360 * sx))
    votes = Counter()
    correction = np.where(np.arange(43) % 2, 1, -1) if compensate else 0
    for y in rows[::2]:
        d = np.flatnonzero(np.diff(np.r_[False, part[y] != 0, False]))
        if len(d) < 44:
            continue
        spans = d[43:] - d[:-43]
        for j in np.flatnonzero((spans > 302 * sx) & (spans < 398 * sx)):
            if j % 2:
                continue
            runs = np.diff(d[j : j + 44])
            units = np.rint(79 * (runs + correction) / runs.sum()).astype(np.int32)
            if tuple(units[:6]) != (2, 1, 1, 2, 3, 2) or tuple(units[-7:]) != (2, 3, 3, 1, 1, 1, 2):
                continue
            codes = [BAR.get(tuple(units[k : k + 6]), -1) for k in range(6, 36, 6)]
            if min(codes) < 0 or max(codes[:4]) > 99:
                continue
            if (105 + sum((k + 1) * c for k, c in enumerate(codes[:4]))) % 103 == codes[-1]:
                votes["".join(f"{c:02d}" for c in codes[:4])] += 1
                break
    # Black bars sometimes bleed by one pixel into white gaps. Retry with a
    # width correction only for the barcode, never modifying any scan pixels.
    if not compensate and sum(votes.values()) < 5:
        adjusted = _barcode(ink, sx, sy, compensate=True)
        if sum(adjusted.values()) > sum(votes.values()) and set(votes) <= set(adjusted):
            return adjusted
    return votes


def _save(out, key, array):
    # The input is one bit per pixel. Never trace, rotate, thicken or resample handwriting.
    if not array.size or not np.any(array):
        return
    Image.fromarray(255 - array.astype(np.uint8) * 255).convert("1").save(
        out / (key + ".png"), compress_level=2
    )


def spans(row):
    edges = np.flatnonzero(np.diff(np.r_[False, row, False]))
    return zip(edges[0::2], edges[1::2])


def erase_rule(a, y, xlo, xhi):
    """Remove long printed runs, keeping only original pixels of crossing strokes."""
    start = max(y - 7, 0)
    stop = min(y + 10, len(a))
    sub = a[start:stop, xlo:xhi]
    line = np.zeros_like(sub)
    for k, row in enumerate(sub):
        for i, j in spans(row):
            if j - i > 50:
                line[k, i:j] = True
    if not np.any(line):
        return
    up = np.argmax(line, axis=0)
    down = len(line) - np.argmax(line[::-1], axis=0)
    cols = np.flatnonzero(line.any(axis=0))
    ti = (up[cols] - 1).clip(0)
    bi = down[cols].clip(max=len(line) - 1)
    # Strip single-pixel fringes and keep adjoining pen strokes.
    for _ in range(2):
        for ii, sign in [(ti, -1), (bi, 1)]:
            nl = (ii + sign).clip(0, len(line) - 1)
            fringe = sub[ii, cols] & (~sub[nl, cols]) & (np.abs(ii - (y - start)) <= 5)
            line[ii[fringe], cols[fringe]] = True
            ii[fringe] = nl[fringe]
    one = np.zeros(sub.shape[1], bool)
    two = one.copy()
    one[cols] = sub[ti, cols]
    two[cols] = sub[bi, cols]
    cross = np.zeros_like(sub)
    for i, j in spans(one):
        for u, v in spans(two):
            if i - v > 7 or u - j > 7:
                continue
            for k in range(-5, 8):
                t = np.clip((k + 3) / 6, 0.0, 1.0)
                lo = round(i * (1 - t) + u * t)
                hi = round(j * (1 - t) + v * t)
                if 0 <= y - start + k < len(line):
                    cross[y - start + k, lo:hi] = 1
    sub[line & ~cross] = 0


def _identity(a, sx, sy, out, boxes, warnings):
    X = lambda v: round(v * sx)
    Y = lambda v: round(v * sy)
    cx = int(a[Y(620) : Y(1170), X(100) : X(300)].sum(axis=0).argmax()) + X(100)

    def rule(y0, y1):
        s = a[y0:y1, X(402) : X(736)].sum(axis=1)
        if not s.size or s.max() < X(230):
            raise LocateError("无法识别身份信息栏")
        return int(s.argmax()) + y0

    y = rule(Y(816), Y(915))
    c = rule(y + Y(248), y + Y(292))
    # This printed form contains no college field. Do not guess it from the class.
    boxes["College"] = [0, cx + X(146), c - Y(114), cx + X(1310), c + Y(24)]
    for key, base, top, below, stop in [("Name", y, 134, 60, 642), ("Class", c, 128, 23, 1310)]:
        start = 135 if key == "Class" else 145
        xl, xr = cx + X(start), cx + X(stop)
        bottom = None
        if key == "Class":
            # A tail may cross the lower edge of the identification panel.
            lo = base + Y(20)
            band = a[lo : base + Y(44), xl:xr].sum(axis=1)
            if band.size and band.max() > X(560):
                bottom = lo + int(band.argmax())
                if a[base + Y(19) : base + Y(23), xl:xr].sum() > 6:
                    below = round((bottom - base) / sy) + 10
                else:
                    below = min(below, round((bottom - base) / sy) - 5)
                    bottom = None
        yt, yb = base - Y(top), base + Y(below)
        boxes[key] = [0, xl, yt, xr, yb]
        # Reject descenders from the preceding ID or examination-room field
        # only when they are connected to the previous ruled line.
        probe = a[yt - Y(25) : yb, xl:xr].astype("uint8")
        _, conn, props, _ = cv2.connectedComponentsWithStats(probe, connectivity=8)
        prior = (props[:, 1] <= Y(25 if key == "Class" else 12)) & (
            props[:, 1] + props[:, 3] < base - yt - Y(30)
        )
        prior[0] = False
        sub = (probe.astype(bool) & ~prior[conn])[Y(25) :]
        line = base - yt
        erase_rule(sub, line, X(155 - start), X(590 - start))
        if bottom is not None:
            erase_rule(sub, bottom - yt, 0, sub.shape[1])
        if key == "Class":
            # A skewed student-number underline may extend into this crop.
            for row in sub[: Y(3)]:
                for i, j in spans(row):
                    if j - i >= X(50):
                        row[i:j] = False
        n, labels, stats, _ = cv2.connectedComponentsWithStats(sub.astype("uint8"), connectivity=8)
        discard = np.zeros(n, bool)
        for idx in range(1, n):
            x0, y0, w, h, area = stats[idx]
            if key == "Name" and y0 > line + Y(22) and y0 + h >= len(sub) - 2:
                # Top of an ID digit in the row below.
                discard[idx] = True
            if key == "Class":
                # Two isolated printed dots just to the left of the writing.
                if x0 + w <= X(12) and h <= Y(11):
                    discard[idx] = True
                # Stray speckle far beyond the end of a short class name.
                if x0 >= X(460) and area < 120 and h < Y(18) and w < X(18):
                    neighbours = stats[1:]
                    dx = x0 - neighbours[:, 0] - neighbours[:, 2]
                    if not np.any((dx < X(130)) & (dx > -X(35)) & (neighbours[:, 4] >= 120)):
                        discard[idx] = True
            # Disconnected scan noise and a trace of a neighbouring printed line.
            if area <= 9 or (area < 65 and ((h < 3 and abs(y0 - line) <= 6) or y0 < 3)):
                discard[idx] = True
            if key == "Class" and (
                (y0 < 3 and (h < Y(5) or (x0 > X(469) and h < Y(28))))
                or (y0 >= line + Y(21) and h <= Y(4))
            ):
                discard[idx] = True
        sub[discard[labels]] = False
        if sub.sum() < 100:
            if key == "Name":
                warnings[key] = "未找到姓名，请核对原卷"
            elif sub.sum() > 30:
                warnings[key] = "班级栏有少量笔迹，请核对"
            continue
        x, z, w, h = cv2.boundingRect(sub.astype("uint8"))
        if x < 3 or z < 3 or x + w >= sub.shape[1] - 3 or z + h >= sub.shape[0] - 3:
            warnings[key] = "笔迹贴近信息栏边缘"
        elif w > X(390 if key == "Name" else 580):
            warnings[key] = "请核对较长的手写内容"
        _save(out, key, sub[z : z + h, x : x + w])


def vstart(ink, s, sx, sy):
    # All full-height rules are present between y=280 and 420, above the registration box.
    xs = np.flatnonzero(ink[round(280 * sy) : round(422 * sy)].sum(axis=0) > 118 * sy)
    groups = [g for g in np.split(xs, np.flatnonzero(np.diff(xs) > 1) + 1) if 2 <= len(g) <= 10]
    regions = (
        [(1630, 1715, 1), (3170, 3250, 2), (4699, 4780, 1)]
        if s == 0
        else [(100, 227, 1), (1600, 1720, 2), (3110, 3240, 2), (4610, 4730, 1)]
    )
    edges = []
    for lo, hi, n in regions:
        hits = [g for g in groups if lo * sx < g[0] < hi * sx]
        if len(hits) > n:
            if n == 1:
                hits = [max(hits, key=len)]
            else:
                hits = max(
                    combinations(hits, 2),
                    key=lambda pair: (
                        len(pair[0])
                        + len(pair[1])
                        - abs(pair[1].mean() - pair[0].mean() - (13 if s else 15))
                    ),
                )
        if len(hits) != n:
            raise LocateError("无法定位竖向边界")
        edges.extend(round(g.mean()) for g in hits)
    return edges


def trace(ink, start, stop, coord, vert, inside, q):
    # Track the printed rule as a curve. A local estimate of the edge is used, never a resampling of the page.
    a = ink if vert else ink.T
    mid = coord
    left = coord - 65
    slab = np.ascontiguousarray(a[start:stop, left : coord + 66])
    n = len(slab)
    if not vert:
        v = slab[100:-100].sum(axis=0)
        mid = int(np.argmax(v) + left)
        if v.max() <= 0.35 * (n - 200):
            raise LocateError("未找到横向边线")
    centers = []
    for dy in range(34, n - 20, 57):
        if not vert and q == 3 and inside == -1 and (dy < 64 or dy > n - 64):
            continue
        lo = round(mid) - left - 5
        z = slab[dy - 27 : dy + 28, lo : lo + 11].sum(axis=0)
        inds = np.flatnonzero(z > 36)
        if len(inds) < 2 or len(inds) > 7 or np.diff(inds).max() > 1:
            continue
        candidate = inds.mean() + lo + left
        if abs(candidate - mid) <= 3.5 or len(centers) < 2:
            mid = candidate
            centers.append((dy, mid))
    if len(centers) <= 0.50 * n / 57:
        raise LocateError("边线倾斜或中断")
    y, x = np.array(centers).T
    approx = np.interp(np.arange(n), y, x)
    row = np.arange(n)[:, None]
    ix = np.rint(approx).astype(np.int32)[:, None] + np.arange(-5, 6)
    data = slab[row, ix - left].astype(np.float32)
    profile = cv2.blur(slab.astype("float32"), (1, 41))[row, ix - left]
    core = (profile > 0.52) & (np.abs(ix - approx[:, None]) <= 3.7)
    refined = (core * ix).sum(axis=1) / np.maximum(core.sum(axis=1), 1)
    mid = np.where((np.abs(refined - approx) < 1.25) & (core.sum(axis=1) >= 2), refined, approx)
    dist = (ix - mid[:, None]) * inside
    mask = (dist >= -0.6) & (dist <= 3.25) & (data > 0)
    last = np.max(np.where(mask, dist, 0), axis=1)
    cut = np.rint(mid + inside * np.maximum(last, 1.0)).astype("int32")
    return cut


def clip_header(mat, q, sx, sy):
    ref = refs[q]
    if (sx, sy) != (1.0, 1.0):
        ref = cv2.resize(ref, None, fx=sx, fy=sy, interpolation=cv2.INTER_NEAREST)

    typ = mat[36:126, 11:121]
    score = cv2.matchTemplate(typ, ref, cv2.TM_CCORR_NORMED)
    _, maxval, _, (px, py) = cv2.minMaxLoc(score)
    if maxval < 0.65:
        raise LocateError("未识别印刷题号")
    xx, yy = 11 + px, 36 + py
    mask = np.zeros_like(mat[:160, :144])
    mask[yy : yy + ref.shape[0], xx : xx + ref.shape[1]] = ref
    patch = mat[:160, :144]
    margin = cv2.dilate(mask, np.ones((7, 7), np.uint8))
    # Retain non-printed strokes, even when close to the printed number.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(patch, 8)
    ov = np.bincount(labels[margin > 0], minlength=n)
    drop = (ov / stats[:, 4]) > 0.91
    drop[0] = False
    leftover = int((patch * margin * (~drop[labels])).sum())
    patch[drop[labels]] = 0
    # Where a response meets a printed glyph, mask only connected print pixels
    # at its actual position. Avoid erasing nearby, disconnected pen strokes.
    overlap = np.bincount(labels[mask > 0], minlength=n)
    mixed = (overlap > 12) & (~drop)
    mixed[0] = False
    patch[mixed[labels] & (cv2.dilate(mask, np.ones((3, 3), np.uint8)) > 0)] = 0
    return round(maxval, 4), leftover, xx, yy


def bounds(mat):
    # Determine the bbox from non-isolated ink. Original pixels within it remain untouched.
    small = cv2.resize(
        mat.astype("float32"), (mat.shape[1] // 5, mat.shape[0] // 5), interpolation=cv2.INTER_AREA
    )
    wt = cv2.boxFilter(small, -1, (9, 9), normalize=False, borderType=cv2.BORDER_CONSTANT)
    near = cv2.dilate((wt > 1.25).astype("uint8"), np.ones((13, 13), np.uint8))
    mask = cv2.resize(near, (mat.shape[1], mat.shape[0]), interpolation=cv2.INTER_NEAREST)
    x, y, w, h = cv2.boundingRect(mask * mat)
    if w == 0:
        return (0, 0, 0, 0)
    return x, y, x + w, y + h


def _question(ink, q, xl, xr, sx, sy, out, boxes, warnings):
    key = f"Q{q}"
    yt, yb = (round(t * sy) for t in blocks[q][2:])
    top = trace(ink, xl - 26, xr + 31, yt, False, 1, q)
    bottom = trace(ink, xl - 26, xr + 31, yb, False, -1, q)
    x0 = xl - 26
    y0 = int(min(top)) - 6
    y1 = int(max(bottom)) + 7
    left = trace(ink, y0, y1, xl, True, 1, q)
    right = trace(ink, y0, y1, xr, True, -1, q)
    # Allow scans with somewhat more skew by clipping the horizontal rule at both ends.
    dx = max(x0 - int(left.min()) + 2, int(right.max()) - xr - 28, 0)
    if dx > 0:
        x0 -= dx
        top = np.pad(top, dx, mode="edge")
        bottom = np.pad(bottom, dx, mode="edge")
    xx, yy = np.arange(x0, x0 + len(top)), np.arange(y0, y1)
    mat = ink[y0:y1, x0 : x0 + len(top)].copy()
    mat[xx[None, :] <= left[:, None]] = 0
    mat[xx[None, :] >= right[:, None]] = 0
    mat[yy[:, None] <= top[None, :]] = 0
    mat[yy[:, None] >= bottom[None, :]] = 0
    xmin = int(left[36]) - 2
    ymin = int(top[xmin - x0 + 100]) - 2
    boxes[key] = [
        int(q > 4),
        int(left.min()) + 1,
        int(top.min()) + 1,
        int(right.max()),
        int(bottom.max()),
    ]
    aux = mat[ymin - y0 : ymin - y0 + 160, xmin - x0 : xmin - x0 + 144]
    confidence, leftover, _, _ = clip_header(aux, q, sx, sy)

    # Check around all four borders. Search for continuations of strokes within
    # the unprinted right margin, or the narrow gap between printed columns.
    rows = np.arange(len(yy))[:, None]
    cols = np.arange(len(xx))[:, None]
    offsets = np.arange(1, 6)
    l = mat[rows, (left[:, None] - x0 + offsets).clip(0, len(xx) - 1)]
    r = mat[rows, (right[:, None] - x0 - offsets).clip(0, len(xx) - 1)]
    t = mat[(top[:, None] - y0 + offsets).clip(0, len(yy) - 1), cols]
    b = mat[(bottom[:, None] - y0 - offsets).clip(0, len(yy) - 1), cols]
    if confidence < 0.82 or leftover > 95:
        warnings[key] = "笔迹与印刷题号相连，请核对"
    elif any(edge[:, :2].sum() >= 6 and edge[:, 2:].sum() >= 8 for edge in (l, r, t, b)):
        warnings[key] = "笔迹靠近边框，请核对"

    if r.sum() >= 3:
        w = 116 if q in (3, 7) else 9
        band = ink[yy[:, None], right[:, None] + np.arange(w)]
        adjacent = band[:, 6:9].any(axis=1)
        links = adjacent & r[:, :3].any(axis=1)
        links[:30] = links[-30:] = False
        if links.sum() >= 2:
            warnings.setdefault(key, "笔迹超出右边框，请核对")
            rows_with_ink = (
                cv2.dilate(links.astype("uint8"), np.ones((141, 1), "uint8")).ravel() > 0
            )
            band[~rows_with_ink] = 0
            band[~links, :6] = 0
            extra = max(0, int(right.max()) + w - x0 - len(xx))
            if extra:
                mat = np.pad(mat, ((0, 0), (0, extra)))
            mat[rows, right[:, None] - x0 + np.arange(w)] = band

    # The top margin ends at the printed instructions. Below a question
    # there is more space, except where Q3 meets the short-answer panel.
    # Include external components only where ink also meets the inside edge.
    for edge, inside, sign, distance in ((top, t, -1, 18), (bottom, b, 1, 29 if q == 3 else 52)):
        if inside[:, :3].sum() < 2:
            continue
        strip = ink[edge[:, None] + sign * np.arange(distance), cols + x0]
        links = inside[:, :3].any(axis=1) & strip[:, 6:10].any(axis=1)
        links[:66] = links[-66:] = False
        if links.sum() < 2:
            continue
        warnings.setdefault(key, "笔迹超出答题框，请核对")
        # Keep only ink connected to those crossing points, excluding the
        # printed line itself outside the crossing.
        strip[~links, :6] = 0
        n, labels, _, _ = cv2.connectedComponentsWithStats(strip, connectivity=8)
        keep = np.zeros(n, bool)
        keep[labels[links, :10]] = True
        keep[0] = False
        col, dy = np.nonzero(keep[labels])
        if not len(col):
            continue
        row = edge[col] + sign * dy - y0
        pad_before = max(0, -int(row.min()))
        pad_after = max(0, int(row.max()) + 1 - len(mat))
        if pad_before or pad_after:
            mat = np.pad(mat, ((pad_before, pad_after), (0, 0)))
            y0 -= pad_before
        mat[row + pad_before, col] = strip[col, dy]

    x, y, x2, y2 = bounds(mat)
    raw = mat[y:y2, x:x2]
    total = int(raw.sum())
    if total < 450:
        if total >= 45:
            warnings.setdefault(key, "笔迹较少，请核对原卷")
        # Exclude scattered scanner dots on otherwise empty pages.
        if total < 45:
            return
        comp = cv2.connectedComponentsWithStats(raw, connectivity=8)[2][1:]
        if not np.any((comp[:, 4] >= 75) & (comp[:, 2] >= 11) & (comp[:, 3] >= 11)):
            return
    _save(out, key, raw)


def regions(sid, front, back, out):
    """Save non-empty field crops and return JSON-ready source boxes and warnings."""
    boxes, warnings = {}, {}
    out = Path(out)
    for side, path in enumerate((front, back)):
        with Image.open(path) as im:
            ink = (np.asarray(im.convert("L")) < 128).astype("uint8")
        h, w = ink.shape
        sx, sy = w / 4942, h / 3512
        if abs(sx - 1) < 0.01:
            sx = 1.0
        if abs(sy - 1) < 0.01:
            sy = 1.0

        def box(x1, y1, x2, y2):
            return [side, round(x1 * sx), round(y1 * sy), round(x2 * sx), round(y2 * sy)]

        if side == 0:
            boxes["Name"] = box(345, 748, 837, 916)
            boxes["Class"] = box(345, 1023, 1510, 1163)
            boxes["College"] = boxes["Class"].copy()
            try:
                _identity(ink, sx, sy, out, boxes, warnings)
            except (ValueError, IndexError, cv2.error):
                warnings["Name"] = warnings["Class"] = "未定位到身份信息栏，请手动框选"
            votes = _barcode(ink, sx, sy)
            if not votes or max(votes.values()) < 5:
                warnings["学号"] = "条码识别不清，请核对学号"
            elif len(votes) != 1 or votes[str(sid)] < 5:
                warnings["学号"] = "条码与文件名不符，请核对学号"

        questions = (2, 3) if side == 0 else (5, 6, 7)
        for q in questions:
            xl, xr, yt, yb = blocks[q]
            boxes[f"Q{q}"] = box(xl, yt, xr, yb)
        try:
            edges = vstart(ink, side, sx, sy)
        except LocateError:
            for q in questions:
                warnings[f"Q{q}"] = "未定位到答题框，请手动框选"
            continue
        for i, q in enumerate(questions):
            try:
                _question(ink, q, *edges[2 * i : 2 * i + 2], sx, sy, out, boxes, warnings)
            except LocateError as exc:
                warnings[f"Q{q}"] = str(exc) + "，请手动框选"
            except (ValueError, IndexError, cv2.error):
                warnings[f"Q{q}"] = "未能提取答题区，请手动框选"
    return boxes, warnings
