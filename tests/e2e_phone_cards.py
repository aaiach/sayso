"""End to end on one machine: the phone app's Cards section manages the computer's card vault.
Local relay + headless Chrome as the phone + real pairing + the broker's command listener, with
a throwaway file vault (never the real keyring). Test card numbers only. Needs port 8788.

  python tests/e2e_phone_cards.py
  SAYSO_FORCE_NOBLE=1 python tests/e2e_phone_cards.py     # the phone's noble-curves path (older iOS)
"""
import os
import subprocess
import sys
import tempfile
import threading
import time

TMP = tempfile.mkdtemp(prefix="sayso-cards-")
os.environ.update(BROKER_SECRET_BACKEND="file", BROKER_STATE_DIR=TMP,
                  BROKER_RELAY_URL="http://127.0.0.1:8788")
from playwright.sync_api import sync_playwright  # noqa: E402

from broker.cards import store  # noqa: E402
from broker.phone import keys, listener, pair, relay_client  # noqa: E402

CHROME = os.environ.get("BROKER_TEST_CHROME",
                        os.path.expanduser("~/.local/share/chrome-for-testing/current/chrome-linux64/chrome"))


def add_on_phone(phone, name, number, expiry, cvc, holder=""):
    phone.click("#c-add")
    phone.fill("#c-name", name)
    inputs = phone.locator("#c-ask input")
    for i, text in enumerate((number, expiry, cvc)):
        inputs.nth(i).click()
        phone.keyboard.type(text)
    phone.fill("#c-holder", holder)
    phone.click("#c-save")


def wait_msg(phone, text, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if text in (phone.text_content("#c-msg") or ""):
            return phone.text_content("#c-msg")
        time.sleep(0.2)
    raise AssertionError(f"phone never said {text!r}; says {phone.text_content('#c-msg')!r}")


def main():
    relay = subprocess.Popen([sys.executable, "-m", "uvicorn", "relay.app:app", "--port", "8788", "--log-level",
                              "warning"], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    links, stop = [], threading.Event()
    pair._show = links.append
    try:
        time.sleep(1.5)
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME, headless=True)
            ctx = browser.new_context()
            ctx.grant_permissions(["notifications", "clipboard-read"], origin="http://127.0.0.1:8788")
            if os.environ.get("SAYSO_FORCE_NOBLE"):
                ctx.add_init_script("globalThis.SAYSO_FORCE_NOBLE = true")
            phone = ctx.new_page()
            phone.on("dialog", lambda d: d.accept())                     # "Remove …?" confirm
            res = {}
            t = threading.Thread(target=lambda: res.update(r=pair.pair(confirm=lambda q: "y")), daemon=True)
            t.start()
            while not links:
                time.sleep(0.1)
            phone.goto(links[0])
            phone.click("#pair-btn")
            phone.wait_for_selector("#paired:not(.hidden)", timeout=30000)
            t.join(30)
            assert res["r"]["status"] == "paired", res
            print("phone app:", phone.text_content("#crypto"))
            threading.Thread(target=listener.serve, args=(stop,), daemon=True).start()
            phone.reload()                                               # first list, now answered
            phone.wait_for_selector("#cards:not(.hidden)")
            phone.wait_for_selector("#c-empty:not(.hidden)", timeout=30000)
            print("ok phone lists the vault (empty)")

            add_on_phone(phone, "Test Visa", "4242424242424242", "1029", "123", "A Tester")
            print("phone:", wait_msg(phone, "Added Test Visa ••4242"))
            assert store.secret(store.choose()["id"]) == {"number": "4242424242424242", "expiry": "10/29",
                                                         "cvc": "123", "holder": "A Tester"}
            assert phone.locator("#c-ask input").count() == 0, "typed card must not stay on screen"
            add_on_phone(phone, "Test MC", "5555555555554444", "0130", "456")
            wait_msg(phone, "Added Test MC ••4444")
            assert phone.locator("#c-list li").count() == 2

            add_on_phone(phone, "Typo", "4242424242424241", "1029", "123")
            print("phone:", wait_msg(phone, "isn't valid"))
            assert len(store.listing()) == 2 and "4242424242424241" not in phone.text_content("#c-msg")
            phone.click("#c-cancel")

            phone.locator("#c-list li", has_text="Test MC").locator("input[type=radio]").check()
            wait_msg(phone, "Preferred card changed")
            assert store.choose()["card"] == "Test MC"
            print("ok preferred card chosen on the phone:", store.choose()["card"])

            phone.locator("#c-list li", has_text="Test Visa").locator("button").click()
            wait_msg(phone, "Card removed")
            assert [c["card"] for c in store.listing()] == ["Test MC"]
            print("ok card removed from the phone")

            cards_before = store.listing()
            relay_client.put(keys.device()["box"], "cmd", relay_client.envelope("forged-nudge-0001"))
            time.sleep(3)                                                 # list sent, phone answers nothing
            assert store.listing() == cards_before, "a forged nudge changed the vault"
            print("ok a forged nudge only gets the phone its card list; nothing changes")
            browser.close()
        print("all phone card checks passed")
    finally:
        stop.set()
        relay.terminate()


if __name__ == "__main__":
    main()
