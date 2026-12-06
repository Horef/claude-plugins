#!/usr/bin/env python3
"""gconsult: ask Gemini (web UI, API, or a human with a chat window) for a second opinion on a brief plus files.

Subcommands: ask, collect, paste, status, web-enable, web-login. `ask` packs the files, tries the backends in
order (auto: config auto_order), writes the answer to --out (default <run_dir>/answer.md) and prints, as the last
stdout line, one JSON object: {exit, out, log, seconds, usage, backend, model, run_id, key}. With --output-format json
that object (plus "result": the answer) is the only thing on stdout. Exit codes: 0 answered, 1 backend or usage
error, 2 no backend available, 3 messenger waiting, 124 timeout. Design: references/design.md.
"""
from __future__ import annotations

import argparse
import copy
import importlib
import json
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gc_common import (BackendError, BackendTimeout, BackendUnavailable, MessengerWaiting, Request, Result,  # noqa: E402
                       UsageError, build_prompt, config_path, display_path, home, load_config, log, new_run,
                       pack_files)

DEFAULT_TIMEOUT_MIN = 15


class Run:
    """Per-invocation state: output format, timing, run folder; emit() prints the final JSON and returns the exit code."""

    def __init__(self, fmt: str = "text"):
        self.fmt, self.t0 = fmt, time.monotonic()
        self.run_id: str | None = None
        self.run_dir: Path | None = None

    def start(self) -> None:
        self.run_id, self.run_dir = new_run()

    def say(self, msg: str) -> None:
        print(msg, file=sys.stderr)
        if self.run_dir:
            log(self.run_dir, msg)

    def emit(self, code: int, out: Path | None = None, res: Result | None = None, error: str | None = None,
             extra: dict | None = None) -> int:
        obj = {"exit": code, "out": str(out) if out else None,
               "log": str(self.run_dir / "log.txt") if self.run_dir else None,
               "seconds": round(time.monotonic() - self.t0, 1), "usage": res.usage if res else None,
               "backend": res.backend if res else None, "model": res.model if res else None, "run_id": self.run_id,
               "key": res.key if res else None, **(extra or {})}
        if error:
            obj["error"] = error
            print(f"gconsult: {error}", file=sys.stderr)
            if self.run_dir:
                log(self.run_dir, f"exit {code}: {error}")
        if self.fmt == "json":
            obj = {"result": res.answer if res else "", **obj}
        print(json.dumps(obj))
        return code


def load_backend(name: str):
    mod = f"backend_{name}"
    try:
        return importlib.import_module(mod)
    except ModuleNotFoundError as e:
        if e.name == mod:
            raise BackendUnavailable(f"{name} backend not installed") from e
        raise BackendUnavailable(f"{name} backend needs a missing module: {e.name}") from e


def read_brief(args) -> str:
    if args.prompt is not None:
        brief = args.prompt
    elif args.brief:
        try:
            brief = Path(args.brief).expanduser().read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise UsageError(f"cannot read brief {args.brief}: {e}") from e
    else:
        brief = "" if sys.stdin.isatty() else sys.stdin.read()
    if not brief.strip():
        raise UsageError("empty brief: give --brief FILE, --prompt TEXT or text on stdin")
    return brief


def cmd_ask(args) -> int:
    run = Run(args.output_format)
    run.start()
    try:
        cfg = copy.deepcopy(load_config())
        brief = read_brief(args)
        packed = pack_files(args.files or [], args.allow_secrets)
        prompt = build_prompt(brief, packed.text_files)
        run.say(f"sending {len(packed.text_files)} text file(s) inlined, {len(packed.attachments)} attachment(s):")
        for f in packed.text_files:
            run.say(f"  text  {display_path(f)} ({len(f.read_text(encoding='utf-8'))} chars)")
        for f in packed.attachments:
            run.say(f"  file  {display_path(f)} ({f.stat().st_size} bytes)")
        run.say(f"total prompt: {len(prompt)} characters")
        choice = args.backend or cfg["default_backend"]
        order = list(cfg["auto_order"]) if choice == "auto" else [choice]
    except UsageError as e:
        return run.emit(1, error=str(e))
    # Messenger options travel in the config copy.
    m = cfg["messenger"]
    if args.to:
        m["outbox"] = args.to
    if args.no_wait:
        m["no_wait"] = True
    if args.timeout:
        m["wait_minutes"] = args.timeout
    if args.key:
        cfg["api"]["use_key"] = args.key
    req = Request(prompt=prompt, brief=brief, text_files=packed.text_files, attachments=packed.attachments,
                  model=args.model, run_dir=run.run_dir, run_id=run.run_id,
                  timeout_s=int((args.timeout or DEFAULT_TIMEOUT_MIN) * 60))
    skipped, res = [], None
    for name in order:
        try:
            run.say(f"backend {name}: asking")
            res = load_backend(name).ask(req, cfg)
            break
        except BackendUnavailable as e:
            skipped.append(f"{name}: {e}")
            run.say(f"backend {name} unavailable: {e}")
        except MessengerWaiting as e:
            out = run.run_dir / "answer.md"
            run.say(f"waiting for a human: bundle {e.bundle}; later: gconsult collect {run.run_id}")
            return run.emit(3, out=out, extra={"backend": "messenger", "waiting": str(e.bundle)})
        except BackendTimeout as e:
            return run.emit(124, error=f"{name}: {e}")
        except BackendError as e:
            return run.emit(1, error=f"{name}: {e}")
        except Exception as e:  # a backend bug must not lose the log
            log(run.run_dir, traceback.format_exc())
            return run.emit(1, error=f"{name}: unexpected {type(e).__name__}: {e}")
    if res is None:
        return run.emit(2, error="no backend available (" + "; ".join(skipped) + ")")
    out = Path(args.out).expanduser() if args.out else run.run_dir / "answer.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(res.answer, encoding="utf-8")
    run.say(f"answered by {res.backend} ({res.model}); answer in {out}")
    return run.emit(0, out=out, res=res)


