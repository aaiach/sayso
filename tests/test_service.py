"""Unit checks for the background service, no browser, no Tailscale needed: settings saved by
setup are read back, the systemd unit runs `sayso serve`, and `serve` hosts the relay on
127.0.0.1 only. Throwaway state directory.

  python tests/test_service.py
"""
import os
import socket
import subprocess
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="sayso-service-")
os.environ.update(BROKER_STATE_DIR=TMP, BROKER_SECRET_BACKEND="file")

import httpx  # noqa: E402

from broker import config  # noqa: E402
from broker.service import settings, systemd  # noqa: E402

PORT = 8791
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith("BROKER_")}   # what a fresh start sees
CLEAN.update(BROKER_STATE_DIR=TMP, BROKER_SECRET_BACKEND="file", PYTHONPATH=str(config.ROOT))


def test_settings():
    open(config.SETTINGS, "w").write("BROKER_OTHER=keep\nBROKER_RELAY_URL=old\n")
    settings.save(relay_url="https://pc.tailnet.ts.net", relay_port=PORT)
    settings.save(relay_port=PORT)
    lines = open(config.SETTINGS).read().splitlines()
    assert lines == ["BROKER_OTHER=keep", "BROKER_RELAY_URL=https://pc.tailnet.ts.net",
                     f"BROKER_RELAY_PORT={PORT}"], lines
    out = subprocess.run([sys.executable, "-c", "from broker import config as c; print(c.RELAY_URL, c.RELAY_PORT)"],
                         env=CLEAN, capture_output=True, text=True).stdout.split()   # beats .env
    assert out == ["https://pc.tailnet.ts.net", str(PORT)], out


def test_unit():
    u = systemd.unit()
    assert f"ExecStart={sys.executable} -m broker.cli serve" in u and "Restart=always" in u


def test_serve_loopback_only():
    env = {**CLEAN, "BROKER_RELAY_URL": "", "BROKER_RELAY_PORT": str(PORT)}
    p = subprocess.Popen([sys.executable, "-m", "broker.cli", "serve"], env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                if httpx.get(f"http://127.0.0.1:{PORT}/healthz", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            raise AssertionError("serve didn't come up")
        assert "Content-Security-Policy" in httpx.get(f"http://127.0.0.1:{PORT}/").headers
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:   # this machine's network address
            u.connect(("192.0.2.1", 9))                                 # (no packet is sent)
            lan = u.getsockname()[0]
        try:
            httpx.get(f"http://{lan}:{PORT}/healthz", timeout=1)
            raise AssertionError(f"reachable on {lan}")
        except httpx.ConnectError:
            pass
        out = subprocess.run(["ss", "-ltn", f"sport = :{PORT}"], capture_output=True, text=True).stdout
        assert f"127.0.0.1:{PORT}" in out and f"0.0.0.0:{PORT}" not in out, out
    finally:
        p.terminate()
        p.wait(10)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all service unit checks passed")
