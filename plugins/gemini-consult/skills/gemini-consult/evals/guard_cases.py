"""Evals for the guards behind O1: under the evals no visible browser opens and no keychain is asked.

A stub "Chrome" (a tiny executable script that only records its arguments and exits) stands in for the browser, so
nothing here can open a window or a keychain dialog, whatever the machine has installed.
"""
from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import backend_web  # noqa: E402
import gc_common  # noqa: E402
from gc_common import BackendError, BackendUnavailable, Request  # noqa: E402
from gc_evalkit import api_config  # noqa: E402


def _stub_chrome(tmp: Path) -> tuple[Path, Path]:
    """An executable that appends its argv to <tmp>/launches.jsonl and exits at once (never a real browser)."""
    log = tmp / "launches.jsonl"
    stub = tmp / "stub-chrome"
    stub.write_text(f"#!{sys.executable}\nimport json, sys\n"
                    f"open({str(log)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n")
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    return stub, log


def _launches(log: Path) -> list[list[str]]:
    return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []


def _web(tmp: Path, stub: Path, **extra) -> dict:
    return {"enabled": True, "chrome": str(stub), "profile_dir": str(tmp / "profile"), "port": 1, "headless": False,
            **extra}


def case_eval_flag_is_set(tmp: Path):
    """evals/run.py marks every case; CLI subprocesses inherit it (gc_evalkit.cli copies os.environ)."""
    assert gc_common.eval_mode() and os.environ["GCONSULT_EVAL"] == "1"


def case_visible_launch_refused_under_evals(tmp: Path):
    stub, log = _stub_chrome(tmp)
    w = _web(tmp, stub)
    (tmp / "profile").mkdir()
    try:
        backend_web._launch(str(stub), {**backend_web.WEB_DEFAULTS, **w}, tmp / "profile", "about:blank",
                            backend_web.time.monotonic() + 5)
    except BackendError as e:
        assert "visible Chrome" in str(e), e
    else:
        raise AssertionError("a visible launch under the evals must raise")
    assert _launches(log) == [], "the stub browser must not even have been started"


def case_visible_login_refused_under_evals(tmp: Path):
    stub, log = _stub_chrome(tmp)
    try:
        backend_web.login({"web": _web(tmp, stub)})
    except BackendError as e:
        assert "visible Chrome" in str(e), e
    else:
        raise AssertionError("a visible login under the evals must raise")
    assert _launches(log) == []


def case_headless_launch_uses_mock_keychain(tmp: Path):
    stub, log = _stub_chrome(tmp)
    (tmp / "profile").mkdir()
    w = {**backend_web.WEB_DEFAULTS, **_web(tmp, stub, headless=True)}
    try:
        backend_web._launch(str(stub), w, tmp / "profile", "about:blank", backend_web.time.monotonic() + 20)
    except BackendError:
        pass  # the stub exits without opening the debugging port: expected
    (args,) = _launches(log)
    assert "--headless=new" in args, args
    assert "--use-mock-keychain" in args and "--password-store=basic" in args, args


def case_outside_evals_launch_unchanged(tmp: Path):
    """Without GCONSULT_EVAL the person's real path is as before: no mock keychain (it would re-key the profile)."""
    stub, log = _stub_chrome(tmp)
    (tmp / "profile").mkdir()
    saved = os.environ.pop("GCONSULT_EVAL")
    try:
        assert backend_web._eval_flags({"headless": False}) == []
        w = {**backend_web.WEB_DEFAULTS, **_web(tmp, stub)}
        try:
            backend_web._launch(str(stub), w, tmp / "profile", "about:blank", backend_web.time.monotonic() + 20)
        except BackendError:
            pass
    finally:
        os.environ["GCONSULT_EVAL"] = saved
    (args,) = _launches(log)
    assert "--headless=new" not in args and "--use-mock-keychain" not in args, args


def case_missing_login_reported_without_launch(tmp: Path):
    """No saved login (an empty profile / empty HOME): reported as not logged in; no browser is started."""
    stub, log = _stub_chrome(tmp)
    cfg = {"web": _web(tmp, stub)}
    st = backend_web.status(cfg)
    assert not st["available"] and "not logged in" in st["reason"] and "web-login" in st["reason"], st
    req = Request(prompt="hi", brief="hi", text_files=[], attachments=[], model=None, run_dir=tmp, run_id="x",
                  timeout_s=10)
    try:
        backend_web.ask(req, cfg)
    except BackendUnavailable as e:
        assert "not logged in" in str(e), e
    else:
        raise AssertionError("expected BackendUnavailable")
    assert _launches(log) == []


def case_missing_keychain_means_no_key(tmp: Path):
    """Under the evals the keychain is never asked (`security` is not run); no key is reported as 'no key'."""
    import subprocess
    cfg = gc_common.deep_merge(gc_common.DEFAULTS, api_config())
    calls = []
    real = subprocess.run
    subprocess.run = lambda *a, **k: calls.append(a) or real(*a, **k)
    try:
        key, why = gc_common.find_api_key(cfg, "free")
    finally:
        subprocess.run = real
    assert key is None and "no 'free' key" in why, (key, why)
    assert calls == [], f"the keychain must not be asked under the evals: {calls}"
