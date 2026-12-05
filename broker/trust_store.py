"""Remembered site fingerprints (trust on first use). Not a gate: it produces warnings that
the approver shows the user ("first time on this site", "new certificate", "different
issuer"). Certificates rotate routinely (often every 60–90 days), so a new fingerprint from
the same issuer is a notice; a different issuer deserves a closer look. It also remembers the foreign
frames (another domain, not a known payment provider) the user approved a card or code going
into on each site, so the warning about such a frame appears the first time only.

Stored at config.TRUST_STORE (no secrets).
"""
from __future__ import annotations

import json
import os
import time

from . import config, policy
from .browser.identity import Identity

PATH = str(config.TRUST_STORE)


def _load() -> dict:
    try:
        with open(PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def warnings(ident: Identity) -> tuple[str, ...]:
    known = _load().get(ident.host)
    if not known:
        return ("first time on this site",)
    out = []
    if ident.sha256 not in known.get("fingerprints", []):
        out.append("new certificate since last approval")
    if ident.issuer not in known.get("issuers", []):
        out.append(f"different certificate issuer ({ident.issuer}; before: {', '.join(known.get('issuers', []))})")
    return tuple(out)


def new_frames(site: str, frame_hosts) -> tuple[str, ...]:
    """Foreign frames not yet approved on this site, in the order given."""
    known = set(_load().get(site, {}).get("frames", []))
    out = []
    for fh in frame_hosts:
        if fh not in known and fh not in out and policy.foreign(site, fh):
            out.append(fh)
    return tuple(out)


def frame_warnings(site: str, frames: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"first time here: this goes into a frame from {fh}, not {site}" for fh in frames)


def _entry(data: dict, host: str) -> dict:
    return data.setdefault(host, {"first_seen": time.strftime("%Y-%m-%d"), "fingerprints": [], "issuers": []})


def remember(ident: Identity, frames: tuple[str, ...] = ()) -> None:
    """Record a fingerprint the user approved, and the foreign frames the approval covered."""
    data = _load()
    e = _entry(data, ident.host)
    for fh in frames:
        if fh not in e.setdefault("frames", []):
            e["frames"].append(fh)
    if ident.sha256 not in e["fingerprints"]:
        e["fingerprints"].append(ident.sha256)
    if ident.issuer not in e["issuers"]:
        e["issuers"].append(ident.issuer)
    e["last_approved"] = time.strftime("%Y-%m-%d")
    os.makedirs(os.path.dirname(PATH), mode=0o700, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, PATH)
