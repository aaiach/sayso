"""A whole card from the vault in one call: number, expiry (one field or two dropdowns), CVC and
name on card, each where the agent pointed. One approval creates a grant; while it lasts,
calling again (a field that failed, a form the page cleared) fills without asking. The card is
read from the vault right before typing and dropped after.
"""
from __future__ import annotations

from ..approval import Approver, grants
from ..browser import cdp, target as tg
from ..cards import store
from ..errors import BrokerError, masked
from . import common, fields, write

PARTS = {"number": ("card_number", "number"), "expiry": ("expiry", "expiry"),
         "cvc": ("cvc", "cvc"), "name": ("name", "holder")}     # part -> (secret, vault key)


def parse_parts(target: dict) -> dict[str, tg.Target]:
    if not target or set(target) - set(PARTS):
        raise BrokerError("target for a vault card: one or more of number, expiry, cvc, name, "
                          "each a target (e.g. {\"number\": {\"selector\": \"#cc\"}})")
    parts = {p: tg.Target.from_dict(t) for p, t in target.items()}
    for p, t in parts.items():
        if t.boxes or t.chrome_prompt or (t.month and p != "expiry"):
            raise BrokerError(f"target.{p}: boxes / chrome_prompt don't apply; month+year only for expiry")
    return parts


async def locate(page, parts: dict[str, tg.Target]) -> dict[str, tuple]:
    """{part: (frame, field)} for every part, all checked, before anything is asked."""
    return {p: (await fields.locate(page, t, PARTS[p][0]))[:2] for p, t in parts.items()}


async def _put(page, frame, field, t, part: str, value: str, ident) -> dict:
    if not value:
        return {"filled": False, "reason": "not stored with this card"}
    try:
        r = await write.put(page, frame, field, value, ident, focused=t.focused)
    except Exception as e:
        return {"filled": False, "reason": masked(e)}
    ok = r["filled"] and fields.fits(PARTS[part][0], r["length"], len(value))
    return {"filled": ok, "length": r["length"], "expected_length": len(value)}


async def fill(page, approver: Approver, parts: dict[str, tg.Target], choice: dict, label: str) -> dict:
    card = store.choose(choice.get("card"), choice.get("last4"))
    name = f"{card['card']} ••{card['last4']}"
    found = await locate(page, parts)
    first = next(iter(found.values()))[0]
    req, ident = await common.request(page, first, "card",
                                      " · ".join(x for x in (name, label, grants.describe()) if x),
                                      frames=tuple(f for f, _ in found.values()))
    k = grants.key(ident.host, ident.sha256, "vault", card["id"])
    grant = None if req.new_frames else grants.use(k)     # a frame never approved: ask again
    reused = grant is not None
    if not reused:
        if not common.approve(approver, req, ident):
            return {"status": "denied"}
        grants.create(k, grants.VAULT)
        grant = grants.use(k)
    secret = store.secret(card["id"])
    try:
        filled = {p: await _put(page, frame, field, parts[p], p, secret.get(PARTS[p][1], ""), ident)
                  for p, (frame, field) in found.items()}
    finally:
        secret = None
    ok = all(f["filled"] for f in filled.values())
    out = {"status": "filled" if ok else "partial", "card": name, "fields": filled,
           "frame": cdp.host(first.url), "grant": grant.facts(), "reused_grant": reused}
    if not ok:
        out["retry"] = ("fix the targets of the fields that failed and call again with just "
                        "those; the grant covers it while fills_left > 0, without asking")
    return out
