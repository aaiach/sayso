"""Tailscale on this computer: is it there and signed in, and `tailscale serve` (tailnet only,
never Funnel) in front of the local relay. Every failure says what the user can do about it."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from typing import Callable

from ..errors import BrokerError

DOWNLOAD = "https://tailscale.com/download"
LINK = re.compile(r"https://login\.tailscale\.com/\S+")


def state() -> dict:
    """{"ready": bool, "host": "<name>.<tailnet>.ts.net" | None, "why": str}."""
    if not shutil.which("tailscale"):
        return {"ready": False, "host": None, "why": f"isn't installed ({DOWNLOAD})"}
    r = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=30)
    try:
        d = json.loads(r.stdout)
    except ValueError:
        return {"ready": False, "host": None, "why": "isn't running"}
    if d.get("BackendState") != "Running":
        return {"ready": False, "host": None, "why": "isn't signed in (run `tailscale up`)"}
    host = (d.get("Self") or {}).get("DNSName", "").rstrip(".") or None
    return {"ready": bool(host), "host": host, "why": "" if host else "has MagicDNS off"}


def serve(port: int, show_link: Callable[[str], None]) -> None:
    """https://<host>/ on the tailnet → http://127.0.0.1:<port>, kept across restarts. If Serve
    isn't enabled on the tailnet yet, Tailscale prints a one-click link (it also turns on HTTPS
    certificates) and waits: the link goes to `show_link`, and this returns once it's done."""
    p = subprocess.Popen(["tailscale", "serve", "--bg", "--yes", str(port)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    out = []
    for line in p.stdout:
        out.append(line)
        if m := LINK.search(line):
            show_link(m.group(0))
    if p.wait() == 0:
        return
    err = "".join(out).strip()
    if "access denied" in err.lower() or "operator" in err.lower():
        raise BrokerError("Tailscale needs your permission once. Run:\n"
                          "    sudo tailscale set --operator=$USER\nthen run setup again")
    raise BrokerError(f"`tailscale serve` failed: {err[-300:]}")
