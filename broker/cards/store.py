"""Cards in the OS secret store (vault.py), and which one is preferred.

Two kinds of entries: one index ("cards") with what anyone may see (id, name, network,
last 4) and which card is preferred, and one entry per card ("card:<id>") with the secret
part (number, expiry, holder name, CVC). Only the user adds, removes or prefers a card
(cards/cli.py); the agent sees the index; the fill flow reads a card's secret part right
before typing it.
"""
from __future__ import annotations

import json
import uuid

from ..errors import BrokerError
from ..vault import open_vault
from . import check

INDEX = "cards"


def _index(v) -> dict:
    return json.loads(v.get(INDEX) or '{"cards": [], "preferred": null}')


def _save(v, idx: dict) -> None:
    v.set(INDEX, json.dumps(idx))


def listing() -> list[dict]:
    """[{id, card, network, last4, preferred}]: safe to show the agent."""
    idx = _index(open_vault())
    return [{**c, "preferred": c["id"] == idx["preferred"]} for c in idx["cards"]]


def add(name: str, number: str, expiry: str, cvc: str, holder: str = "") -> dict:
    """Validates and stores a card; the first card becomes the preferred one."""
    n = check.number(number)
    secret = {"number": n, "expiry": check.expiry(expiry), "cvc": check.cvc(cvc, n),
              "holder": holder.strip()}
    v, cid = open_vault(), uuid.uuid4().hex[:8]
    meta = {"id": cid, "card": name.strip() or check.network(n), "network": check.network(n),
            "last4": n[-4:]}
    v.set(f"card:{cid}", json.dumps(secret))
    idx = _index(v)
    idx["cards"].append(meta)
    idx["preferred"] = idx["preferred"] or cid
    _save(v, idx)
    secret = n = None
    return {**meta, "preferred": idx["preferred"] == cid}


def remove(cid: str) -> None:
    v = open_vault()
    idx = _index(v)
    if not any(c["id"] == cid for c in idx["cards"]):
        raise BrokerError(f"no card {cid!r}")
    idx["cards"] = [c for c in idx["cards"] if c["id"] != cid]
    if idx["preferred"] == cid:
        idx["preferred"] = idx["cards"][0]["id"] if idx["cards"] else None
    _save(v, idx)
    v.delete(f"card:{cid}")


def prefer(cid: str) -> None:
    v = open_vault()
    idx = _index(v)
    if not any(c["id"] == cid for c in idx["cards"]):
        raise BrokerError(f"no card {cid!r}")
    idx["preferred"] = cid
    _save(v, idx)


def choose(card: str | None = None, last4: str | None = None) -> dict:
    """The card the agent named (by name and/or last 4), or the preferred card."""
    cards = listing()
    if not cards:
        raise BrokerError("no card in the vault: the user adds one with "
                          "`python -m broker.cli add-card`")
    if not card and not last4:
        hits = [c for c in cards if c["preferred"]]
    else:
        hits = [c for c in cards if (not last4 or c["last4"] == str(last4))
                and (not card or c["card"].lower() == card.lower())]
    if len(hits) != 1:
        raise BrokerError(f"{len(hits)} vault cards match; name one from sayso_status")
    return hits[0]


def secret(cid: str) -> dict:
    """{number, expiry, cvc, holder} of one card. Only the fill flow calls this."""
    raw = open_vault().get(f"card:{cid}")
    if not raw:
        raise BrokerError("that card's details are missing from the secret store")
    return json.loads(raw)
