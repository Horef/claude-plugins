#!/usr/bin/env python3
"""Scripted evals for herdr-delegate's pre-launch checks in `pick` (O42), usage marks (O35), agy's model group read from the
helper's screen (O39), and the per-provider daily share (O41).

Runs against a temporary HOME / XDG_CONFIG_HOME per scenario and fake kiro-cli, agy, copilot and hc binaries on PATH, never the
real CLIs, the network or the real config. run.py starts this file in its own process. Exit 0 when every check passes, 1 otherwise.
"""
import contextlib
import datetime as dt
import io
import json
import os
import stat
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

tmp = Path(tempfile.mkdtemp(prefix="herdr-delegate-prelaunch-")).resolve()
bindir = tmp / "bin"
bindir.mkdir()
PY = sys.executable
os.environ.update(HOME=str(tmp / "home"), PATH=f"{bindir}:/usr/bin:/bin", FAKE_DIR=str(tmp / "fake"),
                  CODEX_HOME=str(tmp / "codex"))
for var in ("CLAUDE_CONFIG_DIR",):
    os.environ.pop(var, None)
(tmp / "home").mkdir()
(tmp / "fake").mkdir()

# kiro-cli: `whoami` exits 0 unless a file named whoami-fail exists; every call is logged. Anything else fails.
FAKE_KIRO = f"""#!{PY}
import os, sys
d = os.environ['FAKE_DIR']
open(d + '/kiro.log', 'a').write(' '.join(sys.argv[1:]) + '\\n')
if sys.argv[1:2] == ['whoami']:
    if os.path.exists(d + '/whoami-fail'):
        print('Not logged in')
        sys.exit(1)
    sys.exit(0)
sys.exit(1)
"""
# agy: `-p /usage` prints the JSON in usage.json (logged); anything else fails.
FAKE_AGY = f"""#!{PY}
import os, sys
d = os.environ['FAKE_DIR']
if '/usage' in sys.argv:
    open(d + '/agy.log', 'a').write('usage\\n')
    print(open(d + '/usage.json').read())
    sys.exit(0)
sys.exit(1)
"""
FAKE_COPILOT = "#!/bin/sh\nexit 1\n"
# hc: `get --json NAME` and `read NAME` answer from files named after the helper.
FAKE_HC = f"""#!{PY}
import os, sys
d = os.environ['FAKE_DIR']
a = sys.argv[1:]
if a[:1] == ['get']:
    print(open(d + '/get-' + a[-1] + '.json').read())
elif a[:1] == ['read']:
    print(open(d + '/screen-' + a[1] + '.txt').read())
else:
    sys.exit(1)
"""
for cli, text in (("kiro-cli", FAKE_KIRO), ("agy", FAKE_AGY), ("copilot", FAKE_COPILOT), ("hc", FAKE_HC)):
    path = bindir / cli
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)

import helpers  # noqa: E402

failures = 0
scenario_no = 0


def check(ok, label, detail=""):
    global failures
    failures += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {label}" + (f": {detail}" if detail and not ok else ""))


def fresh():
    """A new config dir and fake-state dir: each scenario starts with no marks, caches, ledger or templates."""
    global scenario_no
    scenario_no += 1
    os.environ["XDG_CONFIG_HOME"] = str(tmp / f"cfg{scenario_no}")
    fake = tmp / "fake"
    for f in fake.glob("*"):
        f.unlink()
    return Path(os.environ["XDG_CONFIG_HOME"]) / "herdr-delegate"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = helpers.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def fake(name, text):
    (tmp / "fake" / name).write_text(text)


def usage_json(gemini, claude, gemini_reset=None, claude_reset=None):
    """What `agy -p /usage --output-format json` prints: remaining weekly fractions per group (and each reset time)."""
    def group(name, left, reset):
        bucket = {"id": name, "name": "Weekly Limit Remaining", "window": "weekly", "remaining_fraction": left}
        if reset:
            bucket["reset_time"] = reset
        return {"name": name, "description": "", "buckets": [bucket]}
    return json.dumps({"command": {"name": "usage", "data": {"groups": [
        group("Gemini Models", gemini, gemini_reset), group("Claude and GPT models", claude, claude_reset)]}}})


def stamp(hours):
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def lines(name):
    path = tmp / "fake" / name
    return path.read_text().splitlines() if path.exists() else []


