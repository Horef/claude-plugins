#!/usr/bin/env python3
"""Scripted evals for herdr-delegate (also account_cases.py, auto_account_cases.py, render_cases.py, direct_cases.py, prelaunch_cases.py, wait_cases.py, prompt_cases.py, kill_cases.py): prompt detection on real Copilot screens (captured 2026-11-01), usage read from Kiro and Copilot screens (2026-11-08).

Exit 0 when every check passes, 1 otherwise.
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="herdr-delegate-run-")  # pick may write a missing template: never the real config
import helpers  # noqa: E402

CASES = [
    ("copilot-shell.txt", ["rm -rf ./junk", "Do you want to run this command?", "3. No (Esc)"]),
    ("copilot-url.txt", ["https://httpbin.org/post", "Do you want to allow this access?", "4. No (Esc)"]),
    ("copilot-answered.txt", None),
]

failures = 0
for name, want in CASES:
    got = helpers.pending_prompt((HERE / "screens" / name).read_text())
    if want is None:
        ok = got is None
    else:
        ok = got is not None and all(any(w in line for line in got) for w in want)
    failures += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {got if not ok else 'detected as expected'}")

# pick order: the second-opinion tier (old name argon, still accepted) prefers agy over Copilot (Copilot's Gemini model falls back to Sonnet).
helpers.command_of = lambda name: "sh"
order = helpers.ORDER["argon"]
ok = order[0] == "agy-second" and order.index("agy-second") < order.index("copilot-second")
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} pick argon order: {order}")
import datetime as _dt
picked = [n for n in order if helpers.usable(n, {}, _dt.date(2026, 11, 6))][0]
ok = picked == "agy-second" and [n for n in order if helpers.usable(n, {"agy": "login"}, _dt.date(2026, 11, 6))] == ["copilot-second"]
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} pick argon takes agy, falls to copilot when agy is out")
# A login mark clears itself once the provider reports a login (O11); a failed check keeps it.
helpers.save = lambda state: None
helpers.logged_in = lambda p: p == "kiro"
state = {"kiro": "login", "agy": "login", "copilot": "2099-01-01"}
cleared = helpers.refresh_logins(state)
ok = cleared == ["kiro"] and state == {"agy": "login", "copilot": "2099-01-01"}
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} login mark clears when logged in again: {state}")
# Config, render, set, custom and models: own process, temp config dir, fake CLIs (render_cases.py).
import subprocess  # noqa: E402
sub = subprocess.run([sys.executable, str(HERE / "render_cases.py")], capture_output=True, text=True)
tail = sub.stdout.strip().splitlines()[-1] if sub.stdout.strip() else sub.stderr.strip()[-300:]
failures += sub.returncode != 0
print(f"{'OK  ' if sub.returncode == 0 else 'FAIL'} render_cases.py: {tail}")
if sub.returncode != 0:
    print("\n".join(l for l in sub.stdout.splitlines() if l.startswith("FAIL")))
# pick skips a template whose model the cache says is not offered (O7).
helpers.not_offered = lambda: {"agy-second"}
import io as _io, contextlib as _cl
out = _io.StringIO()
with _cl.redirect_stdout(out), _cl.redirect_stderr(_io.StringIO()):
    rc = helpers.main(["pick", "agy-second,copilot-second"], _dt.date(2026, 11, 7))
ok = rc == 0 and out.getvalue().strip() == "copilot-second"
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} pick skips a template whose model is not offered: {out.getvalue().strip()}")
# Copilot's path-access dialog (screen captured 2026-11-14, paths made generic) uses "enter select · esc cancel" (O10).
got = helpers.pending_prompt((HERE / "screens" / "copilot-path.txt").read_text())
ok = got is not None and any("Do you want to allow this?" in l for l in got) and any("remember these paths" in l for l in got)
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} copilot-path.txt: {got if not ok else 'detected as expected'}")
# pick takes template names; a provider name misses and says so instead of exiting silently (O28).
import os as _os, subprocess as _sp, tempfile as _tf2
_home = _tf2.mkdtemp()
_env = dict(_os.environ, HOME=_home, XDG_CONFIG_HOME=_home + "/cfg")
_r = _sp.run([sys.executable, str(HERE.parent / "scripts" / "helpers.py"), "pick", "kiro,agy"], capture_output=True, text=True, env=_env)
ok = _r.returncode == 1 and "no template named kiro" in _r.stderr and "kiro-standard" in _r.stderr
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} pick with provider names says which names it wants: {_r.stderr.strip()!r}")
# Usage read from real helper screens (captured 2026-11-08): the last figure, nothing for none or 0.
USAGE_CASES = [
    ("kiro", "kiro-done.txt", {"provider": "kiro", "amount": 2.13, "unit": "credits"}),
    ("copilot", "copilot-done.txt", {"provider": "copilot", "amount": 0.25, "unit": "AIC"}),
    ("copilot", "copilot-exit.txt", {"provider": "copilot", "amount": 30.04, "unit": "AIC"}),
    ("copilot", "copilot-shell.txt", None),
    ("agy", "kiro-done.txt", None),
]
for provider, name, want in USAGE_CASES:
    got = helpers.usage_of(provider, (HERE / "screens" / name).read_text())
    ok = got == want
    failures += not ok
    print(f"{'OK  ' if ok else 'FAIL'} usage {provider} {name}: {got}")
ok = helpers.usage_of("kiro", "▸ Credits: turn 0.00 • session 0.00 | Time: 1s") is None
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} usage of 0 is not reported")
# agy usage (2026-11-09): /usage groups, and the drop in the model's weekly fraction since pick's snapshot.
GROUPS = ["Gemini Models", "Claude and GPT models", "Gemini 4 Argon"]
ok = ([helpers.agy_group(m, GROUPS) for m in ("gemini-4-argon-medium", "claude-opus-5-5-high", "gpt-oss-120b-medium",
       "gemini-3.8-flash-high")] == ["Gemini 4 Argon", "Claude and GPT models", "Claude and GPT models", "Gemini Models"])
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} agy model ids map to their /usage group")
import tempfile as _tf
_tmp = Path(_tf.mkdtemp())
_saved = (helpers.agy_weekly, helpers.templates_dir, helpers.agy_snapshot_file)
helpers.templates_dir = lambda: _tmp
helpers.agy_snapshot_file = lambda: _tmp / "agy-usage.json"
(_tmp / "agy-argon.md").write_text("---\nname: agy-argon\ncommand: agy --model gemini-4-argon-high --mode auto\n---\n")
helpers.agy_weekly = lambda: {"Gemini Models": 1.0, "Gemini 4 Argon": 0.64}
helpers.agy_mark()
helpers.agy_weekly = lambda: {"Gemini Models": 0.99, "Gemini 4 Argon": 0.6}
got = helpers.agy_usage("agy-argon")
ok = got == {"provider": "agy", "amount": 4.0, "unit": "% of Gemini 4 Argon weekly"}
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} agy usage is the drop in its group's weekly fraction since pick: {got}")
helpers.agy_weekly = lambda: {}
ok = helpers.agy_usage("agy-argon") is None
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} agy usage is None when /usage can't be read")
helpers.agy_weekly, helpers.templates_dir, helpers.agy_snapshot_file = _saved
# Issue #89: with a login it cannot refresh, `agy -p /usage` opened a browser login through `open` on every read.
# A fake agy calls `open` when it is on PATH (as the real one does then); the read must run without it.
import os as _os
_bin, _opener = _tmp / "bin", _tmp / "opener"
_bin.mkdir(); _opener.mkdir()
(_opener / "open").write_text(f"#!/bin/sh\ntouch '{_tmp}/browser-opened'\n")
(_bin / "agy").write_text('#!/bin/sh\nif command -v open >/dev/null 2>&1; then open https://accounts.google.com; exit 3; fi\n'
                          'echo \'{"command": {"data": {"groups": [{"name": "Gemini Models", "buckets": '
                          '[{"window": "weekly", "remaining_fraction": 0.5}]}]}}}\'\n')
for _f in (_opener / "open", _bin / "agy"):
    _f.chmod(0o755)
_old_path = _os.environ.get("PATH", "")
_os.environ["PATH"] = f"{_opener}:{_bin}:{_old_path}"
try:
    exe, env = helpers.no_browser_cmd("agy")
    got = helpers.agy_weekly()
finally:
    _os.environ["PATH"] = _old_path
ok = (exe == [f"{_bin}/agy"] and str(_opener) not in env["PATH"].split(":") and got == {"Gemini Models": 0.5}
      and not (_tmp / "browser-opened").exists())
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} agy /usage runs by full path with no browser opener on PATH: {exe} {got}")
ok = helpers.no_browser_cmd("no-such-cli-xyz", path=str(_bin)) == (None, None)
failures += not ok
print(f"{'OK  ' if ok else 'FAIL'} a CLI that is not installed is not run")
print(f"{failures} failure(s)")
# Claude-account helpers, readings-based quota, usage delta and Codex quota: own process, temp HOME/XDG, fake CLIs.
acc = subprocess.run([sys.executable, str(HERE / "account_cases.py")], capture_output=True, text=True)
tail = acc.stdout.strip().splitlines()[-1] if acc.stdout.strip() else acc.stderr.strip()[-300:]
failures += acc.returncode != 0
print(f"{'OK  ' if acc.returncode == 0 else 'FAIL'} account_cases.py: {tail}")
if acc.returncode != 0:
    print("\n".join(l for l in acc.stdout.splitlines() if l.startswith("FAIL")))
# Automatic discovery of other Claude accounts: own process, temp HOME/XDG per scenario, fake claude CLI.
auto = subprocess.run([sys.executable, str(HERE / "auto_account_cases.py")], capture_output=True, text=True)
tail = auto.stdout.strip().splitlines()[-1] if auto.stdout.strip() else auto.stderr.strip()[-300:]
failures += auto.returncode != 0
print(f"{'OK  ' if auto.returncode == 0 else 'FAIL'} auto_account_cases.py: {tail}")
if auto.returncode != 0:
    print("\n".join(l for l in auto.stdout.splitlines() if l.startswith("FAIL")))
# NEW/GONE models, the `second` tier and its argon alias, direct mode (`run`): own process, temp HOME/XDG, fake CLIs.
direct = subprocess.run([sys.executable, str(HERE / "direct_cases.py")], capture_output=True, text=True)
tail = direct.stdout.strip().splitlines()[-1] if direct.stdout.strip() else direct.stderr.strip()[-300:]
failures += direct.returncode != 0
print(f"{'OK  ' if direct.returncode == 0 else 'FAIL'} direct_cases.py: {tail}")
if direct.returncode != 0:
    print("\n".join(l for l in direct.stdout.splitlines() if l.startswith("FAIL")))
# Pre-launch checks in pick, usage marks, agy's model group from the screen, daily share: own process, temp HOME/XDG, fake CLIs.
pre = subprocess.run([sys.executable, str(HERE / "prelaunch_cases.py")], capture_output=True, text=True)
tail = pre.stdout.strip().splitlines()[-1] if pre.stdout.strip() else pre.stderr.strip()[-300:]
failures += pre.returncode != 0
print(f"{'OK  ' if pre.returncode == 0 else 'FAIL'} prelaunch_cases.py: {tail}")
if pre.returncode != 0:
    print("\n".join(l for l in pre.stdout.splitlines() if l.startswith("FAIL")))
# `helpers.py wait` (O37): news only, senders that are gone ignored; own process, temp config dir, fake hc.
wait = subprocess.run([sys.executable, str(HERE / "wait_cases.py")], capture_output=True, text=True)
tail = wait.stdout.strip().splitlines()[-1] if wait.stdout.strip() else wait.stderr.strip()[-300:]
failures += wait.returncode != 0
print(f"{'OK  ' if wait.returncode == 0 else 'FAIL'} wait_cases.py: {tail}")
if wait.returncode != 0:
    print("\n".join(l for l in wait.stdout.splitlines() if l.startswith("FAIL")))
# `helpers.py prompt` on Copilot's path and paged dialogs, Claude's folder-trust dialog and an unknown blocked screen (O46, O48, O50): own process, fake hc.
prm = subprocess.run([sys.executable, str(HERE / "prompt_cases.py")], capture_output=True, text=True)
tail = prm.stdout.strip().splitlines()[-1] if prm.stdout.strip() else prm.stderr.strip()[-300:]
failures += prm.returncode != 0
print(f"{'OK  ' if prm.returncode == 0 else 'FAIL'} prompt_cases.py: {tail}")
if prm.returncode != 0:
    print("\n".join(l for l in prm.stdout.splitlines() if l.startswith("FAIL")))
# `helpers.py kill` (O49): real sleeping processes in a temp folder, fake hc; own process, cleans up after itself.
kl = subprocess.run([sys.executable, str(HERE / "kill_cases.py")], capture_output=True, text=True)
tail = kl.stdout.strip().splitlines()[-1] if kl.stdout.strip() else kl.stderr.strip()[-300:]
failures += kl.returncode != 0
print(f"{'OK  ' if kl.returncode == 0 else 'FAIL'} kill_cases.py: {tail}")
if kl.returncode != 0:
    print("\n".join(l for l in kl.stdout.splitlines() if l.startswith("FAIL")))
# `helpers.py cache` / `warm` (O52): fake provider records and clock, fake hc; a real warmer process that `kill` stops.
wm = subprocess.run([sys.executable, str(HERE / "warm_cases.py")], capture_output=True, text=True)
tail = wm.stdout.strip().splitlines()[-1] if wm.stdout.strip() else wm.stderr.strip()[-300:]
failures += wm.returncode != 0
print(f"{'OK  ' if wm.returncode == 0 else 'FAIL'} warm_cases.py: {tail}")
if wm.returncode != 0:
    print("\n".join(l for l in wm.stdout.splitlines() if l.startswith("FAIL")))
sys.exit(1 if failures else 0)
