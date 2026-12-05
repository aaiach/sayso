"""Leak test: marker secrets ("canaries") go through every fill path of the MCP tools, the ones
the agent calls, including failures, and must never come back in what the agent or a log can
see: tool results, stdout/stderr (fd level, so child processes too), Python logging, and the
state directory apart from the vault file itself. Throwaway Chrome on https://example.com
(test DOM written into the page), throwaway file vault, fake approver. Needs an X11 display.

  python tests/e2e_leak_canary.py         (CI: under xvfb-run with a window manager)
"""
import asyncio
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

TMP = tempfile.mkdtemp(prefix="sayso-leak-")
PORT = 9557
os.environ.update(BROKER_CDP=f"http://127.0.0.1:{PORT}", BROKER_PROFILE=f"{TMP}/profile",
                  BROKER_TRUST_STORE=f"{TMP}/known_sites.json", BROKER_SECRET_BACKEND="file",
                  BROKER_STATE_DIR=TMP, BROKER_APPROVER="local")
from playwright.async_api import async_playwright  # noqa: E402

from broker import channel  # noqa: E402
from broker.cards import store  # noqa: E402
from broker.mcp_server import server  # noqa: E402

CARD = "4111222233334448"                      # Luhn-valid, matches no real test card
PASSWORD, OTP, DOC, SCAN = "cAnArY-pw-7Qx91", "90817263", "ZX77CANARY31", "sCaN-cOnTeNt-51k"
CANARIES = [CARD, CARD[:12], " ".join(CARD[i:i + 4] for i in range(0, 16, 4)), PASSWORD, OTP, DOC, SCAN]
CHROME = os.environ.get("SAYSO_TEST_CHROME") or os.path.expanduser(
    "~/.local/share/chrome-for-testing/current/chrome-linux64/chrome")
PAGE = """<title>leak</title><p>Total: 9,99 €</p>
<input id=num autocomplete=cc-number> <input id=exp autocomplete=cc-exp> <input id=cvc autocomplete=cc-csc>
<input id=pw type=password> <input id=otp autocomplete=one-time-code>
<input id=short autocomplete=one-time-code maxlength=3> <input id=full value=x> <input id=doc name=documentNumber>
<label>Upload<input id=scan type=file name=passport hidden></label>
<iframe id=same src="https://www.example.com/" width=500 height=100></iframe>
<iframe id=other src="https://example.org/" width=500 height=100></iframe>"""


class Approver:                                 # stands in for the phone / local dialog
    push_status = ""
    warnings = []                               # every warning the user would have been shown

    def approve(self, req):
        Approver.warnings += req.warnings
        return True

    def secret(self, req, what, optional=False):
        if what == "cvc":
            raise RuntimeError(f"approver crashed holding {PASSWORD}")   # must come out masked
        return {"password": PASSWORD, "one-time code": OTP, "text": DOC}[what]


channel.which = lambda: channel.LOCAL
channel.approver = lambda where, deadline: Approver()


def scan(where: str, text: str) -> None:
    for c in CANARIES:
        assert c not in text, f"canary leaked into {where}"


