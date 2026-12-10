"""A secret the user types when approving (SMS code, password, CVC, card number, expiry), put
where the agent pointed: a field, split code boxes, the expiry dropdowns or Chrome's own CVC
prompt. One call = one secret = one approval. If it doesn't get in, a short grant keeps the
typed value so the agent can retarget and retry without the user typing it again.
"""
from __future__ import annotations

from ..approval import Approver, grants
from ..browser import cdp, target as tg
from ..errors import BrokerError, masked
from . import common, fields, write

RETRY_HINT = (f"the value the user approved is kept for {grants.TYPED_RETRY[0]} s: fix the target "
              "(clear the field if part of it went in) and call sayso_fill again for the same "
              "secret on this site; the user won't be asked again")


async def fill(page, approver: Approver, t: tg.Target, what: str, label: str) -> dict:
    if what == "text" and not label.strip():
        raise BrokerError("secret text needs a label saying what it is (e.g. 'passport number')")
    frame, field, kind = await fields.locate(page, t, what)
    hint = await common.length_hint(field) if what in ("one-time code", "cvc") else None
    req, ident = await common.request(page, frame, kind, label, ((what, hint),))
    k = grants.key(ident.host, ident.sha256, "typed", cdp.host(frame.url),
                   f"text: {label}" if what == "text" else what)     # a kept value only refills the same thing
    grant = grants.use(k)
    if grant:
        secret = grant.value
    elif common.approve(approver, req, ident):
        secret = approver.secret(req, what)
    else:
        return {"status": "denied"}
    n = len(secret)
    try:
        r = await write.put(page, frame, field, secret, ident, focused=t.focused)
        ok = r["filled"] and fields.fits(what, r["length"], n)
    except Exception as e:
        ok, r = False, e
    if ok:
        grants.end(k)                                    # got in: drop the value now
    elif not grant:
        grants.create(k, grants.TYPED_RETRY, secret)
    secret = None
    retry = not ok and (grant is None or grant.fills_left > 0)
    if isinstance(r, Exception):
        raise BrokerError(f"{masked(r)}; {RETRY_HINT}" if retry else masked(r)) from None
    out = {"status": "filled" if ok else "partial", "typed_length": r["length"],
           "expected_length": n, "frame": cdp.host(frame.url),
           **{x: r[x] for x in ("boxes", "month", "year", "mismatch") if x in r}}
    if grant:
        out["reused_approval"] = True
    if retry:
        out["retry"] = RETRY_HINT
    return out
