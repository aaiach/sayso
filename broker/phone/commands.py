"""The card commands the phone may send, inside its answer to a "cards" exchange:

  add     {card: {name, number, expiry, cvc, holder}}   validated, then stored
  prefer  {card_id}            the card used for payments when none is named
  remove  {card_id}

Only the paired phone can send one (it arrives in an authenticated msg 2, see exchange.py);
the agent has no way to. Results go back to the phone only and never echo a card value.
"""
from __future__ import annotations

from ..cards import store
from ..errors import BrokerError


def apply(cmd: dict) -> dict:
    """Runs one command: {"ok": True, "message"} or {"ok": False, "error"}."""
    try:
        op = cmd.get("op")
        if op == "add":
            c = cmd.pop("card", None) or {}
            added = store.add(*(str(c.get(k, "")) for k in ("name", "number", "expiry", "cvc", "holder")))
            c = None
            return {"ok": True, "message": f"Added {added['card']} ••{added['last4']}"}
        if op == "prefer":
            store.prefer(str(cmd.get("card_id", "")))
            return {"ok": True, "message": "Preferred card changed"}
        if op == "remove":
            store.remove(str(cmd.get("card_id", "")))
            return {"ok": True, "message": "Card removed"}
        raise BrokerError(f"unknown command {op!r}")
    except BrokerError as e:
        return {"ok": False, "error": str(e)}
    except Exception as e:
        return {"ok": False, "error": f"unexpected {type(e).__name__}"}
    finally:
        cmd.pop("card", None)
