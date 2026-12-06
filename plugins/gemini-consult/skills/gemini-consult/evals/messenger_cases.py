"""Evals for the human-messenger backend (bundle layout, no-wait + collect, waiting, paste)."""
from __future__ import annotations

import stat
import threading
import time
import zipfile
from pathlib import Path

import sys

from gc_evalkit import cli, write_config

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


def _setup(tmp: Path) -> Path:
    out = tmp / "outbox"
    write_config({"web": {"enabled": False}, "messenger": {"outbox": str(out), "poll_s": 0.05, "wait_minutes": 1}})
    return out


def _ask_no_wait(tmp: Path, *extra: str):
    (tmp / "a.py").write_text("x = 1\n")
    (tmp / "img.png").write_bytes(b"\x89PNG\x00\x01")
    r = cli("ask", "--backend", "messenger", "--no-wait", "--prompt", "question?", "--files", "a.py", "img.png", *extra, cwd=tmp)
    assert r.code == 3, (r.code, r.stderr)
    return r.last


def case_bundle_written(tmp: Path):
    out = _setup(tmp)
    last = _ask_no_wait(tmp)
    bundle = out / last["run_id"]
    prompt = (bundle / "PROMPT.md").read_text()
    assert prompt.startswith("question?") and "## File: a.py" in prompt
    assert (bundle / "files" / "a.py").read_text() == "x = 1\n"
    assert (bundle / "files" / "img.png").read_bytes() == b"\x89PNG\x00\x01"
    with zipfile.ZipFile(bundle / "bundle.zip") as z:
        names = set(z.namelist())
        assert {"PROMPT.md", "files/a.py", "files/img.png"} <= names, names
        assert z.read("PROMPT.md").decode() == prompt
    readme = (bundle / "README.txt").read_text()
    assert "answer.md" in readme and f"gconsult paste {last['run_id']}" in readme
    assert Path(last["log"]).is_file()


def case_no_wait_then_collect(tmp: Path):
    out = _setup(tmp)
    last = _ask_no_wait(tmp)
    rid = last["run_id"]
    r = cli("collect", rid, cwd=tmp)
    assert r.code == 3, (r.code, r.stderr)  # nothing dropped yet
    (out / rid / "answer.md").write_text("collected answer")
    r = cli("collect", rid, cwd=tmp)
    assert r.code == 0, r.stderr
    assert r.last["backend"] == "messenger" and Path(r.last["out"]).read_text() == "collected answer"
    r = cli("collect", rid, "--out", str(tmp / "mine.md"), cwd=tmp)
    assert r.code == 0 and (tmp / "mine.md").read_text() == "collected answer"


def case_collect_accepts_answer_txt_and_rejects_bad_id(tmp: Path):
    out = _setup(tmp)
    rid = _ask_no_wait(tmp)["run_id"]
    (out / rid / "answer.txt").write_text("txt answer")
    assert Path(cli("collect", rid, cwd=tmp).last["out"]).read_text() == "txt answer"
    r = cli("collect", "../../etc", cwd=tmp)
    assert r.code == 1, (r.code, r.stderr)


def case_waiting_picks_up_answer(tmp: Path):
    out = _setup(tmp)

    def responder():
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            dirs = [d for d in out.glob("*") if (d / "README.txt").exists()] if out.exists() else []
            if dirs:
                time.sleep(0.4)
                (dirs[0] / "answer.md").write_text("human says hello")
                return
            time.sleep(0.05)

    t = threading.Thread(target=responder)
    t.start()
    try:
        r = cli("ask", "--backend", "messenger", "--prompt", "hello?", cwd=tmp, timeout=40)
    finally:
        t.join()
    assert r.code == 0, (r.code, r.stderr)
    assert r.last["backend"] == "messenger"
    assert Path(r.last["out"]).read_text() == "human says hello"


def case_wait_timeout_exits_3(tmp: Path):
    _setup(tmp)
    r = cli("ask", "--backend", "messenger", "--prompt", "nobody home", "--timeout", "0.01", cwd=tmp)
    assert r.code == 3 and r.last["exit"] == 3, (r.code, r.stderr)


def case_to_dir(tmp: Path):
    _setup(tmp)
    custom = tmp / "custom"
    last = _ask_no_wait(tmp, "--to", str(custom))
    rid = last["run_id"]
    assert (custom / rid / "PROMPT.md").is_file()
    (custom / rid / "answer.md").write_text("from custom dir")
    r = cli("collect", rid, cwd=tmp)
    assert r.code == 0 and Path(r.last["out"]).read_text() == "from custom dir", r.stderr


def case_paste_uses_clipboard(tmp: Path):
    out = _setup(tmp)
    rid = _ask_no_wait(tmp)["run_id"]
    bin_dir = tmp / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "pbpaste"
    fake.write_text("#!/bin/sh\nprintf 'pasted answer\\n'\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    import os

    r = cli("paste", rid, cwd=tmp, env={"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"})
    assert r.code == 0, (r.code, r.stderr)
    assert (out / rid / "answer.md").read_text() == "pasted answer\n"
    assert Path(r.last["out"]).read_text() == "pasted answer\n"


def case_blank_answer_is_not_taken(tmp: Path):
    """Gemini's review of this module, 2026-12-06: a whitespace-only answer.md counted as an answer."""
    import backend_messenger
    b = tmp / "b"
    b.mkdir()
    (b / "answer.md").write_text("  \n\n")
    assert backend_messenger.find_answer(b) is None
    (b / "answer.txt").write_text("real")
    assert backend_messenger.find_answer(b).name == "answer.txt"


def case_answer_dropped_at_deadline_is_kept(tmp: Path):
    """An answer that appears in the last poll before the deadline is confirmed by one more poll, not missed."""
    import threading
    import backend_messenger
    b = tmp / "b"
    b.mkdir()
    threading.Timer(0.25, lambda: (b / "answer.md").write_text("late")).start()
    assert backend_messenger._wait(b, 0.3, 0.2) is not None


def case_near_miss_answer_names_found(tmp: Path):
    """Gemini via the messenger, 2026-12-06: TextEdit saves answer.md as answer.md.txt, and the wait never ended."""
    import backend_messenger
    for name in ("answer.md.txt", "Answer.md", "answer (1).md"):
        b = tmp / name.replace(" ", "_")
        b.mkdir()
        (b / name).write_text("reply")
        assert backend_messenger.find_answer(b).name.lower() == name.lower(), name  # macOS ignores case
    b = tmp / "none"
    b.mkdir()
    (b / "PROMPT.md").write_text("x")
    (b / "README.txt").write_text("x")
    assert backend_messenger.find_answer(b) is None
