"""Characters -> keystrokes in the keyboard's ACTIVE layout, for any layout set-up.

xdotool `type` may pick a key from another layout group: with "fr,us" active on fr, "!" went
out as us Shift+1 and arrived as "1". Here each character is resolved with XkbLookupKeySym in
the current group and with the locked modifiers (Caps Lock, Num Lock) as they are, trying no
modifier, then the shift-like keys this keymap really has (Shift, Level3/AltGr, Level5) and
their pairs. A character the active layout can't produce gets a spare keycode bound to it for
the duration (all groups, so the group can't matter), checked, then unbound. Before typing,
every character must resolve, or nothing is typed. In-process: the text never leaves it.
"""
from __future__ import annotations

import ctypes
import itertools
import time
from ctypes import c_int, c_uint, c_ulong

from ..errors import BrokerError
from . import xlib

SHIFTERS = {0xFFE1, 0xFFE2, 0xFE03, 0xFE11}    # Shift_L/R, ISO_Level3_Shift, ISO_Level5_Shift


def keysym(ch: str) -> int:
    cp = ord(ch)
    return cp if 0x20 <= cp <= 0x7E or 0xA0 <= cp <= 0xFF else 0x1000000 + cp


class Keyboard:
    def __init__(self):
        self.dpy = xlib.open_display(None)
        if not self.dpy:
            raise BrokerError("cannot open the X display")
        self.group, self.locked = self.state()
        lo, hi = c_int(), c_int()
        xlib.display_keycodes(self.dpy, xlib.byref(lo), xlib.byref(hi))
        self.codes = range(lo.value, hi.value + 1)
        self.scratch: list[int] = []
        self.keys = self._resolve()

    def state(self) -> tuple[int, int]:
        """(active group, locked modifiers) right now."""
        st = xlib.State()
        xlib.get_state(self.dpy, xlib.USE_CORE_KBD, xlib.byref(st))
        return st.group, st.locked_mods

    def sym(self, code: int, mods: int) -> int:
        out, s = c_uint(), c_ulong()
        state = ((self.group & 3) << 13) | ((self.locked | mods) & 0xFF)
        return s.value if xlib.lookup(self.dpy, code, state, xlib.byref(out), xlib.byref(s)) else 0

    def _shifters(self) -> list[tuple[int, int]]:
        """(mask, keycode) for each real modifier held by a shift-like key in this group."""
        mm = xlib.get_modmap(self.dpy)
        try:
            n, out = mm.contents.max_keypermod, []
            for i in (0, 3, 4, 5, 6, 7):                 # Shift, Mod1..Mod5 (never Lock/Control)
                row = [mm.contents.modifiermap[i * n + k] for k in range(n)]
                code = next((c for c in row if c and self.sym(c, 0) in SHIFTERS), None)
                if code:
                    out.append((1 << i, code))
            return out
        finally:
            xlib.free_modmap(mm)

    def _resolve(self) -> dict[int, tuple[int, tuple[int, ...]]]:
        """keysym -> (keycode, modifier keycodes to hold), fewest modifiers first."""
        shifters, keys = self._shifters(), {}
        for r in range(len(shifters) + 1):
            for combo in itertools.combinations(shifters, r):
                mask = sum(m for m, _ in combo)
                for c in self.codes:
                    s = self.sym(c, mask)
                    if s and s not in keys and s not in SHIFTERS:
                        keys[s] = (c, tuple(k for _, k in combo))
        return keys

    def prepare(self, text: str) -> None:
        """Bind spare keycodes to characters the layout lacks; fail if any still won't resolve."""
        lacking = sorted({keysym(ch) for ch in text} - set(self.keys))
        if lacking:
            width = c_int()
            m = xlib.get_mapping(self.dpy, self.codes[0], len(self.codes), xlib.byref(width))
            w = width.value
            free = [c for i, c in enumerate(self.codes) if not any(m[i * w + j] for j in range(w))]
            xlib.xfree(m)
            if len(free) < len(lacking):
                raise BrokerError("the keyboard layout can't type some characters of this value")
            for code, s in zip(free, lacking):
                arr = (c_ulong * w)(*([s] * w))
                xlib.change_mapping(self.dpy, code, w, arr, 1)
                self.scratch.append(code)
                self.keys[s] = (code, ())
            xlib.sync(self.dpy, 0)
            time.sleep(0.2)                              # let the browser see the new mapping
        if any(self.sym(self.keys[keysym(ch)][0], 0) != keysym(ch)
               for ch in set(text) if not self.keys[keysym(ch)][1]):
            raise BrokerError("the keyboard layout can't type some characters of this value")

    def type(self, text: str, delay: float = 0.06) -> None:
        """Before each character the layout state is read again: if the desktop switched group
        (or Caps Lock) meanwhile, keys are resolved afresh for the new state."""
        for ch in text:
            if self.state() != (self.group, self.locked):
                self.group, self.locked = self.state()
                self.keys = {**self._resolve(), **{self.sym(c, 0): (c, ()) for c in self.scratch}}
                self.prepare(ch)
            code, hold = self.keys[keysym(ch)]
            for k in hold:
                xlib.fake_key(self.dpy, k, 1, 0)
            xlib.fake_key(self.dpy, code, 1, 0)
            xlib.fake_key(self.dpy, code, 0, 0)
            for k in reversed(hold):
                xlib.fake_key(self.dpy, k, 0, 0)
            xlib.sync(self.dpy, 0)
            time.sleep(delay)

    def close(self) -> None:
        """Unbind spare keycodes, close the display."""
        if self.scratch:
            time.sleep(0.2)                              # last keystrokes delivered first
            for code in self.scratch:
                xlib.change_mapping(self.dpy, code, 1, (c_ulong * 1)(0), 1)
            self.scratch = []
        xlib.sync(self.dpy, 0)
        xlib.close_display(self.dpy)
        self.dpy = None
