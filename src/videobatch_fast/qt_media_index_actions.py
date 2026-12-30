from __future__ import annotations
import sqlite3
import threading
import time
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog
from .media_index import MediaIndex, media_roots
from .media_index_preferences import save_exclusions
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .qt_ui import VideoBatchQtWindow


def media_index_notice(self: VideoBatchQtWindow, message: str) -> None:
    self._write_log("Mediensuche: " + message)
    status = getattr(self, "media_exclusion_status", None)
    if status is not None:
        status.setText(message)


def refresh_media_index_async(self: VideoBatchQtWindow) -> None:
    if self._media_index_stop.is_set():
        return
    if self._media_index_worker is not None and self._media_index_worker.is_alive():
        if self._media_rescan_pending:
            QTimer.singleShot(1500, self._refresh_media_index_async)
        return
    self._media_rescan_pending = False
    self._media_index_reconfigure.clear()
    index = self._media_index  # capture configuration for this worker
    def worker() -> None:
        from .media_watcher import MediaWatcher
        try:
            for result in index.refresh(cancel=self._media_index_stop):
                if result.error and not self._media_index_stop.is_set():
                    self.mediaIndexMessage.emit(
                        f"{result.root}: {result.error}. Gespeicherte Medien bleiben erhalten."
                    )
            if self._media_index_stop.is_set() or self._media_index_reconfigure.is_set():
                return
            with MediaWatcher(index.roots, index.excluded_paths) as watcher:
                last_full_scan = time.monotonic()
                while not (self._media_index_stop.is_set() or
                           self._media_index_reconfigure.is_set()):
                    affected = watcher.changed(timeout=1.0)
                    if affected:
                        # Bundle bursts (downloads often write in many chunks).
                        time.sleep(0.3)
                        affected.update(watcher.changed(timeout=0.0))
                        for root in sorted(affected):
                            if self._media_index_stop.is_set() or self._media_index_reconfigure.is_set():
                                return
                            index.refresh_root(root, cancel=self._media_index_stop)
                        if watcher.topology_changed:
                            watcher.reset()
                    now = time.monotonic()
                    interval = 300 if watcher.coverage_limited else 1800
                    if now - last_full_scan >= interval:
                        index.refresh(cancel=self._media_index_stop)
                        if watcher.coverage_limited:
                            watcher.reset()
                        last_full_scan = now
        except (OSError, ValueError, RuntimeError, sqlite3.DatabaseError) as exc:
            # Optional index failure is visible but never blocks rendering.
            if not self._media_index_stop.is_set():
                self.mediaIndexMessage.emit(
                    f"Index vorübergehend nicht verfügbar: {exc}. Videos erstellen ist weiterhin möglich."
                )
            return
    self._media_index_worker = threading.Thread(
        target=worker, name="VideoBatch-MediaIndex", daemon=True
    )
    self._media_index_worker.start()


def browse_media_exclusion(self: VideoBatchQtWindow) -> None:
    selected = QFileDialog.getExistingDirectory(
        self, "Programmierordner auslassen", str(media_roots()["downloads"])
    )
    if not selected:
        return
    existing = [line.strip() for line in self.media_exclusions.toPlainText().splitlines()
                if line.strip()]
    if selected not in existing:
        existing.append(selected)
    self.media_exclusions.setPlainText("\n".join(existing))


def save_media_exclusions(self: VideoBatchQtWindow) -> None:
    paths = self.media_exclusions.toPlainText().splitlines()
    try:
        saved = save_exclusions(paths, media_roots())
    except (ValueError, OSError) as exc:
        self.media_exclusion_status.setText(f"Nicht gespeichert: {exc}")
        return
    self._index_exclusions = frozenset(saved)
    self._media_index_reconfigure.set()
    self._media_index = MediaIndex(excluded_paths=self._index_exclusions)
    self._media_rescan_pending = True
    self.media_exclusion_status.setText(
        f"{len(saved)} Ordner ausgeschlossen. Medienliste wird aktualisiert."
    )
    QTimer.singleShot(300, self._refresh_media_index_async)
