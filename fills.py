"""Extract the two seven-question groups on the front of the probability form.

All coordinates are in the original scan. Only the printed references, never
the student's writing, are scaled. The PNGs contain original black pixels.
"""

import cv2 as cv
import numpy as np

from profiles import PRIVATE

# Nominal starts of the fourteen printed lines, at approximately 4940 x 3510.
# The second group starts at top right (8), followed by left then right (9–14).
_START = (
    (357, 1802),
    (1050, 1805),
    (357, 2047),
    (1049, 2050),
    (356, 2291),
    (1049, 2294),
    (355, 2535),
    (4075, 2603),
    (3376, 2848),
    (4073, 2849),
    (3396, 3091),
    (4069, 3092),
    (3397, 3336),
    (4071, 3337),
)
with np.load(PRIVATE / "fills.npz", allow_pickle=False) as _pack:
    _NUMBERS = {i: _pack[f"F{i:02d}"] for i in range(1, 15)}


def _anchors(im, sx, sy):
    points, scores, marks = {}, {}, {}
    for k, (x, y) in enumerate(_START, 1):
        mark = _NUMBERS[k]
        if (sx, sy) != (1, 1):
            mark = cv.resize(mark, None, fx=sx, fy=sy, interpolation=cv.INTER_NEAREST)
        marks[k] = mark
        left = round(x * sx) - mark.shape[1] - round(20 * sx) - 105
        top = round((y - 57) * sy) - 100
        patch = im[
            max(0, top) : top + 200 + mark.shape[0], max(0, left) : left + 210 + mark.shape[1]
        ]
        result = cv.matchTemplate(patch, mark, cv.TM_CCOEFF_NORMED)
        _, score, _, (u, v) = cv.minMaxLoc(result)
        points[k] = (
            max(0, left) + u + mark.shape[1] + round(20 * sx),
            max(0, top) + v + round(57 * sy),
        )
        scores[k] = score
    # A number can be covered by work. Predict its position from other numbers
    # in its group instead of using a stray stroke as a reference.
    for start in (1, 8):
        keys = range(start, start + 7)
        shifts = [
            (
                points[k][0] - round(_START[k - 1][0] * sx),
                points[k][1] - round(_START[k - 1][1] * sy),
            )
            for k in keys
            if scores[k] >= 0.62
        ]
        dx, dy = map(int, np.median(shifts, axis=0)) if shifts else (0, 0)
        for k in keys:
            x, y = _START[k - 1]
            x, y = round(x * sx) + dx, round(y * sy) + dy
            if scores[k] < 0.48 or (
                scores[k] < 0.70 and max(abs(points[k][0] - x), abs(points[k][1] - y)) > 30
            ):
                points[k] = x, y
                scores[k] = 0
    return points, scores, marks


def _remove_line(ink, x, y, sx):
    """Follow the printed rule, preserving overlaps and diagonal descenders."""
    strip = ink[y - 15 : y + 16, x - 8 : x + round(475 * sx) + 10]
    rows, cols = np.indices(strip.shape)
    near = cv.boxFilter(strip, cv.CV_32F, (45, 1), borderType=cv.BORDER_CONSTANT)
    signal = cv.boxFilter(near, cv.CV_32F, (45, 5), borderType=cv.BORDER_REFLECT)
    center = np.clip(np.argmax(signal - 0.023 * np.abs(rows - 15), axis=0), 10, 20)
    offset = rows - center
    rule = ((abs(offset) <= 2) & (near > 75)) | ((abs(offset) <= 4) & (near > 122))
    rule &= (cols >= 2) & (cols < strip.shape[1] - 2)
    # Seven-pixel rules can trigger a false descender near a one-row step.
    # Only infer a crossing from marks narrower than the surrounding line.
    black = (strip > 0) & (near < 230)
    above = np.any(black & (offset >= -7) & (offset <= -4), axis=0)
    below = np.any(black & (offset >= 4) & (offset <= 7), axis=0)

    # Pixels where the stroke is vertical, or changes column going through
    # the baseline. Vary the support by row for slanted intersections.
    def spread(bits, radius):
        return cv.dilate(bits.astype("uint8")[None], np.ones((1, 2 * radius + 1), np.uint8))[0] > 0

    keep = np.broadcast_to(spread(above & below, 1), strip.shape).copy()
    if below.any() and above.any():
        for level in range(-4, 5):
            band = spread(above, level + 4) & spread(below, 4 - level)
            keep[center + level, np.arange(len(center))] |= band
    strip[rule & ~keep] = 0
    return bool(np.count_nonzero(np.max(near, axis=0) > 190) < strip.shape[1] * 0.8)


