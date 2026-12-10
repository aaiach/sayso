"""ctypes bindings to the few Xlib / XKB / XTest calls the keyboard needs. No logic here."""
from __future__ import annotations

import ctypes
import ctypes.util
from ctypes import POINTER, byref, c_char_p, c_int, c_uint, c_ubyte, c_ulong, c_void_p

_x = ctypes.cdll.LoadLibrary(ctypes.util.find_library("X11") or "libX11.so.6")
_xt = ctypes.cdll.LoadLibrary(ctypes.util.find_library("Xtst") or "libXtst.so.6")

USE_CORE_KBD = 0x100


class State(ctypes.Structure):
    """XkbStateRec."""
    _fields_ = [("group", c_ubyte), ("locked_group", c_ubyte), ("base_group", ctypes.c_ushort),
                ("latched_group", ctypes.c_short), ("mods", c_ubyte), ("base_mods", c_ubyte),
                ("latched_mods", c_ubyte), ("locked_mods", c_ubyte), ("compat_state", c_ubyte),
                ("grab_mods", c_ubyte), ("compat_grab_mods", c_ubyte), ("lookup_mods", c_ubyte),
                ("compat_lookup_mods", c_ubyte), ("ptr_buttons", ctypes.c_ushort)]


class ModMap(ctypes.Structure):
    """XModifierKeymap."""
    _fields_ = [("max_keypermod", c_int), ("modifiermap", POINTER(c_ubyte))]


def _sig(lib, name, res, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = res, list(args)
    return f


open_display = _sig(_x, "XOpenDisplay", c_void_p, c_char_p)
close_display = _sig(_x, "XCloseDisplay", c_int, c_void_p)
sync = _sig(_x, "XSync", c_int, c_void_p, c_int)
display_keycodes = _sig(_x, "XDisplayKeycodes", c_int, c_void_p, POINTER(c_int), POINTER(c_int))
get_state = _sig(_x, "XkbGetState", c_int, c_void_p, c_uint, POINTER(State))
lookup = _sig(_x, "XkbLookupKeySym", c_int, c_void_p, c_ubyte, c_uint, POINTER(c_uint), POINTER(c_ulong))
get_modmap = _sig(_x, "XGetModifierMapping", POINTER(ModMap), c_void_p)
free_modmap = _sig(_x, "XFreeModifiermap", c_int, POINTER(ModMap))
get_mapping = _sig(_x, "XGetKeyboardMapping", POINTER(c_ulong), c_void_p, c_ubyte, c_int, POINTER(c_int))
change_mapping = _sig(_x, "XChangeKeyboardMapping", c_int, c_void_p, c_int, c_int, POINTER(c_ulong), c_int)
xfree = _sig(_x, "XFree", c_int, c_void_p)
fake_key = _sig(_xt, "XTestFakeKeyEvent", c_int, c_void_p, c_uint, c_int, c_ulong)
byref = byref
