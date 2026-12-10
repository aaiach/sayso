"""Real X11 input and screen capture. Knows nothing about Chrome or web pages.

Tools: xdotool (windows, mouse, keypad digits), XTest via keymap.py (other characters). X11 only (blocked on
Wayland). Input needs an unlocked desktop. Captures are on-screen pixels, so the window
must be visible.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass

from ..errors import BrokerError
from . import keymap

os.environ.setdefault("DISPLAY", ":0")


@dataclass(frozen=True)
class Window:
    id: str
    title: str
    x: int
    y: int
    width: int
    height: int

    @property
    def key(self) -> tuple:
        """Identity used to spot windows that appeared or changed."""
        return (self.id, self.width, self.height)


def _xdo(*args, timeout=5, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["xdotool", *args], capture_output=True, text=True,
                          timeout=timeout, input=stdin)


def screen_locked() -> bool:
    r = subprocess.run(["loginctl", "show-session", os.environ.get("XDG_SESSION_ID", "auto"),
                        "-p", "LockedHint", "--value"], capture_output=True, text=True)
    return r.stdout.strip() == "yes"


def windows(pid) -> list[Window]:
    """Visible top-level windows of a process, including override-redirect popups."""
    out = []
    for wid in _xdo("search", "--onlyvisible", "--pid", str(pid)).stdout.split():
        g = dict(l.split("=", 1) for l in _xdo("getwindowgeometry", "--shell", wid).stdout.splitlines() if "=" in l)
        try:
            w = Window(wid, _xdo("getwindowname", wid).stdout.strip(),
                       int(g["X"]), int(g["Y"]), int(g["WIDTH"]), int(g["HEIGHT"]))
        except (KeyError, ValueError):
            continue
        if w.width > 1 and w.height > 1:
            out.append(w)
    return out


def main_window(pid, title_hint: str = "") -> Window:
    """The process's titled window matching `title_hint`, else its largest titled window."""
    titled = [w for w in windows(pid) if w.title]
    match = [w for w in titled if title_hint and title_hint[:30] in w.title]
    pool = match or titled
    if not pool:
        raise BrokerError("browser window not found")
    return max(pool, key=lambda w: w.width * w.height)


def activate(win: Window) -> None:
    _xdo("windowactivate", "--sync", win.id)


def bring_to_front(win: Window) -> None:
    """Focus and raise: GNOME focuses a background process's new window without raising it."""
    _xdo("windowactivate", "--sync", win.id)
    _xdo("windowraise", win.id)


def active_pid() -> str:
    return _xdo("getactivewindow", "getwindowpid").stdout.strip()


def click(x: int, y: int) -> None:
    """Real left click at screen coordinates. (No --sync: it hangs if already there.)"""
    _xdo("mousemove", str(int(x)), str(int(y)), "sleep", "0.15", "click", "1")


def key(*names: str) -> None:
    """Real key events to whatever has keyboard focus (e.g. Down, Return, Escape, ctrl+a)."""
    _xdo("key", "--clearmodifiers", *names)


def _runs(secret: str) -> list[tuple[bool, str]]:
    """Splits a secret into runs of digits and runs of other characters: [(is_digits, run)]."""
    runs: list[tuple[bool, str]] = []
    for ch in secret:
        d = ch.isascii() and ch.isdigit()
        if runs and runs[-1][0] == d:
            runs[-1] = (d, runs[-1][1] + ch)
        else:
            runs.append((d, ch))
    return runs


def type_secret(secret: str) -> None:
    """Type a secret as real keystrokes into the focused element. Digits go through the keypad
    (KP_0..KP_9): on layouts where the top row needs Shift (French AZERTY) the top-row digit
    arrives with Shift held, which strict card fields reject; keypad digits arrive the same on
    every layout. Other characters are resolved in the active keyboard layout (keymap.py), so
    multi-layout set-ups can't swap them. Digits go to xdotool on stdin (never argv); output
    discarded unread. Every character is checked typeable before the first keystroke."""
    ok = True
    kb = keymap.Keyboard()
    try:
        kb.prepare("".join(r for d, r in _runs(secret) if not d))
        for digits, run in _runs(secret):
            if digits:
                r = _xdo("-", timeout=30, stdin="key --delay 60 " + " ".join(f"KP_{c}" for c in run) + "\n")
                ok = ok and r.returncode == 0
                del r
            else:
                kb.type(run)
    finally:
        secret = run = None
        kb.close()
    if not ok:
        raise BrokerError("typing failed")