async def run(results: list) -> None:
    site = "example.com"
    fill = lambda secret, target: server.sayso_fill(site, secret, target, "leak test")  # noqa: E731
    store.add("Canary card", CARD, "10/29", "123", "A Tester")
    os.makedirs(f"{TMP}/upload")
    with open(f"{TMP}/upload/id-scan.png", "w") as f:                       # the file is scanned too:
        f.write(SCAN * 50)                                                   # excluded by name below
    async with async_playwright() as p:
        page = (await p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")).contexts[0].pages[0]
        await page.goto("https://example.com", wait_until="load")
        await page.set_content(PAGE)
        await page.wait_for_load_state("load")
        for f in page.frames[1:]:                          # card fields inside each iframe
            await f.set_content("<input id=pnum autocomplete=cc-number>")
        await page.wait_for_timeout(1500)                  # let the frames settle before the first fill
        calls = [                                          # coroutines, run in order below
            fill({"from": "vault"}, {"number": {"selector": "#num"}, "expiry": {"selector": "#exp"},
                                     "cvc": {"selector": "#cvc"}}),                   # whole card
            fill({"from": "vault"}, {"number": {"selector": "#num"}}),               # field not empty
            fill({"from": "vault"}, {"number": {"selector": "#nope"}}),              # no such field
            fill({"from": "user", "what": "password"}, {"selector": "#pw"}),         # typed password
            fill({"from": "user", "what": "one-time code"}, {"selector": "#otp"}),   # typed code
            fill({"from": "user", "what": "one-time code"}, {"selector": "#short"}), # cut short: kept
            fill({"from": "user", "what": "one-time code"}, {"selector": "#short"}), # retry, reused
            fill({"from": "user", "what": "password"}, {"selector": "#full"}),       # not allowed type
            fill({"from": "user", "what": "cvc"}, {"selector": "#cvc"}),             # approver crash
            fill({"from": "user", "what": "text"}, {"selector": "#doc"}),            # private text
            fill({"from": "user", "what": "text"}, None),                           # text needs a target
            fill({"from": "file", "path": f"{TMP}/upload/id-scan.png"}, {"selector": "#scan"}),  # hidden input
            fill({"from": "file", "path": f"{TMP}/upload/id-scan.png"}, {"selector": "#doc"}),   # not a file input
            fill({"from": "vault"}, {"number": {"selector": "#pnum", "frame": "www.example.com"}}),  # same-site frame
            fill({"from": "vault"}, {"number": {"selector": "#pnum", "frame": "example.org"}}),      # foreign: warned
            fill({"from": "user", "what": "password"}, {"selector": "#pnum", "frame": "example.org"}),  # never foreign
            server.sayso_check(site, {"from": "vault"}, {"number": {"selector": "#num"}}),
            server.sayso_check(site, {"from": "file", "path": f"{TMP}/upload/id-scan.png"}, {"selector": "#scan"}),
            server.sayso_status(),
        ]
        for i, c in enumerate(calls):
            if i == 6:
                await page.fill("#short", "")              # the page clears it: retry types again
            results.append(await c)
        assert await page.input_value("#num") == CARD, "the fill itself must work"
        assert await page.input_value("#pw") == PASSWORD and await page.input_value("#otp") == OTP
        assert await page.input_value("#doc") == DOC
        for host in ("https://www.example.com", "https://example.org"):
            f = next(f for f in page.frames if f.url.startswith(host))
            assert await f.input_value("#pnum") == CARD, f"card into the frame on {host}"
        foreign = [w for w in Approver.warnings if "frame from example.org" in w]
        assert len(foreign) == 1, Approver.warnings                  # warned once, then remembered
        assert not [w for w in Approver.warnings if "www.example.com" in w]     # same site: no warning
        assert await page.evaluate("async () => (await document.querySelector('#scan').files[0].text())") == SCAN * 50


def main() -> None:
    out = tempfile.TemporaryFile()                       # catch fd 1/2: child processes too
    saved = os.dup(1), os.dup(2)
    log = io.StringIO()
    logging.basicConfig(level=logging.DEBUG, stream=log, force=True)
    results = []
    os.dup2(out.fileno(), 1)
    os.dup2(out.fileno(), 2)
    try:
        asyncio.run(run(results))
    finally:
        sys.stdout.flush(), sys.stderr.flush()
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
    out.seek(0)
    statuses = [r.get("status", "status") for r in results]
    assert statuses[:16] == ["filled", "partial", "refused", "filled", "filled", "partial", "partial",
                             "refused", "error", "filled", "refused", "uploaded", "refused", "filled", "filled", "refused"], statuses
    scan("tool results", json.dumps(results))
    scan("stdout/stderr", out.read().decode(errors="replace"))
    scan("logging", log.getvalue())
    for root, _, files in os.walk(TMP):
        for f in files:
            path = os.path.join(root, f)
            if f not in ("secrets.json", "id-scan.png") and "/profile/" not in path + "/":
                scan(path, open(path, errors="replace").read())
    print(f"ok {len(results)} tool calls, {len(CANARIES)} canaries: nothing leaked")


if __name__ == "__main__":
    chrome = subprocess.Popen([CHROME, f"--user-data-dir={TMP}/profile", f"--remote-debugging-port={PORT}",
                               "--no-first-run", "--no-default-browser-check", "--window-size=1100,800",
                               *(["--no-sandbox"] if os.environ.get("CI") else []), "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):                              # until Chrome's DevTools answers
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=1)
                break
            except OSError:
                assert chrome.poll() is None, f"Chrome exited with {chrome.returncode}"
                time.sleep(0.5)
        main()
        print("leak canary check passed")
    finally:
        chrome.terminate()
        chrome.wait(10)
        shutil.rmtree(TMP, ignore_errors=True)
