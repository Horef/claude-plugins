#!/usr/bin/env python3
"""Scripted evals for `helpers.py wait` (O37): wait only for news the lead has not been told, ignore messages from helpers that
are gone.

The real hc is replaced by a fake `hc` on PATH (a Python script driven by files in FAKE_DIR): `ls --json [--all]` prints
terminals.json (live ones only without --all), `events` prints a snapshot and then the lines of events.jsonl (a line
{"sleep": S} pauses, {"swap": "file"} replaces terminals.json first), `wait <me>` pops the next entry of messages.json (after its
delay, as a message) or sleeps until its timeout. Every hc call is logged. No real terminal is touched. Exit 0 when all pass.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HELPERS = HERE.parent / "scripts" / "helpers.py"

tmp = Path(tempfile.mkdtemp(prefix="herdr-delegate-wait-")).resolve()
bindir, fake = tmp / "bin", tmp / "fake"
bindir.mkdir()
fake.mkdir()
PY = sys.executable
(bindir / "hc").write_text(f"""#!{PY}
import json, os, shutil, sys, time
d = os.environ['FAKE_DIR']
args = sys.argv[1:]
open(d + '/hc.log', 'a').write(' '.join(args) + '\\n')
def terms():
    return json.load(open(d + '/terminals.json'))
if args[0] == 'ls':
    # compact rows like the real `hc ls --json`: no parent, status a plain word
    t = [{{'address': x['address'], 'state': x['state'], 'turn': x['turn'], 'status': (x.get('status') or {{}}).get('state')}}
         for x in terms() if x.get('state') == 'live']
    print(json.dumps({{'hidden_finished': 0, 'terminals': t}}))
elif args[0] == 'get':
    found = [x for x in terms() if x['address'] == args[1]]
    print(json.dumps(found[0]) if found else '')
    sys.exit(0 if found else 1)
elif args[0] == 'events':
    # number this process atomically BEFORE printing its snapshot, so the lead cannot start the next one in between: the lead's
    # snapshot read (first line only) is process 1, the scripted changes belong to process 2, the live stream
    n = 1
    while True:
        try:
            os.close(os.open(d + '/events.%d' % n, os.O_CREAT | os.O_EXCL))
            break
        except FileExistsError:
            n += 1
    mine = [x for x in terms() if x.get('parent') == args[args.index('--children-of') + 1] and x.get('state') == 'live']
    print(json.dumps({{'seq': 1, 'terminals': mine}}), flush=True)
    p = d + '/events.jsonl'
    for line in (open(p).read().splitlines() if os.path.exists(p) and n == 2 else []):
        e = json.loads(line)
        if 'sleep' in e:
            time.sleep(e['sleep'])
            continue
        if 'swap' in e:
            shutil.copy(d + '/' + e['swap'], d + '/terminals.json')
            continue
        print(json.dumps({{'jsonrpc': '2.0', 'method': 'event', 'params': e}}), flush=True)
    time.sleep(60)
elif args[0] == 'wait':
    timeout = float(args[args.index('--timeout') + 1]) if '--timeout' in args else 180
    p, n = d + '/messages.json', d + '/messages.n'
    msgs = json.load(open(p)) if os.path.exists(p) else []
    i = int(open(n).read()) if os.path.exists(n) else 0
    if i < len(msgs) and msgs[i]['delay'] < timeout:
        open(n, 'w').write(str(i + 1))
        time.sleep(msgs[i]['delay'])
        print(json.dumps({{'children': [], 'ended': False, 'reason': 'message', 'from': msgs[i]['from'], 'status': 'working', 'terminal': args[1], 'turn': 1}}))
    else:
        time.sleep(timeout)
        print(json.dumps({{'children': [], 'ended': False, 'reason': 'timeout', 'status': 'working', 'terminal': args[1], 'turn': 1}}))
else:
    sys.exit(1)
