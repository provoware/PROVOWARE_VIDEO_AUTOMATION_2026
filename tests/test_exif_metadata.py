from datetime import datetime
import os
import struct

import pytest
from PIL import Image

from videobatch_fast import exif_metadata as metadata
from videobatch_fast import slideshow_sequence as sequence


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP", "TIFF"])
@pytest.mark.parametrize("tag", [306, 36867, 36868])
def test_format_parity(tmp_path, fmt, tag):
    path = tmp_path / ("image." + fmt.lower())
    image = Image.new("RGB", (32, 24))
    exif = image.getexif()
    exif[tag] = "2021:05:06 07:08:09"
    image.save(path, format=fmt, exif=exif)
    original = path.read_bytes()
    with Image.open(path) as reference:
        expected = reference.getexif().get(tag)
    assert expected == "2021:05:06 07:08:09"
    assert metadata.read_exif_dates(path)[tag] == expected
    assert path.read_bytes() == original


@pytest.mark.parametrize("endian, marker", [("<", b"II"), (">", b"MM")])
@pytest.mark.parametrize("offset", [0, 7, 0xffffffff, 1000])
def test_invalid_ifd_offset(tmp_path, endian, marker, offset):
    path = tmp_path / "bad.tiff"
    path.write_bytes(marker + struct.pack(endian + "HI", 42, offset))
    assert metadata.read_exif_dates(path) == {}


@pytest.mark.parametrize("offset", [0, 7, 0xffffffff, 1000])
def test_invalid_date_offset(tmp_path, offset):
    path = tmp_path / "bad.tiff"
    path.write_bytes(b"II" + struct.pack("<HIHHHIII", 42, 8, 1, 306, 2, 20, offset, 0))
    assert metadata.read_exif_dates(path) == {}


def test_read_budget(tmp_path, monkeypatch):
    path = tmp_path / "image.jpg"
    image = Image.new("RGB", (32, 24))
    exif = image.getexif()
    exif[306] = "2021:05:06 07:08:09"
    image.save(path, exif=exif)
    monkeypatch.setattr(metadata, "MAX_METADATA_BYTES", 8)
    assert metadata.read_exif_dates(path) == {}


def test_capture_order_reference(tmp_path):
    paths = []
    for name, value, mtime in [
        ("z.jpg", "2020:01:01 00:00:00", 1700000000),
        ("a.jpg", "2022:01:01 00:00:00", 1500000000),
        ("b.jpg", "invalid", 1600000000),
    ]:
        path = tmp_path / name
        image = Image.new("RGB", (32, 24))
        exif = image.getexif()
        exif[306] = value
        image.save(path, exif=exif)
        os.utime(path, (mtime, mtime))
        paths.append(path)
    def candidate_timestamp(path):
        tags = metadata.read_exif_dates(path)
        for tag in sequence._EXIF_DATE_TAGS:
            for fmt in sequence._EXIF_FORMATS:
                try:
                    return datetime.strptime(tags.get(tag, ""), fmt).timestamp()
                except (ValueError, OverflowError, OSError):
                    continue
        return path.stat().st_mtime
    expected = sequence.order_images(paths, sequence.ORDER_CAPTURE_DATE)
    actual = sorted(paths, key=lambda p: (candidate_timestamp(p), p.name.casefold()))
    assert actual == expected
    assert actual == [paths[0], paths[2], paths[1]]
