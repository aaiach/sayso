"""Dry run for the agent: what the broker sees at a target, without approval, clicks or
secrets. Lets the agent iterate on a difficult page before asking the user anything."""
from __future__ import annotations

from . import spec as sp, trust_store
from .browser import cdp, identity, target as tg
from .errors import BrokerError
from .flows import fields, saved, upload, vault_card


async def _field_facts(frame, loc) -> dict:
    f = await tg.facts(loc)
    m = await cdp.masked(loc)
    return {"frame": cdp.host(frame.url), "tag": f["tag"].lower(), "type": f["type"] or "text",
            "name": f["name"], "id": f["id"], "autocomplete": f["autocomplete"], "empty": not m["filled"]}


async def _dropdown_facts(frame, loc) -> dict:
    f = await tg.facts(loc)
    return {"frame": cdp.host(frame.url), "tag": f["tag"].lower(), "name": f["name"], "id": f["id"],
            "kind": "native select" if f["tag"] == "SELECT" else "custom (clicked open)"}


async def check(s: sp.FillSpec) -> dict:
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(cdp.CDP_URL)
        page = await cdp.find_page(browser, s.site)
        tabs = sum(1 for c in browser.contexts for pg in c.pages if cdp.host(pg.url) == s.site)
        ident = await identity.read(page)
        if ident.host != s.site:
            raise BrokerError(f"tab is on {ident.host}, not {s.site}")
        out = {"status": "ok", "tabs_on_site": tabs,
               "site": {"host": ident.host, "issuer": ident.issuer, "sha256": ident.sha256[:16],
                        "warnings": list(trust_store.warnings(ident))}}
        src = s.secret["from"]
        t = None if src == "vault" else s.tgt
        if src == "vault":
            from .cards import store
            c = store.choose(s.secret.get("card"), s.secret.get("last4"))
            out["card"] = f"{c['card']} ••{c['last4']}"
            for part, (frame, field) in (await vault_card.locate(page, s.parts)).items():
                out[part] = (dict(zip(("month", "year"), [await _dropdown_facts(frame, d) for d in field]))
                             if isinstance(field, tuple) else await _field_facts(frame, field))
        elif src in ("google_password", "google_card"):
            frame, field, _ = await saved.locate(page, t, src)
            out["field"] = await _field_facts(frame, field)
        elif src == "file":
            f = upload.file_facts(s.secret["path"])
            frame, loc = await upload.locate(page, t)
            facts = await tg.facts(loc)
            out["field"] = {"frame": cdp.host(frame.url), "tag": "input", "type": "file",
                            "name": facts["name"], "id": facts["id"], "visible": await loc.is_visible(),
                            "files_now": len(await upload.chosen(loc))}
            out["file"] = {k: f[k] for k in ("name", "folder", "size", "type")}
        elif t.chrome_prompt:
            out["chrome_prompt"] = "not checked until fill (needs Chrome active, nothing focused)"
        else:
            frame, field, _ = await fields.locate(page, t, s.secret["what"])
            if isinstance(field, tuple):
                out["month"], out["year"] = [await _dropdown_facts(frame, d) for d in field]
            elif isinstance(field, list):
                out["boxes"] = [await _field_facts(frame, b) for b in field]
            else:
                out["field"] = await _field_facts(frame, field)
        return out
