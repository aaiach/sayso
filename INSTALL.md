# Installing sayso

Written to be followed by you or by your AI agent. Each step says who does it, what to run,
and how to check it worked. Steps marked **you** involve a secret or a tap only you should
see or make: an agent must stop there and ask you.

Works on: Linux, an X11 desktop session, Chrome or Chromium driven over the DevTools protocol.

## 1. Check the machine (agent)

```bash
echo $XDG_SESSION_TYPE          # must print x11 (Wayland is not supported yet)
python3 --version               # 3.11 or newer
command -v uv || command -v pipx
```

Install the two desktop tools sayso uses (typing keystrokes, the local approval dialog):

```bash
sudo apt install xdotool zenity        # Fedora: sudo dnf install xdotool zenity
```

The secret store must work: `python3 -c "import keyring; print(keyring.get_keyring())"`
should name a Secret Service / GNOME Keyring / KWallet backend, not `fail.Keyring`.
On a desktop session this is normally already true.

## 2. Install sayso (agent)

From a clone of this repository:

```bash
uv tool install .                # or: pipx install .
sayso --help                     # check: lists check, fill, setup, pair, serve, mcp, add-card...
```

## 3. Point sayso at the browser the agent drives (agent)

sayso needs that browser's DevTools endpoint and its profile directory. Find them:

```bash
ps -eo args | grep -E -- '--remote-debugging-port' | grep -v grep
```

Read `--remote-debugging-port=<port>` and `--user-data-dir=<dir>` from that line, then check
the endpoint answers: `curl -s http://127.0.0.1:<port>/json/version` prints JSON.
The port must be bound to loopback (the default). If no browser runs with a debugging port,
start the agent's browser with `--remote-debugging-port=9222 --user-data-dir=<a profile dir>`.

Write both to the settings file:

```bash
mkdir -p ~/.local/share/credential-broker
cat >> ~/.local/share/credential-broker/settings.env <<EOF
BROKER_CDP=http://127.0.0.1:<port>
BROKER_PROFILE=<dir>
EOF
```

Every other setting is optional; `.env.example` lists them.

## 4. Choose how approvals reach you (agent asks you)

- **Phone over Tailscale (recommended).** Needs [Tailscale](https://tailscale.com/download)
  signed in on this computer and on the phone, same account. Check: `tailscale status`
  lists both. Nothing runs on a public server.
- **Phone through a relay you host.** See `relay/README.md`; you need its HTTPS address.
- **This computer only.** Desktop notification and dialog, no phone. Weaker: an agent running
  as you could click Approve itself. Nothing more to do: skip to step 6.

For Tailscale, one-time, if it isn't already done (**you**, it needs sudo):

```bash
sudo tailscale set --operator=$USER
```

## 5. Run setup and pair the phone (you)

In your own terminal, not the agent's: the QR code it prints is a one-time secret.

```bash
sayso setup
```

It checks the secret store, sets up the phone connection, installs the background service
(`sayso.service`, a systemd user service) and shows the pairing QR code.

- Tailscale may print a link to turn on **Serve** for your tailnet: open it, enable Serve.
  Leave **Funnel** off: Funnel would put the phone app on the public internet.
- On the phone: Tailscale on, scan the QR code, open the link in Safari (iPhone) or Chrome
  (Android), add it to the Home Screen, open it from there, pair, and check the key
  fingerprint matches on both screens. Allow notifications when asked.

Safe to run again; it asks before replacing a paired phone.

## 6. Connect the agent (agent)

Claude Code:

```bash
claude mcp add --scope user sayso -- sayso mcp
```

Other MCP clients: a stdio server whose command is `sayso mcp`.
Start a new agent session (MCP servers load at session start), then call `sayso_status`.
Check: `approvals_on` is `phone` with `phone: paired (...)`, or `local` if you chose that.

## 7. Check it end to end (agent, then you approve)

```bash
systemctl --user is-active sayso          # active (phone modes)
curl -s https://<computer>.<tailnet>.ts.net/healthz   # ok (Tailscale mode; from the computer)
```

Then a real approval: open any HTTPS page with a text field in the agent's browser and run
`sayso_fill` with `{"from": "user", "what": "one-time code"}` on that field. You get a
notification; approve and type any digits; the result is `filled`.

## 8. Add cards (you, optional)

Never through the agent. Either in a terminal, `sayso add-card` (typed hidden), or in the
phone app's **Cards** section. The first card becomes the preferred one.

## When something fails

| Symptom | Fix |
|---|---|
| `Access denied` / `operator` from tailscale | `sudo tailscale set --operator=$USER` (**you**), then setup again |
| setup waits on "enable Serve" | Open the printed link, enable Serve, keep Funnel off |
| phone app "didn't answer" | `systemctl --user status sayso`; `journalctl --user -u sayso -n 50` |
| `no OS secret store found` | install/unlock gnome-keyring, or `BROKER_SECRET_BACKEND=file` (not encrypted) |
| `no frame on ...` / field not found | the agent's target is wrong: run `sayso_check` and fix the selector |
| keystrokes don't arrive | the desktop is locked, or the session is Wayland |
| relay address changed | run `sayso setup` again: it asks you to pair the phone again |

Uninstall: `systemctl --user disable --now sayso`, `tailscale serve reset`,
`uv tool uninstall sayso`, delete `~/.local/share/credential-broker` and the `sayso` keyring
entries, remove the Home Screen app.
