"""Scripted eval for session-handoff: `claude plugin validate` passes, then the mod's engine tests (claude plugin test).

The tests cover everything up to the session switch; the test kit cannot bind a session, so the switch itself and what
follows it are judged live (cases.md). Exit 2 when the claude CLI is missing.
"""
import shutil
import subprocess
import sys
from pathlib import Path

if not shutil.which("claude"):
    print("session-handoff evals: NOT RUN (no claude CLI on PATH)")
    sys.exit(2)
plugin = Path(__file__).resolve().parents[1]
failures = []

v = subprocess.run(["claude", "plugin", "validate", str(plugin)], capture_output=True, text=True)
if v.returncode != 0:
    failures.append("claude plugin validate failed:\n" + "\n".join((v.stdout + v.stderr).strip().splitlines()[-15:]))

r = subprocess.run(["claude", "plugin", "test", str(plugin)], capture_output=True, text=True)
print("\n".join((r.stdout + r.stderr).strip().splitlines()[-3:]))
if r.returncode != 0:
    failures.append("claude plugin test failed")

for f in failures:
    print(f"FAIL: {f}")
print(f"session-handoff evals: {'pass' if not failures else 'FAIL'}")
sys.exit(0 if not failures else 1)
