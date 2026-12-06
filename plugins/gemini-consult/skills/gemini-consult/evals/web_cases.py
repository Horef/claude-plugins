"""Evals for the web backend (backend_web.py + cdp.py) against evals/fake_gemini.html in headless Chrome.

Each case_* takes a temp dir (GCONSULT_HOME points at <tmp>/home). Cases that need Chrome raise NotRun when no Chrome
binary is found. Chrome runs headless with a throw-away profile in the temp dir on a free port and is killed after
every case; the fake page is served from a local http.server (clipboard APIs need http://localhost, not file://).
"""
from __future__ import annotations

import contextlib
import functools
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from run import NotRun

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import backend_web  # noqa: E402
import cdp  # noqa: E402
from gc_common import BackendError, BackendUnavailable, Request  # noqa: E402

# What fake_gemini.html answers (markdown), without the trailing "Prompt-chars" line.
EXPECTED = """\
# Fake title

A paragraph with **bold**, *italic*, `code` and a [link](https://example.com/).

- item one
- item two
  - nested

```python
print("hi")
```

| a | b |
| --- | --- |
| 1 | 2 |"""


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@contextlib.contextmanager
def web_env(tmp: Path, query: str = "", **web):
    """Yield a cfg dict for the fake page (+ query); serve the page, start/stop headless Chrome around the case."""
    if not backend_web.find_chrome({}):
        raise NotRun("no Chrome binary found (set web.chrome / install Google Chrome)")
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(HERE)))
    except OSError as e:
        raise NotRun(f"cannot open a local port: {e}") from e
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    profile = tmp / "test-profile"
    profile.mkdir(parents=True, exist_ok=True)
    (profile / backend_web.MARKER).write_text("{}")
    w = {"enabled": True, "url": f"http://localhost:{httpd.server_address[1]}/fake_gemini.html{query}",
         "port": _free_port(), "profile_dir": str(profile), "min_interval_s": 0, "headless": True,
         "stable_s": 0.6, "poll_ms": 100, "page_load_s": 15, "prompt_wait_s": 10, "send_wait_s": 10,
         "upload_settle_s": 0.2}
    w.update(web)
    cfg = {"web": w}
    try:
        yield cfg
    finally:
        try:
            backend_web.shutdown(cfg)
        finally:
            subprocess.run(["pkill", "-f", f"--user-data-dir={profile}"], capture_output=True)
            httpd.shutdown()
            httpd.server_close()


def _req(tmp: Path, prompt: str = "Hello\nworld", attachments=(), model=None, timeout_s: int = 60) -> Request:
    run_dir = tmp / "run"
    run_dir.mkdir(exist_ok=True)
    return Request(prompt=prompt, brief=prompt, text_files=[], attachments=list(attachments), model=model,
                   run_dir=run_dir, run_id="20260101-000000-abcd", timeout_s=timeout_s)


def _log(tmp: Path) -> str:
    p = tmp / "run" / "log.txt"
    return p.read_text() if p.exists() else ""


def _prompt_chars(prompt: str) -> str:
    return f"Prompt-chars: {len(prompt)}"


def case_ask_roundtrip_copy_button(tmp: Path):
    with web_env(tmp) as cfg:
        res = backend_web.ask(_req(tmp), cfg)
    assert res.backend == "web" and res.model == "gemini-web", res
    assert res.answer.strip() == EXPECTED + "\n\n" + _prompt_chars("Hello\nworld"), repr(res.answer)
    assert "converting the response HTML" not in _log(tmp), _log(tmp)


def case_fallback_html_to_markdown(tmp: Path):
    with web_env(tmp, "?nocopy=1") as cfg:
        res = backend_web.ask(_req(tmp), cfg)
    assert "converting the response HTML" in _log(tmp), _log(tmp)
    assert res.answer.strip() == EXPECTED + "\n\n" + _prompt_chars("Hello\nworld"), repr(res.answer)


def case_long_prompt(tmp: Path):
    prompt = "\n".join(f"line {i}: " + "x" * 90 for i in range(3000))  # ~290 KB
    with web_env(tmp) as cfg:
        res = backend_web.ask(_req(tmp, prompt), cfg)
    assert _prompt_chars(prompt) in res.answer, res.answer[-200:]


def case_attachments_listed(tmp: Path):
    a, b = tmp / "a.txt", tmp / "b.png"
    a.write_text("hi")
    b.write_bytes(b"\x89PNG\x00")
    with web_env(tmp) as cfg:
        res = backend_web.ask(_req(tmp, attachments=[a, b]), cfg)
    assert "Files: a.txt, b.png" in res.answer, res.answer