def _outer_edges(im, p, sx, sy):
    """Stop just inside the printed border even for wide answers to Q10."""
    x, y = p[10]
    x1 = x + round(630 * sx)
    right = im[y - round(230 * sy) : y + 15, x1 : x + round(690 * sx)]
    line = np.flatnonzero((right < 128).sum(axis=0) > right.shape[0] * 0.44)
    if len(line):
        x1 += max(0, int(line[0]) - 2)
    x, y = p[13]
    y1 = y + round(26 * sy)
    bottom = im[y1 : y + round(58 * sy), x : x + round(1100 * sx)]
    frame = np.flatnonzero((bottom < 128).sum(axis=1) > bottom.shape[1] * 0.16)
    if len(frame):
        y1 += max(0, int(frame[0]) - 2)
    return min(x1, im.shape[1]), min(y1, im.shape[0])


def _owner(mx, my, p, group, sx, sy):
    if group == 1:
        col = int(mx > p[2][0] - 116 * sx)
        row = sum(my > p[k + col][1] + 36 * sy for k in (1, 3, 5))
        return min(1 + 2 * row + col, 7)
    if mx > p[10][0] - 140 * sx:
        return 8 + 2 * sum(my > p[k][1] + 34 * sy for k in (8, 10, 12))
    return 9 + 2 * sum(my > p[k][1] + 35 * sy for k in (9, 11))


def _gap(a, b):
    # Separation of the two component boxes, zero when they intersect.
    _, x, y, r, d, _ = a
    _, l, t, u, v, _ = b
    return max(0, x - u, l - r, y - v, t - d)


def _reassign(parts, p, sx, sy, warnings):
    """Inspect isolated fragments near row and column boundaries."""
    moved = []
    q10_below = any(
        b > p[10][1] + 28 * sy and t < p[10][1] - 65 * sy for _, _, t, _, b, _ in parts.get(10, [])
    )
    for k, group in parts.items():
        ax, ay = p[k]
        for el in group:
            _, x, y, r, d, count = el
            if count < 25:
                continue
            alt = None
            strong = False
            if k == 7 and x > p[6][0] - 35 * sx and y < p[6][1] + 120 * sy:
                # A piecewise function may fill the space to the right of Q7.
                alt = 6
                strong = any(b > p[6][1] + 15 * sy for _, _, _, _, b, _ in parts[6])
            elif k == 12 and x < ax - 25 * sx and r <= ax + 12 * sx:
                alt = 11
                strong = any(b > p[11][0] + 370 * sx for _, _, _, b, _, _ in parts[11])
            elif k == 12 and q10_below and d < ay - 124 * sy:
                alt = 10
                strong = True
            elif k == 10 and x < ax - 110 * sx and y > ay - 20 * sy:
                alt = 11
            elif k in (10, 14) and r < ax - 10 * sx:
                alt = k - 1
            elif k == 9 and (y >= ay + 4 * sy or (x > ax + 375 * sx and y > ay - 20 * sy)):
                alt = 11
                strong = any(
                    t < ay + 48 * sy and max(0, x - u, l - r) < 65 * sx
                    for _, l, t, u, _, _ in parts[11]
                )
            elif k in (1, 2, 3, 4, 5, 8, 10, 11, 12) and y > ay + 4 * sy:
                alt = k + 2
            if not alt or not parts[alt]:
                continue

            def distance(field):
                return min(
                    (_gap(el, z) for z in parts[field] if z[0] != el[0] and z[-1] >= 36),
                    default=10000,
                )

            own, other = distance(k), distance(alt)
            if (strong and other < 125 * sx) or (other < 63 * sx and other + 10 * sx < own):
                moved.append((k, alt, el))
                for n in (k, alt):
                    warnings.setdefault(n, "笔迹靠近相邻题，请核对归属")
    for k, target, el in moved:
        parts[k].remove(el)
        parts[target].append(el)


