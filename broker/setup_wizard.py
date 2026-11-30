"""`sayso setup`: first-run setup, safe to run again. Checks the secret store, connects the
phone (Tailscale when it's there, else a relay you host, else approvals on this computer),
installs the background service and pairs the phone. Run it in a terminal: the pairing QR
code is a one-time secret."""
from __future__ import annotations

import sys
import time

import httpx

from . import config
from .errors import BrokerError
from .service import settings, systemd, tailscale
from .vault import open_vault

PORT = 8787


def _ask(q: str, default: str = "") -> str:
    return input(q).strip().lower() or default


def _check_store() -> str:
    v = open_vault()
    v.set("setup-probe", "ok")
    ok = v.get("setup-probe") == "ok"
    v.delete("setup-probe")
    if not ok:
        raise BrokerError("the secret store didn't keep a test value")
    return config.SECRET_BACKEND


def _wait_up(url: str, seconds: int = 90) -> None:
    """The first request may wait for the ts.net certificate to be issued."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if httpx.get(f"{url}/healthz", timeout=20).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(3)
    raise BrokerError(f"{url} didn't answer: check `systemctl --user status {systemd.NAME}`")


def _use(url: str, port: int | str) -> None:
    settings.save(relay_url=url, relay_port=port)
    config.RELAY_URL, config.RELAY_PORT = url, int(port or 0)


def _tailscale(ts: dict) -> str:
    url, before = f"https://{ts['host']}", (config.RELAY_URL, config.RELAY_PORT)
    try:
        _use(url, PORT)
        systemd.install()
        tailscale.serve(PORT, lambda link: print(
            f"   Tailscale asks you to turn on Serve for your tailnet (one click, once):\n     {link}\n"
            "   Waiting for you to enable it..."))
        _wait_up(url)
    except BaseException:                    # failed or Ctrl-C: keep what worked before
        _use(*before)
        systemd.install()
        raise
    print(f"   Serving the phone app at {url} (your tailnet only).")
    return url


def _own_relay() -> str:
    url = input("   Your relay's HTTPS address (see relay/README.md): ").strip().rstrip("/")
    if not url.startswith("https://"):
        raise BrokerError("the relay address must start with https://")
    _wait_up(url, 30)
    _use(url, "")
    systemd.install()
    return url


def _connect() -> str | None:
    """How the phone reaches this computer. Returns the relay URL, or None for local mode."""
    ts = tailscale.state()
    if ts["ready"]:
        print(f"2. Phone: Tailscale is on here ({ts['host']}). Your phone reaches this computer\n"
              "   through it, privately: nothing on a public server.")
        choice = _ask("   [T]ailscale (recommended) / [r]elay I host / [s]kip, approve on this computer: ", "t")
    else:
        print(f"2. Phone: Tailscale {ts['why']}. Easiest: install Tailscale on this computer and your\n"
              f"   phone ({tailscale.DOWNLOAD}), sign in, run setup again.")
        choice = _ask("   [r]elay I host / [s]kip, approve on this computer: ", "s")
    if choice.startswith("t") and ts["ready"]:
        return _tailscale(ts)
    if choice.startswith("r"):
        return _own_relay()
    _use("", "")
    return None


def run() -> dict:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise BrokerError("setup needs an interactive terminal")
    out = {"secret_store": _check_store()}
    print(f"sayso setup\n\n1. Secret store: {out['secret_store']}, ok.")
    before = config.RELAY_URL
    url = _connect()
    if not url:
        print("   Approvals will come up on this computer (local mode).")
        return {**out, "approvals": "this computer"}
    out["relay"] = url
    from .phone import keys, pair
    dev = keys.device()
    if dev and url != before:
        print(f"3. Your phone ({dev['name']}) was paired through {before or 'another address'}: pair it again.")
    q = f"Replace the paired phone ({dev['name']}, key {dev['fingerprint']})" if dev else "Pair your phone now"
    if (dev and url != before) or _ask(f"3. {q}? [Y/n] ", "y").startswith("y"):
        if config.RELAY_PORT:
            print("   On the phone: Tailscale on, then scan the code below.")
        out["phone"] = pair.pair()
    return out
