"""Scripted eval for model-router: the release checks, then the mod's engine tests (claude plugin test).

Release checks (O17: from 0.31 to 0.44 `claude plugin validate` failed and VERSION stayed 0.30.0, unnoticed because only
the tests ran): VERSION in hooks/logic.ts equals plugin.json's version, and `claude plugin validate` passes.
Exit 2 when the claude CLI is missing.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

if not shutil.which("claude"):
    print("model-router evals: NOT RUN (no claude CLI on PATH)")
    sys.exit(2)
plugin = Path(__file__).resolve().parents[1]
failures = []

manifest = json.loads((plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
m = re.search(r"export const VERSION = '([^']+)'", (plugin / "hooks" / "logic.ts").read_text(encoding="utf-8"))
if not m or m.group(1) != manifest:
    failures.append(f"VERSION in hooks/logic.ts is {m.group(1) if m else 'missing'}, plugin.json says {manifest}")

v = subprocess.run(["claude", "plugin", "validate", str(plugin)], capture_output=True, text=True)
if v.returncode != 0:
    failures.append("claude plugin validate failed:\n" + "\n".join((v.stdout + v.stderr).strip().splitlines()[-15:]))

r = subprocess.run(["claude", "plugin", "test", str(plugin)], capture_output=True, text=True)
print("\n".join((r.stdout + r.stderr).strip().splitlines()[-3:]))
if r.returncode != 0:
    failures.append("claude plugin test failed")

for f in failures:
    print(f"FAIL: {f}")
print(f"model-router evals: {'pass' if not failures else 'FAIL'}")
sys.exit(0 if not failures else 1)
