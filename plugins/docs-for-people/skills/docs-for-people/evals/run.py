#!/usr/bin/env python3
"""Scripted checks of docs-for-people: readme_check.py passes a good short README and names each planted fault
(long first line, missing prerequisites, too many first commands, no Next links, a broken link, too long, missing
--max-lines). Exit 0 when every check passes, 1 otherwise."""
import subprocess
import sys
import tempfile
from pathlib import Path

CHECK = Path(__file__).resolve().parent.parent / "scripts" / "readme_check.py"

GOOD = """# clusterq
Status: current (verified 2026-12-20)

Run your Python script on the lab cluster and see whether it finished.
For lab members with a cluster account; it does not manage data transfers.

## Prerequisites

Python 3.11 or newer (`python3 --version`) and a cluster account (`ssh cluster hostname` answers).

## First three commands

```bash
pip install clusterq              # install the tool
clusterq submit my_script.py      # send your script to the cluster
clusterq status                   # see whether it is queued, running or done
```

## Next

- Run 100 jobs at once: [guide](docs/guide.md#many-jobs)
- Get the results back: [guide](docs/guide.md#results)

## Help and licence

Ask in the lab channel. MIT licence.
"""

FAULTS = {
    "long first line": (GOOD.replace("Run your Python script on the lab cluster and see whether it finished.",
                                     "Run " + "very " * 30 + "long."), "characters; keep it under"),
    "no prerequisites": (GOOD.replace("## Prerequisites", "## Setup"), "no Prerequisites section"),
    "four commands": (GOOD.replace("clusterq status ", "clusterq log\nclusterq status "), "4 commands"),
    "no next links": (GOOD.replace("- Run 100 jobs at once: [guide](docs/guide.md#many-jobs)\n", "")
                      .replace("- Get the results back: [guide](docs/guide.md#results)\n", "- see the guide\n"),
                      "has no links"),
    "broken link": (GOOD.replace("docs/guide.md#results", "docs/missing.md"), "link to a missing file: docs/missing.md"),
    "too long": (GOOD + "\n".join(f"line {i}" for i in range(80)), "should fit one screen"),
    "prereqs after commands": (
        GOOD.replace("## Prerequisites\n\nPython 3.11 or newer (`python3 --version`) and a cluster account "
                     "(`ssh cluster hostname` answers).\n\n", "")
        .replace("## Next", "## Prerequisites\n\nPython 3.11.\n\n## Next"), "Prerequisites come after"),
    "no first commands": (GOOD.replace("## First three commands", "## Usage"), "no first-commands section"),
}


def run(readme_text, *extra, max_lines="60"):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "docs").mkdir()
        (root / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
        p = root / "README.md"
        p.write_text(readme_text, encoding="utf-8")
        args = [sys.executable, str(CHECK), str(p), *extra]
        if max_lines is not None:
            args += ["--max-lines", max_lines]
        return subprocess.run(args, capture_output=True, text=True)


def main():
    fails = 0

    def report(ok, name, detail=""):
        nonlocal fails
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {detail}"))
        fails += not ok

    r = run(GOOD)
    report(r.returncode == 0 and "ok" in r.stdout, "good README passes", r.stdout + r.stderr)
    for name, (text, expect) in FAULTS.items():
        r = run(text)
        report(r.returncode == 1 and expect in r.stdout, f"fault named: {name}", r.stdout + r.stderr)
    r = run(GOOD, max_lines=None)
    report(r.returncode == 2 and "--max-lines" in r.stderr, "--max-lines is required", r.stdout + r.stderr)
    print(f"{'all passed' if not fails else f'{fails} failed'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
