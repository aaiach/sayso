"""Unit checks, no browser: saved-card listing, the kept-for-retry value, expiry option matching.

  python tests/test_fill_recovery.py
"""
import os
import sqlite3
import tempfile
import time

from broker.browser import saved_cards
from broker.flows import choose, held


def test_saved_cards():
    d = tempfile.mkdtemp()
    os.makedirs(f"{d}/Default")
    con = sqlite3.connect(f"{d}/Default/Account Web Data")
    con.executescript("""
      CREATE TABLE masked_credit_cards (id, nickname, product_description, network, last_four, exp_month, exp_year);
      CREATE TABLE server_card_metadata (id, use_count, use_date);
      INSERT INTO masked_credit_cards VALUES ('a', '', 'Bank Visa', 'visaCC', '4242', 10, 2029),
        ('b', 'Work', '', 'masterCardCC', '4444', 1, 2030), ('c', '', '', 'amexCC', '0005', 1, 2020),
        ('d', '', '', 'americanExpressCC', '1111', 12, 2031);
      INSERT INTO server_card_metadata VALUES ('a', 9, 13440427344954181), ('b', 30, 0), ('d', 1, 0);""")
    con.commit()
    con.close()
    got = saved_cards.cards(d, time.strptime("2026-11", "%Y-%m"))
    assert [c["card"] for c in got] == ["Work", "Bank Visa", "American Express"], got
    assert got[1] == {"card": "Bank Visa", "last4": "4242", "network": "Visa", "uses": 9,
                      "last_used": "2026-11-29"}, got[1]
    assert all("expires" not in c and "number" not in c for c in got)   # nothing secret listed
    assert saved_cards.cards("/nonexistent") == []


def test_held():
    held.forget_all()
    k = held.key("shop.example", "ab12", "pay.example", "card_number")
    assert held.take(k) is None
    assert held.keep(k, "4242424242424242")
    assert held.take(held.key("shop.example", "ffff", "pay.example", "card_number")) is None  # other cert
    first = held.take(k)
    assert first.value == "4242424242424242" and first.left == held.RETRIES
    assert held.take(k) is None                                        # taken once
    prior = first
    for _ in range(held.RETRIES - 1):                                  # failed retries count down
        assert held.keep(k, prior.value, prior)
        prior = held.take(k)
    assert not held.keep(k, prior.value, prior)                        # out of retries
    held.keep(k, "1")
    item = held.take(k)
    assert not held.keep(k, "1", held.Held((time.time() - 1, "1", 3)))  # past the deadline
    assert item.until <= time.time() + held.HOLD_S


def test_expiry_matching():
    m, y = "month", "year"
    assert choose.matches("05", m, 5) and choose.matches("5", m, 5) and choose.matches("May", m, 5)
    assert choose.matches("05 - mayo", m, 5) and choose.matches("mai", m, 5) and choose.matches("Juillet", m, 7)
    assert not choose.matches("Mes", m, 5) and not choose.matches("15", m, 5) and not choose.matches("Mars", m, 5)
    assert choose.matches("2029", y, 29) and choose.matches("29", y, 29) and not choose.matches("2030", y, 29)
    assert not choose.matches("Año", y, 29) and not choose.matches("202", y, 2)
    assert choose._pick(["Mois", "01", "02", "03"], m, 2) == 2
    try:
        choose._pick(["2029", "29"], y, 29)
        raise AssertionError("two matches must be refused")
    except Exception as e:
        assert "2 options" in str(e)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all fill-recovery unit checks passed")
