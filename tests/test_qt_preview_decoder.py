from pathlib import Path

import pytest

from videobatch_fast import preview_service as preview

pytest.importorskip("PySide6")
from PySide6.QtGui import QImage


def test_native_preview_scaling_and_alpha(tmp_path: Path) -> None:
    path = tmp_path / "image.png"
    source = QImage(320, 160, QImage.Format.Format_ARGB32)
    source.fill(0x80123456)
    assert source.save(str(path))
    image = preview.load_qt_preview_bitmap(path, max_width=128, max_height=96)
    assert (image.width(), image.height()) == (128, 64)
    assert image.hasAlphaChannel()
    assert image.pixelColor(0, 0).alpha() == 128


@pytest.mark.parametrize("damage", ["missing", "empty", "corrupt", "bytes", "pixels"])
def test_native_preview_rejects_invalid_input(tmp_path: Path, monkeypatch, damage: str) -> None:
    path = tmp_path / "image.png"
    if damage == "empty":
        path.touch()
    elif damage == "corrupt":
        path.write_bytes(b"not an image")
    elif damage in {"bytes", "pixels"}:
        source = QImage(32, 32, QImage.Format.Format_RGB32)
        source.fill(0)
        assert source.save(str(path))
        if damage == "bytes":
            monkeypatch.setattr(preview, "MAX_PREVIEW_FILE_BYTES", 1)
        else:
            monkeypatch.setattr(preview, "MAX_PREVIEW_PIXELS", 1023)
    with pytest.raises(preview.PreviewError):
        preview.load_qt_preview_bitmap(path, max_width=128, max_height=96)


@pytest.mark.parametrize("orientation, expected", [(1, (128, 64)), (3, (128, 64)), (6, (48, 96)), (8, (48, 96))])
def test_jpeg_exif_orientation(tmp_path, orientation, expected):
    from PIL import Image

    path = tmp_path / "oriented.jpg"
    source = Image.new("RGB", (320, 160), "red")
    exif = source.getexif()
    exif[274] = orientation
    source.save(path, exif=exif)
    image = preview.load_qt_preview_bitmap(path, max_width=128, max_height=96)
    assert (image.width(), image.height()) == expected


def test_thumbnail_cache_and_fallback(tmp_path, monkeypatch):
    from videobatch_fast import qt_thumbnail_cache as cache

    source = tmp_path / "source.jpg"
    source.write_bytes(b"invalid")
    fallback = tmp_path / "fallback.png"
    image = QImage(288, 192, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(fallback))
    target = tmp_path / "cached.png"
    monkeypatch.setattr(cache, "thumbnail_path", lambda _: target)
    calls = []
    def build(path, width):
        calls.append((path, width))
        return fallback
    monkeypatch.setattr(cache, "build_preview", build)
    first = cache.load_thumbnail(source)
    assert (first.width(), first.height()) == (144, 96)
    assert target.is_file()
    assert not cache.load_thumbnail(source).isNull()
    assert calls == [(source, 320)]
    assert source.read_bytes() == b"invalid"


def test_decoder_isolated_peak_rss(tmp_path):
    import json
    import subprocess
    import sys

    path = tmp_path / "large.png"
    source = QImage(4000, 3000, QImage.Format.Format_RGB32)
    source.fill(0xff123456)
    assert source.save(str(path))
    del source
    code = """
import json, resource, sys
from pathlib import Path
from videobatch_fast.preview_service import load_qt_preview_bitmap
before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
image = load_qt_preview_bitmap(Path(sys.argv[1]), max_width=128, max_height=96)
after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(json.dumps({"baseline_peak_kib": before, "peak_kib": after, "width": image.width(), "height": image.height()}))
"""
    result = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, text=True, timeout=30, check=True)
    facts = json.loads(result.stdout)
    print("QT_DECODER_RSS", facts)
    assert (facts["width"], facts["height"]) == (128, 96)
    assert facts["peak_kib"] < 512 * 1024


