"""Human-messenger backend: write a bundle a person can paste into any chat model, then wait for the answer.

ask(req, cfg) writes <outbox>/<run_id>/ (PROMPT.md, files/, bundle.zip, README.txt), copies PROMPT.md to the
clipboard and sends a macOS notification (both skipped when GCONSULT_NO_NOTIFY=1 or the tool is missing), then
waits for answer.md / answer.txt. collect() and paste() serve the later `gconsult collect` / `paste` commands.
Config overrides set by the CLI: messenger.no_wait (do not wait), messenger.wait_minutes, messenger.outbox.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

from gc_common import (RUN_ID_RE, BackendError, BackendUnavailable, MessengerWaiting, Request, Result,
                       UsageError, display_path, home, log)

ANSWER_NAMES = ("answer.md", "answer.txt")
README = """gconsult request {run_id}

1. Paste PROMPT.md into any chat model (it is already on your clipboard if pbcopy was available).
   Attach files from files/ (or bundle.zip) if the model wants them.
2. Save the reply as answer.md in this folder (answer.txt, Answer.md or answer.md.txt also work), or copy it and run:
       gconsult paste {run_id}
3. A waiting `gconsult ask` picks the answer up; otherwise run: gconsult collect {run_id}
"""


def status(cfg: dict) -> dict:
    return {"available": True, "reason": f"outbox {_outbox(cfg)} (blocks on a human)"}


def _outbox(cfg: dict) -> Path:
    return Path(cfg["messenger"]["outbox"]).expanduser()


def _quiet() -> bool:
    return os.environ.get("GCONSULT_NO_NOTIFY") == "1"


def _best_effort(cmd: list[str], stdin: str | None = None) -> None:
    if _quiet() or not shutil.which(cmd[0]):
        return
    try:
        subprocess.run(cmd, input=stdin, text=True, capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def _rel(path: Path) -> str:
    return display_path(path).lstrip("/")


def write_bundle(req: Request, bundle: Path) -> None:
    (bundle / "files").mkdir(parents=True, exist_ok=True)
    (bundle / "PROMPT.md").write_text(req.prompt, encoding="utf-8")
    copied = []
    for f in [*req.text_files, *req.attachments]:
        dest = bundle / "files" / _rel(f)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
        copied.append(dest)
    with zipfile.ZipFile(bundle / "bundle.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(bundle / "PROMPT.md", "PROMPT.md")
        for dest in sorted(set(copied)):
            z.write(dest, dest.relative_to(bundle).as_posix())
    (bundle / "README.txt").write_text(README.format(run_id=req.run_id), encoding="utf-8")


def _answer_candidates(bundle: Path) -> list[Path]:
    """answer.md / answer.txt first, then near misses (Answer.md, answer.md.txt from TextEdit, answer (1).md)."""
    exact = [bundle / n for n in ANSWER_NAMES]
    try:
        near = sorted(p for p in bundle.iterdir() if p.is_file() and p not in exact
                      and p.name.lower().startswith("answer") and p.suffix.lower() in (".md", ".txt"))
    except OSError:
        near = []
    return exact + near


def find_answer(bundle: Path) -> Path | None:
    """The first answer file holding non-blank text (an editor's half-written or empty file does not count)."""
    for p in _answer_candidates(bundle):
        try:
            if p.is_file() and p.read_text(encoding="utf-8", errors="replace").strip():
                return p
        except OSError:  # replaced or removed between the check and the read
            continue
    return None


def _size(p: Path | None) -> tuple[str, int, int] | None:
    """(name, size, mtime) of an answer file: an unchanged triple across two polls means the person stopped writing."""
    try:
        st = p.stat() if p else None
        return (p.name, st.st_size, st.st_mtime_ns) if p else None
    except OSError:
        return None


def _wait(bundle: Path, wait_s: float, poll_s: float) -> Path | None:
    """First answer file whose size stayed the same across two polls; one more poll past the deadline when a file
    has just appeared, so an answer dropped in the last seconds is not missed."""
    deadline = time.monotonic() + wait_s
    last: tuple[str, int, int] | None = None
    grace = True
    while True:
        p = find_answer(bundle)
        cur = _size(p)
        if cur and cur == last:
            return p
        last = cur
        if time.monotonic() >= deadline:
            if not (cur and grace):
                return None
            grace = False
        time.sleep(max(0.01, min(poll_s, max(deadline - time.monotonic(), poll_s if cur else 0))))


def _result(answer_file: Path) -> Result:
    return Result(answer=answer_file.read_text(encoding="utf-8"), model="human", backend="messenger")


def ask(req: Request, cfg: dict) -> Result:
    m = cfg["messenger"]
    bundle = _outbox(cfg) / req.run_id
    write_bundle(req, bundle)
    (req.run_dir / "meta.json").write_text(json.dumps({"bundle": str(bundle)}), encoding="utf-8")
    log(req.run_dir, f"messenger bundle written to {bundle}")
    _best_effort(["pbcopy"], req.prompt)
    _best_effort(["osascript", "-e", f'display notification "Request {req.run_id} is ready in {bundle.name}" with title "gconsult"'])
    wait_min = float(m.get("wait_minutes") or 0)
    if m.get("no_wait") or wait_min <= 0:
        raise MessengerWaiting(bundle)
    answer = _wait(bundle, wait_min * 60, float(m.get("poll_s") or 3))
    if answer is None:
        log(req.run_dir, f"no answer after {wait_min} min")
        raise MessengerWaiting(bundle)
    return _result(answer)


def bundle_for(run_id: str, cfg: dict) -> Path:
    if not RUN_ID_RE.match(run_id):
        raise UsageError(f"not a run id: {run_id}")
    meta = home() / "runs" / run_id / "meta.json"
    try:
        bundle = Path(json.loads(meta.read_text(encoding="utf-8"))["bundle"])
    except (OSError, ValueError, KeyError):
        bundle = _outbox(cfg) / run_id
    if not bundle.is_dir():
        raise UsageError(f"no messenger bundle for run {run_id} (looked in {bundle})")
    return bundle


def collect(run_id: str, cfg: dict) -> Result | None:
    """The dropped answer for a run, or None when there is none yet."""
    answer = find_answer(bundle_for(run_id, cfg))
    return _result(answer) if answer else None


def paste(run_id: str, cfg: dict) -> Result:
    """Write the clipboard (pbpaste) as the run's answer.md."""
    bundle = bundle_for(run_id, cfg)
    exe = shutil.which("pbpaste")
    if not exe:
        raise BackendUnavailable("pbpaste not found on PATH")
    try:
        text = subprocess.run([exe], capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise BackendError(f"pbpaste failed: {e}") from e
    if not text.strip():
        raise BackendError("the clipboard is empty")
    (bundle / "answer.md").write_text(text, encoding="utf-8")
    return _result(bundle / "answer.md")
