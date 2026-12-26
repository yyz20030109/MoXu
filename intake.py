"""Import scan pairs without extracting archive paths onto the filesystem."""

import ctypes as ct
import ctypes.util
import io
import os
import re
import stat
import tempfile
import unicodedata
import zipfile
import zlib
from contextlib import contextmanager
from pathlib import Path

from PIL import Image

_MAX_FILES = 1000
_MAX_FILE = 16 * 1024 * 1024
_MAX_TOTAL = 500 * 1024 * 1024
_MAX_ENTRIES = 4096  # Includes directories and hidden metadata.
_IMAGES = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}
_NAME = re.compile(
    r"(?P<sid>[0-9]{4,16})"
    r"(?:[-_ .]+00)?[-_ .]*"
    r"(?P<side>(?<![0-9])[12]|\([12]\)|正面?|反面?|背面?|前面?|第一[页面]|第二[页面]|第[12][页面]|front|back|[ab])"
    r"(?:[-_ .]+[01])?",
    re.I,
)
_FRONT = {
    "1",
    "(1)",
    "正",
    "正面",
    "前",
    "前面",
    "第一页",
    "第一面",
    "第1页",
    "第1面",
    "front",
    "a",
}


def _parts(name):
    # Never use a member name as a destination, even after validation.
    name = unicodedata.normalize("NFKC", name).replace("\\", "/")
    if (
        not name
        or len(name) > 2048
        or name.startswith("/")
        or ":" in name
        or any(ord(c) < 32 for c in name)
    ):
        raise ValueError("文件路径不安全，请移除绝对路径和特殊字符。")
    parts = [p for p in name.split("/") if p and p != "."]
    if not parts or ".." in parts:
        raise ValueError("压缩包包含不安全的相对路径。")
    return parts


def _size_ok(size, total):
    if size < 0 or size > _MAX_FILE:
        raise ValueError("压缩包内或单独上传的每个文件不得超过 16 MB。")
    if total + size > _MAX_TOTAL:
        raise ValueError("全部文件解压后合计不得超过 500 MB。")


@contextmanager
def _input(path, limit):
    path = Path(path)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("只支持普通文件，请移除符号链接或目录。")
    with os.fdopen(
        os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)), "rb"
    ) as f:
        attr = os.fstat(f.fileno())
        if not stat.S_ISREG(attr.st_mode):
            raise ValueError("只支持普通文件。")
        if attr.st_size > limit:
            raise ValueError(f"上传文件不能超过 {limit // (1024**2)} MB。")
        yield f, attr.st_size


def _zip(f):
    try:
        # Bound the directory before ZipFile allocates its member list.
        end = zipfile._EndRecData(f)
        if not end:
            raise ValueError("ZIP 文件损坏或格式不正确。")
        if (
            end[zipfile._ECD_ENTRIES_TOTAL] > _MAX_ENTRIES
            or end[zipfile._ECD_SIZE] > 8 * 1024 * 1024
        ):
            raise ValueError("压缩包中条目过多或目录过大。")
        with zipfile.ZipFile(f) as archive:
            if len(archive.infolist()) > _MAX_ENTRIES:
                raise ValueError("压缩包中条目过多。")
            for item in archive.infolist():
                name = item.orig_filename
                if not (item.flag_bits & 0x800) and not name.isascii():
                    # Legacy Chinese Windows ZIP files often use GBK.
                    try:
                        name = name.encode("cp437").decode("gb18030")
                    except UnicodeError:
                        pass
                _parts(name)
                kind = stat.S_IFMT(item.external_attr >> 16)
                if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ValueError("压缩包中不能含有符号链接或特殊文件。")
                if item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ValueError("请使用普通 ZIP 压缩方式（存储或 Deflate）。")
                if item.flag_bits & 1:
                    raise ValueError("请先解密 ZIP 文件。")
                if item.is_dir() or kind == stat.S_IFDIR:
                    if item.file_size:
                        raise ValueError("ZIP 目录条目异常。")
                    continue

                def read(item=item):
                    with archive.open(item) as member:
                        return member.read(item.file_size + 1)

                yield name, item.file_size, read
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        NotImplementedError,
        RuntimeError,
        EOFError,
        UnicodeError,
        zlib.error,
    ) as exc:
        raise ValueError("ZIP 文件损坏、已加密或压缩方式不受支持。") from exc


