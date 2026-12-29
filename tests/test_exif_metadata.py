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


@pytest.mark.parametrize("endian, marker", [("<", b"II"), (">", b"MM")])
def test_nested_exif_priority(tmp_path, monkeypatch, endian, marker):
    path = tmp_path / "nested.tiff"
    pack = lambda fmt, *values: struct.pack(endian + fmt, *values)
    data = marker + pack("HI", 42, 8)
    data += pack("H", 2)
    data += pack("HHII", 306, 2, 20, 56)
    data += pack("HHII", 34665, 4, 1, 38)
    data += pack("I", 0)
    data += pack("H", 1) + pack("HHII", 36867, 2, 20, 76) + pack("I", 0)
    data += b"2022:01:01 00:00:00\x00"
    data += b"2020:01:01 00:00:00\x00"
    path.write_bytes(data)
    assert metadata.read_exif_dates(path) == {
        306: "2022:01:01 00:00:00", 36867: "2020:01:01 00:00:00"
    }
    def forbidden(*args, **kwargs):
        pytest.fail("native metadata must not require Pillow")
    monkeypatch.setattr(Image, "open", forbidden)
    assert sequence._capture_datetime(path) == datetime(2020, 1, 1)


def test_production_compatibility_fallback(tmp_path, monkeypatch):
    path = tmp_path / "fallback.jpg"
    image = Image.new("RGB", (32, 24))
    exif = image.getexif()
    exif[306] = "2021:05:06 07:08:09"
    image.save(path, exif=exif)
    monkeypatch.setattr(sequence, "read_exif_dates", lambda _: {})
    assert sequence._capture_datetime(path) == datetime(2021, 5, 6, 7, 8, 9)


def test_production_mtime_fallback(tmp_path):
    path = tmp_path / "broken.jpg"
    path.write_bytes(b"invalid")
    os.utime(path, (1600000000, 1600000000))
    assert sequence.capture_timestamp(path) == 1600000000
    assert sequence.capture_timestamp(tmp_path / "missing.jpg") == 0.0


@pytest.mark.parametrize("worker", [
    "raise SystemExit(1)",
    "print('invalid date')",
    "print('x' * 65)",
    "import time; time.sleep(10)",
])
def test_isolated_worker_failure(tmp_path, monkeypatch, worker):
    path = tmp_path / "source.jpg"
    path.write_bytes(b"invalid")
    monkeypatch.setattr(sequence, "_PILLOW_WORKER", worker)
    assert sequence._isolated_capture_datetime(path) is None


def test_isolated_worker_resource_limits(tmp_path, monkeypatch):
    path = tmp_path / "source.jpg"
    path.write_bytes(b"invalid")
    prefix = sequence._PILLOW_WORKER.split("from PIL import Image")[0]
    worker = prefix + """
assert resource.getrlimit(resource.RLIMIT_AS) == (256 * 1024**2, 256 * 1024**2)
assert resource.getrlimit(resource.RLIMIT_CPU) == (2, 3)
assert resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
print("2021-05-06T07:08:09")
"""
    monkeypatch.setattr(sequence, "_PILLOW_WORKER", worker)
    assert sequence._isolated_capture_datetime(path) == datetime(2021, 5, 6, 7, 8, 9)


def test_isolated_worker_memory_exhaustion(tmp_path, monkeypatch):
    path = tmp_path / "source.jpg"
    path.write_bytes(b"invalid")
    prefix = sequence._PILLOW_WORKER.split("from PIL import Image")[0]
    monkeypatch.setattr(sequence, "_PILLOW_WORKER", prefix + "\nbytearray(512 * 1024**2)\n")
    assert sequence._isolated_capture_datetime(path) is None


def test_isolated_worker_cpu_exhaustion(tmp_path, monkeypatch):
    path = tmp_path / "source.jpg"
    path.write_bytes(b"invalid")
    prefix = sequence._PILLOW_WORKER.split("from PIL import Image")[0]
    monkeypatch.setattr(sequence, "_PILLOW_WORKER", prefix + "\nwhile True: pass\n")
    assert sequence._isolated_capture_datetime(path) is None


def test_worker_output_flood_reaped(tmp_path, monkeypatch):
    import time
    path = tmp_path / "source.jpg"
    path.write_bytes(b"invalid")
    pidfile = tmp_path / "worker.pid"
    worker = (
        "import os\n"
        + f"open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
        + "while True: os.write(1, b'x' * 4096)\n"
    )
    monkeypatch.setattr(sequence, "_PILLOW_WORKER", worker)
    started = time.monotonic()
    assert sequence._isolated_capture_datetime(path) is None
    assert time.monotonic() - started < 5
    pid = int(pidfile.read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
