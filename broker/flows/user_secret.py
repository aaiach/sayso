"""A secret the user supplies at approval time (SMS code, password, CVC, card number, expiry),
typed into the field the agent pointed at, into Chrome's own CVC prompt, or chosen in the two
expiry dropdowns. One call = one secret = one approval; a value that didn't get in is kept
briefly so a retry doesn't ask again (held.py)."""
from __future__ import annotations

from ..approval import Approver
from ..browser import cdp, target as tg
from ..errors import BrokerError, masked
from . import choose, common, held, write

# what the user types -> policy kind, default field when the agent gives no target
WHAT = {
    "one-time code": ("otp", 'input[autocomplete="one-time-code"]'),
    "password": ("password", 'input[type="password"]'),
    "cvc": ("cvc", 'input[autocomplete="cc-csc"]'),
    "card_number": ("card", 'input[autocomplete="cc-number"]'),
    "expiry": ("card", 'input[autocomplete="cc-exp"]'),
}


async def locate(page, t: tg.Target, what: str):
    """(frame, field or [boxes], kind) for `what`, without touching anything."""
    if what not in WHAT:
        raise BrokerError(f"unknown secret {what!r} (choose from {', '.join(WHAT)})")
    kind, default = WHAT[what]
    if t.chrome_prompt:
        if what != "cvc":
            raise BrokerError("chrome_prompt is only for the CVC Chrome asks for")
        return page.main_frame, None, kind      # Chrome's UI, not a page field
    if t.month:
        if what != "expiry":
            raise BrokerError("month and year are only for the card expiry")
        frame, month = await tg.resolve_dropdown(page, t, t.month)
        year_frame, year = await tg.resolve_dropdown(page, t, t.year)
        if year_frame != frame:
            raise BrokerError("the month and year dropdowns are in different frames")
        return frame, (month, year), kind
    if t.boxes:
        if what != "one-time code":
            raise BrokerError("boxes are only for one-time codes")
        frame, boxes = await tg.resolve_boxes(page, t, kind)
        return frame, boxes, kind
    frame, field = await tg.resolve(page, t, kind, default)
    return frame, field, kind


async def _write(page, frame, field, t: tg.Target, what: str, secret: str, ident) -> dict:
    """Puts the secret in; returns {"filled", "length"[, "boxes" | "month", "year"]}."""
    if t.chrome_prompt:
        return await write.type_in_chrome_prompt(page, secret, ident)
    if isinstance(field, tuple):
        return {**await choose.expiry(page, frame, *field, secret, ident), "length": len(secret)}
    if isinstance(field, list):
        return await write.type_boxes(page, frame, field, secret, ident)
    return await write.type_into(page, frame, field, secret, ident, click=not t.focused)


async def fill(page, approver: Approver, t: tg.Target, what: str, label: str) -> dict:
    frame, field, kind = await locate(page, t, what)
    hint = await common.length_hint(field) if what in ("one-time code", "cvc") else None
    req, ident = await common.request(page, frame, kind, label, ((what, hint),))
    k = held.key(ident.host, ident.sha256, cdp.host(frame.url), what)
    prior = held.take(k)
    reused = prior is not None
    secret = prior.value if reused else None
    if not reused:
        if not common.approve(approver, req, ident):
            return {"status": "denied"}
        secret = approver.secret(req, what)
    n = len(secret)
    try:
        r = await _write(page, frame, field, t, what, secret, ident)
    except Exception as e:
        kept = held.keep(k, secret, prior)
        raise BrokerError(f"{masked(e)}; {held.HINT}" if kept else masked(e)) from None
    # sites may reformat card numbers/expiry as you type ("4242 4242 …", "05 / 29")
    ok = r["filled"] and (r["length"] == n or what in ("card_number", "expiry") and r["length"] >= n)
    kept = not ok and held.keep(k, secret, prior)
    secret = prior = None
    out = {"status": "filled" if ok else "partial", "typed_length": r["length"],
           "expected_length": n, "frame": cdp.host(frame.url)}
    out.update({x: r[x] for x in ("boxes", "month", "year") if x in r})
    if reused:
        out["reused_approval"] = True
    if kept:
        out["retry"] = held.HINT
    return out