def _rar(f):
    """Use the system RAR/RAR5 reader, with no filesystem extraction."""
    try:
        lib = ct.CDLL(ct.util.find_library("archive") or "/usr/lib/libarchive.dylib")
        ptr, integer = ct.c_void_p, ct.c_int

        def bind(name, result, *args):
            fn = getattr(lib, "archive_" + name)
            fn.argtypes, fn.restype = args, result
            return fn

        create = bind("read_new", ptr)
        free = bind("read_free", integer, ptr)
        rar = bind("read_support_format_rar", integer, ptr)
        rar5 = bind("read_support_format_rar5", integer, ptr)
        open_fd = bind("read_open_fd", integer, ptr, integer, ct.c_size_t)
        next_entry = bind("read_next_header", integer, ptr, ct.POINTER(ptr))
        path = bind("entry_pathname_utf8", ct.c_char_p, ptr)
        filetype = bind("entry_filetype", ct.c_uint, ptr)
        hard = bind("entry_hardlink", ptr, ptr)
        sym = bind("entry_symlink", ptr, ptr)
        size = bind("entry_size", ct.c_int64, ptr)
        encrypted = bind("entry_is_encrypted", integer, ptr)
        data = bind("read_data", ct.c_ssize_t, ptr, ptr, ct.c_size_t)
    except (OSError, AttributeError) as exc:
        raise ValueError("此系统缺少 RAR 支持，请改用 ZIP 或直接上传图片。") from exc

    err = "RAR 无法读取，请检查是否损坏、加密或分卷。"
    reader = create()
    if not reader:
        raise ValueError(err)
    try:
        if rar(reader) or rar5(reader) or open_fd(reader, f.fileno(), 65536):
            raise ValueError(err)
        entry = ptr()
        buf = ct.create_string_buffer(65536)
        for i in range(_MAX_ENTRIES + 1):
            status = next_entry(reader, ct.byref(entry))
            if status == 1:  # ARCHIVE_EOF
                return
            if status != 0 or not entry or not path(entry):
                raise ValueError(err)
            if i == _MAX_ENTRIES:
                raise ValueError("压缩包中条目过多。")
            name = path(entry).decode("utf-8")
            _parts(name)
            kind = filetype(entry)
            if hard(entry) or sym(entry) or kind not in (stat.S_IFREG, stat.S_IFDIR):
                raise ValueError("压缩包中不能含有链接或特殊文件。")
            if encrypted(entry):
                raise ValueError("请先解密 RAR 文件。")
            length = size(entry)
            if kind == stat.S_IFDIR:
                if length:
                    raise ValueError("RAR 目录条目异常。")
                continue

            def read(length=length):
                contents = bytearray()
                while True:
                    n = data(reader, buf, min(len(buf), length - len(contents) + 1))
                    if n < 0 or len(contents) + n > length:
                        raise ValueError(err)
                    if not n:
                        return contents
                    contents.extend(buf.raw[:n])

            yield name, length, read
    finally:
        free(reader)


def _entries(files):
    archives = [
        (name, path) for name, path in files if Path(name).suffix.lower() in (".rar", ".zip")
    ]
    if archives:
        if len(files) != 1:
            raise ValueError("请上传一个 ZIP 或 RAR 文件，或单独选择多张扫描图。")
        name, path = archives[0]
        with _input(path, _MAX_TOTAL) as (f, _):
            yield from (_rar(f) if name.lower().endswith(".rar") else _zip(f))
    else:
        if len(files) > _MAX_FILES:
            raise ValueError("一次最多上传 1000 张扫描图。")
        for name, path in files:
            with _input(path, _MAX_FILE) as (f, length):
                yield name, length, lambda: f.read(length + 1)


