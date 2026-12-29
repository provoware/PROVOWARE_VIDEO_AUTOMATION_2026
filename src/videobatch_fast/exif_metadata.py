"""Bounded, read-only EXIF dates without decoding image pixels.

Container offsets are checked against the actual file or item; large image data
is skipped by seeking, not downloaded into RAM. Unsupported metadata falls back
to filesystem time at the caller.
"""
from __future__ import annotations

import io
import os
import stat
import struct
import time
import zlib
from pathlib import Path
from typing import BinaryIO, Iterator

MAX_METADATA_BYTES = 8 * 1024 * 1024
MAX_IFD_ENTRIES = 4096
MAX_CONTAINER_CHUNKS = 4096
MAX_METADATA_SECONDS = 2.0
DATE_TAGS = (36867, 36868, 306)


class _ReadBudget:
    def __init__(self) -> None:
        self.remaining = MAX_METADATA_BYTES
        self.deadline = time.monotonic() + MAX_METADATA_SECONDS

    def consume(self, size: int) -> None:
        if size > self.remaining or time.monotonic() >= self.deadline:
            raise ValueError("EXIF-Lesebudget überschritten")
        self.remaining -= size


class _Reader:
    def __init__(self, stream: BinaryIO, size: int, budget: _ReadBudget,
                 base: int = 0) -> None:
        self.stream, self.size, self.budget, self.base = stream, size, budget, base

    def read(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0 or offset > self.size or size > self.size - offset:
            raise ValueError("EXIF-Offset liegt außerhalb des Containers")
        self.budget.consume(size)
        self.stream.seek(self.base + offset)
        data = self.stream.read(size)
        if len(data) != size:
            raise ValueError("EXIF-Daten sind abgeschnitten")
        return data

    def view(self, offset: int, size: int) -> _Reader:
        if offset < 0 or size < 0 or offset > self.size or size > self.size - offset:
            raise ValueError("EXIF-Teilcontainer liegt außerhalb der Datei")
        return _Reader(self.stream, size, self.budget, self.base + offset)


def _tiff_dates(reader: _Reader) -> dict[int, str]:
    header = reader.read(0, 8)
    if header[:2] not in (b"II", b"MM"):
        return {}
    endian = "little" if header[:2] == b"II" else "big"
    number = lambda data: int.from_bytes(data, endian)
    magic = number(header[2:4])
    if magic == 42:
        offset_size, count_size, entry_size = 4, 2, 12
        pending = [number(header[4:8])]
        header_size = 8
    elif magic == 43 and number(header[4:6]) == 8 and header[6:8] == b"\x00\x00":
        offset_size, count_size, entry_size = 8, 8, 20
        pending = [number(reader.read(8, 8))]
        header_size = 16
    else:
        return {}
    dates: dict[int, str] = {}
    visited: set[int] = set()
    while pending and len(visited) < 2:
        offset = pending.pop()
        if offset < header_size or offset in visited or offset + count_size > reader.size:
            continue
        visited.add(offset)
        count = number(reader.read(offset, count_size))
        if count > MAX_IFD_ENTRIES or count*entry_size+offset_size > reader.size-offset-count_size:
            continue
        entries = reader.read(offset+count_size, count*entry_size)
        for index in range(count):
            entry = entries[index*entry_size:(index+1)*entry_size]
            tag, kind = number(entry[:2]), number(entry[2:4])
            size = number(entry[4:4+offset_size])
            value = entry[4+offset_size:]
            if tag == 34665 and kind in (4, 13, 16, 18) and size == 1 and len(visited) == 1:
                pending.append(number(value[:4] if kind in (4, 13) else value))
            if tag not in DATE_TAGS or kind != 2 or not 1 <= size <= 64:
                continue
            if size <= offset_size:
                raw = value[:size]
            else:
                start = number(value)
                if start < header_size or size > reader.size-start:
                    continue
                raw = reader.read(start, size)
            try:
                dates.setdefault(tag, raw.decode("ascii").strip().replace("\x00", ""))
            except UnicodeDecodeError:
                continue
    return dates


def _jpeg_dates(reader: _Reader) -> dict[int, str]:
    pos = 2
    payload = bytearray()
    for _ in range(MAX_CONTAINER_CHUNKS):
        if pos+2 > reader.size or reader.read(pos, 1) != b"\xff":
            break
        pos += 1
        marker = reader.read(pos, 1)[0]
        # Fill bytes are legal, but still count toward the read/time budget.
        while marker == 255:
            pos += 1
            marker = reader.read(pos, 1)[0]
        pos += 1
        if marker in (0xDA, 0xD9, 0):
            break
        if marker == 1 or 0xD0 <= marker <= 0xD7:
            continue
        size = int.from_bytes(reader.read(pos, 2), "big")
        if size < 2 or size > reader.size-pos:
            break
        if marker == 0xE1 and size >= 8 and reader.read(pos+2, 6) == b"Exif\x00\x00":
            payload.extend(reader.read(pos+8, size-8))
        pos += size
    return _tiff_dates(_Reader(io.BytesIO(payload), len(payload), reader.budget)) if payload else {}


def _raw_png_profile(kind: bytes, payload: bytes, budget: _ReadBudget) -> bytes:
    key, separator, value = payload.partition(b"\x00")
    if separator != b"\x00" or key != b"Raw profile type exif":
        return b""
    compressed = False
    if kind == b"zTXt":
        if not value.startswith(b"\x00"):
            return b""
        compressed, value = True, value[1:]
    elif kind == b"iTXt":
        if len(value) < 2 or value[:2] not in (b"\x00\x00", b"\x01\x00"):
            return b""
        compressed = value[0] == 1
        parts = value[2:].split(b"\x00", 2)
        if len(parts) != 3:
            return b""
        value = parts[2]
    if compressed:
        decoder = zlib.decompressobj()
        value = decoder.decompress(value, budget.remaining+1)
        budget.consume(len(value))
        if not decoder.eof or decoder.unused_data:
            return b""
    return bytes.fromhex(b"".join(value.splitlines()[3:]).decode("ascii")).removeprefix(b"Exif\x00\x00")


def _png_dates(reader: _Reader) -> dict[int, str]:
    pos = 8
    for _ in range(MAX_CONTAINER_CHUNKS):
        if pos+12 > reader.size:
            break
        size, kind = struct.unpack(">I4s", reader.read(pos, 8))
        if size > reader.size-pos-12 or kind == b"IEND":
            break
        raw_profile = kind in (b"tEXt", b"zTXt", b"iTXt") and reader.read(pos+8, min(size, 22)).startswith(b"Raw profile type exif\x00")
        if kind == b"eXIf" or raw_profile:
            # Validate the metadata chunk's integrity without reading image data.
            payload = reader.read(pos+8, size)
            crc = int.from_bytes(reader.read(pos+8+size, 4), "big")
            if zlib.crc32(kind+payload) != crc:
                return {}
            if raw_profile:
                payload = _raw_png_profile(kind, payload, reader.budget)
            return _tiff_dates(_Reader(io.BytesIO(payload), len(payload), reader.budget)) if payload else {}
        pos += size+12
    return {}


def _webp_dates(reader: _Reader) -> dict[int, str]:
    end = int.from_bytes(reader.read(4, 4), "little")+8
    if not 12 <= end <= reader.size:
        return {}
    pos = 12
    for _ in range(MAX_CONTAINER_CHUNKS):
        if pos+8 > end:
            break
        kind, size = struct.unpack("<4sI", reader.read(pos, 8))
        if size+(size & 1) > end-pos-8:
            break
        if kind == b"EXIF":
            offset = 6 if size >= 6 and reader.read(pos+8, 6) == b"Exif\x00\x00" else 0
            return _tiff_dates(reader.view(pos+8+offset, size-offset))
        pos += 8+size+(size & 1)
    return {}


def _boxes(reader: _Reader, start: int = 0) -> Iterator[tuple[bytes, _Reader]]:
    pos = start
    for _ in range(MAX_CONTAINER_CHUNKS):
        if pos == reader.size:
            return
        size, kind = struct.unpack(">I4s", reader.read(pos, 8))
        header = 8
        if size == 1:
            size = int.from_bytes(reader.read(pos+8, 8), "big")
            header = 16
        elif size == 0:
            size = reader.size-pos
        if size < header or size > reader.size-pos:
            raise ValueError("Ungültiger ISO-BMFF-Container")
        yield kind, reader.view(pos+header, size-header)
        pos += size
    raise ValueError("Zu viele ISO-BMFF-Container")


def _exif_item_ids(iinf: _Reader) -> set[int]:
    version = iinf.read(0, 1)[0]
    if version not in (0, 1):
        return set()
    ids: set[int] = set()
    for kind, entry in _boxes(iinf, 6 if version == 0 else 8):
        if kind != b"infe" or entry.size < 10:
            continue
        version = entry.read(0, 1)[0]
        if version in (2, 3):
            width = 2 if version == 2 else 4
            if entry.read(4+width+2, 4) == b"Exif":
                ids.add(int.from_bytes(entry.read(4, width), "big"))
    return ids


def _item_extents(iloc: _Reader, ids: set[int]) -> list[tuple[int, int, int]]:
    version = iloc.read(0, 1)[0]
    if version not in (0, 1, 2):
        return []
    first, second = iloc.read(4, 2)
    offset_size, length_size, base_size = first >> 4, first & 15, second >> 4
    index_size = second & 15 if version else 0
    if any(size not in (0, 4, 8) for size in (offset_size, length_size, base_size, index_size)):
        return []
    pos = 6

    def number(width: int) -> int:
        nonlocal pos
        value = int.from_bytes(iloc.read(pos, width), "big")
        pos += width
        return value

    count = number(4 if version == 2 else 2)
    if count > MAX_CONTAINER_CHUNKS:
        return []
    for _ in range(count):
        item = number(4 if version == 2 else 2)
        method = number(2) & 15 if version else 0
        data_reference = number(2)
        base = number(base_size)
        count_extent = number(2)
        if count_extent > MAX_CONTAINER_CHUNKS:
            return []
        extents: list[tuple[int, int, int]] = []
        for _ in range(count_extent):
            number(index_size)
            offset, length = number(offset_size), number(length_size)
            if item in ids and method in (0, 1) and data_reference == 0 and length:
                extents.append((method, base+offset, length))
        if item in ids:
            return extents
    return []


def _heif_dates(reader: _Reader) -> dict[int, str]:
    for kind, meta in _boxes(reader):
        if kind != b"meta":
            continue
        children = dict(_boxes(meta, 4))
        if b"iinf" not in children or b"iloc" not in children:
            continue
        ids = _exif_item_ids(children[b"iinf"])
        extents = _item_extents(children[b"iloc"], ids)
        payload = bytearray()
        for method, offset, length in extents:
            source = reader if method == 0 else children.get(b"idat")
            if source is None or length > reader.budget.remaining:
                return {}
            payload.extend(source.read(offset, length))
        if len(payload) < 4:
            continue
        start = 4+int.from_bytes(payload[:4], "big")
        if start >= len(payload):
            return {}
        return _tiff_dates(_Reader(io.BytesIO(payload[start:]), len(payload)-start, reader.budget))
    return {}


def read_exif_dates(path: Path) -> dict[int, str]:
    """Read bounded metadata from JPEG, PNG, WebP, TIFF and AVIF/HEIF files."""
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return {}
        # O_NONBLOCK prevents a swapped-in FIFO from hanging image ordering.
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size < 8:
                return {}
            reader = _Reader(stream, info.st_size, _ReadBudget())
            header = reader.read(0, min(12, reader.size))
            if header.startswith((b"II", b"MM")):
                return _tiff_dates(reader)
            if header.startswith(b"\xff\xd8"):
                return _jpeg_dates(reader)
            if header.startswith(b"\x89PNG\r\n\x1a\n"):
                return _png_dates(reader)
            if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
                return _webp_dates(reader)
            if header[4:8] == b"ftyp":
                return _heif_dates(reader)
    except (OSError, ValueError, struct.error, zlib.error):
        return {}
    return {}
