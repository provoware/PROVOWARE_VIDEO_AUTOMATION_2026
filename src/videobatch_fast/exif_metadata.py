"""Bounded read-only EXIF extraction; unsupported containers return no tags."""
from pathlib import Path
import struct
import stat

MAX_METADATA_BYTES = 8 * 1024 * 1024
MAX_IFD_ENTRIES = 4096
DATE_TAGS = (36867, 36868, 306)


def _tiff_dates(data: bytes) -> dict[int, str]:
    if len(data) < 8 or data[:2] not in (b"II", b"MM"):
        return {}
    endian = "<" if data[:2] == b"II" else ">"
    def number(fmt: str, offset: int) -> int:
        return struct.unpack_from(endian + fmt, data, offset)[0]
    if number("H", 2) != 42:
        return {}
    dates: dict[int, str] = {}
    pending = [number("I", 4)]
    visited: set[int] = set()
    while pending and len(visited) < 2:
        offset = pending.pop()
        if offset < 8 or offset in visited or offset + 2 > len(data):
            continue
        visited.add(offset)
        count = number("H", offset)
        if count > MAX_IFD_ENTRIES or offset + 2 + count * 12 + 4 > len(data):
            continue
        for index in range(count):
            entry = offset + 2 + index * 12
            tag, kind, size = struct.unpack_from(endian + "HHI", data, entry)
            if tag == 34665 and kind == 4 and size == 1 and len(visited) == 1:
                pending.append(number("I", entry + 8))
            if tag not in DATE_TAGS or kind != 2 or not 1 <= size <= 64:
                continue
            start = entry + 8 if size <= 4 else number("I", entry + 8)
            if start < 8 or start + size > len(data):
                continue
            try:
                dates.setdefault(tag, data[start:start + size].decode("ascii").strip().replace("\x00", ""))
            except UnicodeDecodeError:
                continue
    return dates


def read_exif_dates(path: Path) -> dict[int, str]:
    """Read at most 8 MiB; never follow untrusted offsets outside that buffer."""
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return {}
        with path.open("rb") as stream:
            data = stream.read(MAX_METADATA_BYTES)
        if data.startswith((b"II", b"MM")):
            return _tiff_dates(data)
        if data.startswith(b"\xff\xd8"):
            pos = 2
            while pos + 4 <= len(data):
                if data[pos] != 255:
                    break
                while pos < len(data) and data[pos] == 255:
                    pos += 1
                if pos >= len(data):
                    break
                marker = data[pos]
                pos += 1
                if marker in (0xDA, 0xD9):
                    break
                if marker == 1 or 0xD0 <= marker <= 0xD7:
                    continue
                if pos + 2 > len(data):
                    break
                size = int.from_bytes(data[pos:pos + 2], "big")
                if size < 2 or pos + size > len(data):
                    break
                if marker == 0xE1 and data[pos + 2:pos + 8] == b"Exif\x00\x00":
                    return _tiff_dates(data[pos + 8:pos + size])
                pos += size
        elif data.startswith(b"\x89PNG\r\n\x1a\n"):
            pos = 8
            while pos + 12 <= len(data):
                size = int.from_bytes(data[pos:pos + 4], "big")
                end = pos + 12 + size
                if end > len(data):
                    break
                if data[pos + 4:pos + 8] == b"eXIf":
                    return _tiff_dates(data[pos + 8:end - 4])
                pos = end
        elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            pos = 12
            while pos + 8 <= len(data):
                size = int.from_bytes(data[pos + 4:pos + 8], "little")
                end = pos + 8 + size
                if end > len(data):
                    break
                if data[pos:pos + 4] == b"EXIF":
                    payload = data[pos + 8:end]
                    return _tiff_dates(payload.removeprefix(b"Exif\x00\x00"))
                pos = end + (size & 1)
    except (OSError, ValueError, struct.error):
        return {}
    return {}
