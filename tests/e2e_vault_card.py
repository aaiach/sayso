"""End to end on the desktop: a vault card filled in one call with one approval, the form cleared
and filled again under the same grant (no second approval), the preferred card used by
default, and expiry dropdowns. Real keystrokes and clicks into a throwaway, signed-out Chrome
on https://example.com (test DOM written into the page). Throwaway file vault, test cards only.
Needs an unlocked X11 desktop.

  python tests/e2e_vault_card.py
"""
import asyncio
import os
import subprocess
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="sayso-e2e-")
PORT = 9556
os.environ.update(BROKER_CDP=f"http://127.0.0.1:{PORT}", BROKER_PROFILE=f"{TMP}/profile",
                  BROKER_TRUST_STORE=f"{TMP}/known_sites.json", BROKER_SECRET_BACKEND="file",
                  BROKER_STATE_DIR=TMP)
from playwright.async_api import async_playwright  # noqa: E402

from broker import runner, spec  # noqa: E402
from broker.cards import store  # noqa: E402
from broker.desktop import x11  # noqa: E402

CHROME = os.path.expanduser("~/.local/share/chrome-for-testing/current/chrome-linux64/chrome")
OPTS = lambda xs: "".join(f"<option>{x}</option>" for x in xs)  # noqa: E731
PAGE = f"""<title>pay</title>
<p>Total: 65,00 €</p>
<p><input id=num type=tel autocomplete=cc-number size=24>
   <input id=exp type=tel autocomplete=cc-exp size=7>
   <input id=cvc type=tel autocomplete=cc-csc size=4>
   <input id=name type=text autocomplete=cc-name size=20></p>
<p><select id=m><option>Mes</option>{OPTS(f"{m:02d}" for m in range(1, 13))}</select>
   <select id=y><option>Año</option>{OPTS(range(2026, 2036))}</select></p>"""
FIELDS = {"number": {"selector": "#num"}, "expiry": {"selector": "#exp"},
          "cvc": {"selector": "#cvc"}, "name": {"selector": "#name"}}


class Approver:
    def __init__(self):
        self.asked, self.labels = 0, []

    def approve(self, req):
        self.asked += 1
        self.labels.append((req.label, req.amount))
        return True

    def secret(self, req, what, optional=False):
        raise AssertionError("a vault fill must not ask the user to type anything")


async def fill(ap, target, **choice):
    s = spec.parse({"site": "example.com", "secret": {"from": "vault", **choice},
                    "target": target, "label": "e2e checkout"})
    return await runner.execute(s, ap)


async def values(page, sels):
    return [await page.input_value(s) for s in sels]


async def main():
    assert not x11.screen_locked(), "unlock the desktop first"
    visa = store.add("Test Visa", "4242424242424242", "10/29", "123", "A Tester")
    mc = store.add("Test MC", "5555555555554444", "01/30", "456")
    async with async_playwright() as p:
        page = (await p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")).contexts[0].pages[0]
        await page.goto("https://example.com", wait_until="load")
        await page.set_content(PAGE)
        ap = Approver()

        r = await fill(ap, FIELDS)                                       # preferred card: Test Visa
        assert r["status"] == "filled" and ap.asked == 1 and not r["reused_grant"], r
        assert r["card"] == "Test Visa ••4242" and r["grant"]["fills_left"] == 4, r
        got = await values(page, ("#num", "#exp", "#cvc", "#name"))
        assert got == ["4242424242424242", "10/29", "123", "A Tester"], got
        assert "Test Visa ••4242" in ap.labels[0][0] and ap.labels[0][1] == "65,00 €", ap.labels
        assert "4242424242424242" not in str(r) and "123" not in str(r["fields"]["cvc"].get("reason", ""))
        print("ok one call, one approval, whole card:", r["status"], r["grant"])

        for sel in ("#num", "#exp", "#cvc", "#name"):                   # the page clears the form
            await page.fill(sel, "")
        r = await fill(ap, FIELDS)
        assert r["status"] == "filled" and r["reused_grant"] and ap.asked == 1, (r, ap.asked)
        print("ok form cleared, filled again under the grant, no new approval")

        r = await fill(ap, {"expiry": {"month": "#m", "year": "#y"}})   # dropdowns, same grant
        assert r["status"] == "filled" and await values(page, ("#m", "#y")) == ["10", "2029"], r
        print("ok expiry dropdowns from the vault")

        store.prefer(mc["id"])
        for sel in ("#num", "#cvc"):
            await page.fill(sel, "")
        r = await fill(ap, {"number": {"selector": "#num"}, "cvc": {"selector": "#cvc"}})
        assert r["card"] == "Test MC ••4444" and ap.asked == 2 and not r["reused_grant"], r
        assert await values(page, ("#num", "#cvc")) == ["5555555555554444", "456"]
        print("ok new preferred card used by default, with its own approval")

        r = await fill(ap, {"number": {"selector": "#num"}}, last4="4242")  # field not empty
        assert r["status"] == "partial" and "already has a value" in r["fields"]["number"]["reason"], r
        assert "retry" in r and r["reused_grant"], r
        print("ok a failed field is reported, the grant still covers a retry")
        assert visa["id"] != mc["id"]


if __name__ == "__main__":
    chrome = subprocess.Popen([CHROME, f"--user-data-dir={TMP}/profile", f"--remote-debugging-port={PORT}",
                               "--no-first-run", "--no-default-browser-check", "--window-size=1100,800",
                               "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(3)
        asyncio.run(main())
        print("all vault-card end-to-end checks passed")
    finally:
        chrome.terminate()
        chrome.wait(10)
