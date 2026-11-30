"""`sayso serve`: the background process (run by the systemd user unit, see systemd.py).
Answers the phone's Cards screen, and when this computer hosts the relay (RELAY_PORT, reached
through `tailscale serve`), serves it on 127.0.0.1 only: never on a network address."""
from __future__ import annotations

import threading

from .. import config
from ..phone import listener


def run() -> None:
    stop = threading.Event()
    if not config.RELAY_PORT:
        listener.serve(stop)                    # relay elsewhere (e.g. Railway): only the listener
        return
    import uvicorn
    from relay.app import app
    listener.start_background(stop)
    try:
        uvicorn.run(app, host="127.0.0.1", port=config.RELAY_PORT, log_level="warning",
                    access_log=False)           # no access log: mailbox ids stay out of logs
    finally:
        stop.set()
