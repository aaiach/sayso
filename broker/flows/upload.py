"""Upload a local file (e.g. a document scan) into a page's file input, after approval.

The agent names the file by path and the file input by selector; the broker checks both,
shows the user the site, the field and the file (name, folder, size, type), and on approval
sets the file on the input through the DevTools protocol. File contents never pass through
the agent or a tool result. No clicks: a file input needs no focus, and it may be hidden
(sites often style a label instead), so hidden inputs count.
"""
from __future__ import annotations

import mimetypes
import os

from .. import policy
from ..approval import Approver
from ..browser import cdp, target as tg
from ..errors import BrokerError
from . import common

MAX_BYTES = 25 * 1024 * 1024


def file_facts(path: str) -> dict:
    """What the user is shown about the file; never its contents."""
    if not os.path.isabs(path):
        raise BrokerError("secret.path must be an absolute path")
    real = os.path.realpath(path)
    if not os.path.isfile(real):
        raise BrokerError("secret.path is not a file")
    size = os.path.getsize(real)
    if size == 0 or size > MAX_BYTES:
        raise BrokerError(f"file is {size} bytes (allowed: 1 byte to {MAX_BYTES // 2**20} MB)")
    if not os.access(real, os.R_OK):
        raise BrokerError("file is not readable")
    folder = os.path.dirname(real)
    home = os.path.expanduser("~")
    if folder == home or folder.startswith(home + os.sep):
        folder = "~" + folder[len(home):]
    return {"path": real, "name": os.path.basename(real), "folder": folder, "size": size,
            "type": mimetypes.guess_type(real)[0] or "unknown type"}


def describe(f: dict) -> str:
    size = f"{f['size'] / 2**20:.1f} MB" if f["size"] >= 2**20 else f"{max(1, f['size'] // 1024)} KB"
    return f"file {f['name']} ({size}, {f['type']}) from {f['folder']}"


async def locate(page, t: tg.Target):
    """(frame, locator): exactly one enabled <input type=file>, visible or not."""
    if not t.selector or t.focused or t.boxes or t.chrome_prompt or t.month:
        raise BrokerError("a file upload needs target {\"selector\": ...} (plus \"frame\" if in an iframe)")
    hits = []
    for f in tg._frames(page, t):
        loc = f.locator(t.selector)
        hits += [(f, loc.nth(i)) for i in range(await loc.count())]
    if len(hits) != 1:
        raise BrokerError(f"{t.selector!r} matched {len(hits)} elements; need exactly 1 file input")
    frame, loc = hits[0]
    policy.check(cdp.host(page.url), frame.url, "file")
    facts = await tg.facts(loc)
    if facts["tag"] != "INPUT" or facts["type"] != "file":
        raise BrokerError(f"field is <{facts['tag'].lower()} type={facts['type'] or 'text'}>, "
                          "not a file input")
    if facts["disabled"]:
        raise BrokerError("file input is disabled")
    return frame, loc


async def chosen(loc) -> list[dict]:
    """Names and sizes of the files the input now holds (no contents)."""
    return await loc.evaluate("e => [...e.files].map(f => ({name: f.name, size: f.size}))")


async def fill(page, approver: Approver, t: tg.Target, path: str, label: str) -> dict:
    f = file_facts(path)
    frame, loc = await locate(page, t)
    with open(f["path"], "rb") as fh:          # these exact bytes are what gets uploaded
        data = fh.read()
    if len(data) != f["size"]:
        raise BrokerError("the file changed while it was being read")
    item = f"{label} · {describe(f)}" if label.strip() else describe(f)
    req, ident = await common.request(page, frame, "file", item)
    if not common.approve(approver, req, ident):
        return {"status": "denied"}
    await common.before_write(page, ident)
    mime = f["type"] if "/" in f["type"] else "application/octet-stream"
    try:
        await loc.set_input_files({"name": f["name"], "mimeType": mime, "buffer": data})
    finally:
        data = None
    got = await chosen(loc)
    ok = got == [{"name": f["name"], "size": f["size"]}]
    return {"status": "uploaded" if ok else "partial", "file": f["name"], "size": f["size"],
            "frame": cdp.host(frame.url)}