def case_attachments_via_file_chooser(tmp: Path):
    a = tmp / "c.pdf"
    a.write_bytes(b"%PDF-1.4")
    with web_env(tmp, "?chooser=1") as cfg:
        res = backend_web.ask(_req(tmp, attachments=[a]), cfg)
    assert "Files: c.pdf" in res.answer, res.answer


def case_attachment_without_file_input(tmp: Path):
    a = tmp / "a.txt"
    a.write_text("hi")
    sel = tmp / "sel.json"
    sel.write_text(json.dumps({"selectors": {"file_input": ["input.does-not-exist"], "upload_button": []}}))
    with web_env(tmp, selectors=str(sel)) as cfg:
        try:
            backend_web.ask(_req(tmp, attachments=[a]), cfg)
        except BackendError as e:
            assert "file input" in str(e), e
        else:
            raise AssertionError("expected BackendError for a missing file input")


def case_model_pick(tmp: Path):
    with web_env(tmp) as cfg:
        res = backend_web.ask(_req(tmp, model="pro"), cfg)
    assert "Model: Pro" in res.answer and res.model == "Pro", (res.model, res.answer)
    with web_env(tmp) as cfg:  # unknown model: skipped with a log line, still answers
        res = backend_web.ask(_req(tmp, model="no-such-model"), cfg)
    assert "Model:" not in res.answer and "not in the picker" in _log(tmp)


def case_not_logged_in(tmp: Path):
    with web_env(tmp, "?login=1") as cfg:
        try:
            backend_web.ask(_req(tmp), cfg)
        except BackendUnavailable as e:
            assert "web-login" in str(e), e
        else:
            raise AssertionError("expected BackendUnavailable")


def case_quota_message(tmp: Path):
    with web_env(tmp, "?quota=1") as cfg:
        try:
            backend_web.ask(_req(tmp), cfg)
        except BackendError as e:
            assert not isinstance(e, TimeoutError) and "limit" in str(e).lower(), e
        else:
            raise AssertionError("expected BackendError")


def case_timeout_when_never_finishes(tmp: Path):
    with web_env(tmp, "?hang=1") as cfg:
        w = cfg["web"]
        backend_web._launch(backend_web.find_chrome(w), w, Path(w["profile_dir"]), "about:blank", time.monotonic() + 60)
        t0 = time.monotonic()
        try:
            backend_web.ask(_req(tmp, timeout_s=6), cfg)
        except TimeoutError as e:
            assert isinstance(e, backend_web.WebTimeout)
        else:
            raise AssertionError("expected TimeoutError")
        assert time.monotonic() - t0 < 15, time.monotonic() - t0
        assert backend_web._port_up(w["port"]), "Chrome should be left running"


def case_status(tmp: Path):
    profile = tmp / "p"
    base = {"enabled": False, "profile_dir": str(profile), "chrome": sys.executable}
    st = backend_web.status({"web": base})
    assert not st["available"] and "web-enable" in st["reason"], st
    st = backend_web.status({"web": {**base, "enabled": True, "chrome": str(tmp / "no-chrome")}})
    assert not st["available"] and "Chrome" in st["reason"], st
    st = backend_web.status({"web": {**base, "enabled": True}})
    assert not st["available"] and "web-login" in st["reason"], st
    profile.mkdir()
    (profile / backend_web.MARKER).write_text("{}")
    st = backend_web.status({"web": {**base, "enabled": True}})
    assert st["available"], st


def case_enable_needs_yes(tmp: Path):
    from gc_common import config_path, load_config
    for answer, expect in (("no\n", 1), ("yes\n", 0)):
        old = sys.stdin
        sys.stdin = io.StringIO(answer)
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = backend_web.enable(config_path(), load_config())
        finally:
            sys.stdin = old
        assert rc == expect, (answer, rc)
        assert "terms of service" in out.getvalue()
        assert load_config()["web"]["enabled"] is (expect == 0)


