#!/usr/bin/env python3
"""Scripted evals for `helpers.py kill` (O49): a helper's process tree, process-group mates and orphans whose cwd is its worktree are
stopped after `hc kill`; a kept job, an unrelated process, another helper's tree and the lead itself are not; a process that ignores TERM
is KILLed; survivors are reported loudly.

Real processes (sleeping python scripts) in a temp folder; the real hc is replaced by a fake `hc` on PATH (`get`, `ls`, `kill` from
files in FAKE_DIR; `kill` ends only the helper's own program, as the real one does). Everything started here is killed in the `finally`,
and every sleeper ends by itself after 120 s should that fail. Exit 0 when every check passes, 1 otherwise.
"""
import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
tmp = Path(tempfile.mkdtemp(prefix="herdr-delegate-kill-")).resolve()
os.environ["XDG_CONFIG_HOME"] = str(tmp / "cfg")
os.environ["HOME"] = str(tmp / "home")
import helpers  # noqa: E402

PY = sys.executable
wt, elsewhere, pids_dir, fake = tmp / "wt", tmp / "elsewhere", tmp / "pids", tmp / "fake"
for d in (wt, elsewhere, pids_dir, fake, tmp / "bin", tmp / "home"):
    d.mkdir(parents=True, exist_ok=True)
(tmp / "bin" / "hc").write_text(f"""#!{PY}
import json, os, signal, sys
d, a = os.environ['FAKE_DIR'], sys.argv[1:]
if a[0] == 'ls':
    print(json.dumps({{'terminals': [{{'address': 't1'}}, {{'address': 't2'}}]}}))
elif a[0] == 'get':
    print(open(d + '/' + {{'helper': 't1'}}.get(a[1], a[1]) + '.json').read())
elif a[0] == 'kill':
    pid = json.loads(open(d + '/t1.json').read())['pid']
    os.kill(pid, signal.SIGTERM)  # the helper's own program only: what it started stays
else:
    sys.exit(1)
""")
(tmp / "bin" / "hc").chmod(0o755)
os.environ["PATH"] = f"{tmp / 'bin'}:{os.environ['PATH']}"
os.environ["FAKE_DIR"] = str(fake)

# tree.py <prefix> <spec>...: spec name:cwd:how:term. how = child (a child in our group), session (a child in its own session) or
# orphan (double-forked and detached: reparented, not a descendant); term = ign (ignores SIGTERM) or std. Each sleeper writes its pid to
# pids/<prefix>-<name>. Then this script sleeps as the "helper".
(tmp / "tree.py").write_text(f"""
import os, signal, subprocess, sys, time
pids = {str(pids_dir)!r}
SLEEPER = ("import os, signal, sys, time\\nif sys.argv[3] == 'ign': signal.signal(signal.SIGTERM, signal.SIG_IGN)\\n"
           "open(sys.argv[2], 'w').write(str(os.getpid()))\\ntime.sleep(120)")
def sleeper(tag, cwd, term):
    return [{PY!r}, '-c', SLEEPER, tag, pids + '/' + tag, term]
prefix = sys.argv[1]
for spec in sys.argv[2:]:
    name, cwd, how, term = spec.split(':')
    cmd = sleeper(prefix + '-' + name, cwd, term)
    if how == 'orphan':
        if os.fork() == 0:
            os.setsid()
            if os.fork() == 0:
                os.chdir(cwd)
                os.execv(cmd[0], cmd)
            os._exit(0)
        os.wait()
    else:
        subprocess.Popen(cmd, cwd=cwd, start_new_session=(how == 'session'))
open(pids + '/' + prefix + '-self', 'w').write(str(os.getpid()))
time.sleep(120)
""")

started = []  # every process we start, for the cleanup


def spawn(prefix, *specs):
    p = subprocess.Popen([PY, str(tmp / "tree.py"), prefix, *specs], cwd=elsewhere)  # not the lead's cwd (wt): only the sleepers are in wt
    started.append(p)
    return p


def pid_of(tag):
    path = pids_dir / tag
    for _ in range(100):
        if path.exists() and path.read_text().strip():
            return int(path.read_text())
        time.sleep(0.1)
    raise RuntimeError(f"{tag} did not start")


def is_alive(pid):
    return helpers.alive(helpers.ps_table(), pid)


