"""Card expiry as two dropdowns (month, year): a native <select> or a custom list.

Native: the option is matched here, in the broker, and selected by index. Custom: the broker
clicks the dropdown open with a real click, finds the options that appeared, and clicks the
matching one. Option texts are read (they are the page's own labels); the expiry itself is
never sent to the page as text, and never returned.
"""
from __future__ import annotations

import re

from ..browser import cdp, chrome_ui
from ..browser.identity import Identity
from ..desktop import x11
from ..errors import BrokerError
from . import common

# month names, short forms (en, fr, es, de, it, pt); index = month number - 1
MONTHS = [("jan", "janv", "ene", "gen"), ("feb", "fév", "fev", "febr"), ("mar", "mär", "mars"),
          ("apr", "avr", "abr"), ("may", "mai", "mayo", "mag", "maio"), ("jun", "juin", "giu"),
          ("jul", "juil", "lug"), ("aug", "août", "aout", "ago"), ("sep", "set", "sept"),
          ("oct", "okt", "ott", "out"), ("nov",), ("dec", "déc", "dez", "dic")]

_OPTIONS_JS = """s => [...s.options].map(o => [o.value, o.text])"""
_SHOWN_JS = """() => [...document.querySelectorAll('[role=option], li, [class*=option], [class*=choice], [class*=item]')]
    .map((e, i) => { const r = e.getBoundingClientRect(), t = (e.innerText || '').trim();
        return {i, t, x: r.x + r.width / 2, y: r.y + r.height / 2,
                ok: r.width > 0 && r.height > 0 && t.length > 0 && t.length <= 20}; })
    .filter(o => o.ok)"""


def matches(label: str, part: str, want: int) -> bool:
    """Does an option label ("05", "5", "May", "05 - mayo", "2029", "29") mean `want`?"""
    label = label.strip().lower()
    nums = re.findall(r"\d+", label)
    if part == "month":
        if nums:
            return int(nums[0]) == want and len(nums[0]) <= 2
        return any(label.startswith(n) for n in MONTHS[want - 1])
    return bool(nums) and len(nums[0]) in (2, 4) and int(nums[0]) % 100 == want


def _pick(labels: list[str], part: str, want: int) -> int:
    hits = [i for i, lab in enumerate(labels) if matches(lab, part, want)]
    if len(hits) != 1:
        raise BrokerError(f"{len(hits)} options in the {part} list match; need exactly 1")
    return hits[0]


async def _native(loc, part: str, want: int) -> bool:
    opts = await loc.evaluate(_OPTIONS_JS)
    try:
        i = _pick([v for v, _ in opts], part, want)
    except BrokerError:
        i = _pick([t for _, t in opts], part, want)
    await loc.select_option(index=i)
    return await loc.evaluate("s => s.selectedIndex") == i


async def _custom(page, frame, loc, part: str, want: int) -> bool:
    before = {(o["t"], round(o["x"]), round(o["y"])) for o in await frame.evaluate(_SHOWN_JS)}
    await chrome_ui.real_click(page, loc)
    await page.wait_for_timeout(500)
    new = [o for o in await frame.evaluate(_SHOWN_JS)
           if (o["t"], round(o["x"]), round(o["y"])) not in before]
    if not new:
        raise BrokerError(f"clicking the {part} dropdown showed no options")
    o = new[_pick([o["t"] for o in new], part, want)]
    offset = await _frame_offset(frame)
    x11.click(*await cdp.to_screen(page, o["x"] + offset[0], o["y"] + offset[1]))
    await page.wait_for_timeout(400)
    shown = (await loc.inner_text()).strip()
    return bool(shown) and matches(shown, part, want)


async def _frame_offset(frame) -> tuple[float, float]:
    """Where a frame's viewport starts in the page (0, 0 for the main frame)."""
    el = await frame.frame_element() if frame.parent_frame else None
    b = await el.bounding_box() if el else None
    return (b["x"], b["y"]) if b else (0.0, 0.0)


async def expiry(page, frame, month_loc, year_loc, value: str, ident: Identity) -> dict:
    """Select the month and year of `value` ("MM/YY" or "MMYY"). Returns masked facts."""
    digits = re.sub(r"\D", "", value)
    month, year = int(digits[:2]), int(digits[-2:])
    value = digits = None
    await common.before_write(page, ident)
    await chrome_ui.activate(page)
    done = {}
    for part, loc, want in (("month", month_loc, month), ("year", year_loc, year)):
        native = (await loc.evaluate("e => e.tagName")) == "SELECT"
        done[part] = await (_native(loc, part, want) if native else _custom(page, frame, loc, part, want))
    return {"filled": all(done.values()), "month": done["month"], "year": done["year"]}
