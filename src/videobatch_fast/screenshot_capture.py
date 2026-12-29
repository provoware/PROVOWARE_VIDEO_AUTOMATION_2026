"""Screenshot backends: owned Qt widgets and legacy Tk/X11 windows."""
from __future__ import annotations

import ctypes as c
import os
import subprocess
import sys
import tempfile
import time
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
    """Capture a mapped Tk client, never the desktop or window-manager frame."""
    if not os.environ.get("DISPLAY", "").strip():
        raise RuntimeError("Historische Tk-Aufnahme benötigt X11/XWayland (DISPLAY).")
    if not widget.winfo_ismapped():
        raise ValueError("Tk-Fenster ist nicht sichtbar.")
    width, height = widget.winfo_width(), widget.winfo_height()
    if not (0 < width and 0 < height and width*height <= 24_000_000):
        raise ValueError("Ungültige Screenshot-Abmessungen.")
    with tempfile.TemporaryDirectory(prefix="videobatch-x11-capture-") as directory:
        candidate = Path(directory)/"capture.png"
        _run_capture_worker(widget, width, height, candidate)
        image = QImageReader(str(candidate), b"png").read()
        _validate(image, width, height)
        return _publish(image, target)


def _run_capture_worker(widget, width: int, height: int, candidate: Path) -> None:
    # Let Tk process exposures while the worker holds its own redirection.
    ready, ack = candidate.with_suffix(".ready"), candidate.with_suffix(".ack")
    deadline = time.monotonic() + 15
    with subprocess.Popen(
        [sys.executable, "-m", "videobatch_fast.screenshot_capture",
         str(widget.winfo_id()), str(width), str(height), str(candidate)],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    ) as process:
        try:
            while process.poll() is None and not ready.exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError("XComposite-Aufnahme: Zeitlimit erreicht.")
                time.sleep(0.01)
            if ready.exists() and process.poll() is None:
                widget.update_idletasks()
                widget.update()
                if not widget.winfo_ismapped():
                    raise ValueError("Tk-Fenster ist nicht mehr sichtbar.")
                ack.touch()
            _, error = process.communicate(timeout=max(0.01, deadline-time.monotonic()))
            if process.returncode:
                raise RuntimeError("XComposite-Fensteraufnahme fehlgeschlagen: " + error[-1000:])
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()


class _Visual(c.Structure):
    _fields_ = [
        ("ext_data", c.c_void_p), ("visualid", c.c_ulong), ("class_", c.c_int),
        ("red_mask", c.c_ulong), ("green_mask", c.c_ulong), ("blue_mask", c.c_ulong),
        ("bits_per_rgb", c.c_int), ("map_entries", c.c_int),
    ]


class _WindowAttributes(c.Structure):
    _fields_ = [
        ("x", c.c_int), ("y", c.c_int), ("width", c.c_int), ("height", c.c_int),
        ("border_width", c.c_int), ("depth", c.c_int), ("visual", c.POINTER(_Visual)),
        ("root", c.c_ulong), ("class_", c.c_int), ("bit_gravity", c.c_int),
        ("win_gravity", c.c_int), ("backing_store", c.c_int),
        ("backing_planes", c.c_ulong), ("backing_pixel", c.c_ulong),
        ("save_under", c.c_int), ("colormap", c.c_ulong),
        ("map_installed", c.c_int), ("map_state", c.c_int),
        ("all_event_masks", c.c_long), ("your_event_mask", c.c_long),
        ("do_not_propagate_mask", c.c_long), ("override_redirect", c.c_int),
        ("screen", c.c_void_p),
    ]


class _XImage(c.Structure):
    # XImage prefix; XDestroyImage owns all fields, including its function table.
    _fields_ = [
        ("width", c.c_int), ("height", c.c_int), ("xoffset", c.c_int),
        ("format", c.c_int), ("data", c.c_void_p), ("byte_order", c.c_int),
        ("bitmap_unit", c.c_int), ("bitmap_bit_order", c.c_int),
        ("bitmap_pad", c.c_int), ("depth", c.c_int), ("bytes_per_line", c.c_int),
        ("bits_per_pixel", c.c_int), ("red_mask", c.c_ulong),
        ("green_mask", c.c_ulong), ("blue_mask", c.c_ulong),
    ]


_ErrorHandler = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)


def _bind_x11():
    x11 = c.CDLL("libX11.so.6")
    composite = c.CDLL("libXcomposite.so.1")
    display, xid, integer = c.c_void_p, c.c_ulong, c.c_int
    int_pointer = c.POINTER(integer)
    signatures = (
        (x11, "XOpenDisplay", [c.c_char_p], display),
        (x11, "XCloseDisplay", [display], integer),
        (x11, "XSetErrorHandler", [_ErrorHandler], _ErrorHandler),
        (x11, "XSync", [display, integer], integer),
        (x11, "XGetWindowAttributes", [display, xid, c.POINTER(_WindowAttributes)], integer),
        (x11, "XGetImage", [display, xid, integer, integer, c.c_uint, c.c_uint,
                           xid, integer], c.POINTER(_XImage)),
        (x11, "XDestroyImage", [c.POINTER(_XImage)], integer),
        (x11, "XFreePixmap", [display, xid], integer),
        (composite, "XCompositeQueryExtension", [display, int_pointer, int_pointer], integer),
        (composite, "XCompositeQueryVersion", [display, int_pointer, int_pointer], integer),
        (composite, "XCompositeRedirectWindow", [display, xid, integer], None),
        (composite, "XCompositeUnredirectWindow", [display, xid, integer], None),
        (composite, "XCompositeNameWindowPixmap", [display, xid], xid),
    )
    for library, name, arguments, result in signatures:
        function = getattr(library, name)
        function.argtypes, function.restype = arguments, result
    return x11, composite


