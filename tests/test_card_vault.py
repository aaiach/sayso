"""Unit checks, no browser: card validation, the vault store with a preferred card, and what
one approval allows (grants: vault cards and the typed-value retry).
Uses a throwaway file store (never the real keyring). Test card numbers only.

  python tests/test_card_vault.py
"""
import os
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="sayso-vault-")
os.environ.update(BROKER_SECRET_BACKEND="file", BROKER_STATE_DIR=TMP)

from broker.approval import grants  # noqa: E402
from broker.cards import check, store  # noqa: E402
from broker.errors import BrokerError  # noqa: E402

VISA, MC, AMEX = "4242424242424242", "5555555555554444", "378282246310005"


def refused(fn, *a, has=""):
    try:
        fn(*a)
    except BrokerError as e:
        assert has in str(e), e
        for secret in (VISA, MC, AMEX):
            assert secret not in str(e)
        return
    raise AssertionError(f"{fn.__name__}{a} should be refused")


def test_check():
    now = time.strptime("2026-11", "%Y-%m")
    assert check.number("4242 4242 4242 4242") == VISA
    refused(check.number, "4242424242424241", has="isn't valid")
    assert [check.network(n) for n in (VISA, MC, AMEX, "2221000000000009")] == \
        ["Visa", "Mastercard", "American Express", "Mastercard"]
    assert check.expiry("1029", now) == "10/29" and check.expiry("10/2029", now) == "10/29"
    assert check.expiry("11/26", now) == "11/26"
    refused(check.expiry, "10/26", now, has="expired")
    refused(check.expiry, "13/29", now, has="MM/YY")
    assert check.cvc("123", VISA) == "123" and check.cvc("1234", AMEX) == "1234"
    refused(check.cvc, "123", AMEX, has="4 digits")


def test_store_and_preferred():
    refused(store.choose, has="no card in the vault")
    a = store.add("Main Visa", VISA, "10/29", "123", "A Tester")
    b = store.add("", MC, "01/30", "456")
    assert a["preferred"] and not b["preferred"] and b["card"] == "Mastercard"
    listing = store.listing()
    assert [c["last4"] for c in listing] == ["4242", "4444"]
    assert all(set(c) == {"id", "card", "network", "last4", "preferred"} for c in listing)
    assert store.choose()["id"] == a["id"]                       # preferred by default
    assert store.choose(last4="4444")["id"] == b["id"]
    assert store.choose("main visa")["id"] == a["id"]
    refused(store.choose, "Nope", has="0 vault cards")
    store.prefer(b["id"])
    assert store.choose()["id"] == b["id"]
    assert store.secret(a["id"]) == {"number": VISA, "expiry": "10/29", "cvc": "123", "holder": "A Tester"}
    store.remove(b["id"])                                        # preferred goes to the next card
    assert store.choose()["id"] == a["id"]
    refused(store.secret, b["id"], has="missing")
    refused(store.prefer, "zzz", has="no card")
    index = open(f"{TMP}/secrets.json").read()
    assert index.count(VISA) == 1 and MC not in index            # number only in the card entry


def test_grants():
    grants.forget_all()
    k = grants.key("shop.example", "ab", "vault", "c1")
    assert grants.use(k) is None
    grants.create(k, grants.VAULT)
    for other in (grants.key("shop.example", "ff", "vault", "c1"),       # other certificate
                  grants.key("other.example", "ab", "vault", "c1"),      # other site
                  grants.key("shop.example", "ab", "vault", "c2")):      # other card
        assert grants.use(other) is None
    fills = grants.VAULT[1]
    assert [grants.use(k).fills_left for _ in range(fills)] == list(range(fills - 1, -1, -1))
    assert grants.use(k) is None                                         # used up
    grants.create(k, grants.VAULT).until = time.time() - 1
    assert grants.use(k) is None                                         # expired
    assert "5 fills" in grants.describe() and "3 min" in grants.describe()
    t = grants.key("shop.example", "ab", "typed", "pay.example", "cvc")  # typed-value retry
    grants.create(t, grants.TYPED_RETRY, "123")
    g = grants.use(t)
    assert g.value == "123" and g.fills_left == grants.TYPED_RETRY[1] - 1
    grants.end(t)
    assert grants.use(t) is None                                         # value dropped


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all card-vault unit checks passed")
