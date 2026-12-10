"""The typed-value check: a field holding something other than what was typed is not filled
(e.g. "!" arriving as "1"), while site formatting and masked displays don't count against it.

  PYTHONPATH=. python tests/test_typed_match.py
"""
from broker.browser.cdp import same
from broker.desktop.keymap import keysym
from broker.flows.write import _checked

assert same("test!?Ab1", "test!?Ab1") is True
assert same("test1?Ab1", "test!?Ab1") is False                    # the fr,us swap
assert same("ZA77", "ZQ77") is False
assert same("4242 4242 4242 4242", "4242424242424242") is True    # card formatting
assert same("12 / 28", "1228") is True                            # expiry formatting
assert same("•••• 4242", "4242424242424242") is None              # masked display: unknown
assert same("", "x") is False

assert _checked({"filled": True, "length": 9, "same": False}) == {"filled": False, "length": 9, "mismatch": True}
assert _checked({"filled": True, "length": 9, "same": True}) == {"filled": True, "length": 9}
assert _checked({"filled": True, "length": 9, "same": None}) == {"filled": True, "length": 9}

assert keysym("!") == 0x21 and keysym("é") == 0xE9 and keysym("€") == 0x10020AC
print("ok")
