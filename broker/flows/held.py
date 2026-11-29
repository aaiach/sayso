"""A value the user approved and typed, kept briefly when it didn't reach the page, so the agent
can fix its target and retry without the user being asked (and typing it) again.

Kept only after a fill that failed (nothing or not all of it got in, the field lost focus, a
pop-up got in the way), for HOLD_S seconds from the approval and at most RETRIES retries.
A retry must be for the same secret, on the same site, with the same certificate, into the
same frame as the approval showed the user, and it goes through every check a first fill
does. In memory only.
"""
from __future__ import annotations

import time

HOLD_S = 60
RETRIES = 3
HINT = (f"the value the user approved is kept for {HOLD_S} s: fix the target (clear the field "
        "if part of it went in) and call sayso_fill again for the same secret on this site; "
        "the user won't be asked again")

_held: dict[tuple, "Held"] = {}


class Held(tuple):
    """(until, value, retries left)."""
    until = property(lambda self: self[0])
    value = property(lambda self: self[1])
    left = property(lambda self: self[2])


def key(site: str, sha256: str, frame: str, what: str) -> tuple:
    return (site, sha256, frame, what)


def keep(k: tuple, value: str, prior: Held | None = None) -> bool:
    """Keep `value` after a failed fill. `prior`: the kept item this retry used, so the clock
    and the retry count carry on instead of restarting. False if nothing is kept."""
    _drop_expired()
    until, left = (prior.until, prior.left - 1) if prior else (time.time() + HOLD_S, RETRIES)
    if left <= 0 or until < time.time():
        return False
    _held[k] = Held((until, value, left))
    return True


def take(k: tuple) -> Held | None:
    """The kept item for `k`, removed; None if there is none or it expired."""
    _drop_expired()
    return _held.pop(k, None)


def forget_all() -> None:
    _held.clear()


def _drop_expired() -> None:
    now = time.time()
    for k in [k for k, h in _held.items() if h.until < now]:
        del _held[k]
