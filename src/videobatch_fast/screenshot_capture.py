"""Screenshot backends: owned Qt widgets and legacy Tk/X11 windows."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtGui import QImage, QImageReader


def _validate(image: QImage, width: int, height: int) -> None:
    if image.isNull() or (image.width(), image.height()) != (width, height):
        raise ValueError("Screenshot fehlt oder besitzt unerwartete Abmessungen.")
    # A blank or uniformly colored frame is not useful desktop evidence.
    sample = image.scaled(32, 32)
    first = sample.pixel(0, 0)
    if all(sample.pixel(x, y) == first for y in range(32) for x in range(32)):
        raise ValueError("Screenshot enthält keine sichtbare Fensterstruktur.")


def capture_qt_widget(widget, target: Path) -> Path:
    """Capture only the application's own widget, including native Wayland."""
    if not widget.isVisible():
        raise ValueError("Qt-Fenster ist nicht sichtbar.")
    pixmap = widget.grab()
    ratio = pixmap.devicePixelRatio()
    _validate(pixmap.toImage(), round(widget.width()*ratio), round(widget.height()*ratio))
    return _publish(pixmap.toImage(), target)


def _publish(image: QImage, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".png", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        if not image.save(str(temporary), "PNG"):
            raise OSError("Screenshot konnte nicht gespeichert werden.")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def capture_tk_window(widget, target: Path) -> Path:
    """Legacy X11/XWayland only; never grab an unrelated desktop."""
    if not os.environ.get("DISPLAY", "").strip():
        raise RuntimeError("Historische Tk-Aufnahme benötigt X11/XWayland (DISPLAY).")
    if not widget.winfo_ismapped():
        raise ValueError("Tk-Fenster ist nicht sichtbar.")
    width, height = widget.winfo_width(), widget.winfo_height()
    if not (0 < width and 0 < height and width*height <= 24_000_000):
        raise ValueError("Ungültige Screenshot-Abmessungen.")
    frame = int(str(widget.tk.call("wm", "frame", widget._w)), 0)
    with tempfile.TemporaryDirectory(prefix="videobatch-x11-capture-") as directory:
        candidate = Path(directory)/"capture.png"
        env = {**os.environ, "QT_QPA_PLATFORM":"xcb", "QT_SCALE_FACTOR":"1",
               "QT_SCREEN_SCALE_FACTORS":"", "QT_AUTO_SCREEN_SCALE_FACTOR":"0"}
        result = subprocess.run(
            [sys.executable, "-m", "videobatch_fast.screenshot_capture",
             str(widget.winfo_id()), str(width), str(height), str(candidate), str(frame)],
            env=env, capture_output=True, text=True, timeout=15,
        )
        if result.returncode:
            raise RuntimeError("X11-Fensteraufnahme fehlgeschlagen: " + result.stderr[-1000:])
        image = QImageReader(str(candidate), b"png").read()
        _validate(image, width, height)
        return _publish(image, target)


def _xcb_worker() -> int:
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication([sys.argv[0]])
    if app.platformName() != "xcb":
        raise RuntimeError("X11-Aufnahme benötigt Qt-xcb.")
    window, width, height = map(int, sys.argv[1:4])
    screen = app.primaryScreen()
    if not screen or window <= 0:
        raise RuntimeError("Kein gültiges X11-Fenster.")
    # XTranslateCoordinates obtains the client origin relative to the frame,
    # including decorations and reparenting by the window manager.
    import ctypes as c
    from ctypes.util import find_library

    frame = int(sys.argv[5])
    x11 = c.CDLL(find_library("X11") or "libX11.so.6")
    x11.XOpenDisplay.argtypes = [c.c_char_p]
    x11.XOpenDisplay.restype = c.c_void_p
    x11.XCloseDisplay.argtypes = [c.c_void_p]
    x11.XTranslateCoordinates.argtypes = [
        c.c_void_p, c.c_ulong, c.c_ulong, c.c_int, c.c_int,
        c.POINTER(c.c_int), c.POINTER(c.c_int), c.POINTER(c.c_ulong),
    ]
    x11.XTranslateCoordinates.restype = c.c_int
    display = x11.XOpenDisplay(None)
    if not display:
        raise RuntimeError("X11-Verbindung nicht verfügbar.")
    try:
        x, y, child = c.c_int(), c.c_int(), c.c_ulong()
        if not x11.XTranslateCoordinates(display, window, frame, 0, 0,
                                         c.byref(x), c.byref(y), c.byref(child)):
            raise RuntimeError("X11-Fensterkoordinaten nicht verfügbar.")
        image = screen.grabWindow(frame, x.value, y.value, width, height).toImage()
    finally:
        x11.XCloseDisplay(display)
    _validate(image, width, height)
    _publish(image, Path(sys.argv[4]))
    return 0


if __name__ == "__main__":
    raise SystemExit(_xcb_worker())