def _messenger_followup(args, action) -> int:
    run = Run()
    run.run_id = args.run_id
    run.run_dir = home() / "runs" / args.run_id
    try:
        msg = load_backend("messenger")
        cfg = load_config()
        run.run_dir.mkdir(parents=True, exist_ok=True)
        res = action(msg, cfg)
        if res is None:
            return run.emit(3, error=f"no answer yet for {args.run_id} (save it as answer.md in the bundle folder)")
        out = Path(args.out).expanduser() if getattr(args, "out", None) else run.run_dir / "answer.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(res.answer, encoding="utf-8")
        return run.emit(0, out=out, res=res)
    except UsageError as e:
        return run.emit(1, error=str(e))
    except BackendUnavailable as e:
        return run.emit(2, error=str(e))
    except BackendError as e:
        return run.emit(1, error=str(e))


def cmd_collect(args) -> int:
    return _messenger_followup(args, lambda msg, cfg: msg.collect(args.run_id, cfg))


def cmd_paste(args) -> int:
    return _messenger_followup(args, lambda msg, cfg: msg.paste(args.run_id, cfg))


def backend_status(name: str, cfg: dict) -> dict:
    try:
        return load_backend(name).status(cfg)
    except BackendUnavailable as e:
        return {"available": False, "reason": str(e)}
    except Exception as e:
        return {"available": False, "reason": f"status failed: {type(e).__name__}: {e}"}


def cmd_status(args) -> int:
    try:
        cfg = load_config()
    except UsageError as e:
        print(f"gconsult: {e}", file=sys.stderr)
        return 1
    if args.check:
        reasons = []
        for name in cfg["auto_order"]:
            st = backend_status(name, cfg)
            if st["available"]:
                print(f"available: {name} ({st['reason']})")
                return 0
            reasons.append(f"{name}: {st['reason']}")
        print("no backend available: " + "; ".join(reasons))
        return 2
    print(json.dumps({n: backend_status(n, cfg) for n in ("api", "web", "messenger")}, indent=2))
    return 0


def _web_call(fn: str, *call_args) -> int:
    try:
        rc = getattr(load_backend("web"), fn)(*call_args)
    except UsageError as e:
        print(f"gconsult: {e}", file=sys.stderr)
        return 1
    except BackendUnavailable as e:
        print(f"gconsult: {e}", file=sys.stderr)
        return 2
    except BackendError as e:
        print(f"gconsult: {e}", file=sys.stderr)
        return 1
    return rc if isinstance(rc, int) else 0


def cmd_web_enable(args) -> int:
    try:
        cfg = load_config()
    except UsageError as e:
        print(f"gconsult: {e}", file=sys.stderr)
        return 1
    return _web_call("enable", config_path(), cfg)


def cmd_web_login(args) -> int:
    try:
        cfg = load_config()
    except UsageError as e:
        print(f"gconsult: {e}", file=sys.stderr)
        return 1
    return _web_call("login", cfg)


class Parser(argparse.ArgumentParser):
    def error(self, message):  # usage errors are exit 1; 2 means "no backend available"
        self.print_usage(sys.stderr)
        print(f"gconsult: {message}", file=sys.stderr)
        sys.exit(1)


def build_parser() -> argparse.ArgumentParser:
    p = Parser(prog="gconsult", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    a = sub.add_parser("ask", help="send a brief (plus files) and get the answer")
    a.add_argument("--brief", metavar="FILE")
    a.add_argument("--prompt", metavar="TEXT")
    a.add_argument("--files", nargs="+", metavar="P", help="files, globs or directories")
    a.add_argument("--backend", choices=["auto", "api", "web", "messenger"])
    a.add_argument("--model", metavar="M")
    a.add_argument("--key", metavar="NAME", help="api: key profile (default: api.model_keys for the model, else api.default_key)")
    a.add_argument("--out", metavar="FILE")
    a.add_argument("--timeout", type=float, metavar="MIN", help=f"minutes (default {DEFAULT_TIMEOUT_MIN}; messenger: wait)")
    a.add_argument("--allow-secrets", action="store_true")
    a.add_argument("--to", metavar="DIR", help="messenger: write the bundle under DIR instead of the outbox")
    a.add_argument("--no-wait", action="store_true", help="messenger: write the bundle and exit 3")
    a.add_argument("--output-format", choices=["text", "json"], default="text",
                   help="json: print one JSON object (with the answer as 'result') and nothing else on stdout")
    a.set_defaults(fn=cmd_ask)
    for name, fn, help_ in (("collect", cmd_collect, "messenger: read the dropped answer"),
                            ("paste", cmd_paste, "messenger: use the clipboard as the answer")):
        c = sub.add_parser(name, help=help_)
        c.add_argument("run_id")
        c.add_argument("--out", metavar="FILE")
        c.set_defaults(fn=fn)
    s = sub.add_parser("status", help="each backend's status as JSON")
    s.add_argument("--check", action="store_true", help="exit 0 if a backend in auto_order is available, else 2")
    s.set_defaults(fn=cmd_status)
    sub.add_parser("web-enable", help="warning + typed yes; sets web.enabled").set_defaults(fn=cmd_web_enable)
    sub.add_parser("web-login", help="open the Chrome profile for a one-time Google login").set_defaults(fn=cmd_web_login)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
