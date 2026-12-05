"""Unit checks for the frame rule: which frames may receive which secrets.

  python tests/test_policy.py
"""
from broker import policy

ok, no = policy.frame_allowed, lambda *a: not policy.frame_allowed(*a)


def test_registrable():
    assert policy.registrable("secure.shop.example.com") == "example.com"
    assert policy.registrable("www.example.co.uk") == "example.co.uk"
    assert policy.registrable("a.github.io") == "a.github.io"         # private suffix: one tenant each
    assert policy.registrable("github.io") == "github.io"
    assert policy.registrable("127.0.0.1") == "127.0.0.1" != policy.registrable("10.0.0.1")
    assert policy.registrable("WWW.Example.COM.") == "example.com"


def test_cards_same_site():
    assert ok("secure.example.com", "https://pay.example.com/x?y", "card")
    assert ok("secure.example.com", "https://pay.example.com/x", "cvc")
    assert ok("www.example.co.uk", "https://payments.example.co.uk/", "card")
    assert ok("shop.example.com", "https://js.stripe.com/v3/", "card")             # provider list kept
    assert no("www.example.com", "https://pay.example.org/", "card")              # other domain
    assert no("www.example.com", "http://pay.example.com/", "card")               # not HTTPS
    assert no("www.example.co.uk", "https://evil.co.uk/", "card")                 # public suffix
    assert no("shop.github.io", "https://evil.github.io/", "card")                # other tenant
    assert no("10.0.0.1", "https://20.0.0.1/", "card")
    assert ok("www.example.com", "https://prd.payment.amadeus.com/checkout/pan.html", "card")
    assert ok("www.example.com", "https://up.cybersource.com/uc/v1/x", "cvc")
    assert no("www.example.com", "https://amadeus.com/", "card")                  # only its payment hosts
    assert no("www.example.com", "https://payment.amadeus.com.evil.example/", "card")


def test_other_kinds():
    assert ok("www.example.com", "https://login.example.com/", "password")
    assert no("www.example.com", "https://js.stripe.com/", "password")             # providers: cards, codes
    assert ok("www.example.com", "https://js.stripe.com/", "otp")
    assert no("www.example.com", "https://js.stripe.com/", "text")
    assert no("shop.github.io", "https://evil.github.io/", "otp")
    assert no("www.example.com", "https://www.example.com/", "unknown")


if __name__ == "__main__":
    test_registrable()
    test_cards_same_site()
    test_other_kinds()
    print("ok")
