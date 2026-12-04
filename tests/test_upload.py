"""Unit checks for file uploads, no browser: what the user is shown about the file, the
checks on the path, the request spec, and the frame rule.

  python tests/test_upload.py
"""
import os
import tempfile

from broker import policy, spec
from broker.errors import BrokerError
from broker.flows import upload


def refused(fn, *args) -> str:
    try:
        fn(*args)
    except BrokerError as e:
        return str(e)
    raise AssertionError(f"{fn.__name__}{args} was not refused")


def test_file_facts():
    d = tempfile.mkdtemp()
    path = os.path.join(d, "scan.pdf")
    with open(path, "wb") as f:
        f.write(b"%PDF-1.4 test" * 200)
    got = upload.file_facts(path)
    assert {k: got[k] for k in ("name", "size", "type")} == {
        "name": "scan.pdf", "size": 2600, "type": "application/pdf"}, got
    assert upload.describe(got).startswith("file scan.pdf (2 KB, application/pdf) from "), got
    os.symlink(path, os.path.join(d, "link.pdf"))
    assert upload.file_facts(os.path.join(d, "link.pdf"))["name"] == "scan.pdf"  # shows the real file
    open(os.path.join(d, "empty.png"), "w").close()
    assert "absolute" in refused(upload.file_facts, "scan.pdf")
    assert "not a file" in refused(upload.file_facts, d)
    assert "not a file" in refused(upload.file_facts, os.path.join(d, "missing.pdf"))
    assert "bytes" in refused(upload.file_facts, os.path.join(d, "empty.png"))


def test_spec():
    ok = spec.parse({"site": "example.com", "secret": {"from": "file", "path": "/x/a.pdf"},
                     "target": {"selector": "input[type=file]"}, "label": "ID scan"})
    assert spec.label(ok) == "ID scan"
    assert "path" in refused(spec.parse, {"site": "example.com", "secret": {"from": "file"},
                                          "target": {"selector": "input"}})
    assert "selector" in refused(spec.parse, {"site": "example.com",
                                              "secret": {"from": "file", "path": "/x/a.pdf"}})


def test_frames():
    assert policy.frame_allowed("www.example.com", "https://upload.example.com/x", "file")
    assert not policy.frame_allowed("www.example.com", "https://js.stripe.com/x", "file")
    assert not policy.frame_allowed("www.example.com", "http://www.example.com/x", "file")


if __name__ == "__main__":
    test_file_facts()
    test_spec()
    test_frames()
    print("ok")
