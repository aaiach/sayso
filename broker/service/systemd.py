"""The systemd user unit that keeps `sayso serve` running: starts at login, restarts if it
stops. Linux only for now (launchd on macOS later)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from .. import config
from ..errors import BrokerError

NAME = "sayso.service"
UNIT = Path.home() / ".config/systemd/user" / NAME


def _ctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def available() -> bool:
    return shutil.which("systemctl") is not None and _ctl("is-system-running").stdout.strip() != "offline"


def unit() -> str:
    return f"""[Unit]
Description=sayso: answers your phone, hosts the relay when using Tailscale
After=network-online.target

[Service]
ExecStart={sys.executable} -m broker.cli serve
Environment=PYTHONPATH={config.ROOT}
WorkingDirectory={config.ROOT}
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
"""


def install() -> None:
    """Writes the unit and (re)starts it, so it runs the code and settings now on disk."""
    if not available():
        raise BrokerError("no systemd user session: run `sayso serve` yourself and keep it running")
    UNIT.parent.mkdir(parents=True, exist_ok=True)
    UNIT.write_text(unit())
    for args in (("daemon-reload",), ("enable", NAME), ("restart", NAME)):
        r = _ctl(*args)
        if r.returncode:
            raise BrokerError(f"systemctl --user {' '.join(args)} failed: {r.stderr.strip()[:200]}")


def active() -> bool:
    return _ctl("is-active", NAME).stdout.strip() == "active"
