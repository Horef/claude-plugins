#!/usr/bin/env python3
"""Scripted evals for gconsult: run every case_* function in every evals/*_cases.py module.

    python3 plugins/gemini-consult/skills/gemini-consult/evals/run.py [substring ...]

Each case gets a fresh temp directory (a pathlib.Path) and runs with GCONSULT_HOME pointing at <tmp>/home; it fails
by raising (AssertionError, anything) and reports NOT RUN by raising NotRun (e.g. no local port can be opened).
GCONSULT_EVAL=1 is set for every case (and inherited by CLI subprocesses): under it backend_web never launches a
visible browser (it raises) and Chrome gets --use-mock-keychain --password-store=basic; gc_common never asks the
keychain. With substrings, only cases whose "module.case" name contains one of them run. Output is PASS / FAIL / NOT RUN per
case. Exit 0 when nothing failed, 1 if any case failed, 2 if every case was NOT RUN.
"""
from __future__ import annotations

import importlib
import inspect
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent


class NotRun(Exception):
    """Raised by a case that cannot run in this environment (never counts as a pass)."""


# Case modules do `from run import NotRun`; make that the same module (and class) when run as a script.
sys.modules["run"] = sys.modules[__name__]
sys.path.insert(0, str(HERE))


def collect(filters: list[str]):
    for path in sorted(HERE.glob("*_cases.py")):
        mod = importlib.import_module(path.stem)
        for name, fn in sorted(inspect.getmembers(mod, inspect.isfunction)):
            full = f"{path.stem}.{name}"
            if name.startswith("case_") and fn.__module__ == mod.__name__ and (not filters or any(f in full for f in filters)):
                yield full, fn


def run_case(fn) -> tuple[str, str]:
    saved = os.environ.get("GCONSULT_HOME")
    saved_eval = os.environ.get("GCONSULT_EVAL")
    os.environ["GCONSULT_EVAL"] = "1"  # backend_web refuses a visible launch and keeps Chrome off the keychain (O1)
    try:
        with tempfile.TemporaryDirectory(prefix="gconsult-eval-") as d:
            tmp = Path(d).resolve()
            os.environ["GCONSULT_HOME"] = str(tmp / "home")
            fn(tmp)
        return "PASS", ""
    except NotRun as e:
        return "NOT RUN", str(e)
    except BaseException as e:  # noqa: BLE001 - a case may fail in any way
        if isinstance(e, KeyboardInterrupt):
            raise
        return "FAIL", "".join(traceback.format_exception(e)).rstrip()
    finally:
        if saved is None:
            os.environ.pop("GCONSULT_HOME", None)
        else:
            os.environ["GCONSULT_HOME"] = saved
        if saved_eval is None:
            os.environ.pop("GCONSULT_EVAL", None)
        else:
            os.environ["GCONSULT_EVAL"] = saved_eval


def main(argv: list[str]) -> int:
    counts = {"PASS": 0, "FAIL": 0, "NOT RUN": 0}
    for name, fn in collect(argv):
        status, detail = run_case(fn)
        counts[status] += 1
        print(f"{status:7} {name}")
        if detail:
            print("        " + detail.replace("\n", "\n        "))
    total = sum(counts.values())
    print(f"\n{counts['PASS']} passed, {counts['FAIL']} failed, {counts['NOT RUN']} not run (of {total})")
    if counts["FAIL"]:
        return 1
    if total and counts["NOT RUN"] == total:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
