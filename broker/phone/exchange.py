"""One exchange with the paired phone, the only way the broker talks to it after pairing:
Noise KK started by the broker (msg 1 -> slot "req"), answered by the phone (msg 2 -> slot
"ans"). The answer is authenticated by the phone's pinned key and bound to this exact request
by the handshake (no replay), and anything secret the phone sends (typed codes, a card to
store) travels in msg 2, which keeps forward secrecy.

Approvals and the phone's card commands both use it. A file lock lets only one broker process
at a time talk to the phone, so two agents' requests queue instead of overwriting each other.
"""
from __future__ import annotations

import fcntl
import json
import time
import uuid
from contextlib import contextmanager

from .. import config
from ..errors import BrokerError
from . import keys, noise, push, relay_client as relay

LOCK = config.STATE_DIR / "phone.lock"


@contextmanager
def _turn(deadline: float):
    """Waits for this process's turn with the phone, until `deadline`."""
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as f:
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.time() > deadline:
                    raise BrokerError("the phone is busy with another request") from None
                time.sleep(0.5)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def exchange(payload: dict, ttl: int, wake: bool = True) -> tuple[dict, str]:
    """Sends `payload` (gets an "id" and "expires" if missing), returns (the phone's answer,
    push status). `wake`: send a Web Push so the phone opens the app (approvals)."""
    d = keys.device()
    if not d:
        raise BrokerError("no phone paired: run `python -m broker.cli setup`")
    rid = payload.setdefault("id", uuid.uuid4().hex)
    expires = payload.setdefault("expires", int(time.time()) + ttl)
    with _turn(expires):
        hs = noise.approval_initiator(keys.broker_key()[0], keys.unb64u(d["p_pub"]))
        m1 = hs.write_message(json.dumps(payload).encode())
        after = relay.latest_seq(d["box"], "ans")
        relay.put(d["box"], "req", relay.envelope(rid, m1))
        pushed = push.notify(d.get("push")) if wake else "not needed"
        while (got := relay.wait_for(d["box"], "ans", after, expires)) is not None:
            after = got[0]
            env, m2 = relay.open_envelope(got[1])
            if env.get("id") != rid or m2 is None:
                continue                     # an older answer, or noise: keep waiting
            try:
                ans = json.loads(bytes(hs.read_message(m2)))
            except Exception:
                raise BrokerError("the phone's answer failed authentication (tampered?)") from None
            if ans.get("id") != rid:
                raise BrokerError("the phone answered a different request")
            return ans, pushed
    raise BrokerError(f"no answer from the phone within {ttl // 60} minutes")
