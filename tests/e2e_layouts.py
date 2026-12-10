"""Every printable ASCII character, typed by type_secret, arrives exactly as given whatever the
keyboard set-up: one layout, AZERTY, QWERTZ, Mac variants, and two-layout set-ups with either
group active (the "fr,us" case where "!" arrived as "1"), including a switch of group mid-value. Each set-up gets its own Xvfb, so the
real desktop's layout is never touched. Throwaway Chrome, local page, no network.

  python tests/e2e_layouts.py
"""
import asyncio
import ctypes
import os
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time

from playwright.async_api import async_playwright

CHROME = os.environ.get("SAYSO_TEST_CHROME") or os.path.expanduser(
    "~/.local/share/chrome-for-testing/current/chrome-linux64/chrome")
ASCII = string.ascii_letters + string.digits + string.punctuation + " "
VALUES = [ASCII, "test!?Ab1", "!1!1&&??", "Qq^`~é€ab12"]
SETUPS = [("us", "", "", 0), ("fr", "", "", 0), ("fr", "mac", "", 0), ("de", "", "", 0),
          ("fr,us", "mac,", "lv3:alt_switch", 0), ("fr,us", "mac,", "lv3:alt_switch", 1),
          ("us,fr", ",", "", 1), ("ch", "fr", "", 0)]


def lock_group(display: str, group: int) -> None:
    x = ctypes.cdll.LoadLibrary("libX11.so.6")
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XkbLockGroup.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
    x.XSync.argtypes = x.XCloseDisplay.argtypes = [ctypes.c_void_p]
    d = x.XOpenDisplay(display.encode())
    x.XkbLockGroup(d, 0x100, group)
    x.XSync(d)
    x.XCloseDisplay(d)


async def run_setup(n: int, layout, variant, options, group) -> list[str]:
    disp = f":{90 + n}"
    xvfb = subprocess.Popen(["Xvfb", disp, "-screen", "0", "1280x800x24", "-nolisten", "tcp"],
                            stderr=subprocess.DEVNULL)
    tmp = tempfile.mkdtemp(prefix="sayso-kb-")
    fails = []
    try:
        time.sleep(1)
        subprocess.run(["setxkbmap", "-display", disp, "-layout", layout, "-variant", variant,
                        "-option", "", *(["-option", options] if options else [])], check=True)
        lock_group(disp, group)
        os.environ["DISPLAY"] = disp
        for m in [m for m in sys.modules if m.startswith("broker.desktop")]:
            del sys.modules[m]
        from broker.desktop import x11
        async with async_playwright() as p:
            ctx = await p.chromium.launch_persistent_context(
                tmp, executable_path=CHROME, headless=False, env={**os.environ, "DISPLAY": disp},
                args=["--window-position=0,0", "--window-size=1200,700", "--no-first-run"])
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            await page.set_content("<textarea id=t style='width:900px;height:300px'></textarea>")
            flips = [False] * len(VALUES) * 2 + ([True, True] if "," in layout else [])
            for v, flip in zip(VALUES * 2 + [ASCII, ASCII], flips):
                if flip:                     # the desktop switches layout while we type
                    group = 1 - group
                    threading.Timer(1.0, lock_group, (disp, group)).start()
                await page.fill("#t", "")
                await page.mouse.click(200, 100)
                await page.focus("#t")
                x11.type_secret(v)
                await page.wait_for_timeout(300)
                got = await page.input_value("#t")
                if got != v:
                    bad = [(a, b) for a, b in zip(v, got) if a != b][:5]
                    fails.append(f"{layout}/{variant}/g{group}{' flip' if flip else ''}: {len(got)}/{len(v)} chars, first diffs {bad}")
            await ctx.close()
    finally:
        xvfb.terminate()
        shutil.rmtree(tmp, ignore_errors=True)
    return fails


async def main():
    fails = []
    for n, s in enumerate(SETUPS):
        f = await run_setup(n, *s)
        print(("FAIL " if f else "ok   ") + f"{s}", *f, sep="\n  ")
        fails += f
    sys.exit(1 if fails else 0)


asyncio.run(main())