def _window_attributes(x11, display, window: int, width: int, height: int):
    attributes = _WindowAttributes()
    if not x11.XGetWindowAttributes(display, window, c.byref(attributes)):
        raise RuntimeError("X11-Fensterinformationen fehlen.")
    if (attributes.map_state != 2 or not attributes.visual
            or (attributes.width, attributes.height) != (width, height)
            or window == attributes.root):
        raise RuntimeError("X11-Client ist nicht sichtbar oder hat andere Abmessungen.")
    return attributes


def _pixmap_image(x11, display, pixmap: int, width: int, height: int, visual) -> QImage:
    native = x11.XGetImage(display, pixmap, 0, 0, width, height, c.c_ulong(-1).value, 2)
    if not native:
        raise RuntimeError("XComposite-Pixmap konnte nicht gelesen werden.")
    try:
        info = native.contents
        # The pixmap has no Visual; use the original client Visual's channel masks.
        masks = (visual.red_mask, visual.green_mask, visual.blue_mask)
        if (masks != (0xff0000, 0xff00, 0xff) or info.bits_per_pixel != 32
                or info.byte_order != int(sys.byteorder == "big")
                or info.depth not in (24, 32) or info.xoffset != 0
                or (info.width, info.height) != (width, height)
                or not width*4 <= info.bytes_per_line <= width*4+64 or not info.data):
            raise RuntimeError("Nicht unterstütztes XComposite-Pixelformat.")
        data = c.string_at(info.data, info.bytes_per_line*height)
        return QImage(data, width, height, info.bytes_per_line, QImage.Format.Format_RGB32).copy()
    finally:
        x11.XDestroyImage(native)


def _await_tk_repaint(candidate: Path) -> None:
    candidate.with_suffix(".ready").touch()
    deadline = time.monotonic() + 5
    while not candidate.with_suffix(".ack").exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("Tk hat die XComposite-Aufnahme nicht bestätigt.")
        time.sleep(0.01)


def _capture_composite(x11, composite, display, window: int,
                       width: int, height: int, candidate: Path, errors: list[int]) -> QImage:
    major, minor = c.c_int(), c.c_int()
    if (not composite.XCompositeQueryExtension(display, c.byref(major), c.byref(minor))
            or not composite.XCompositeQueryVersion(display, c.byref(major), c.byref(minor))
            or (major.value, minor.value) < (0, 2)):
        raise RuntimeError("XComposite 0.2 oder neuer wird benötigt.")
    attributes = _window_attributes(x11, display, window, width, height)
    redirected, pixmap = False, 0
    try:
        # Automatic mode is non-exclusive. Release only this connection's request.
        composite.XCompositeRedirectWindow(display, window, 0)
        x11.XSync(display, 0)
        if errors:
            raise RuntimeError("XComposite-Redirection fehlgeschlagen.")
        redirected = True
        _await_tk_repaint(candidate)
        _window_attributes(x11, display, window, width, height)
        named = composite.XCompositeNameWindowPixmap(display, window)
        x11.XSync(display, 0)
        if errors or not named:
            raise RuntimeError("XComposite-Backing-Pixmap ist nicht verfügbar.")
        pixmap = named
        image = _pixmap_image(x11, display, pixmap, width, height, attributes.visual.contents)
        x11.XSync(display, 0)
        if errors:
            raise RuntimeError("XComposite-Pixmap-Lesefehler.")
        return image
    finally:
        if pixmap:
            x11.XFreePixmap(display, pixmap)
        if redirected:
            composite.XCompositeUnredirectWindow(display, window, 0)
        x11.XSync(display, 0)


def _xcb_worker() -> int:
    window, width, height = map(int, sys.argv[1:4])
    if not (window > 0 and 0 < width and 0 < height and width*height <= 24_000_000):
        raise ValueError("Ungültiger X11-Client oder Screenshot-Abmessungen.")
    candidate = Path(sys.argv[4])
    x11, composite = _bind_x11()
    display = x11.XOpenDisplay(None)
    if not display:
        raise RuntimeError("X11-Verbindung nicht verfügbar.")
    errors: list[int] = []

    @_ErrorHandler
    def on_error(_display, _event):
        errors.append(1)
        return 0

    previous = x11.XSetErrorHandler(on_error)
    try:
        image = _capture_composite(x11, composite, display, window, width, height, candidate, errors)
        if errors:
            raise RuntimeError("XComposite-Ressourcenfreigabe fehlgeschlagen.")
        _validate(image, width, height)
        _publish(image, candidate)
    finally:
        x11.XCloseDisplay(display)
        x11.XSetErrorHandler(previous)
    return 0


if __name__ == "__main__":
    raise SystemExit(_xcb_worker())
