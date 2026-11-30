# sayso relay

Keyless and stateless: serves the phone app and forwards encrypted messages between your broker
and your paired phone through short-lived mailboxes. It holds no keys and can't read or approve
anything (see `../PROTOCOL.html`).

**With Tailscale you don't deploy anything:** `sayso setup` runs this relay on your computer
(127.0.0.1 only) and serves it to your own devices with `tailscale serve`. Host it yourself only
without Tailscale: it needs HTTPS (phones require it for the app, its crypto and notifications)
and no configuration.

- **Railway:** new service from this repo, root directory `relay/` (it builds the Dockerfile).
  Then generate a domain, run `sayso setup`, choose "relay I host" and give it `https://<your-domain>`.
- **Docker anywhere:** `docker build -t sayso-relay relay/ && docker run -p 8080:8080 sayso-relay`
  behind any HTTPS proxy.
- **Locally (tests):** `uvicorn relay.app:app --port 8787` from the repo root.
