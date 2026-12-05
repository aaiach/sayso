# sayso

Let AI agents use your passwords, one-time codes and payment cards **without ever seeing
them**. The agent drives the web page; a separate broker types the secret; you approve each
use from your phone with one tap, and type codes or CVCs there when a site asks.

> **Alpha.** Linux (X11) with Chrome. Approvals go to your phone (a Home Screen web app your
> computer serves to it privately over Tailscale), or to a desktop notification on the computer.

## How it works

- **Agent points, broker writes.** The agent finds the login, 2FA or checkout step and asks the
  broker to fill it. The broker checks the site (HTTPS, certificate fingerprint, frame rules),
  gets your approval, and types the secret as real keystrokes. The agent only gets a status.
- **You decide where a card goes.** Passwords only go to the site's own domain. A card or code
  may go into a payment company's frame: known providers are listed, and for any other the
  approval warns you the first time on that site ("goes into a frame from pay.example.net"),
  then remembers your answer. A missing provider never blocks a payment.
- **Secrets you type** at approval time (SMS codes, passwords, card details, CVC) are typed by
  the broker into the field the agent pointed at, as real keystrokes, or chosen in the card's
  expiry dropdowns. The agent never sees them. If a value doesn't get in (a pop-up, a field that
  rejects keystrokes), the broker keeps it for 60 seconds so the agent can fix its target and
  retry, at most 3 times, without asking you to approve and type it again.
- **Private text and files.** Other private values (a passport or ID number, a tax ID) are typed
  the same way, with `"what": "text"` and a label saying what it is. A local file, such as an
  ID scan, can be uploaded into a page's file input with `{"from": "file", "path": ...}`: you
  see its name, folder, size and type, and on approval the broker sets it on the input itself.
  The agent never needs to open the file.
- **Card vault, one approval per payment.** You store cards once in your computer's secret store
  (`sayso add-card`: number, expiry, CVC and name, typed hidden) and pick a
  **preferred card**, used for every payment unless you or the agent name another. The agent
  sees only names and last 4. One approval creates a **grant**: that card, that site and its
  certificate, up to 5 fills within 3 minutes. If the page clears the form or a field fails,
  the agent fills again without asking you; each fill reads the vault and types it as real
  keystrokes. Manage cards with `cards`, `prefer-card <id>`, `remove-card <id>`, or from the
  phone app's **Cards** section: add a card, pick the preferred one, remove one. The phone only
  nudges the computer, which then asks it the usual way; the card travels in the phone's
  encrypted, authenticated answer (Noise KK, like a typed approval code), so only your phone can
  change the vault. It works whenever the computer is on: setup installs a small background
  service.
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

## Set it up (Linux, X11, Chrome)

Follow [`INSTALL.md`](INSTALL.md): step by step, written so your AI agent can do it with you.
The agent does the checks and configuration; you run `sayso setup` in your own terminal to
pair your phone (its QR code is a one-time secret), and add cards yourself.

In short:

```bash
sudo apt install xdotool zenity
uv tool install .           # from a clone of this repo; gives the `sayso` command
sayso setup                 # you: phone connection, background service, pairing
claude mcp add --scope user sayso -- sayso mcp
```

## Use it

From an agent (MCP), the agent gets three tools: `sayso_check` (dry run: is the target right?),
`sayso_fill` (one secret into one field, after your approval) and `sayso_status`. It passes
where the field is (a selector, the frame, "the focused field", split code boxes, or the
expiry's month and year dropdowns) and which secret (a vault card, a Chrome-saved password or
card, or one you type when approving), never a value, never code.

By hand, the same request as JSON, on a page open in that browser:

```bash
sayso check '{"site": "bank.example.com", "secret": {"from": "user", "what": "one-time code"}}'
sayso fill  '{"site": "bank.example.com", "secret": {"from": "user", "what": "one-time code"}}'
```

Approvals go to your phone: a notification, then Approve / Deny, plus any code, password or card
detail you type there.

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

## What it protects, and what it doesn't

**The bar is a desktop password manager's, like 1Password.** sayso runs as you; its keys and
your vault cards sit in the OS keyring, unlocked with your session.

- **Protected:** secrets never pass through the agent: not its prompts, tool results or logs,
  so not the model provider's transcript. Every use shows on your phone with the real site and
  certificate and needs your tap. Only your phone can approve, and only your phone (or you in a
  terminal) can add or change cards. The relay, and anyone on the network, see only ciphertext.
- **Not protected:** code running as you can read what you can: the keyring while your session
  is unlocked, and a field after the broker fills it. That includes an agent with a shell, or one
  running JavaScript in the page it drives. sayso keeps an honest agent from ever holding your
  secrets and makes every use visible; it doesn't contain a hostile program running as you.
  Prefer one-time codes and single-use or merchant-locked virtual cards; run untrusted agents
  in a sandbox without your session.
- **Chrome-saved secrets** live in the profile the agent drives, so for them the approval is a
  go-ahead on record, not a lock. The vault is the locked path.
- **Checked in CI:** a leak test sends marker secrets through every fill path the agent can
  call, including failures, and fails if one appears in a tool result, output, log or state file.
- Machines without an OS keyring can opt into a 0600 file with `BROKER_SECRET_BACKEND=file`
  (not encrypted at rest). Never commit `.env` or the state directory; `.gitignore` covers both.
- The phone's Noise code is our own short implementation, checked against the official Noise
  test vectors and the Python reference library: see
  [`tests/noise_vectors/README.md`](tests/noise_vectors/README.md).

Full protocol and threat model: [`PROTOCOL.html`](PROTOCOL.html).

## License

MIT, see [`LICENSE`](LICENSE).
