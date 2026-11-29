"""Approval on the paired phone: one exchange (exchange.py) per request.

  msg 1 (broker -> phone): the request R, readable only by the phone
  msg 2 (phone -> broker): the decision, plus any secrets R asks the user to type (a code, a
         password, a CVC…), readable only by this broker and bound to this exact R

Typed secrets are held in memory only until the flow takes them (secret() hands each out once).
"""
from __future__ import annotations

from ..approval.request import Request, Typed
from ..errors import BrokerError
from . import exchange, keys

TTL_S = 120


def request_payload(req: Request) -> dict:
    return {"v": 2, "site": req.site, "frame": req.frame, "kind": req.kind, "item": req.label,
            "amount": req.amount, "certificate": req.certificate, "warnings": list(req.warnings),
            "asks": [{"what": w, "length": n} for w, n in req.asks]}


class PhoneApprover:
    def __init__(self):
        if not keys.device():
            raise BrokerError("no phone paired: run `python -m broker.cli setup`")
        self.push_status = ""
        self.typed = Typed("the phone")

    def approve(self, req: Request) -> bool:
        ans, self.push_status = exchange.exchange(request_payload(req), TTL_S)
        if ans.get("decision") != "approve":
            return False
        typed = ans.get("secrets") or {}
        self.typed.hold({w: str(typed.get(w) or "") for w, _ in req.asks})
        return True

    def secret(self, req: Request, what: str, optional: bool = False) -> str | None:
        """The value the user typed on the phone for `what`, handed out once."""
        return self.typed.take(what, optional)
