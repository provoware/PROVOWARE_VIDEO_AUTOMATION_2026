from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QListWidget
from .qt_thumbnail_cache import load_thumbnail
from .probe import IMAGE_EXTENSIONS, VIDEO_EXTENSIONS
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .qt_media_import_dialog import MediaImportDialog


def show_visible_thumbnails(self: MediaImportDialog, *_args: object) -> None:
    if self._thumb_closing or self.audio or self.files.viewMode() != QListWidget.ViewMode.IconMode:
        return
    current = self.files.indexAt(QPoint(20, 20))
    start = max(0, current.row() - 10) if current.isValid() else max(0, self.files.currentRow())
    viewport = self.files.viewport().rect()
    scheduled = 0
    for row in range(start, min(self.files.count(), start + 120)):
        item = self.files.item(row)
        if not self.files.visualItemRect(item).intersects(viewport):
            continue
        filename = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if Path(filename).suffix.lower() not in (IMAGE_EXTENSIONS | VIDEO_EXTENSIONS):
            continue
        key = self._thumb_keys.get(filename)
        if key is None or key in self._thumb_pending or key in self._thumb_images:
            continue
        self._thumb_pending.add(key)
        generation = self._thumb_generation
        future = self._thumb_pool.submit(load_thumbnail, Path(filename))

        def on_done(fut, image_key=key, token=generation):
            try:
                picture = fut.result()
            except Exception:
                picture = QImage()
            if not self._thumb_closing:
                try:
                    self._thumbReady.emit(token, image_key, picture)
                except RuntimeError:
                    pass

        future.add_done_callback(on_done)
        scheduled += 1
        if scheduled >= 32:
            break