# --- O42: Kiro is checked with `kiro-cli whoami` before it is picked, not only when a login mark exists
fresh()
fake("whoami-fail", "")
code, out, err = run("pick", "kiro-standard,copilot-standard")
check(out.strip() == "copilot-standard" and "not logged in" in err, "pick skips a logged-out Kiro and says why", f"{out!r} {err!r}")
code, out, err = run("status")
check("not logged in" in next((l for l in out.splitlines() if l.startswith("kiro")), ""), "status shows a logged-out Kiro", out)
fresh()
code, out, _ = run("pick", "kiro-standard,copilot-standard")
code, out2, _ = run("pick", "kiro-standard,copilot-standard")
check(out.strip() == out2.strip() == "kiro-standard", "pick takes a logged-in Kiro", f"{out!r} {out2!r}")
check(lines("kiro.log").count("whoami") == 1, "a successful login check is cached between picks", str(lines("kiro.log")))

# --- O42: agy's /usage says a model group is used up (remaining 0 until its reset): pick skips agy templates of that group
fresh()
fake("usage.json", usage_json(0.0, 0.5, gemini_reset=stamp(48)))
code, out, err = run("pick", "agy-deep,copilot-deep")
check(out.strip() == "copilot-deep" and "Gemini Models" in err and "used up" in err, "pick skips agy when its model group has 0 left", f"{out!r} {err!r}")
code, out, err = run("pick", "agy-deep,copilot-deep")
check(lines("agy.log") == ["usage"], "the agy /usage reading is cached between picks", str(lines("agy.log")))
fresh()
fake("usage.json", usage_json(0.4, 0.0, claude_reset=stamp(48)))
code, out, err = run("pick", "agy-deep,copilot-deep")
check(out.strip() == "agy-deep", "an exhausted group other than the template's does not block agy", f"{out!r} {err!r}")
fresh()
fake("usage.json", usage_json(0.0, 0.5, gemini_reset="2020-01-01T00:00:00Z"))
code, out, err = run("pick", "agy-deep,copilot-deep")
check(out.strip() == "agy-deep", "a group at 0 whose reset time has passed is not exhausted", f"{out!r} {err!r}")

# --- O42: a launch failure the lead saw on the screen (Copilot's org budget has no cheap reading) is remembered for hours
fresh()
code, out, _ = run("out", "copilot", "--until", "6h")
state = json.loads((tmp / f"cfg{scenario_no}" / "herdr-delegate" / "quota.json").read_text())
check(code == 0 and "T" in state.get("copilot", ""), "out --until 6h stores a date and time", str(state))
code, out, err = run("pick", "copilot-standard,kiro-standard")
check(out.strip() == "kiro-standard", "pick skips a provider marked out for hours", f"{out!r} {err!r}")
code, out, _ = run("status")
check("out until" in next((l for l in out.splitlines() if l.startswith("copilot")), ""), "status shows the hours mark", out)
fresh()
helpers.save({"copilot": (dt.datetime.now() - dt.timedelta(hours=1)).isoformat(timespec="minutes")})
code, out, _ = run("pick", "copilot-standard,kiro-standard")
check(out.strip() == "copilot-standard", "an hours mark in the past has expired", out)
code, _, err = run("out", "copilot", "--until", "soon")
check(code == 2, "out --until rejects text that is neither a date nor hours", err)

# --- O35: `mark` records a fresh usage mark; `usage` warns when the mark predates the helper
fresh()
fake("usage.json", usage_json(0.9, 0.8))
code, out, _ = run("mark", "agy-deep")
snap = json.loads((tmp / f"cfg{scenario_no}" / "herdr-delegate" / "agy-usage.json").read_text()) if code == 0 else {}
check(code == 0 and abs(snap.get("time", 0) - time.time()) < 60 and snap["weekly"]["Gemini Models"] == 0.9, "mark records a fresh agy mark", f"{code} {out!r} {snap}")
code, out, _ = run("mark", "kiro-standard")
check(code == 0 and "no mark needed" in out, "mark says Kiro needs none (usage is read from its screen)", out)


def helper(name, template, created, screen="", address="t7"):
    fake(f"get-{name}.json", json.dumps({"address": address, "template": template, "created_ms": int(created * 1000)}))
    fake(f"screen-{name}.txt", screen)


def set_mark(hours_before_now, weekly):
    helpers.write_json(helpers.agy_snapshot_file(), {"time": time.time() - hours_before_now * 3600, "weekly": weekly})