@pytest.mark.parametrize("valid", [True, False])
def test_slideshow_thumbnail_rendering(tmp_path, monkeypatch, valid):
    import base64
    from types import SimpleNamespace
    from videobatch_fast import slideshow_editor as editor

    path = tmp_path / "source.png"
    if valid:
        source = QImage(252, 84, QImage.Format.Format_RGB32)
        source.fill(0xff123456)
        assert source.save(str(path))
    else:
        path.write_bytes(b"invalid")
    monkeypatch.setattr(editor, "PhotoImage", lambda **kwargs: kwargs)
    result = editor.ThumbnailOrderStrip._thumbnail(SimpleNamespace(canvas=None), path)
    image = QImage.fromData(base64.b64decode(result["data"]), "PNG")
    assert (image.width(), image.height()) == (126, 84)
    assert image.pixelColor(0, 0).name() == ("#09131d" if valid else "#28131f")
    if valid:
        assert image.pixelColor(63, 42).name() == "#123456"
        assert image.pixelColor(63, 5).name() == "#09131d"
    else:
        assert image.pixelColor(12, 12).name() == "#ff5c7c"


@pytest.mark.parametrize("limit", ["bytes", "pixels"])
def test_thumbnail_resource_rejection_no_ffmpeg(tmp_path, monkeypatch, limit):
    from videobatch_fast import preview_service, qt_thumbnail_cache
    path = tmp_path / "source.png"
    image = QImage(32, 32, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(path))
    monkeypatch.setattr(qt_thumbnail_cache, "thumbnail_path", lambda _: tmp_path / "cache.png")
    monkeypatch.setattr(preview_service, "MAX_PREVIEW_FILE_BYTES" if limit == "bytes" else "MAX_PREVIEW_PIXELS", 1)
    def forbidden(*args, **kwargs):
        pytest.fail("FFmpeg must not bypass resource rejection")
    monkeypatch.setattr(qt_thumbnail_cache, "build_preview", forbidden)
    assert qt_thumbnail_cache.load_thumbnail(path).isNull()
    assert not (tmp_path / "cache.png").exists()


@pytest.mark.parametrize("reject", ["unknown", "pixels", "bytes"])
def test_central_preview_rejects_before_ffmpeg(tmp_path, monkeypatch, reject):
    from types import SimpleNamespace
    from videobatch_fast import preview_service as service
    path = tmp_path / "source.png"
    path.write_bytes(b"image")
    monkeypatch.setattr(service, "probe_media", lambda _: SimpleNamespace(
        kind="image", width=None if reject == "unknown" else 10000, height=10000))
    if reject == "bytes":
        monkeypatch.setattr(service, "MAX_PREVIEW_FILE_BYTES", 1)
    def forbidden(*args, **kwargs):
        pytest.fail("FFmpeg must not start for rejected input")
    monkeypatch.setattr(service, "ffmpeg_path", forbidden)
    with pytest.raises(service.PreviewLimitError):
        service.build_preview(path)


def test_real_ffmpeg_central_preview(tmp_path, monkeypatch):
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path, ffprobe_path
    if not ffmpeg_path() or not ffprobe_path():
        pytest.skip("real FFmpeg and ffprobe required")
    path = tmp_path / "source.png"
    image = QImage(640, 480, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(path))
    original = path.read_bytes()
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    result = service.build_preview(path, width=320)
    decoded = QImage(str(result))
    assert (decoded.width(), decoded.height()) == (320, 240)
    assert decoded.pixelColor(10, 10).name() == "#123456"
    assert path.read_bytes() == original
    assert service.build_preview(path, width=320) == result


@pytest.mark.parametrize("extension,codec", [
    ("mp4", "mpeg4"), ("mkv", "mpeg4"), ("mov", "mpeg4"), ("webm", "libvpx-vp9"),
    ("mp4", "libx264"), ("mkv", "libx265"), ("mkv", "libaom-av1"), ("webm", "libvpx"),
])
def test_real_video_preview_matrix(tmp_path, monkeypatch, extension, codec):
    import subprocess
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path, ffprobe_path
    binary = ffmpeg_path()
    if not binary or not ffprobe_path():
        pytest.skip("real FFmpeg and ffprobe required")
    source = tmp_path / f"source.{extension}"
    subprocess.run([
        binary, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
        "color=c=red:s=640x480:r=10:d=2", "-c:v", codec,
        "-threads", "1", "-pix_fmt", "yuv420p", str(source),
    ], check=True, timeout=30, capture_output=True)
    original = source.read_bytes()
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    result = service.build_preview(source, width=320)
    image = QImage(str(result))
    assert (image.width(), image.height()) == (320, 240)
    color = image.pixelColor(10, 10)
    assert color.red() > 200 and color.green() < 40 and color.blue() < 40
    assert source.read_bytes() == original
    assert service.build_preview(source, width=320) == result


