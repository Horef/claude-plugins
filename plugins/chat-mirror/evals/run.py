"""Scripted eval for chat-mirror: `claude plugin validate` passes, then the mod's engine tests (claude plugin test).

The tests cover what is read, told apart and paged; how good a recap is that rests on it is judged (cases.md). Exit 2 when the claude CLI is missing.
"""
import shutil
import subprocess
import sys
from pathlib import Path

if not shutil.which("claude"):
    print("chat-mirror evals: NOT RUN (no claude CLI on PATH)")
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
print(f"chat-mirror evals: {'pass' if not failures else 'FAIL'}")
sys.exit(0 if not failures else 1)
