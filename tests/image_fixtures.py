"""Small deterministic RGB/EXIF fixtures using only the standard library."""
from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
COLORS = {"red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
          "white": (255, 255, 255), "black": (0, 0, 0)}


def png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data))+kind+data+struct.pack(">I", zlib.crc32(kind+data))


def write_rgb_png(path: Path, size: tuple[int, int], pixels: bytes) -> None:
    width, height = size
    stride = width*3
    assert len(pixels) == stride*height
    rows = b"".join(b"\x00"+pixels[y*stride:(y+1)*stride] for y in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+png_chunk(b"IHDR", struct.pack(">IIBBBBB",width,height,8,2,0,0,0))
                     +png_chunk(b"IDAT",zlib.compress(rows))+png_chunk(b"IEND",b""))


def write_solid_png(path: Path, size: tuple[int, int], color: str | tuple[int, int, int] = "black") -> None:
    rgb = COLORS[color] if isinstance(color,str) else color
    write_rgb_png(path,size,bytes(rgb)*(size[0]*size[1]))


def tiff_exif(tag: int, value: str | int) -> bytes:
    if isinstance(value, int):
        entry = struct.pack("<HHIHH", tag, 3, 1, value, 0)
        suffix = b""
    else:
        suffix = value.encode("ascii")+b"\x00"
        entry = struct.pack("<HHII", tag, 2, len(suffix), 26)
    return b"II"+struct.pack("<HIH",42,8,1)+entry+b"\x00"*4+suffix


def inject_jpeg_exif(path: Path, tag: int, value: str | int) -> None:
    original = path.read_bytes()
    assert original.startswith(b"\xff\xd8")
    payload = b"Exif\x00\x00"+tiff_exif(tag,value)
    path.write_bytes(original[:2]+b"\xff\xe1"+struct.pack(">H",len(payload)+2)+payload+original[2:])


def write_jpeg_exif(path: Path, tag: int, value: str | int) -> None:
    path.write_bytes(base64.b64decode((FIXTURES/"plain_8x8_jpeg.txt").read_text()))
    inject_jpeg_exif(path,tag,value)