def run_kill(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = helpers.kill_cmd(list(args))
    return code, out.getvalue(), err.getvalue()


failures = 0


def check(ok, text):
    global failures
    failures += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {text}")


def scenario(prefix):
    """A helper H with a child C (same group), a child D in its own session (cwd wt), orphans O (cwd wt) and S (cwd wt, ignores TERM),
    a job K to keep (cwd wt, matched by --keep-match), an unrelated B, and another helper X whose child Y has its cwd in wt too."""
    h = spawn(prefix + "H", "C:%s:child:std" % elsewhere, "D:%s:session:std" % wt, "O:%s:orphan:std" % wt,
              "S:%s:orphan:ign" % wt, "K:%s:orphan:std" % wt)
    x = spawn(prefix + "X", "Y:%s:session:std" % wt)
    b = spawn(prefix + "B", "B:%s:session:std" % elsewhere)
    ids = {n: pid_of(f"{prefix}H-{n}") for n in ("C", "D", "O", "S", "K")}
    ids.update(Y=pid_of(f"{prefix}X-Y"), B=pid_of(f"{prefix}B-B"), H=h.pid, X=x.pid)
    for n, (pid, cwd) in {"t1": (h.pid, wt), "t2": (x.pid, elsewhere)}.items():
        (fake / f"{n}.json").write_text(json.dumps({"address": n, "pid": pid, "cwd": str(cwd), "foreground": {"pid": pid, "cwd": str(cwd)}}))
    return ids


home = os.getcwd()
try:
    os.chdir(wt)  # the lead itself has its cwd in the worktree: it must never be a target
    # 1. dry run lists the helper's tree, the orphans by cwd, and nothing else; nothing is stopped.
    ids = scenario("a")
    code, out, err = run_kill("helper", "--worktree", str(wt), "--dry-run", "--keep-match", r"H-K\b", "--grace", "2")
    rep = json.loads(out)
    found = {int(p): v["why"] for p, v in rep["found"].items()}
    check(code == 0 and found.get(ids["C"]) == "tree" and found.get(ids["D"]) == "tree" and found.get(ids["O"]) == "cwd"
          and found.get(ids["S"]) == "cwd" and found.get(ids["H"]) == "tree", f"dry run finds tree and cwd orphans: {found}")
    check(not ({ids["K"], ids["B"], ids["Y"], ids["X"], os.getpid()} & set(found)),
          "dry run leaves out the kept job, the unrelated process, another helper's tree and the lead")
    check(all(is_alive(p) for p in ids.values()), "dry run stops nothing")
    # 2. the real run: TERM, then KILL for the one that ignores it; only the helper's own are gone.
    code, out, err = run_kill("helper", "--worktree", str(wt), "--keep-match", r"H-K\b", "--grace", "2")
    rep = json.loads(out)
    gone = [n for n in ("H", "C", "D", "O", "S") if not is_alive(ids[n])]
    check(code == 0 and gone == ["H", "C", "D", "O", "S"] and rep["survivors"] == {}, f"kill stops tree, group and cwd orphans: gone {gone}, exit {code} {err.strip()}")
    check(rep["stopped"].get(str(ids["S"])) == "KILL" and rep["stopped"].get(str(ids["O"])) == "TERM", f"a process that ignores TERM is KILLed: {rep['stopped']}")
    check(all(is_alive(ids[n]) for n in ("K", "B", "Y", "X")) and os.getpid() in helpers.ps_table(),
          "kept job, unrelated process, another helper's tree and the lead are alive")
    # 3. survivors are reported loudly: a stop that does nothing leaves processes, which are named on stderr with exit 1.
    ids2 = scenario("b")
    real_stop = helpers.stop_all
    helpers.stop_all = lambda pids, table_fn, grace, **kw: {pid: "TERM" for pid in pids}
    try:
        code, out, err = run_kill("helper", "--worktree", str(wt), "--keep-match", r"H-K\b", "--grace", "2")
    finally:
        helpers.stop_all = real_stop
    rep = json.loads(out)
    check(code == 1 and "SURVIVORS" in err and str(ids2["O"]) in err and str(ids2["O"]) in rep["survivors"], f"survivors reported loudly: exit {code}, {err.strip()[:120]}")
    # 4. `/` is not a worktree.
    code, out, err = run_kill("helper", "--worktree", "/", "--dry-run", "--grace", "1")
    check(code == 1 and "own worktree" in err, f"a worktree of / is refused: {err.strip()[:80]}")
finally:
    os.chdir(home)
    for p in list(started):
        with contextlib.suppress(OSError):
            p.kill()
    for f in pids_dir.glob("*"):
        with contextlib.suppress(OSError, ValueError):
            os.kill(int(f.read_text()), signal.SIGKILL)
    for p in started:
        with contextlib.suppress(Exception):
            p.wait(timeout=5)
    shutil.rmtree(tmp, ignore_errors=True)

# 5. A linked git worktree is the helper's own folder (found from the record's cwd); the main checkout is not, and `~` or `/` is refused.
repo = Path(tempfile.mkdtemp(prefix="herdr-delegate-kill-git-")).resolve()
try:
    genv = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    for argv in (["init", "-q", "main"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", "../linked"]):
        subprocess.run(["git", "-C", str(repo / "main"), *argv] if argv[0] != "init" else ["git", "-C", str(repo), *argv],
                       check=True, capture_output=True, env=genv)
    check(helpers.worktree_root(str(repo / "main")) is None and helpers.worktree_root(str(repo / "linked")) == str(repo / "linked"),
          "only a linked git worktree is scanned for cwd matches, not the main checkout")
    check(helpers.worktree_root(str(tmp)) is None, "a folder outside git is not a worktree")
finally:
    shutil.rmtree(repo, ignore_errors=True)
print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
