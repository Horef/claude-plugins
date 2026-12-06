#!/usr/bin/env python3
"""gconsult launcher: install.sh copies this file to ~/.local/bin/gconsult.

It runs the newest installed copy of the gemini-consult plugin, so plugin updates need no reinstall and no link
points into a checkout that may switch branches. Search order:
  1. $GCONSULT_ROOT (a skill folder holding scripts/gconsult.py), for development;
  2. every Claude config dir ($CLAUDE_CONFIG_DIR, ~/.claude, ~/.claude-*): plugins/cache/<marketplace>/gemini-consult/
     <version>/skills/gemini-consult/scripts/gconsult.py, highest version wins;
  3. the folder install.sh ran from (FALLBACK below), if it still exists.
"""
from __future__ import annotations

import glob
import os
import re
import sys
from pathlib import Path

FALLBACK = "@FALLBACK@"  # filled in by install.sh
SCRIPT = Path("skills", "gemini-consult", "scripts", "gconsult.py")


def version_key(path: Path) -> tuple:
    """(1, numbers) for a version folder like 0.12.3, (0,) for anything else, so real versions sort last."""
    name = path.parents[3].name  # .../gemini-consult/<version>/skills/gemini-consult/scripts/gconsult.py
    m = re.fullmatch(r"(\d+(?:\.\d+)*)", name)
    return (1, *map(int, m.group(1).split("."))) if m else (0,)


def candidates() -> list[Path]:
    dirs = [os.environ.get("CLAUDE_CONFIG_DIR", ""), "~/.claude", *glob.glob(os.path.expanduser("~/.claude-*"))]
    found = set()
    for d in filter(None, dirs):
        pattern = Path(d).expanduser() / "plugins" / "cache" / "*" / "gemini-consult" / "*" / SCRIPT
        found.update(Path(p) for p in glob.glob(str(pattern)))
    return sorted(found, key=version_key)


def find() -> Path | None:
    root = os.environ.get("GCONSULT_ROOT")
    if root:
        p = Path(root).expanduser() / "scripts" / "gconsult.py"
        return p if p.is_file() else None
    found = candidates()
    if found:
        return found[-1]
    p = Path(FALLBACK) / "gconsult.py"
    return p if not FALLBACK.startswith("@") and p.is_file() else None


def main() -> None:
    target = find()
    if target is None:
        print("gconsult: no installed gemini-consult plugin found (claude plugin install gemini-consult@<marketplace>,"
              " or set GCONSULT_ROOT to the skill folder)", file=sys.stderr)
        sys.exit(2)
    if sys.argv[1:2] == ["--which"]:
        print(target)
        return
    os.execv(sys.executable, [sys.executable, str(target), *sys.argv[1:]])


if __name__ == "__main__":
    main()
