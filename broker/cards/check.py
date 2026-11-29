"""Validation of a card the user adds, before it's stored. Messages never echo the value."""
from __future__ import annotations

import re
import time

from ..errors import BrokerError


def luhn(number: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def network(number: str) -> str:
    if number.startswith("4"):
        return "Visa"
    if number[:2] in ("34", "37"):
        return "American Express"
    if 51 <= int(number[:2]) <= 55 or 2221 <= int(number[:4]) <= 2720:
        return "Mastercard"
    if number.startswith(("6011", "65")):
        return "Discover"
    return "card"


def number(value: str) -> str:
    n = re.sub(r"[\s\-]", "", value)
    if not re.fullmatch(r"\d{12,19}", n) or not luhn(n):
        raise BrokerError("that card number isn't valid (check the digits)")
    return n


def expiry(value: str, now: time.struct_time | None = None) -> str:
    """'MM/YY' from 'MM/YY', 'MMYY', 'MM/YYYY' or 'MM-YY'; refuses expired cards."""
    m = re.fullmatch(r"(0[1-9]|1[0-2])\s*[/\-]?\s*(\d{2}|\d{4})", value.strip())
    if not m:
        raise BrokerError("expiry must look like MM/YY")
    month, year = int(m.group(1)), int(m.group(2)) % 100
    now = now or time.localtime()
    if (2000 + year, month) < (now.tm_year, now.tm_mon):
        raise BrokerError("that card has expired")
    return f"{month:02d}/{year:02d}"


def cvc(value: str, card_number: str) -> str:
    v = value.strip()
    want = 4 if network(card_number) == "American Express" else 3
    if not re.fullmatch(rf"\d{{{want}}}", v):
        raise BrokerError(f"the security code should be {want} digits")
    return v