fresh()
fake("usage.json", usage_json(0.8, 0.8))
helper("late", "agy-deep", time.time() - 600, "auto · Gemini 4 Neon · high")
set_mark(5, {"Gemini Models": 0.9, "Claude and GPT models": 0.8})
code, out, err = run("usage", "late")
check(code == 0 and json.loads(out)["amount"] == 10.0 and "usage mark" in err and "mark agy-" in err,
      "usage warns when the mark is older than the helper's start", f"{code} {out!r} {err!r}")
set_mark(0.001, {"Gemini Models": 0.9, "Claude and GPT models": 0.8})  # a mark a few seconds before the launch, as pick leaves it
code, out, err = run("usage", "late")
check(code == 0 and "usage mark" not in err, "no warning for a mark just before the helper's start", err)

# --- O39: agy usage reads the group of the model on the helper's screen, not the template's
check(helpers.agy_screen_model("Gemini 4 Neon (High)\n...\n auto · Claude Opus 5.5 · high\n") == "claude-opus-5-5",
      "the status line's model wins over the banner (a /model switch)")
check(helpers.agy_screen_model("x\nGemini 4 Neon (High)\ny\n") == "gemini-4-neon", "the banner is read when there is no status line")
check(helpers.agy_screen_model("nothing about a model here") is None, "no model on the screen is None")
fresh()
fake("usage.json", usage_json(0.9, 0.7))
helper("switched", "agy-deep", time.time(), (HERE / "screens" / "agy-switched.txt").read_text())
set_mark(0.001, {"Gemini Models": 0.9, "Claude and GPT models": 0.8})
code, out, err = run("usage", "switched")
got = json.loads(out) if out.strip() else None
check(got == {"provider": "agy", "amount": 10.0, "unit": "% of Claude and GPT models weekly"},
      "usage uses the model group shown on the screen after a /model switch", f"{code} {out!r} {err!r}")
helper("blind", "agy-deep", time.time(), "nothing readable")
set_mark(0.001, {"Gemini Models": 0.95, "Claude and GPT models": 0.8})
code, out, err = run("usage", "blind")
got = json.loads(out) if out.strip() else None
check(got == {"provider": "agy", "amount": 10.0, "unit": "% of Claude and GPT models weekly"} and "Gemini Models" in err,
      "with no model on the screen usage reports every group that dropped, largest first", f"{code} {out!r} {err!r}")

# --- O41: per-day spend ledger from `usage`, and a daily_share per provider
fresh()
kiro_screen = "▸ Credits: turn 1.00 • session {} | Time: 1s"
helper("k1", "kiro-standard", time.time(), kiro_screen.format("4.00"), address="t1")
helper("k2", "kiro-standard", time.time(), kiro_screen.format("3.00"), address="t2")
run("usage", "k1")
run("usage", "k1")
code, out, _ = run("usage", "k2")
ledger = json.loads((tmp / f"cfg{scenario_no}" / "herdr-delegate" / "spend.json").read_text()) if (tmp / f"cfg{scenario_no}" / "herdr-delegate" / "spend.json").exists() else {}
today = dt.date.today().isoformat()
check(ledger.get(today, {}).get("kiro") == {"t1": 4.0, "t2": 3.0}, "usage records each helper's spend once per day", str(ledger))
cfg_file = tmp / f"cfg{scenario_no}" / "herdr-delegate" / "helpers.json"
helpers.write_json(cfg_file, {"providers": {"kiro": {"daily_share": 6}}})
code, out, err = run("pick", "kiro-standard,copilot-standard")
check(out.strip() == "copilot-standard" and "daily_share" in err, "pick skips a provider whose spend today is over its daily_share", f"{out!r} {err!r}")
code, out, _ = run("status")
check("7" in next((l for l in out.splitlines() if l.startswith("kiro")), "") and "of 6" in out, "status shows today's spend against the share", out)
helpers.write_json(cfg_file, {"providers": {"kiro": {"daily_share": 10}}})
code, out, err = run("pick", "kiro-standard,copilot-standard")
check(out.strip() == "kiro-standard", "pick takes a provider under its daily_share", f"{out!r} {err!r}")
helpers.write_json(cfg_file, {})
code, out, err = run("pick", "kiro-standard,copilot-standard")
check(out.strip() == "kiro-standard", "no daily_share means no limit", f"{out!r} {err!r}")

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
