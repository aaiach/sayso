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
    assert ok("www.example.com", "https://pay.example.org/", "card")              # other domain: warned
    assert no("www.example.com", "http://pay.example.com/", "card")               # not HTTPS
    assert policy.foreign("www.example.co.uk", "evil.co.uk")                      # public suffix
    assert policy.foreign("shop.github.io", "evil.github.io")                     # other tenant
    assert policy.foreign("10.0.0.1", "20.0.0.1")
    assert not policy.foreign("secure.example.com", "pay.example.com")
    assert not policy.foreign("www.example.com", "js.stripe.com")                 # known provider
    assert not policy.foreign("www.example.com", "prd.payment.amadeus.com")
    assert policy.foreign("www.example.com", "amadeus.com")                       # only its payment hosts
    assert policy.foreign("www.example.com", "payment.amadeus.com.evil.example")


def test_other_kinds():
    assert ok("www.example.com", "https://login.example.com/", "password")
    assert no("www.example.com", "https://js.stripe.com/", "password")             # providers: cards, codes
    assert ok("www.example.com", "https://js.stripe.com/", "otp")
    assert no("www.example.com", "https://js.stripe.com/", "text")
    assert ok("shop.github.io", "https://evil.github.io/", "otp")                 # codes: warned
    assert no("shop.github.io", "https://evil.github.io/", "password")            # never foreign
    assert no("www.example.com", "https://pay.example.org/", "text")
    assert no("www.example.com", "https://pay.example.org/", "file")
    assert no("www.example.com", "https://www.example.com/", "unknown")


if __name__ == "__main__":
    test_registrable()
    test_cards_same_site()
    test_other_kinds()
    print("ok")
