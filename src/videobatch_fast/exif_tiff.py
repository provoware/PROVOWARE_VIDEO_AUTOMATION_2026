from __future__ import annotations
import time
from typing import BinaryIO


MAX_METADATA_BYTES = 8 * 1024 * 1024
MAX_IFD_ENTRIES = 4096
MAX_METADATA_SECONDS = 2.0
DATE_TAGS = (36867, 36868, 306)

class _ReadBudget:
    def __init__(self, maximum_bytes: int = MAX_METADATA_BYTES, maximum_seconds: float = MAX_METADATA_SECONDS) -> None:
        self.remaining = maximum_bytes
        self.deadline = time.monotonic() + maximum_seconds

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


def _tiff_dates(reader: _Reader, *, max_ifd_entries: int = MAX_IFD_ENTRIES, date_tags: tuple[int, ...] = DATE_TAGS) -> dict[int, str]:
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
        if count > max_ifd_entries or count*entry_size+offset_size > reader.size-offset-count_size:
            continue
        entries = reader.read(offset+count_size, count*entry_size)
        for index in range(count):
            entry = entries[index*entry_size:(index+1)*entry_size]
            tag, kind = number(entry[:2]), number(entry[2:4])
            size = number(entry[4:4+offset_size])
            value = entry[4+offset_size:]
            if tag == 34665 and kind in (4, 13, 16, 18) and size == 1 and len(visited) == 1:
                pending.append(number(value[:4] if kind in (4, 13) else value))
            if tag not in date_tags or kind != 2 or not 1 <= size <= 64:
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
