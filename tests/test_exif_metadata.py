from datetime import datetime
import base64
import json
import os
import struct
import zlib
from pathlib import Path

import pytest
from image_fixtures import FIXTURES, png_chunk, tiff_exif, write_jpeg_exif, write_solid_png
from videobatch_fast import exif_metadata as metadata
from videobatch_fast import slideshow_sequence as sequence


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP", "TIFF", "AVIF"])
@pytest.mark.parametrize("tag", [306, 36867, 36868])
def test_format_parity(tmp_path, fmt, tag):
    path = tmp_path / ("image." + fmt.lower())
    oracle = json.loads((FIXTURES/"exif_reference.json").read_text())
    original = base64.b64decode(oracle["fixtures"][f"{fmt}:{tag}"])
    path.write_bytes(original)
    assert metadata.read_exif_dates(path)[tag] == "2021:05:06 07:08:09"
    assert sequence._capture_datetime(path) == datetime(2021,5,6,7,8,9)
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
    write_jpeg_exif(path,306,"2021:05:06 07:08:09")
    monkeypatch.setattr(metadata, "MAX_METADATA_BYTES", 8)
    assert metadata.read_exif_dates(path) == {}


def test_capture_order_reference(tmp_path):
    paths = []
    for name,value,mtime in [("z.jpg","2020:01:01 00:00:00",1700000000),
                            ("a.jpg","2022:01:01 00:00:00",1500000000),
                            ("b.jpg","invalid",1600000000)]:
        path = tmp_path/name
        write_jpeg_exif(path,306,value)
        os.utime(path,(mtime,mtime))
        paths.append(path)
    assert sequence.order_images(paths, sequence.ORDER_CAPTURE_DATE) == [paths[0],paths[2],paths[1]]


@pytest.mark.parametrize("endian, marker", [("<",b"II"),(">",b"MM")])
def test_nested_exif_priority(tmp_path, endian, marker):
    path = tmp_path / "nested.tiff"
    pack = lambda fmt,*values: struct.pack(endian+fmt,*values)
    data = marker + pack("HI",42,8)
    data += pack("H",2) + pack("HHII",306,2,20,56) + pack("HHII",34665,4,1,38) + pack("I",0)
    data += pack("H",1) + pack("HHII",36867,2,20,76) + pack("I",0)
    data += b"2022:01:01 00:00:00\x002020:01:01 00:00:00\x00"
    path.write_bytes(data)
    assert metadata.read_exif_dates(path) == {306:"2022:01:01 00:00:00",36867:"2020:01:01 00:00:00"}
    assert sequence._capture_datetime(path) == datetime(2020,1,1)


def test_late_png_metadata_preserves_previous_fallback(tmp_path):
    path = tmp_path/"late.png"
    write_solid_png(path,(8,8),"red")
    original = path.read_bytes()
    # eXIf after image data and beyond the old 8 MiB prefix.
    raw = original[:-12] + png_chunk(b"raNd",b"x"*(8*1024*1024)) + png_chunk(b"eXIf",tiff_exif(306,"2021:05:06 07:08:09")) + original[-12:]
    path.write_bytes(raw)
    assert sequence._capture_datetime(path) == datetime(2021,5,6,7,8,9)
    assert path.read_bytes() == raw


@pytest.mark.parametrize("kind",[b"tEXt",b"zTXt",b"iTXt"])
def test_legacy_png_raw_profile(tmp_path,kind):
    path = tmp_path/"profile.png"
    write_solid_png(path,(8,8),"red")
    old = path.read_bytes()
    tiff = b"Exif\x00\x00"+tiff_exif(306,"2021:05:06 07:08:09")
    profile = b"\nexif\n"+str(len(tiff)).encode()+b"\n"+tiff.hex().encode()+b"\n"
    key=b"Raw profile type exif\x00"
    data=key+profile if kind==b"tEXt" else key+(b"\x00" if kind==b"zTXt" else b"\x01\x00\x00\x00")+zlib.compress(profile)
    path.write_bytes(old[:-12]+png_chunk(kind,data)+old[-12:])
    assert sequence._capture_datetime(path)==datetime(2021,5,6,7,8,9)


def test_sparse_tiff_metadata_offset(tmp_path):
    path=tmp_path/"late.tiff"
    offset=16*1024*1024
    with path.open("wb") as stream:
        stream.write(b"II"+struct.pack("<HI",42,offset))
        stream.seek(offset)
        stream.write(struct.pack("<HHHIII",1,306,2,20,offset+18,0))
        stream.write(b"2021:05:06 07:08:09\x00")
    assert sequence._capture_datetime(path)==datetime(2021,5,6,7,8,9)


def test_bigtiff(tmp_path):
    path=tmp_path/"big.tiff"
    path.write_bytes(b"II"+struct.pack("<HHHQ",43,8,0,16)+struct.pack("<QHHQQQ",1,306,2,20,52,0)+b"2021:05:06 07:08:09\x00")
    assert sequence._capture_datetime(path)==datetime(2021,5,6,7,8,9)


def test_production_mtime_fallback(tmp_path):
    path=tmp_path/"broken.jpg"
    path.write_bytes(b"invalid")
    os.utime(path,(1600000000,1600000000))
    assert sequence.capture_timestamp(path)==1600000000
    assert sequence.capture_timestamp(tmp_path/"missing.jpg")==0.0


def test_deadline_and_container_limit(tmp_path,monkeypatch):
    path=tmp_path/"source.jpg"
    write_jpeg_exif(path,306,"2021:05:06 07:08:09")
    monkeypatch.setattr(metadata,"MAX_METADATA_SECONDS",0)
    assert metadata.read_exif_dates(path)=={}
    monkeypatch.setattr(metadata,"MAX_METADATA_SECONDS",2)
    monkeypatch.setattr(metadata,"MAX_CONTAINER_CHUNKS",0)
    assert metadata.read_exif_dates(path)=={}


def test_nonregular_and_truncated_metadata(tmp_path):
    fifo=tmp_path/"pipe"
    os.mkfifo(fifo)
    assert metadata.read_exif_dates(fifo)=={}
    path=tmp_path/"truncated.jpg"
    path.write_bytes(b"\xff\xd8\xff\xe1\xff\xffExif\x00\x00")
    assert metadata.read_exif_dates(path)=={}


def test_png_metadata_crc_and_inflate_budget(tmp_path,monkeypatch):
    path=tmp_path/"damaged.png"
    write_solid_png(path,(8,8),"red")
    raw=path.read_bytes()
    chunk=png_chunk(b"eXIf",tiff_exif(306,"2021:05:06 07:08:09"))
    path.write_bytes(raw[:-12]+chunk[:-1]+bytes([chunk[-1]^1])+raw[-12:])
    assert metadata.read_exif_dates(path)=={}
    profile=b"Raw profile type exif\x00\x00"+zlib.compress(b"x"*100000)
    path.write_bytes(raw[:-12]+png_chunk(b"zTXt",profile)+raw[-12:])
    monkeypatch.setattr(metadata,"MAX_METADATA_BYTES",4096)
    assert metadata.read_exif_dates(path)=={}
