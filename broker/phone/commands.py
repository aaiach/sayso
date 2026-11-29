"""What the paired phone may ask the broker to do, outside approvals: manage the card vault.

  list                         the vault cards (id, name, network, last 4, preferred)
  add     {card: {name, number, expiry, cvc, holder}}   validated, then stored
  prefer  {card_id}            the card used for payments when none is named
  remove  {card_id}

Every answer carries the current card list. Only the phone can send these (Noise KK with the
phone's pinned key, see listener.py); the agent has no way to. Errors go back to the phone
only and never echo a card value.
"""
from __future__ import annotations

import time

from ..cards import store
from ..errors import BrokerError

MAX_AGE_S = 300


def handle(cmd: dict) -> dict:
    """The answer to one decrypted command (already authenticated as the phone's)."""
    out = {"id": cmd.get("id")}
    try:
        if abs(time.time() - float(cmd.get("ts", 0))) > MAX_AGE_S:
            raise BrokerError("this command is too old (check the phone's clock)")
        op = cmd.get("op")
        if op == "add":
            c = cmd.get("card") or {}
            added = store.add(str(c.get("name", "")), str(c.get("number", "")), str(c.get("expiry", "")),
                              str(c.get("cvc", "")), str(c.get("holder", "")))
            out["message"] = f"Added {added['card']} ••{added['last4']}"
        elif op == "prefer":
            store.prefer(str(cmd.get("card_id", "")))
            out["message"] = "Preferred card changed"
        elif op == "remove":
            store.remove(str(cmd.get("card_id", "")))
            out["message"] = "Card removed"
        elif op != "list":
            raise BrokerError(f"unknown command {op!r}")
        out.update(ok=True, cards=store.listing())
    except BrokerError as e:
        out.update(ok=False, error=str(e))
    except Exception as e:
        out.update(ok=False, error=f"unexpected {type(e).__name__}")
    finally:
        cmd.pop("card", None)                       # drop the card values from the request
    return out
