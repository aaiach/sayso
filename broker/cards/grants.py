"""What one approval allows: fills of one vault card on one site, as long as the site keeps the
certificate it had when the user approved, for LIFETIME_S seconds and at most MAX_FILLS fills.

A grant holds no secret: each fill reads the card from the vault right before typing it.
In broker memory only (a restart drops every grant); the agent can't create or extend one.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

LIFETIME_S = 180
MAX_FILLS = 5


@dataclass
class Grant:
    until: float
    fills_left: int

    def facts(self) -> dict:
        return {"fills_left": self.fills_left, "expires_in_s": max(0, int(self.until - time.time()))}


_grants: dict[tuple, Grant] = {}


def _key(card_id: str, site: str, sha256: str) -> tuple:
    return (card_id, site, sha256)


def create(card_id: str, site: str, sha256: str) -> Grant:
    g = Grant(time.time() + LIFETIME_S, MAX_FILLS)
    _grants[_key(card_id, site, sha256)] = g
    return g


def use(card_id: str, site: str, sha256: str) -> Grant | None:
    """Spend one fill of a valid grant; None if there is none (ask the user)."""
    k = _key(card_id, site, sha256)
    g = _grants.get(k)
    if g is None or g.until < time.time() or g.fills_left <= 0:
        _grants.pop(k, None)
        return None
    g.fills_left -= 1
    return g


def describe() -> str:
    """For the approval card: what the user's tap allows."""
    return f"allows up to {MAX_FILLS} fills on this site for {LIFETIME_S // 60} min"


def forget_all() -> None:
    _grants.clear()
