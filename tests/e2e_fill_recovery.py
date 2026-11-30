"""End to end on the desktop: a fill that doesn't get in is retried without a second approval,
card expiry dropdowns (native and custom) are chosen, and digits get into a strict field that
rejects Shift (top-row digits need Shift on AZERTY). Real keystrokes and clicks into a
throwaway, signed-out Chrome window on https://example.com (test DOM written into the page,
so the certificate checks are real). Test values only. Needs an unlocked X11 desktop.

  python tests/e2e_fill_recovery.py
"""
import asyncio
import os
import subprocess
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="sayso-e2e-")
PORT = 9555
os.environ.update(BROKER_CDP=f"http://127.0.0.1:{PORT}", BROKER_PROFILE=f"{TMP}/profile",
                  BROKER_TRUST_STORE=f"{TMP}/known_sites.json")
from playwright.async_api import async_playwright  # noqa: E402

from broker import runner, spec  # noqa: E402
from broker.desktop import x11  # noqa: E402

CHROME = os.path.expanduser("~/.local/share/chrome-for-testing/current/chrome-linux64/chrome")
OPTS = lambda xs: "".join(f"<option>{x}</option>" for x in xs)  # noqa: E731
ITEMS = lambda xs: "".join(f"<li>{x}</li>" for x in xs)  # noqa: E731
MONTHS, YEARS = [f"{m:02d}" for m in range(1, 13)], [str(y) for y in range(2026, 2036)]
PAGE = f"""<title>test</title><style>ul{{display:none;border:1px solid}} .open ul{{display:block}}
  .dd{{width:160px;border:1px solid;padding:4px;margin:6px}} li{{padding:2px}}</style>
<p><input id=num type=tel autocomplete=cc-number size=24></p>
<p><input id=strict type=tel size=24></p>
<p><select id=m><option>Mes</option>{OPTS(MONTHS)}</select>
   <select id=y><option>Año</option>{OPTS(YEARS)}</select></p>
<div id=cm class=dd><span>Month</span><ul>{ITEMS(MONTHS)}</ul></div>
<div id=cy class=dd><span>Year</span><ul>{ITEMS(YEARS)}</ul></div>
<script>
  window.block = true;   // like a field that rejects the first keystrokes
  num.addEventListener('keydown', e => {{ if (window.block && e.key.length === 1) e.preventDefault(); }});
  strict.addEventListener('keydown', e => {{   // like strict card fields: digits only, no Shift
    if (e.key.length === 1 && (e.shiftKey || !/[0-9]/.test(e.key))) e.preventDefault(); }});
  for (const dd of [cm, cy]) dd.addEventListener('click', e => {{
    if (e.target.tagName === 'LI') {{ dd.querySelector('span').textContent = e.target.textContent; dd.classList.remove('open'); }}
    else dd.classList.toggle('open'); }});
</script>"""
VALUES = {"card_number": "4242424242424242", "expiry": "10/29"}


class Approver:
    def __init__(self):
        self.asked = 0

    def approve(self, req):
        self.asked += 1
        return True

    def secret(self, req, what, optional=False):
        return VALUES[what]


async def fill(ap, what, target):
    s = spec.parse({"site": "example.com", "secret": {"from": "user", "what": what},
                    "target": target, "label": "e2e"})
    return await runner.execute(s, ap)


async def main():
    assert not x11.screen_locked(), "unlock the desktop first"
    async with async_playwright() as p:
        page = (await p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")).contexts[0].pages[0]
        await page.goto("https://example.com", wait_until="load")
        await page.set_content(PAGE)
        assert page.url.startswith("https://example.com"), page.url
        ap = Approver()

        r = await fill(ap, "card_number", {"selector": "#num"})
        assert r["status"] == "partial" and r["typed_length"] == 0 and "retry" in r, r
        await page.evaluate("window.block = false")
        r = await fill(ap, "card_number", {"selector": "#num"})
        assert r["status"] == "filled" and r.get("reused_approval") and ap.asked == 1, (r, ap.asked)
        assert await page.input_value("#num") == VALUES["card_number"]
        print("ok retry without a second approval:", r["status"], "asked", ap.asked)

        r = await fill(ap, "card_number", {"selector": "#num"})     # error path: field not empty
        assert r["status"] == "refused" and "already has a value" in r["reason"] and "kept" in r["reason"], r
        await page.fill("#num", "")                                  # the agent clears it
        r = await fill(ap, "card_number", {"selector": "#num"})
        assert r["status"] == "filled" and r.get("reused_approval") and ap.asked == 2, (r, ap.asked)
        print("ok retry after an error, kept value reused")

        r = await fill(ap, "card_number", {"selector": "#strict"})   # any keyboard layout
        assert r["status"] == "filled" and await page.input_value("#strict") == VALUES["card_number"], r
        print("ok strict digits-only field")

        r = await fill(ap, "expiry", {"month": "#m", "year": "#y"})
        assert r["status"] == "filled" and r["month"] and r["year"], r
        assert [await page.input_value(s) for s in ("#m", "#y")] == ["10", "2029"]
        print("ok native expiry dropdowns")

        r = await fill(ap, "expiry", {"month": "#cm", "year": "#cy"})
        shown = [await page.inner_text(f"{s} span") for s in ("#cm", "#cy")]
        assert r["status"] == "filled" and shown == ["10", "2029"], (r, shown)
        print("ok custom expiry dropdowns")
        assert "4242" not in str(r) and "10" not in str(r.get("month"))   # results carry no values


if __name__ == "__main__":
    chrome = subprocess.Popen([CHROME, f"--user-data-dir={TMP}/profile", f"--remote-debugging-port={PORT}",
                               "--no-first-run", "--no-default-browser-check", "--window-size=1100,800",
                               "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(3)
        asyncio.run(main())
        print("all fill-recovery end-to-end checks passed")
    finally:
        chrome.terminate()
        chrome.wait(10)