@pytest.mark.parametrize("payload", [b"", b"not a video", b"\x00\x00\x00\x18ftypisom"])
def test_invalid_video_no_preview(tmp_path, monkeypatch, payload):
    from videobatch_fast import preview_service as service
    source = tmp_path / "broken.mp4"
    source.write_bytes(payload)
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    with pytest.raises(service.PreviewError):
        service.build_preview(source)
    assert source.read_bytes() == payload
    assert not list(cache.glob("*.png"))
    assert not list(cache.glob("*.partial"))


def test_decoder_limit_independent_of_probe(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path
    if not ffmpeg_path():
        pytest.skip("real FFmpeg required")
    source = tmp_path / "source.png"
    image = QImage(640, 480, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(source))
    monkeypatch.setattr(service, "MAX_PREVIEW_PIXELS", 100000)
    monkeypatch.setattr(service, "probe_media", lambda _: SimpleNamespace(
        kind="image", width=64, height=64))
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    with pytest.raises(service.PreviewError):
        service.build_preview(source, width=320)
    assert not list(cache.glob("*.png"))
    assert not list(cache.glob("*.partial"))


@pytest.mark.parametrize("limit", [24000000, 100000])
def test_dynamic_h264_dimensions(tmp_path, monkeypatch, limit):
    import subprocess
    from types import SimpleNamespace
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path
    binary = ffmpeg_path()
    if not binary:
        pytest.skip("real FFmpeg required")
    parts = []
    for index, size in enumerate(("160x120", "640x480")):
        part = tmp_path / f"{index}.h264"
        subprocess.run([binary, "-v", "error", "-f", "lavfi", "-i",
                        f"color=red:s={size}:r=10:d=1", "-c:v", "libx264",
                        "-threads", "1", "-f", "h264", str(part)],
                       check=True, timeout=30, capture_output=True)
        parts.append(part.read_bytes())
    source = tmp_path / "changing.h264"
    source.write_bytes(b"".join(parts))
    # Decode the entire stream to exercise the second sequence header.
    result = service.run_bounded([binary, "-v", "error", "-xerror",
        "-threads", "1", "-max_pixels", str(limit), "-i", str(source),
        "-f", "null", "-"], timeout=30)
    assert (result.returncode == 0) == (limit == 24000000)
    assert source.read_bytes() == b"".join(parts)


def test_truncated_real_mp4(tmp_path, monkeypatch):
    import subprocess
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path, ffprobe_path
    binary = ffmpeg_path()
    if not binary or not ffprobe_path():
        pytest.skip("real FFmpeg required")
    source = tmp_path / "source.mp4"
    subprocess.run([binary, "-v", "error", "-f", "lavfi", "-i",
        "color=red:s=320x240:r=10:d=2", "-c:v", "mpeg4", str(source)],
        check=True, timeout=30, capture_output=True)
    original = source.read_bytes()
    broken = tmp_path / "truncated.mp4"
    broken.write_bytes(original[:len(original)//2])
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    assert service.build_preview(source).is_file()
    with pytest.raises(service.PreviewError):
        service.build_preview(broken)
    assert source.read_bytes() == original
    assert broken.read_bytes() == original[:len(original)//2]
    assert not list(cache.glob("*.partial"))


@pytest.mark.parametrize("damage", ["garbage", "truncated"])
def test_corrupt_cache_regeneration(tmp_path, monkeypatch, damage):
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path, ffprobe_path
    if not ffmpeg_path() or not ffprobe_path():
        pytest.skip("real FFmpeg required")
    source = tmp_path / "source.png"
    image = QImage(640, 480, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(source))
    original = source.read_bytes()
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    target = service.build_preview(source, width=320)
    valid = target.read_bytes()
    target.write_bytes(b"x"*512 if damage == "garbage" else valid[:len(valid)//2])
    assert service.build_preview(source, width=320) == target
    assert target.read_bytes() == valid
    assert source.read_bytes() == original
    assert not list(cache.glob("*.partial"))


def test_parallel_cache_regeneration(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path, ffprobe_path
    if not ffmpeg_path() or not ffprobe_path():
        pytest.skip("real FFmpeg required")
    source = tmp_path / "source.png"
    image = QImage(640, 480, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(source))
    original = source.read_bytes()
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    target = service.build_preview(source, width=320)
    target.write_bytes(b"x"*512)
    real_run = service.run_bounded
    calls = []
    def counted(*args, **kwargs):
        calls.append(1)
        return real_run(*args, **kwargs)
    monkeypatch.setattr(service, "run_bounded", counted)
    barrier = threading.Barrier(4)
    def request():
        barrier.wait(timeout=10)
        return service.build_preview(source, width=320)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(request) for _ in range(4)]
        assert all(f.result(timeout=60) == target for f in futures)
    assert len(calls) == 1
    assert not QImage(str(target)).isNull()
    assert source.read_bytes() == original
    assert not list(cache.glob("*.partial"))


def test_prune_skips_locked_preview(tmp_path):
    from videobatch_fast import preview_service as service
    target = tmp_path / ("a"*24 + ".png")
    target.write_bytes(b"x"*512)
    with service.preview_generation_lock(target):
        service.prune_preview_cache(directory=tmp_path, max_files=0)
        assert target.exists()
    service.prune_preview_cache(directory=tmp_path, max_files=0)
    assert not target.exists()


def test_preview_performance_matrix(tmp_path, monkeypatch):
    import json
    import resource
    import statistics
    import time
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path, ffprobe_path
    if not ffmpeg_path() or not ffprobe_path():
        pytest.skip("real FFmpeg required")
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    for width, height in [(640, 480), (1920, 1080), (3840, 2160)]:
        source = tmp_path / f"{width}.png"
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(0xff123456)
        assert image.save(str(source))
        del image
        samples = {"cold": [], "warm": []}
        service._validated_png.cache_clear()
        for phase in samples:
            for _ in range(3 if phase == "cold" else 10):
                if phase == "cold":
                    service.preview_cache_path(source, 320).unlink(missing_ok=True)
                start = time.perf_counter()
                cpu = time.process_time()
                children = resource.getrusage(resource.RUSAGE_CHILDREN)
                target = service.build_preview(source, width=320)
                after = resource.getrusage(resource.RUSAGE_CHILDREN)
                samples[phase].append({
                    "wall_ms": (time.perf_counter()-start)*1000,
                    "parent_cpu_ms": (time.process_time()-cpu)*1000,
                    "child_cpu_ms": ((after.ru_utime+after.ru_stime)-
                                     (children.ru_utime+children.ru_stime))*1000,
                })
                assert target.is_file()
        print("PREVIEW_PERF", json.dumps({
            "source": [width,height],
            "parent_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "children_peak_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "samples": samples,
            "median_wall_ms": {k: statistics.median(x["wall_ms"] for x in v)
                               for k,v in samples.items()},
            "validation_cache": str(service._validated_png.cache_info()),
        }))


def test_cross_process_cache_regeneration(tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    from videobatch_fast import preview_service as service
    from videobatch_fast.probe import ffmpeg_path, ffprobe_path
    if not ffmpeg_path() or not ffprobe_path():
        pytest.skip("real FFmpeg required")
    source = tmp_path / "source.png"
    image = QImage(640, 480, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(source))
    original = source.read_bytes()
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(service, "preview_cache_directory", lambda: cache)
    target = service.build_preview(source, width=320)
    target.write_bytes(b"x"*512)
    counter = tmp_path / "generations"
    worker = """
import sys, os
from pathlib import Path
from videobatch_fast import preview_service as s
source, cache, counter = map(Path, sys.argv[1:])
s.preview_cache_directory = lambda: cache
real = s.run_bounded
def counted(*a, **kw):
    with counter.open('a') as stream:
        stream.write('generation\\n')
    return real(*a, **kw)
s.run_bounded = counted
print(s.build_preview(source, width=320))
"""
    processes = []
    try:
        for _ in range(3):
            processes.append(subprocess.Popen(
                [sys.executable, "-c", worker, str(source), str(cache), str(counter)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}))
        for process in processes:
            out, err = process.communicate(timeout=60)
            assert process.returncode == 0, err
            assert out.strip() == str(target)
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
            process.communicate()
    assert counter.read_text().splitlines() == ["generation"]
    assert not QImage(str(target)).isNull()
    assert source.read_bytes() == original
    assert not list(cache.glob("*.partial"))


@pytest.mark.parametrize("replace", [False, True])
def test_validation_identity_tampering(tmp_path, replace):
    import os
    from videobatch_fast import preview_service as service
    target = tmp_path / "cached.png"
    image = QImage(320, 240, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(target))
    assert service._valid_preview_png(target)
    stat = target.stat()
    damaged = target.with_suffix(".bad") if replace else target
    damaged.write_bytes(b"x" * stat.st_size)
    os.utime(damaged, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    if replace:
        os.replace(damaged, target)
    assert target.stat().st_size == stat.st_size
    assert target.stat().st_mtime_ns == stat.st_mtime_ns
    assert not service._valid_preview_png(target)


@pytest.mark.parametrize("format", ["JPEG", "PNG"])
def test_isolated_qt_pillow_benchmark(tmp_path, format):
    import json
    import os
    import random
    import subprocess
    import sys
    from PIL import Image
    rng = random.Random(345)
    width, height = 1920, 1080
    data = bytearray(width * height * 3)
    for y in range(height):
        for x in range(width):
            i = (y*width+x)*3
            noise = rng.randrange(32)
            data[i:i+3] = bytes(((x//8+noise)%256, (y//5+noise)%256,
                                 ((x^y)//4+noise)%256))
    source = tmp_path / ("detail.jpg" if format == "JPEG" else "detail.png")
    Image.frombytes("RGB", (width,height), bytes(data)).save(source)
    worker = """
import json, resource, sys, time
from pathlib import Path
from videobatch_fast import preview_service as s
mode, source = sys.argv[1:]
if mode == 'qt':
    from PySide6.QtGui import QImageReader
    decode = s.load_qt_preview_bitmap
else:
    decode = s.load_preview_bitmap
def rss():
    with open('/proc/self/status') as stream:
        return int(next(line for line in stream if line.startswith('VmRSS:')).split()[1])
baseline = rss()
start = time.perf_counter()
cpu = time.process_time()
image = decode(Path(source), max_width=320, max_height=240)
elapsed = (time.perf_counter()-start)*1000
cpu_ms = (time.process_time()-cpu)*1000
size = [image.width(), image.height()] if mode == 'qt' else list(image.size)
print(json.dumps(dict(mode=mode, size=size, wall_ms=elapsed, cpu_ms=cpu_ms,
    baseline_rss_kib=baseline, peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    final_rss_kib=rss())))
"""
    samples = []
    for mode in ("qt", "pillow") * 3:
        result = subprocess.run([sys.executable, "-c", worker, mode, str(source)],
            capture_output=True, text=True, check=True, timeout=30,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        sample = json.loads(result.stdout)
        assert sample["size"] == [320,180]
        samples.append(sample)
    print("DECODER_COMPARISON", json.dumps({"format":format,"samples":samples}))


def test_preview_startup_without_pillow(tmp_path):
    import os
    import subprocess
    import sys
    source = tmp_path / "source.png"
    image = QImage(640, 480, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    assert image.save(str(source))
    worker = """
import sys
import importlib.abc
from pathlib import Path
class RejectPillow(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'PIL' or fullname.startswith('PIL.'):
            raise ImportError('Pillow deliberately unavailable')
sys.meta_path.insert(0, RejectPillow())
from videobatch_fast import preview_service as service
from videobatch_fast import ui_selection_preview_mixin
from videobatch_fast import slideshow_editor
from videobatch_fast import qt_thumbnail_cache
image = service.load_qt_preview_bitmap(Path(sys.argv[1]), max_width=320, max_height=240)
assert (image.width(), image.height()) == (320,240)
assert not any(k == 'PIL' or k.startswith('PIL.') for k in sys.modules)
try:
    service.load_preview_bitmap(Path(sys.argv[1]), max_width=320, max_height=240)
except ImportError:
    print('PILLOW_FREE_PREVIEW_IMPORT=PASS')
else:
    raise AssertionError('Import blocker did not work')
"""
    result = subprocess.run([sys.executable, "-c", worker, str(source)],
        capture_output=True, text=True, timeout=30,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert result.returncode == 0, result.stderr
    assert "PILLOW_FREE_PREVIEW_IMPORT=PASS" in result.stdout


@pytest.mark.parametrize("orientation", range(1, 9))
def test_exif_orientation_pixels(tmp_path, orientation):
    from PIL import Image, ImageOps
    from videobatch_fast.preview_service import load_qt_preview_bitmap
    source = tmp_path / "orientation.jpg"
    image = Image.new("RGB", (160, 96))
    for box, color in [((0,0,80,48), (240,20,20)),
                       ((80,0,160,48), (20,240,20)),
                       ((0,48,80,96), (20,20,240)),
                       ((80,48,160,96), (240,240,20))]:
        image.paste(color, box)
    exif = image.getexif()
    exif[274] = orientation
    image.save(source, exif=exif, quality=95, subsampling=0)
    original = source.read_bytes()
    with Image.open(source) as raw:
        reference = ImageOps.exif_transpose(raw).convert("RGB")
    actual = load_qt_preview_bitmap(source, max_width=320, max_height=240)
    assert (actual.width(), actual.height()) == reference.size
    for y in range(8, actual.height()-8, 8):
        for x in range(8, actual.width()-8, 8):
            color = actual.pixelColor(x,y)
            expected = reference.getpixel((x,y))
            assert max(abs(a-b) for a,b in zip(
                (color.red(),color.green(),color.blue()), expected)) <= 8
    assert source.read_bytes() == original


def test_real_tk_selection_preview(tmp_path):
    import os
    import subprocess
    import sys
    if not os.environ.get("DISPLAY"):
        pytest.skip("Tk requires an X11/XWayland display")
    source = tmp_path / "source.png"
    image = QImage(320, 180, QImage.Format.Format_RGB32)
    image.fill(0xff123456)
    for y in range(image.height()):
        for x in range(160, image.width()):
            image.setPixel(x, y, 0xffe02010)
    assert image.save(str(source))
    worker = """
import importlib.abc
import tkinter as tk
import sys
class RejectPillow(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'PIL' or fullname.startswith('PIL.'):
            raise ImportError('Pillow blocked')
sys.meta_path.insert(0, RejectPillow())
from pathlib import Path
from types import SimpleNamespace
from PySide6.QtGui import QImage
from videobatch_fast.screenshot_capture import capture_tk_window
from videobatch_fast.ui_selection_preview_mixin import UiSelectionPreviewMixin
root = tk.Tk()
try:
    root.geometry("320x180+10+10")
    view = UiSelectionPreviewMixin()
    view.root = root
    view.preview_label = tk.Label(root, borderwidth=0, highlightthickness=0)
    view.preview_label.pack(fill="both", expand=True)
    view.preview_meta = tk.StringVar(root)
    view.preview_status = tk.StringVar(root)
    view.guidance_text = tk.StringVar(root)
    view.preview_zoom = tk.IntVar(root, value=100)
    def fail(*args):
        raise AssertionError(args)
    view._show_error = fail
    path = Path(sys.argv[1])
    view._show_preview(path, path, info=SimpleNamespace(width=320,height=180))
    root.update_idletasks()
    root.update()
    assert view.preview_photo.width() == 320
    assert view.preview_photo.height() == 180
    assert view.preview_photo.get(100,80) == (18,52,86)
    assert str(view.preview_label.cget('image')) == str(view.preview_photo)
    target = path.with_name('actual-preview.png')
    capture_tk_window(root, target)
    actual = QImage(str(target))
    assert actual.pixelColor(80, 90).getRgb()[:3] == (18, 52, 86)
    assert actual.pixelColor(240, 90).getRgb()[:3] == (224, 32, 16)
    assert not any(k == 'PIL' or k.startswith('PIL.') for k in sys.modules)
finally:
    root.destroy()
"""
    result = subprocess.run([sys.executable, "-c", worker, str(source)],
                            capture_output=True, text=True, timeout=45)
    assert result.returncode == 0, result.stderr


def test_native_wayland_start_without_pillow(tmp_path):
    import json
    import os
    import subprocess
    import sys
    if not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("native Wayland session required")
    home = tmp_path / "home"
    home.mkdir()
    ready = tmp_path / "ready.json"
    clean = tmp_path / "clean"
    worker = """
import importlib.abc
import sys
class RejectPillow(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'PIL' or fullname.startswith('PIL.'):
            raise ImportError('Pillow deliberately unavailable')
sys.meta_path.insert(0, RejectPillow())
from videobatch_fast.qt_phase3 import main
code = main()
assert not any(k == 'PIL' or k.startswith('PIL.') for k in sys.modules)
raise SystemExit(code)
"""
    env = {**os.environ, "HOME":str(home), "QT_QPA_PLATFORM":"wayland",
           "XDG_CONFIG_HOME":str(home/"config"), "XDG_STATE_HOME":str(home/"state"),
           "XDG_CACHE_HOME":str(home/"cache"), "XDG_DATA_HOME":str(home/"data"),
           "VIDEOBATCH_UI_READY_FILE":str(ready),
           "VIDEOBATCH_DEBUG_CLEAN_MARKER":str(clean),
           "VIDEOBATCH_SAFE_MODE":"1", "VIDEOBATCH_TEST_AUTO_CLOSE_MS":"1000"}
    result = subprocess.run([sys.executable,"-c",worker], env=env,
                            capture_output=True,text=True,timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert ready.is_file()
    assert json.loads(ready.read_text())["existing_instance"] is False
    assert clean.is_file()
