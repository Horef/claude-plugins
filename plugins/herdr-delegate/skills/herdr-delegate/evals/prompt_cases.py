#!/usr/bin/env python3
"""Scripted evals for `helpers.py prompt` (O46, O48, O50): Copilot's path-permission dialog in other wordings, the paged approval of a
long command, Claude's folder-trust dialog (needs the person), and a helper hc reports blocked whose screen matches nothing (said
loudly, never "no prompt").

The real hc is replaced by a fake `hc` on PATH: `read NAME` prints evals/screens/<file> named in FAKE_DIR/<NAME>.screen, `get NAME --json`
prints a record whose status is the word in FAKE_DIR/<NAME>.status. Exit 0 when every check passes, 1 otherwise.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HELPERS = HERE.parent / "scripts" / "helpers.py"
tmp = Path(tempfile.mkdtemp(prefix="herdr-delegate-prompt-")).resolve()
(tmp / "bin").mkdir()
(tmp / "fake").mkdir()
(tmp / "bin" / "hc").write_text(f"""#!{sys.executable}
import json, os, sys
d, a = os.environ['FAKE_DIR'], sys.argv[1:]
if a[0] == 'read':
    print(open(os.environ['SCREENS'] + '/' + open(d + '/' + a[1] + '.screen').read().strip()).read())
elif a[0] == 'get':
    print(json.dumps({{'address': 't9', 'state': 'live', 'status': {{'app': 'x', 'state': open(d + '/' + a[1] + '.status').read().strip()}}}}))
else:
    sys.exit(1)
""")
(tmp / "bin" / "hc").chmod(0o755)
env = dict(os.environ, PATH=f"{tmp / 'bin'}:{os.environ['PATH']}", FAKE_DIR=str(tmp / "fake"), SCREENS=str(HERE / "screens"),
           XDG_CONFIG_HOME=str(tmp / "cfg"), HOME=str(tmp / "home"))

# (screen file, hc status, exit code, texts the output must contain, texts it must not contain)
CASES = [
    ("copilot-path.txt", "blocked", 0, ["waiting on approval", "remember these paths"], ["no prompt", "no known prompt"]),
    ("copilot-path-wrapped.txt", "blocked", 0, ["waiting on approval", "remember these paths"], ["no prompt", "no known prompt"]),
    ("copilot-paged.txt", "blocked", 0, ["waiting on approval", "more lines below", "hc keys h space", "O50"], ["no known prompt"]),
    ("copilot-paged-bare.txt", "blocked", 0, ["waiting on approval", "hc keys h space"], ["no known prompt"]),
    ("claude-trust.txt", "blocked", 3, ["NEEDS THE PERSON", "folder-trust", "Herdr app"], ["no prompt"]),
    ("unknown-blocked.txt", "blocked", 3, ["hc says blocked; no known prompt matched", "hc read h --lines 40", "Type y to proceed"], ["no prompt\n"]),
    ("copilot-answered.txt", "working", 1, ["h: no prompt"], ["hc says blocked"]),
]
failures = 0
for screen, status, code, want, avoid in CASES:
    (tmp / "fake" / "h.screen").write_text(screen)
    (tmp / "fake" / "h.status").write_text(status)
    r = subprocess.run([sys.executable, str(HELPERS), "prompt", "h"], capture_output=True, text=True, env=env)
    ok = r.returncode == code and all(w in r.stdout for w in want) and not any(a in r.stdout for a in avoid)
    failures += not ok
    print(f"{'OK  ' if ok else 'FAIL'} prompt {screen} ({status}): exit {r.returncode}" + ("" if ok else f" want {code}\n{r.stdout}{r.stderr}"))
print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
