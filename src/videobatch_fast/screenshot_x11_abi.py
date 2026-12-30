from __future__ import annotations
import ctypes as c


_ErrorHandler = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)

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
