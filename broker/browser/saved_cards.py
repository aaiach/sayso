"""Cards saved in Chrome, listed so the agent can name one for {"from": "google_card"} instead
of asking the user to type a card. Read from the profile's own database, read-only.

Only what Chrome shows in its autofill menu: the card's name, network and last 4. Not the
expiry: elsewhere the broker treats it as a secret, so here it only skips expired cards. The
tables read here (`masked_credit_cards`: cards saved in the Google account) hold no card
number at all, only the last 4. Cards saved on this device only keep an encrypted number, so
their last 4 can't be read without the keyring: they are not listed.
"""
from __future__ import annotations

import os
import sqlite3
import time

from .. import config

DATABASES = ("Account Web Data", "Web Data")     # account cards (newer Chrome), then older layout
NETWORKS = {"visa": "Visa", "mastercard": "Mastercard", "americanexpress": "American Express",
            "amex": "American Express", "discover": "Discover", "jcb": "JCB",
            "dinersclub": "Diners Club", "unionpay": "UnionPay", "elo": "Elo", "mir": "Mir"}
WINDOWS_EPOCH = 11644473600                       # Chrome times: microseconds since 1601

_QUERY = """SELECT m.nickname, m.product_description, m.network, m.last_four, m.exp_month,
                   m.exp_year, COALESCE(s.use_count, 0), COALESCE(s.use_date, 0)
            FROM masked_credit_cards m LEFT JOIN server_card_metadata s ON s.id = m.id"""


def _network(raw: str) -> str:
    key = (raw or "").lower().removesuffix("cc").replace("_", "").replace(" ", "")
    return NETWORKS.get(key, raw or "card")


def _rows(path: str) -> list[tuple]:
    if not os.path.exists(path):
        return []
    try:   # immutable: no locks, so it works while Chrome has the file open
        con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    except sqlite3.Error:
        return []
    try:
        return con.execute(_QUERY).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _last_used(use_date: int) -> str | None:
    if not use_date:
        return None
    return time.strftime("%Y-%m-%d", time.gmtime(use_date / 1e6 - WINDOWS_EPOCH))


def cards(profile: str | None = None, now: time.struct_time | None = None) -> list[dict]:
    """Unexpired account cards, most used first: [{card, last4, network, uses, last_used}].
    `card` + `last4` are what google_card needs."""
    base = os.path.join(profile or config.PROFILE, "Default")
    now = now or time.localtime()
    seen, out = set(), []
    for db in DATABASES:
        for nick, desc, net, last4, month, year, uses, used in _rows(os.path.join(base, db)):
            if not last4 or (year, month) < (now.tm_year, now.tm_mon):
                continue
            key = (net, last4, month, year)
            if key in seen:
                continue
            seen.add(key)
            network = _network(net)
            out.append({"card": nick or desc or network, "last4": str(last4), "network": network,
                        "uses": uses, "last_used": _last_used(used)})
    return sorted(out, key=lambda c: -c["uses"])
