# sayso

Let AI agents use your passwords, one-time codes and payment cards **without ever seeing
them**. The agent drives the web page; a separate broker types the secret; you approve each
use from your phone with one tap, and type codes or CVCs there when a site asks.

> **Alpha.** Linux (X11) with Chrome. Approvals go to your phone (self-hosted relay + Home
> Screen web app), or, when the agent runs on your own computer, to a desktop notification there.

## How it works

- **Agent points, broker writes.** The agent finds the login, 2FA or checkout step and asks the
  broker to fill it. The broker checks the site (HTTPS, certificate fingerprint, frame rules),
  gets your approval, and types the secret as real keystrokes. The agent only gets a status.
- **Secrets you type** at approval time (SMS codes, passwords, card details, CVC) are typed by
  the broker into the field the agent pointed at, as real keystrokes, or chosen in the card's
  expiry dropdowns. The agent never sees them. If a value doesn't get in (a pop-up, a field that
  rejects keystrokes), the broker keeps it for 60 seconds so the agent can fix its target and
  retry, at most 3 times, without asking you to approve and type it again.
- **Card vault, one approval per payment.** You store cards once in your computer's secret store
  (`python -m broker.cli add-card`: number, expiry, CVC and name, typed hidden) and pick a
  **preferred card**, used for every payment unless you or the agent name another. The agent
  sees only names and last 4. One approval creates a **grant**: that card, that site and its
  certificate, up to 5 fills within 3 minutes. If the page clears the form or a field fails,
  the agent fills again without asking you; each fill reads the vault and types it as real
  keystrokes. Manage cards with `cards`, `prefer-card <id>`, `remove-card <id>`, or from the
  phone app's **Cards** section: add a card, pick the preferred one, remove one. The phone only
  nudges the computer, which then asks it the usual way; the card travels in the phone's
  encrypted, authenticated answer (Noise KK, like a typed approval code), so only your phone can
  change the vault. It works while sayso runs on the computer (an agent session, or
  `python -m broker.cli serve-phone`).
- **Secrets saved in Chrome** (Google Password Manager, Google Pay): the broker checks the site
  and asks you first; the agent then picks the approved entry in Chrome's autofill itself.
  (Chrome-saved secrets sit in the profile the agent drives, so they can't be locked away from it.)
  `sayso_status` lists your saved cards (name and last 4 only) so the agent pays with one of
  them instead of asking you to type a card.
- **No screen reading in the broker:** its checks use the page's own data (site certificate,
  frames, field types, focus), so they work on any screen size, theme or language.
- **Nothing is ever submitted** by the broker. Pressing Log in or Pay stays a separate step.
- **Open by design (Kerckhoffs's principle):** the code, protocol and relay are public;
  security rests only on keys each instance generates for itself.

Phone approval protocol: [`PROTOCOL.html`](PROTOCOL.html).

## Try it (Linux, X11, Chrome)

```bash
sudo apt install xdotool
pip install -e .            # playwright, qrcode, cryptography, mcp
cp .env.example .env        # set your browser's CDP endpoint and profile directory
```

Start Chrome with `--remote-debugging-port=9222 --user-data-dir=<profile>`, open a login or
checkout page, then check the target (dry run), and fill. The request is the same JSON the MCP
tool takes:

```bash
python -m broker.cli check '{"site": "bank.example.com", "secret": {"from": "user", "what": "one-time code"}}'
python -m broker.cli fill  '{"site": "bank.example.com", "secret": {"from": "user", "what": "one-time code"}}'
```

You approve on your paired phone, or on this computer when no phone is paired (see Local mode).

## Use it from an agent (MCP)

```bash
claude mcp add --scope user sayso -e PYTHONPATH=$PWD -- python -m broker.mcp_server
```

The agent gets three tools: `sayso_check` (dry run: is the target right?), `sayso_fill` (one
secret into one field, after your approval) and `sayso_status`. It passes where the field is
(a selector, the frame, "the focused field", split code boxes, or the expiry's month and year
dropdowns) and which secret (a Chrome-saved
password or card, or one you type when approving), never a value, never code. The approval
appears on your phone, or on this computer when no phone is paired.

## Phone approval (alpha)

1. Deploy your relay (`relay/README.md`: Railway, or any Docker host with HTTPS).
2. Put its URL in `.env` as `BROKER_RELAY_URL`.
3. Run `python -m broker.cli setup` in a terminal: it checks the secret store, then shows a
   QR code. Scan it on your phone, add sayso to the Home Screen,
   pair, and confirm the key fingerprint on both screens.

Approvals then go to your phone: a notification, then Approve / Deny, plus any code, password
or card detail you type there.

There is no PIN or authenticator step. Someone holding your unlocked phone already has the apps
and sites it's logged into; a PIN would guard only the same things. The secrets that matter
(CVC, passwords, codes) come from you anyway.

## Local mode (agent on your own computer)

With no phone paired, approvals come up on this computer: a desktop notification with
Approve / Deny, or a small dialog when you need to type a code, CVC or password. No phone,
relay or pairing. Needs a Linux desktop session (freedesktop notifications) and `zenity`.
`BROKER_APPROVER=local` forces it; `sayso_status` tells the agent where approvals go.

Limit: an agent running as you on the same desktop could click Approve itself. Local mode stops
an agent from using a secret without asking, not one set on getting around the check. If that
matters to you, approve from a paired phone instead.

Check it by hand: `PYTHONPATH=. python tests/manual_local_mode.py`.

## Security notes

- **The card vault is as safe as your user session.** It lives in the OS secret store, which
  any program running as you can read, including an agent that has a shell on this computer.
  If agents with a shell run on the machine, don't store cards, or accept that risk.
- The broker's own secrets (the phone-pairing and push keys) live in
  the OS keyring (GNOME Keyring / Secret Service on Linux, Keychain on macOS), encrypted at rest.
  Machines without one can opt into a 0600 file with `BROKER_SECRET_BACKEND=file`.
- Never commit `.env` or anything from the state directory; the repo's `.gitignore` covers both.
- Like desktop password managers, sayso runs as your user and doesn't defend against hostile
  code running as you. Phone approval moves the approval to a separate device.
- The phone's Noise code is our own short implementation; it is checked against the official
  Noise test vectors and against the Python reference library. See
  [`tests/noise_vectors/README.md`](tests/noise_vectors/README.md).
