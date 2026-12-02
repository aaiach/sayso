"""Where each secret goes: the field (or boxes, dropdowns, Chrome's CVC prompt) for one secret,
resolved and checked before anything is asked or typed. Used by every fill and by the dry run.
"""
from __future__ import annotations

from ..browser import target as tg
from ..errors import BrokerError

# secret -> policy kind, default field when the agent gives no target
WHAT = {
    "one-time code": ("otp", 'input[autocomplete="one-time-code"]'),
    "password": ("password", 'input[type="password"]'),
    "text": ("text", None),                                      # any other private text: ID, passport no.
    "cvc": ("cvc", 'input[autocomplete="cc-csc"]'),
    "card_number": ("card", 'input[autocomplete="cc-number"]'),
    "expiry": ("card", 'input[autocomplete="cc-exp"]'),
    "name": ("card", 'input[autocomplete="cc-name"]'),           # name on card (vault cards)
}


async def locate(page, t: tg.Target, what: str):
    """(frame, field, kind): field is a locator, [boxes], (month, year) or None (Chrome's prompt)."""
    if what not in WHAT:
        raise BrokerError(f"unknown secret {what!r} (choose from {', '.join(WHAT)})")
    kind, default = WHAT[what]
    if default is None and not (t.selector or t.focused):
        raise BrokerError(f"{what} needs a target: a selector or the focused field")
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


def fits(what: str, typed: int, expected: int) -> bool:
    """Did the whole value get in? Sites may reformat card numbers / expiry as you type."""
    return typed >= expected if what in ("card_number", "expiry") else typed == expected
