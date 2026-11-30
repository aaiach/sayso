"""Per-instance settings. Read from the environment, then `settings.env` in the state directory
(written by `sayso setup`, so your latest setup choice wins), then `.env` at the repo root
(gitignored; copy `.env.example`).
Nothing here is a secret by design (Kerckhoffs): secrets live in the OS keyring, created per
install and never committed."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader."""
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip().strip("\"'")
    return out


_dotenv = _read(ROOT / ".env")


def _path(name: str, default: str) -> Path:
    return Path(os.path.expanduser(os.environ.get(name, _dotenv.get(name, default))))



# Per-instance non-secret state (known sites, settings chosen at setup).
STATE_DIR = _path("BROKER_STATE_DIR", "~/.local/share/credential-broker")
SETTINGS = STATE_DIR / "settings.env"
for _k, _v in {**_dotenv, **_read(SETTINGS)}.items():     # real environment variables win
    os.environ.setdefault(_k, _v)
TRUST_STORE = _path("BROKER_TRUST_STORE", str(STATE_DIR / "known_sites.json"))

# Browser to drive (Chrome DevTools Protocol endpoint, loopback only) and its profile dir.
CDP_URL = os.environ.get("BROKER_CDP", "http://127.0.0.1:9222")
PROFILE = os.path.expanduser(os.environ.get("BROKER_PROFILE", ""))

# Per-instance secrets (the phone-pairing keys): see vault.py.
SECRET_BACKEND = os.environ.get("BROKER_SECRET_BACKEND", "keyring")
KEYRING_SERVICE = os.environ.get("BROKER_KEYRING_SERVICE", "sayso")

# Phone approval: your relay, and which approver to use (see channel.py). RELAY_PORT set: this
# computer hosts the relay itself on 127.0.0.1 (`sayso serve`), reached through Tailscale.
#   auto (default): the paired phone when there is one, else this computer (local mode)
#   phone / local: always that one
RELAY_URL = os.environ.get("BROKER_RELAY_URL", "")
RELAY_PORT = int(os.environ.get("BROKER_RELAY_PORT", "0") or 0)
APPROVER = os.environ.get("BROKER_APPROVER", "auto")