def case_lock_and_min_interval(tmp: Path):
    lock = tmp / "web.lock"
    stamp = tmp / "last"
    held = threading.Event()
    release = threading.Event()

    def holder():
        with backend_web._Lock(lock, time.monotonic() + 30):
            held.set()
            release.wait(10)

    t = threading.Thread(target=holder)
    t.start()
    held.wait(5)
    try:
        with backend_web._Lock(lock, time.monotonic() + 1):
            raise AssertionError("second lock must not be granted while held")
    except backend_web.WebTimeout:
        pass
    threading.Timer(0.7, release.set).start()
    t0 = time.monotonic()
    with backend_web._Lock(lock, time.monotonic() + 10):
        assert time.monotonic() - t0 >= 0.5  # waited for the holder instead of failing
    t.join()
    stamp.write_text(str(time.time()))
    t0 = time.monotonic()
    backend_web._wait_interval(stamp, 1.0, time.monotonic() + 10, lambda m: None)
    assert 0.6 <= time.monotonic() - t0 < 3
    try:
        backend_web._wait_interval(stamp, 100, time.monotonic() + 1, lambda m: None)
    except backend_web.WebTimeout:
        pass
    else:
        raise AssertionError("an interval longer than the deadline must time out")


def case_websocket_frames(tmp: Path):
    """cdp.WebSocket parsing: 126/127 length frames, fragmentation, ping/pong, masked client frames."""
    class Sock:
        sent = []

        def sendall(self, b): self.sent.append(b)
        def settimeout(self, t): pass

    ws = object.__new__(cdp.WebSocket)
    ws.sock, ws._buf, ws._frag, ws._frag_op, ws.closed = Sock(), bytearray(), bytearray(), 0, False
    big = ("é" * 70000).encode()  # > 65535 bytes: 127-length frame
    mid = b"m" * 300  # 126-length frame
    ws._buf += cdp.encode_frame(9, b"hi", mask=False)  # ping first
    ws._buf += bytes([0x01, 3]) + b"abc"  # text, not final
    ws._buf += bytes([0x00, 3]) + b"def"  # continuation, not final
    ws._buf += bytes([0x80, 1]) + b"g"  # final continuation
    ws._buf += cdp.encode_frame(1, mid, mask=False) + cdp.encode_frame(1, big, mask=False)
    d = time.monotonic() + 2
    assert ws.recv_message(d) == "abcdefg"
    assert Sock.sent and Sock.sent[0][0] == 0x8A and Sock.sent[0][1] & 0x80, "pong must be a masked frame"
    assert ws.recv_message(d) == mid.decode()
    assert ws.recv_message(d) == big.decode()
    # client frames are masked and round-trip through the unmasking parser
    ws._buf += cdp.encode_frame(1, big, mask=True)
    assert ws.recv_message(d) == big.decode()


def case_cdp_large_reply(tmp: Path):
    """A 400 KB Runtime.evaluate reply (127-length websocket frames) arrives intact from real Chrome."""
    with web_env(tmp) as cfg:
        w = cfg["web"]
        backend_web._launch(backend_web.find_chrome(w), w, Path(w["profile_dir"]), "about:blank", time.monotonic() + 60)
        c = cdp.CDP(backend_web._browser_ws(w["port"]))
        try:
            tid, sid = c.create_tab("about:blank")
            r = c.send("Runtime.evaluate", {"expression": "'ab'.repeat(200000)", "returnByValue": True}, sid)
            assert r["result"]["value"] == "ab" * 200000
            c.close_target(tid)
        finally:
            c.close()


def _login(cfg: dict) -> None:
    old = sys.stdin
    sys.stdin = io.StringIO("\n")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            backend_web.login(cfg)
    finally:
        sys.stdin = old


def case_login_writes_marker(tmp: Path):
    with web_env(tmp) as cfg:
        marker = Path(cfg["web"]["profile_dir"]) / backend_web.MARKER
        marker.unlink()
        _login(cfg)
        assert marker.exists() and backend_web.status(cfg)["available"]


def case_login_refused_when_signed_out(tmp: Path):
    with web_env(tmp, "?login=1") as cfg:
        marker = Path(cfg["web"]["profile_dir"]) / backend_web.MARKER
        marker.unlink()
        try:
            _login(cfg)
        except BackendError as e:
            assert "sign" in str(e).lower(), e
        else:
            raise AssertionError("expected BackendError")
        assert not marker.exists()


def case_chrome_closed_after_run_unless_keep_running(tmp: Path):
    """An open debugging port lets any local process drive the logged-in session: a Chrome gconsult started is closed."""
    with web_env(tmp) as cfg:
        backend_web.ask(_req(tmp), cfg)
        assert not backend_web._port_up(cfg["web"]["port"]), "Chrome still listening after the run"
    with web_env(tmp, keep_running=True) as cfg:
        backend_web.ask(_req(tmp), cfg)
        assert backend_web._port_up(cfg["web"]["port"]), "keep_running: Chrome should stay up"