""")
(bindir / "hc").chmod(0o755)


def term(addr, state="live", status=None, turn=0, ms=None, parent="t1", name=None, **extra):
    t = {"address": addr, "state": state, "turn": turn, "parent": parent, "name": name or "h" + addr}
    if status:
        t["status"] = {"app": "claude-code", "state": status}
        t["status_ms"] = ms
    t.update(extra)
    return t


def scenario(terminals, events=(), messages=(), swaps=None, keep_seen=False):
    for f in fake.glob("*"):
        f.unlink()
    if not keep_seen:
        shutil.rmtree(tmp / "cfg", ignore_errors=True)  # what the previous waits told the lead
    (fake / "terminals.json").write_text(json.dumps(terminals))
    for name, data in (swaps or {}).items():
        (fake / name).write_text(json.dumps(data))
    if events:
        (fake / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events))
    if messages:
        (fake / "messages.json").write_text(json.dumps(list(messages)))


def run_wait(timeout=3, me="t1"):
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}", FAKE_DIR=str(fake), XDG_CONFIG_HOME=str(tmp / "cfg"))
    env.pop("HC_TERMINAL_ID", None)
    if me:
        env["HC_TERMINAL_ID"] = me
    t0 = time.monotonic()
    r = subprocess.run([PY, str(HELPERS), "wait", "--timeout", str(timeout)], capture_output=True, text=True, env=env)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    try:
        got = json.loads(last)
    except ValueError:
        got = {}
    return r, got, time.monotonic() - t0


failures = 0


def check(ok, text):
    global failures
    failures += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {text}")


def tids(got):
    return [c["terminal"] for c in got.get("children", [])]


# 1. A child that finished and was reported does not end every later wait at once (the O37 loop).
scenario([term("t5", status="idle", turn=3, ms=100), term("t6", status="working", turn=0, ms=50)])
r, got, secs = run_wait()
check(r.returncode == 0 and got.get("reason") == "child" and tids(got) == ["t5"], f"a finished child is reported once: {got}")
(fake / "hc.log").unlink()
r, got, secs = run_wait(timeout=2)
check(r.returncode == 1 and got.get("reason") == "timeout" and secs >= 1.5 and got.get("working") == ["t6"],
      f"the same child is not reported again; the wait runs to its timeout ({secs:.1f}s): {got}")
check((fake / "hc.log").exists() and "wait --children" not in (fake / "hc.log").read_text(), "wait does not use hc wait --children (it returns at once for done children)")

# 2. News that happens during the wait ends it, with the helper named.
scenario([term("t5", status="working", turn=0, ms=10)], events=[{"swap": "t5-done.json"}, {"type": "status", "terminal": "t5"}],
         swaps={"t5-done.json": [term("t5", status="idle", turn=1, ms=500)]})
r, got, secs = run_wait(timeout=10)
check(got.get("reason") == "child" and tids(got) == ["t5"] and got["children"][0]["status"] == "idle" and secs < 5,
      f"a helper finishing during the wait ends it ({secs:.1f}s): {got}")

# 3. Blocked on the same turn is news; once told, it is not repeated.
scenario([term("t5", status="working", turn=0, ms=10)], events=[{"swap": "t5-blocked.json"}, {"type": "status", "terminal": "t5"}],
         swaps={"t5-blocked.json": [term("t5", status="blocked", turn=0, ms=20)]})
r, got, secs = run_wait(timeout=10)
check(got.get("reason") == "child" and tids(got) == ["t5"] and got["children"][0]["status"] == "blocked", f"a blocked helper is news: {got}")
scenario([term("t5", status="blocked", turn=0, ms=20)], keep_seen=True)
r, got, secs = run_wait(timeout=1)
check(got.get("reason") == "timeout", f"a blocked helper already reported is not reported again: {got}")

# 4. A message from a live helper (or from the person) ends the wait; one from a helper that is gone does not.
scenario([term("t5", status="working", turn=0, ms=10)], messages=[{"delay": 0.3, "from": "t5"}])
r, got, secs = run_wait(timeout=10)
check(got.get("reason") == "message" and got.get("from") == "t5" and secs < 5, f"a message from a live helper ends the wait: {got}")
scenario([term("t5", status="working", turn=0, ms=10)], messages=[{"delay": 0.2, "from": "t9"}])
r, got, secs = run_wait(timeout=2)
check(got.get("reason") == "timeout" and "t9" in got.get("ignored", []) and secs >= 1.5,
      f"a message from a killed helper is ignored, the wait goes on ({secs:.1f}s): {got}")
scenario([term("t5", status="working", turn=0, ms=10)], messages=[{"delay": 0.2, "from": "t9"}, {"delay": 0.2, "from": "t5"}])
r, got, secs = run_wait(timeout=10)
check(got.get("reason") == "message" and got.get("from") == "t5" and "t9" in got.get("ignored", []),
      f"after ignoring a gone sender the next real message ends it: {got}")
scenario([term("t5", status="working", turn=0, ms=10)], messages=[{"delay": 0.2, "from": None}])
r, got, secs = run_wait(timeout=10)
check(got.get("reason") == "message" and got.get("from") is None, f"a message typed by the person ends the wait: {got}")

# 5. A helper that exited (gone from the live snapshot, `hc get` says finished) ends the wait once; another lead's helper is not mine.
scenario([term("t5", status="working", turn=1, ms=10), term("t7", status="idle", turn=4, ms=70, parent="t2")])
r, got, secs = run_wait(timeout=1)
scenario([term("t5", state="finished", turn=2, finished_ms=900, exit_code=0), term("t7", status="idle", turn=4, ms=70, parent="t2")], keep_seen=True)
r, got, secs = run_wait(timeout=2)
check(got.get("reason") == "child" and tids(got) == ["t5"] and got["children"][0].get("exited"),
      f"an exited helper is news, another lead's helper is not: {got}")
r, got, secs = run_wait(timeout=1)
check(got.get("reason") == "timeout", f"an exited helper is told once: {got}")

# 6. Outside an hc terminal: say so.
r, got, secs = run_wait(me=None)
check(r.returncode == 2 and "HC_TERMINAL_ID" in r.stderr, f"no HC_TERMINAL_ID: exit {r.returncode}: {r.stderr.strip()!r}")

# 7. A fresh helper that is idle at startup (turn 0) is not news.
scenario([term("t5", status="idle", turn=0, ms=10)])
r, got, secs = run_wait(timeout=1)
check(got.get("reason") == "timeout", f"startup idle (turn 0) is not news: {got}")

# 8. A helper launched with notes (notify: true) still ends the wait, marked noted; one launched with --no-notify is not marked.
scenario([term("t5", status="blocked", turn=1, ms=10, notify=True), term("t6", status="idle", turn=2, ms=20, notify=False)])
r, got, secs = run_wait(timeout=1)
kids = {c["terminal"]: c for c in got.get("children", [])}
check(got.get("reason") == "child" and kids.get("t5", {}).get("noted") is True and "noted" not in kids.get("t6", {"noted": 1}),
      f"noted marks only helpers hc also sends notes about: {got}")

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
