"""User-run CLI. Fills take the same request as the MCP tool (site, secret, target, label),
as JSON, and go through the same code. Nothing is ever submitted.

  python -m broker.cli check '{"site": "bank.example.com", "secret": {"from": "user", "what": "one-time code"}}'
  python -m broker.cli fill  '{"site": "bank.example.com", "secret": {"from": "user", "what": "one-time code"}}'

check is a dry run (no approval, no clicks). fill asks for approval on the paired phone or on
this computer (channel.py). One-time setup, run in a terminal: setup (secret store check +
phone pairing), pair, unpair. Card vault: add-card, cards, prefer-card <id>, remove-card <id>,
serve-phone (cards/cli.py).

Prints one JSON line of masked results. Errors print their type only when unexpected.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from . import setup_wizard, spec
from .cards import cli as cards_cli
from .errors import BrokerError, masked


def _args():
    ap = argparse.ArgumentParser(prog="broker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "fill"):
        sub.add_parser(name).add_argument("request", help="JSON: site, secret, target, label")
    for name in ("setup", "pair", "unpair"):
        sub.add_parser(name)
    cards_cli.add_parsers(sub)
    return ap.parse_args()


def _unpair(_a) -> dict:
    from .phone import keys
    keys.forget_device()
    return {"status": "unpaired"}


def _pair(_a) -> dict:
    from .phone import pair
    return pair.pair()


async def _check(a) -> dict:
    from . import inspect_target
    return await inspect_target.check(spec.parse(json.loads(a.request)))


async def _fill(a) -> dict:
    import time
    from . import channel, runner
    s = spec.parse(json.loads(a.request))
    deadline = time.time() + 170
    approver = runner.Expiring(channel.approver(channel.which(), deadline), deadline)
    return await runner.execute(s, approver)


COMMANDS = {"setup": lambda a: setup_wizard.run(), "pair": _pair, "unpair": _unpair,
            "check": lambda a: asyncio.run(_check(a)), "fill": lambda a: asyncio.run(_fill(a)),
            **cards_cli.COMMANDS}


def main():
    a = _args()
    try:
        out = COMMANDS[a.cmd](a)
    except BrokerError as e:
        sys.exit(f"FAIL: {e}")
    except json.JSONDecodeError:
        sys.exit("FAIL: the request isn't valid JSON")
    except Exception as e:  # secrets may be in scope: never print exception details
        sys.exit(f"FAIL: {masked(e)}")
    print(json.dumps(out))
    if a.cmd == "fill":
        print("Nothing was submitted. Review the page before continuing.")


if __name__ == "__main__":
    main()
