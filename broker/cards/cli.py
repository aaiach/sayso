"""The user's card commands, run in a terminal (never by the agent):

  python -m broker.cli add-card              prompts for name, number, expiry, CVC, holder
  python -m broker.cli cards                 lists cards (name, network, last 4, preferred)
  python -m broker.cli prefer-card <id>      the card used when the agent names none
  python -m broker.cli remove-card <id>
  python -m broker.cli serve-phone           answer the phone's card screen (when no agent runs)

Number, expiry and CVC are read with getpass: not echoed, not in shell history or arguments.
"""
from __future__ import annotations

import getpass

from . import store


def add_card(_args=None) -> dict:
    name = input("Card name (as you call it, e.g. Personal Visa): ")
    number = getpass.getpass("Card number (hidden): ")
    expiry = getpass.getpass("Expiry MM/YY (hidden): ")
    cvc = getpass.getpass("Security code / CVC (hidden): ")
    holder = input("Name on card (optional): ")
    try:
        return {"status": "added", **store.add(name, number, expiry, cvc, holder)}
    finally:
        number = expiry = cvc = None


def cards(_args=None) -> dict:
    return {"cards": store.listing()}


def prefer_card(args) -> dict:
    store.prefer(args.id)
    return {"status": "preferred", "cards": store.listing()}


def remove_card(args) -> dict:
    store.remove(args.id)
    return {"status": "removed", "cards": store.listing()}


def serve_phone(_args=None) -> dict:
    from ..phone import listener
    print("Answering the phone's card screen. Ctrl-C to stop.")
    try:
        listener.serve()
    except KeyboardInterrupt:
        pass
    return {"status": "stopped"}


COMMANDS = {"serve-phone": serve_phone, "add-card": add_card, "cards": cards, "prefer-card": prefer_card,
            "remove-card": remove_card}


def add_parsers(sub) -> None:
    sub.add_parser("add-card")
    sub.add_parser("serve-phone")
    sub.add_parser("cards")
    for name in ("prefer-card", "remove-card"):
        sub.add_parser(name).add_argument("id", help="the card's id, from `cards`")
