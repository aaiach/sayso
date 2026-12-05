"""Where a secret may be written — general rules, no per-site allowlist.

- The page must be HTTPS and Chrome must judge it secure (checked in browser/identity.py).
- Every secret may go into the site's own frame or a frame on the same registrable domain
  (login.example.com or pay.example.com on www.example.com). Registrable domains come from the
  Public Suffix List, so two tenants of a shared host (a.github.io, b.github.io) never match;
  IP addresses only match themselves. Frames must be HTTPS (Chrome blocks bad certificates).
- card / cvc may also go into a frame from a known payment provider, and so may a one-time code
  (card checks such as Click to Pay or 3-D Secure ask for it there). Never another foreign frame.

The user's approval (which shows the real origin and certificate) is the per-site decision.
"""
from __future__ import annotations

import ipaddress
from functools import lru_cache

from .errors import BrokerError

# Payment-provider frame hosts. A frame matches if its host equals an entry or ends with
# "." + entry. Extend deliberately: these are the only foreign frames that may receive cards.
PAYMENT_PROVIDERS: tuple[str, ...] = (
    "js.stripe.com",                      # Stripe Elements / Checkout
    "adyen.com",                          # Adyen (checkoutshopper-*.adyen.com)
    "braintreegateway.com",               # Braintree hosted fields
    "checkout.com",                       # Checkout.com Frames
    "squareup.com", "squareupsandbox.com",  # Square
    "paypal.com",                         # PayPal / Braintree card fields
    "recurly.com",                        # Recurly.js
    "chargebee.com",                      # Chargebee
    "worldpay.com", "access.worldpay.com",  # Worldpay
    "mollie.com",                         # Mollie Components
    "pay-iberia-pci.indra-netplus.com",   # Indra card frames (used by some airlines)
    "realexpayments.com",                 # Global Payments / Comercia hosted payment page
    "redsys.es",                          # Redsys (most Spanish banks' card terminals)
    "payment.amadeus.com",                # Amadeus Payment (airline checkouts)
    "cybersource.com",                    # Cybersource Unified Checkout / Flex (Visa)
)

KINDS = ("password", "otp", "text", "file", "card", "cvc")


def _matches(hostname: str, entry: str) -> bool:
    return hostname == entry or hostname.endswith("." + entry)


@lru_cache(maxsize=1)
def _psl():
    from publicsuffixlist import PublicSuffixList    # bundled list, no network
    return PublicSuffixList()


def registrable(hostname: str) -> str:
    """eTLD+1 from the Public Suffix List (private section included); an IP address, a public
    suffix or an unknown single label is its own registrable domain."""
    host = hostname.lower().rstrip(".").split(":")[0] if not hostname.startswith("[") else hostname
    try:
        ipaddress.ip_address(host.strip("[]"))
        return host
    except ValueError:
        pass
    return _psl().privatesuffix(host) or host


def frame_allowed(site: str, frame_url: str, kind: str) -> bool:
    if kind not in KINDS:
        return False
    if not frame_url.startswith("https://"):
        return False
    fh = frame_url.split("/")[2]
    if fh == site:
        return True
    if registrable(fh) == registrable(site):
        return True
    return kind in ("card", "cvc", "otp") and any(_matches(fh, p) for p in PAYMENT_PROVIDERS)


def check(site: str, frame_url: str, kind: str) -> None:
    if not frame_allowed(site, frame_url, kind):
        fh = frame_url.split("/")[2] if "://" in frame_url else frame_url
        raise BrokerError(f"{kind} may not be written into frame {fh} on {site}")
