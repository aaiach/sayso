"""Writes the settings `sayso setup` chose to `settings.env` in the state directory (read by
config.py at the next start). Never secrets: only where things are."""
from __future__ import annotations

from .. import config


def save(**values: str | int) -> None:
    """Sets BROKER_<NAME>=value for each name; other lines are kept."""
    keys = {f"BROKER_{k.upper()}": str(v) for k, v in values.items()}
    try:
        lines = config.SETTINGS.read_text().splitlines()
    except FileNotFoundError:
        lines = []
    kept = [l for l in lines if l.split("=", 1)[0].strip() not in keys]
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    config.SETTINGS.write_text("\n".join(kept + [f"{k}={v}" for k, v in keys.items()]) + "\n")
