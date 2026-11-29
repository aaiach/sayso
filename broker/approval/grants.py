"""What an approval allows after the moment it's given: more fills of the same secret on the
same site, as long as the site keeps the certificate the user saw, for a short time and a
small number of fills. The agent can't create or extend one. In broker memory only.

Two uses, same rules:
  vault cards   created by the approval; each fill reads the vault again (no value held)
  typed secrets created only when a fill didn't get in: holds the value the user typed, so
                the agent can fix its target and retry without the user typing it again
"""
from __future__ import annotations

import time
from dataclasses import dataclass

VAULT = (180, 5)            # lifetime (s), fills
TYPED_RETRY = (60, 3)


@dataclass
class Grant:
    until: float
    fills_left: int
    value: str | None = None

    def facts(self) -> dict:
        return {"fills_left": self.fills_left, "expires_in_s": max(0, int(self.until - time.time()))}


_grants: dict[tuple, Grant] = {}


def key(site: str, sha256: str, *scope: str) -> tuple:
    """site + certificate + what the grant is for (e.g. "vault", card id; or frame, secret)."""
    return (site, sha256, *scope)


def create(k: tuple, rule: tuple[int, int], value: str | None = None) -> Grant:
    lifetime, fills = rule
    g = _grants[k] = Grant(time.time() + lifetime, fills, value)
    return g


def use(k: tuple) -> Grant | None:
    """Spend one fill of a valid grant; None when there is none (ask the user)."""
    g = _grants.get(k)
    if g is None or g.until < time.time() or g.fills_left <= 0:
        _grants.pop(k, None)
        return None
    g.fills_left -= 1
    return g


def end(k: tuple) -> None:
    _grants.pop(k, None)


def describe(rule: tuple[int, int] = VAULT) -> str:
    """For the approval card: what the user's tap allows."""
    return f"allows up to {rule[1]} fills on this site for {rule[0] // 60} min"


def forget_all() -> None:
    _grants.clear()
