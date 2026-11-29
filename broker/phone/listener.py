"""Answers the phone's Cards screen. The phone only sends a nudge (slot "cmd": an id, nothing
else, no secret); the broker then starts a normal exchange (exchange.py) carrying the card
list, and the phone answers it with its command, if any. A command's result goes back in a
second exchange. So the phone never starts a handshake: every secret it sends is in an
authenticated, replay-proof msg 2, exactly like an approval.

A forged or replayed nudge only makes the broker send the phone its card list, which the
phone answers with nothing. Runs as a background thread of the MCP server, or in the
foreground with `python -m broker.cli serve-phone`; with several broker processes, a list
of handled nudge ids makes sure only one answers each nudge.
"""
from __future__ import annotations

import fcntl
import json
import threading
import time
import uuid

from .. import config
from ..cards import store
from . import commands, exchange, keys, relay_client as relay

TTL_S = 30
SEEN = config.STATE_DIR / "phone_nudges.json"


def _claim(nudge_id: str) -> bool:
    """True for the one broker process that answers this nudge."""
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(f"{SEEN}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            seen = {k: v for k, v in json.loads(SEEN.read_text()).items() if v > time.time() - 3600}
        except (FileNotFoundError, ValueError):
            seen = {}
        if nudge_id in seen:
            return False
        SEEN.write_text(json.dumps({**seen, nudge_id: time.time()}))
        return True


def answer(nudge_id: str) -> None:
    """One Cards session: send the list, apply the phone's command, send the result."""
    ans, _ = exchange.exchange({"v": 2, "type": "cards", "id": nudge_id, "cards": store.listing()},
                               TTL_S, wake=False)
    cmd = ans.get("command")
    if not cmd:
        return
    result = commands.apply(cmd)
    cmd = ans = None
    exchange.exchange({"v": 2, "type": "cards", "id": uuid.uuid4().hex, "for": nudge_id,
                       "result": result, "cards": store.listing()}, TTL_S, wake=False)


def serve(stop: threading.Event | None = None) -> None:
    """Answers nudges until `stop` is set. Re-reads the pairing every minute."""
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
                env, _ = relay.open_envelope(got[1])
                nid = str(env.get("id", ""))
                if 8 <= len(nid) <= 64 and _claim(nid):
                    answer(nid)
        except Exception:
            stop.wait(5)                       # relay unreachable, phone gone: try again shortly


def start_background() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=serve, args=(stop,), daemon=True, name="phone-cards").start()
    return stop
