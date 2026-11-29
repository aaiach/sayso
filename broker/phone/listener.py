"""Listens for the paired phone's commands (phone -> slot "cmd", answer -> slot "cmdans").

Each command is one Noise KK exchange started by the phone with the keys pinned at pairing, so
only that phone can send one, and the answer is readable by it alone. Runs as a background
thread of the MCP server, or in the foreground with `python -m broker.cli serve-phone`.
Several broker processes may listen at once: a file lock and a list of handled command ids
make sure each command is handled once.
"""
from __future__ import annotations

import fcntl
import json
import threading
import time

from .. import config
from . import commands, keys, noise, relay_client as relay

SEEN = config.STATE_DIR / "phone_commands.json"
LOCK = config.STATE_DIR / "phone_commands.lock"


def _seen() -> dict:
    try:
        return {k: v for k, v in json.loads(SEEN.read_text()).items() if v > time.time() - 3600}
    except (FileNotFoundError, ValueError):
        return {}


def handle_one(device: dict, data: bytes) -> bool:
    """Decrypts, runs and answers one command; False if it was ignored."""
    env, m1 = relay.open_envelope(data)
    if not m1 or not env.get("id"):
        return False
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        seen = _seen()
        if env["id"] in seen:
            return False
        hs = noise.manage_responder(keys.broker_key()[0], keys.unb64u(device["p_pub"]))
        try:
            cmd = json.loads(bytes(hs.read_message(m1)))
        except Exception:
            return False                               # not from the paired phone: ignore
        if cmd.get("id") != env["id"]:
            return False
        answer = commands.handle(cmd)
        cmd = None
        relay.put(device["box"], "cmdans", relay.envelope(env["id"], bytes(hs.write_message(
            json.dumps(answer).encode()))))
        SEEN.write_text(json.dumps({**seen, env["id"]: time.time()}))
        return True


def serve(stop: threading.Event | None = None) -> None:
    """Handles commands until `stop` is set. Re-reads the pairing every minute."""
    stop = stop or threading.Event()
    after = 0
    while not stop.is_set():
        device = keys.device()
        if not (device and config.RELAY_URL):
            stop.wait(60)
            continue
        try:
            got = relay.wait_for(device["box"], "cmd", after, time.time() + 60)
            if got:
                after = got[0]
                handle_one(device, got[1])
        except Exception:
            stop.wait(5)                               # relay unreachable: try again shortly


def start_background() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=serve, args=(stop,), daemon=True, name="phone-commands").start()
    return stop
