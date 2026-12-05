"""Unit checks for remembered frames: a foreign frame is warned about the first time it is used
on a site, then remembered once the user approves; known providers and the site's own domain
are never warned about.

  python tests/test_trust_frames.py
"""
import os
import tempfile

os.environ["BROKER_TRUST_STORE"] = os.path.join(tempfile.mkdtemp(), "known_sites.json")
from broker import trust_store  # noqa: E402
from broker.browser.identity import Identity  # noqa: E402


def test_frames():
    site = "shop.example.com"
    frames = ["pay.example.com", "js.stripe.com", "pay.example.org", "pay.example.org", "cards.example.net"]
    new = trust_store.new_frames(site, frames)
    assert new == ("pay.example.org", "cards.example.net"), new
    w = trust_store.frame_warnings(site, new)
    assert w[0] == "first time here: this goes into a frame from pay.example.org, not shop.example.com"
    ident = Identity(host=site, subject="CN=shop.example.com", issuer="Test CA", sha256="ab" * 32)
    trust_store.remember(ident, new[:1])
    assert trust_store.new_frames(site, frames) == ("cards.example.net",)
    assert trust_store.new_frames("other.example.com", ["pay.example.org"]) == ("pay.example.org",)
    assert trust_store.warnings(ident) == ()                  # the site itself is remembered too


if __name__ == "__main__":
    test_frames()
    print("ok")
