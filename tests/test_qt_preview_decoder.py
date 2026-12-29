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