def _group(im, start, p, scores, marks, sx, sy, warnings):
    keys = range(start, start + 7)
    if start == 1:
        x0, y0 = p[1][0] - round(133 * sx), p[1][1] - round(277 * sy)
        x1, y1 = p[2][0] + round(573 * sx), p[7][1] + round(740 * sy)
    else:
        x0, y0 = p[9][0] - round(136 * sx), p[8][1] - round(269 * sy)
        x1, y1 = _outer_edges(im, p, sx, sy)
    x0, y0 = max(0, x0), max(0, y0)
    ink = 255 - im[y0:y1, x0:x1]
    ink[: round(106 * sy), : round(301 * sx)] = 0  # printed section title
    if start == 8:
        # The right frame can slope inward. Extend only Q10 to the margin.
        limit = p[8][0] + round(630 * sx) - x0
        ink[: p[8][1] + 2 - y0, limit:] = 0
        ink[p[10][1] + round(36 * sy) - y0 :, limit:] = 0
    for k in keys:
        x, y = p[k][0] - x0, p[k][1] - y0
        mark = marks[k]
        left = x - round(20 * sx) - mark.shape[1]
        top = y - round(57 * sy)
        if left < 0 or top < 0 or x < 10 or y + 15 >= ink.shape[0]:
            raise ValueError("填空题区域超出扫描范围，请检查正面方向和尺寸")
        weak = _remove_line(ink, x, y, sx)
        if scores[k] < 0.62 or weak:
            warnings[k] = "题号或横线定位不稳，请核对"
        label = ink[top : top + mark.shape[0], left : left + mark.shape[1]]
        label[cv.dilate(255 - mark, np.ones((5, 5), np.uint8)) > 0] = 0
    n, labels, stats, _ = cv.connectedComponentsWithStats(ink, connectivity=8)
    parts = {k: [] for k in keys}
    for j in range(1, n):
        x, y, w, h, count = map(int, stats[j])
        x += x0
        y += y0
        if count < 9 or (start == 8 and x > p[10][0] + 644 * sx and w <= 3):
            continue
        k = _owner(x + w * 0.5, y + h * 0.5, p, start, sx, sy)
        dx, dy = x - p[k][0], y - p[k][1]
        if (
            -11 < dy
            and dy + h < 13
            and -11 < dx
            and dx + w < 490 * sx
            and (h <= 4 or (w * h < 60 and count < 28))
        ):
            continue
        if -130 * sx < dx and dx + w < -23 * sx and -54 * sy < dy and dy + h < 8 and count < 29:
            continue
        parts[k].append((j, x, y, x + w, y + h, count))
    _reassign(parts, p, sx, sy, warnings)
    for k, group in parts.items():
        ax, ay = p[k]
        keep = []
        for el in group:
            _, x, y, r, b, count = el
            gap = min((_gap(el, z) for z in group if z[0] != el[0] and z[-1] >= 36), default=10000)
            if count < 36 and gap > 52 * sx:
                continue
            if count < 145 and gap > 130 * sx and len(group) > 1 and max(r - x, b - y) < 30 * sx:
                warnings.setdefault(k, "有孤立墨点，请核对")
                continue
            keep.append(el)
        pixels = sum(z[-1] for z in keep)
        if pixels < 64:
            warnings.setdefault(k, "未检测到作答，请确认空白")
            yield k, [0, ax, ay - round(175 * sy), ax + round(475 * sx), ay - 4], None
            continue
        l = min(z[1] for z in keep)
        t = min(z[2] for z in keep)
        r = max(z[3] for z in keep)
        b = max(z[4] for z in keep)
        lookup = np.full(n, 255, np.uint8)
        lookup[[z[0] for z in keep]] = 0
        crop = lookup[labels[t - y0 : b - y0, l - x0 : r - x0]]
        if l <= x0 + 1 or t <= y0 + 1 or r >= x0 + ink.shape[1] - 1 or b >= y0 + ink.shape[0] - 1:
            warnings.setdefault(k, "笔迹贴近外框，请检查是否裁全")
        elif (
            b > ay + 36 * sy
            or t < ay - (225 if k == 9 else 204) * sy
            or l < ax - 30 * sx
            or r > ax + 545 * sx
        ):
            warnings.setdefault(k, "笔迹超出常规范围，请核对串题或补写")
        elif pixels < 260:
            warnings.setdefault(k, "笔迹较少，请核对")
        elif b > ay + 4 * sy:
            warnings.setdefault(k, "笔迹压线，请核对")
        yield k, [0, l, t, r, b], crop


def fills(sid, front, back, out):
    """Save F01–F14 for one card, returning editable source boxes and warnings."""
    im = cv.imread(str(front), cv.IMREAD_GRAYSCALE)
    if im is None:
        raise ValueError("无法读取答题卡正面")
    h, w = im.shape
    sx, sy = w / 4940, h / 3510
    if not (0.8 <= sx <= 1.2 and 0.8 <= sy <= 1.2):
        raise ValueError("填空题扫描件尺寸异常，请检查分辨率和纸张方向")
    sx = 1 if abs(sx - 1) < 0.012 else sx
    sy = 1 if abs(sy - 1) < 0.012 else sy
    p, scores, marks = _anchors(im, sx, sy)
    boxes, warnings = {}, {}
    for start in (1, 8):
        for k, box, crop in _group(im, start, p, scores, marks, sx, sy, warnings):
            tag = f"F{k:02d}"
            boxes[tag] = box
            path = out / f"{tag}.png"
            if crop is None:
                path.unlink(missing_ok=True)
            elif not cv.imwrite(str(path), crop):
                raise OSError(f"无法保存填空题 {k}")
    return boxes, {f"F{k:02d}": msg for k, msg in sorted(warnings.items())}
