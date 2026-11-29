"""A whole card from the vault in one call: number, expiry (one field or two dropdowns), CVC and
name on card, each where the agent pointed. One approval creates a grant (cards/grants.py);
while it lasts, calling again (a field that failed, a form the page cleared) fills without
asking. The card is read from the vault right before typing and dropped after.
"""
from __future__ import annotations

from ..approval import Approver
from ..browser import cdp, target as tg
from ..cards import grants, store
from ..errors import BrokerError, masked
from . import common, user_secret

PARTS = {"number": "card_number", "expiry": "expiry", "cvc": "cvc", "name": None}
NAME = 'input[autocomplete="cc-name"]'
SECRET_KEY = {"number": "number", "expiry": "expiry", "cvc": "cvc", "name": "holder"}


def parse_parts(target: dict) -> dict[str, tg.Target]:
    unknown = set(target) - set(PARTS)
    if unknown or not target:
        raise BrokerError("target for a vault card: one or more of number, expiry, cvc, name, "
                          "each a target (e.g. {\"number\": {\"selector\": \"#cc\"}})")
    parts = {p: tg.Target.from_dict(t) for p, t in target.items()}
    for p, t in parts.items():
        if t.boxes or t.chrome_prompt or (t.month and p != "expiry"):
            raise BrokerError(f"target.{p}: boxes / chrome_prompt don't apply; month+year only for expiry")
    return parts


async def locate(page, parts: dict[str, tg.Target]) -> dict[str, tuple]:
    """{part: (frame, field)} for every part, all checked, before anything is asked."""
    out = {}
    for p, t in parts.items():
        if p == "name":
            out[p] = await tg.resolve(page, t, "card", NAME)
        else:
            frame, field, _ = await user_secret.locate(page, t, PARTS[p])
            out[p] = (frame, field)
    return out


def _label(card: dict, extra: str) -> str:
    return " · ".join(x for x in (f"{card['card']} ••{card['last4']}", extra, grants.describe()) if x)


async def _put(page, frame, field, t, part: str, value: str, ident) -> dict:
    if not value:
        return {"filled": False, "reason": "not stored with this card"}
    try:
        r = await user_secret._write(page, frame, field, t, PARTS[part] or "name", value, ident)
    except Exception as e:
        return {"filled": False, "reason": masked(e)}
    reformats = part in ("number", "expiry")       # "4242 4242 …", "05 / 29"
    ok = r["filled"] and (r["length"] >= len(value) if reformats else r["length"] == len(value))
    return {"filled": ok, "length": r["length"], "expected_length": len(value)}


async def fill(page, approver: Approver, parts: dict[str, tg.Target], choice: dict, label: str) -> dict:
    card = store.choose(choice.get("card"), choice.get("last4"))
    found = await locate(page, parts)
    first = next(iter(found.values()))[0]
    req, ident = await common.request(page, first, "card", _label(card, label))
    grant = grants.use(card["id"], ident.host, ident.sha256)
    reused = grant is not None
    if not reused:
        if not common.approve(approver, req, ident):
            return {"status": "denied"}
        grants.create(card["id"], ident.host, ident.sha256)
        grant = grants.use(card["id"], ident.host, ident.sha256)
    secret = store.secret(card["id"])
    try:
        fields = {p: await _put(page, frame, field, parts[p], p, secret.get(SECRET_KEY[p], ""), ident)
                  for p, (frame, field) in found.items()}
    finally:
        secret = None
    ok = all(f["filled"] for f in fields.values())
    out = {"status": "filled" if ok else "partial", "card": f"{card['card']} ••{card['last4']}",
           "fields": fields, "frame": cdp.host(first.url), "grant": grant.facts(),
           "reused_grant": reused}
    if not ok:
        out["retry"] = ("fix the targets of the fields that failed and call again with just "
                        "those; the grant covers it while fills_left > 0, without asking")
    return out
