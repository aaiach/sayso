"""MCP tools for agents: check a target, fill one secret, see where approvals go.

The agent does everything about the page (navigation, multi-step flows, clicks, retries) and
calls sayso_fill once per secret, at the moment it's needed. No argument carries a secret and
no result contains one. Nothing is ever submitted.
"""
from __future__ import annotations

import asyncio

from mcp.server.mcpserver import MCPServer

import time

from .. import channel, config, inspect_target, runner, spec as sp
from ..errors import BrokerError, masked

TARGET_DOC = """target says where the secret goes (locations only, never code), one of:
  {"selector": "#password"}                    CSS or Playwright selector, must match exactly 1 visible field
  {"selector": "input[name=cardnumber]", "frame": "js.stripe.com"}   field inside an iframe
  {"focused": true}                            the field the agent just clicked (custom widgets)
  {"boxes": "input.otp-digit"}                 split code boxes, one character each (from=user codes)
  {"chrome_prompt": true}                      Chrome's own "Enter the CVC" prompt you see open (from=user, cvc)
  {"month": "#exp-month", "year": "#exp-year"} expiry as two dropdowns, native <select> or custom
                                               (from=user, expiry); the broker opens and picks them
  {} or omitted                                standard field for that secret (autocomplete hints)"""

SECRET_DOC = """secret says which secret, one of:
  {"from": "vault"}  or  {"from": "vault", "card": "Personal Visa", "last4": "1234"}
      USE THIS FOR CARD PAYMENTS when sayso_status lists vault_cards. Without card/last4 the
      user's PREFERRED card is used; name another only if the user asked for it. One call
      fills the whole card: target is one target per field, any of
      {"number": {...}, "expiry": {...} or {"month": ..., "year": ...}, "cvc": {...}, "name": {...}}.
      One approval allows several fills on this site for a few minutes ("grant" in the
      result): if a field fails or the page clears the form, call again, no new approval.
  {"from": "google_card", "card": "My Visa", "last4": "4242"}
      Otherwise, when sayso_status lists saved_cards: take card and last4
      from there (most used first; ask the user which one only if it's unclear). APPROVAL ONLY. On "approved", open Chrome's autofill on that field
      yourself and pick exactly that entry. If Chrome then asks for the CVC, call again with
      {"from": "user", "what": "cvc"} and target {"chrome_prompt": true}.
  {"from": "google_password", "username": "user@example.com"}
  {"from": "user", "what": "one-time code" | "password" | "cvc" | "card_number" | "expiry" | "text"}
      the user types it when approving; the broker types it into the target. "text" is any
      other private value (passport / ID number, tax ID, date of birth...) for a text field the
      agent targets: label must say what it is, e.g. 'Iberia claim, passport number'. If it doesn't
      get in (status partial, or an error), the approved value is kept for 60 s: fix the
      target and call again for the same secret; the user isn't asked again.
  {"from": "file", "path": "/absolute/path/to/scan.pdf"}
      UPLOAD a local file (an ID or passport scan, a certificate...) into a file input, with
      target {"selector": "input[type=file]"} (+ "frame"); the input may be hidden. The user
      sees the file's name, folder, size and type and approves; the broker sets the file
      itself (status "uploaded"). Never open or read the file yourself: it isn't needed."""

mcp = MCPServer("sayso", instructions=(
    "Fill passwords, one-time codes, cards and private text, and upload files (ID scans), without seeing them. You drive the page; call "
    "sayso_check to verify a target (no approval needed), then sayso_fill once per secret. "
    "For a card payment, call sayso_status first: pay with the vault (from=vault, the user's "
    "preferred card by default) when vault_cards lists one, else a Chrome-saved card "
    "(google_card); have the user type a card only as a last resort. The user approves each fill. Nothing is submitted: press Log in / Continue yourself, "
    "and never press Pay without the user's explicit yes in chat."))
_one_at_a_time = asyncio.Lock()


def _spec(site: str, secret: dict, target: dict | None, label: str = ""):
    return sp.parse({"site": site, "secret": secret, "target": target or {}, "label": label})


@mcp.tool(description="Dry run, no approval, no clicks: resolve the target on the open tab and "
          "report the site (host, certificate issuer, first-visit warnings) and the field found "
          "(frame, tag, type, name, id, autocomplete, empty). Use it to get the target right.\n\n"
          f"site: host of the open tab.\n{TARGET_DOC}\n{SECRET_DOC}")
async def sayso_check(site: str, secret: dict, target: dict | None = None) -> dict:
    try:
        return await inspect_target.check(_spec(site, secret, target))
    except BrokerError as e:
        return {"status": "refused", "reason": str(e)}
    except Exception as e:
        return {"status": "error", "reason": masked(e)}


@mcp.tool(description="Fill ONE secret into ONE target on the open tab, after the user approves "
          "(one approval per call, ~2 min to answer). The broker re-checks the site and field, "
          "types real keystrokes, and returns only a status: filled | partial | approved (Chrome-"
          "saved secrets: you pick the entry) | uploaded (files) | denied | timeout | refused | error, with a reason "
          "you can act on (e.g. retarget and retry). It never submits.\n\n"
          f"site: host of the open tab.\n{TARGET_DOC}\n{SECRET_DOC}\n"
          "label: what the user sees on the approval card (e.g. 'Example login, SMS code').")
async def sayso_fill(site: str, secret: dict, target: dict | None = None, label: str = "") -> dict:
    try:
        s = _spec(site, secret, target, label)
    except BrokerError as e:
        return {"status": "refused", "reason": str(e)}
    async with _one_at_a_time:
        try:
            where = channel.which()
            deadline = time.time() + 170
            approver = runner.Expiring(channel.approver(where, deadline), deadline)
        except BrokerError as e:
            return {"status": "refused", "reason": str(e)}
        out = await asyncio.to_thread(lambda: asyncio.run(runner.execute(s, approver)))
        extra = {"push": approver.inner.push_status} if where == channel.PHONE else {}
        return {**out, "approved_on": where, **extra}


@mcp.tool(description="Where approvals go (the user's paired phone or this computer; tell the "
          "user where to look); the vault cards (name, last 4, which one is preferred) for "
          "{\"from\": \"vault\"}; and the cards saved in Chrome (name, last 4; most used "
          "first) for {\"from\": \"google_card\"}. Call it before any card payment.")
async def sayso_status() -> dict:
    from ..browser import saved_cards
    from ..cards import store
    from ..phone import keys
    dev = keys.device()
    try:
        where = channel.which()
    except BrokerError as e:
        where = f"none: {e}"
    return {"approvals_on": where, "phone": f"paired ({dev['name']})" if dev else "not paired",
            "relay": "set" if config.RELAY_URL else "not set", "secrets_in": config.SECRET_BACKEND,
            "vault_cards": _vault_cards(store), "saved_cards": saved_cards.cards()}


def _vault_cards(store) -> list | str:
    try:
        return [{k: c[k] for k in ("card", "network", "last4", "preferred")} for c in store.listing()]
    except BrokerError as e:
        return f"unavailable: {e}"


def main() -> None:
    mcp.run("stdio")