def _convert(data, ext, dest, specialist=False):
    """Preserve black/white source pixels and always output PIL mode 1."""
    try:
        with Image.open(io.BytesIO(data), formats=[_IMAGES[ext]]) as im:
            w, h = im.size
            if min(w, h) < 150 or max(w, h) > 12000 or w * h > 32_000_000:
                return "图片短边须至少 150 像素、长边不超过 12000 像素，总像素最多 3200 万"
            if specialist and (abs(w - 4940) > 4940 * 0.02 or abs(h - 3514) > 3514 * 0.02):
                return f"尺寸 {w}×{h} 不符，应为约 4940×3514 的横向扫描图"
            if getattr(im, "n_frames", 1) != 1:
                return "不支持多帧图片"
            im.load()
            if im.format == "PNG":
                with Image.open(io.BytesIO(data)) as check:
                    check.verify()
            if "transparency" in im.info or "A" in im.getbands():
                rgba = im.convert("RGBA")
                gray = Image.new("L", im.size, 255)
                gray.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
                result = gray.convert("1", dither=Image.Dither.NONE)
            elif im.mode == "1":
                result = None
            elif (
                im.mode == "P" and data[24] == 1 and im.getpalette()[:6] == [0, 0, 0, 255, 255, 255]
            ):
                # Original scans are 1-bit indexed PNGs. Map indices 0/1
                # directly to black/white without thresholding or rescaling.
                result = im.point([0, 255] + [0] * 254, "1")
            else:
                result = im.convert("L").convert("1", dither=Image.Dither.NONE)
    except (
        OSError,
        ValueError,
        SyntaxError,
        EOFError,
        IndexError,
        TypeError,
        Image.DecompressionBombError,
        zlib.error,
    ):
        return "图片损坏或与扩展名不符"
    if result is None:
        dest.write_bytes(data)
    else:
        result.save(dest, "PNG", compress_level=2)
    return None


def intake(files, out, specialist=False):
    """Validate first, then publish only complete, unambiguous student pairs."""
    if not files:
        raise ValueError("请选择答题卡图片或压缩包。")
    out = Path(out)
    if out.is_symlink() or not out.is_dir():
        raise ValueError("扫描件保存目录不可用。")
    issues, seen, ids = [], {}, []
    count = total = stored = 0
    with tempfile.TemporaryDirectory(prefix=".intake-", dir=out) as work:
        work = Path(work)
        entries = _entries(files)
        try:
            for name, length, read in entries:
                parts = _parts(name)
                _size_ok(length, total)
                total += length
                data = read()
                if len(data) != length:
                    raise ValueError("文件长度异常，可能已损坏。")
                if any(p == "__MACOSX" or p.startswith(".") for p in parts):
                    continue
                filename = parts[-1]
                ext = Path(filename).suffix.lower()
                if ext not in _IMAGES:
                    issues.append(f"{filename[:80]} 格式不支持，已跳过")
                    continue
                count += 1
                if count > _MAX_FILES:
                    raise ValueError("一次最多导入 1000 张扫描图。")
                match = _NAME.fullmatch(filename[: -len(ext)].strip())
                if not match:
                    issues.append(f"{filename[:80]} 无法识别 4–16 位数字学号和面次")
                    continue
                sid = match["sid"]
                if specialist and len(sid) != 8:
                    issues.append(f"{filename[:80]} 专用模板要求 8 位学号")
                    continue
                side = 1 if match["side"].lower() in _FRONT else 2
                pair = seen.setdefault(sid, [0, 0])
                pair[side - 1] += 1
                if pair[side - 1] > 1:
                    continue
                dest = work / f"{sid}_{side}.png"
                error = _convert(data, ext, dest, specialist)
                if error:
                    issues.append(f"{sid} 第{side}面{error}")
                    continue
                stored += dest.stat().st_size
                if stored > _MAX_TOTAL:
                    raise ValueError("转换后的图片合计超过 500 MB。")
        finally:
            entries.close()

        for sid, pair in sorted(seen.items()):
            for side, n in enumerate(pair, 1):
                if n != 1:
                    issues.append(f"{sid} 第{side}面{'重复' if n else '缺失'}，已跳过该生")
            if pair == [1, 1] and all((work / f"{sid}_{k}.png").is_file() for k in (1, 2)):
                ids.append(sid)
        if not count and not issues:
            issues.append("未找到 PNG 或 JPG 扫描图")
        # A hard link is atomic and cannot follow or replace an existing symlink.
        published = []
        try:
            for sid in ids:
                for k in (1, 2):
                    name = f"{sid}_{k}.png"
                    os.link(work / name, out / name)
                    published.append(out / name)
        except OSError as exc:
            for path in published:
                path.unlink(missing_ok=True)
            raise ValueError("保存失败，请确认目录可写且没有同名文件。") from exc
    return {"ids": ids, "issues": issues, "count": count}
