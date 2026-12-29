#!/usr/bin/env python3
"""Scripted checks of research-talks: the starter project passes check_talk.py; each planted fault is named; and, where latexmk and
lualatex are installed, the starter builds (slides, speaker's pages, handout, sheet, dense size) without an error or an overfull box, and an
unknown number stops the build. Exit 0 when all pass, 1 otherwise. Without LaTeX the build part is skipped, and the output says so."""
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
TALK = (SKILL / "templates/talk/talk.tex").read_text(encoding="utf-8")
NUMS = (SKILL / "templates/talk/numbers.tex").read_text(encoding="utf-8")
SAY = "\\say{Say first what the axes are.}"
failures = []


def report(name, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      {detail[-900:]}"))
    if not ok:
        failures.append(name)


def check(talk=TALK, nums=NUMS, *extra, log="This is LuaHBTeX\n"):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "talk.tex").write_text(talk, encoding="utf-8"), (Path(d) / "numbers.tex").write_text(nums, encoding="utf-8")
        if log is not None:
            (Path(d) / "talk.log").write_text(log, encoding="utf-8")
        r = subprocess.run([sys.executable, str(SKILL / "scripts/check_talk.py"), f"{d}/talk.tex", *extra], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr


def swap(text, old, new):
    assert text.count(old) == 1, f"the template changed: {old!r} stands there {text.count(old)} times"
    return text.replace(old, new)


FAULTS = {      # name: (arguments of check, what the output must say)
    "a digit typed in a sentence": ((swap(TALK, "in \\lit{3} of \\lit{3} runs", "in 17 of \\lit{3} runs"),), "17 typed by hand"),
    "a percentage typed in a sentence": ((swap(TALK, "in \\lit{3} of \\lit{3} runs", "in 64\\% of the runs"),), "64 typed by hand"),
    "a digit in a drawing's words": ((swap(TALK, "{the puzzle}", "{the puzzle, 12 times}"),), "12 typed by hand"),
    "an unknown number": ((swap(TALK, "From \\numu{demo.old}", "From \\numu{demo.lost}"),), "'demo.lost' is used, but no file defines it"),
    "a number without a source": ((TALK, NUMS.replace("{made up for the template}", "{}", 1)), "'demo.old' has no source"),
    "a value that waits": ((TALK, NUMS.replace("{87}", "{\\waits}")), "'demo.new' still waits"),
    "no \\say": ((swap(TALK, SAY, ""),), f"slide 2 (line {TALK[:TALK.index('name=result')].count(chr(10)) + 1}): no \\say"),
    "no minutes": ((swap(TALK, "[minutes=2,name=result]", "[name=result]"),), "no minutes"),
    "too many minutes": ((TALK, NUMS, "--minutes", "5"), "6 minutes planned, 5 available"),
    # the next seven passed unseen in the first version: found by an agent that made a talk with the skill (2026-12-29)
    "a digit right after a brace": ((swap(TALK, "\\para{An animal,", "\\para{42 animals,"),), "42 typed by hand"),
    "a digit right after a brace in a heading": ((swap(TALK, "\\says{End on", "\\head{3 of 4 animals}\\says{End on"),), "3 typed by hand"),
    "a result that looks like a year": ((swap(TALK, "in \\lit{3} of \\lit{3} runs", "after 1500 generations"),), "1500 typed by hand"),
    "a digit in a title": ((swap(TALK, "{The title is the result, not the topic}", "{Accuracy rose by 47 points}"),), "47 typed by hand"),
    "no log": ((TALK, NUMS), "talk.log is not there"),
    "a title that is too long, in the log": ((TALK, NUMS), "Title of slide 2 is too long"),
    "discussion minutes in the talk's time": ((swap(TALK, "[minutes=5,discussion,", "[minutes=5,"), NUMS, "--minutes", "6"), "11 minutes planned, 6 available"),
    "an overfull box in the log": ((TALK, NUMS), "Overfull"),
    "a file that is no talk": (("\\documentclass{article}\\begin{document}x\\end{document}",), "no \\begin{slide} found"),
}


def build(job):
    """One kind of build in its own folder."""
    name, targets, edit, expect = job
    with tempfile.TemporaryDirectory() as d:
        dest = Path(d) / "talk"
        shutil.copytree(SKILL / "templates/talk", dest), shutil.copy(SKILL / "scripts/check_talk.py", dest)
        if edit:
            (dest / "talk.tex").write_text(edit(TALK), encoding="utf-8")
        r = subprocess.run(["make", f"PY={sys.executable}", *targets], cwd=dest, capture_output=True, text=True)
        out = r.stdout + r.stderr
        logs = "".join(p.read_text(encoding="utf-8", errors="replace") for p in dest.glob("talk*.log"))
        if expect:
            return name, r.returncode != 0 and expect in re.sub(r"\s*\n\s*", " ", out + logs), out + logs[-600:]
        bad = re.findall(r"(?m)^(?:!.*|Overfull.*)$", logs)
        missing = [t for t in targets if t in ("notes", "handout") and not (dest / f"talk_{t}.pdf").exists()] + (["sheet"] if "sheet" in targets and not (dest / "sheet.pdf").exists() else [])
        return name, r.returncode == 0 and (dest / "talk.pdf").exists() and not bad and not missing, f"{out}\n{bad} missing {missing}"


LOGS = {"no log": None, "an overfull box in the log": "Overfull \\hbox (12pt too wide)\n",
        "a title that is too long, in the log": "Package beamerthemetalk Warning: Title of slide 2 is too long.\n"}
code, out = check(TALK, NUMS, "--minutes", "6")
report("the starter passes, discussion not counted", code == 0 and "0 to fix" in out and "6 minutes and 5 for discussion" in out, out)
code, out = check(swap(TALK, "Not an overview slide.", "Palmer, 1999. Marr (1982)."))
report("years of citations pass", code == 0, out)
code, out = check(swap(TALK, "Say first what the axes are.", "It took 12 days. ``Their words'' again."))
report("digits and quotations in \\say are listed", code == 0 and "2: 12" in out and "slide 2: Their words" in out, out)
code, out = check(swap(TALK, "{The details somebody will ask for}", "{He said ``only this''}").replace("Definitions, methods, a table.", "Vol. 266, 504."))
report("back-up digits are listed, not failed; quotations are listed", code == 0 and "5: 266; 5: 504" in out and "slide 5: only this" in out, out)
for name, (args, words) in FAULTS.items():
    code, out = check(*args, log=LOGS.get(name, "This is LuaHBTeX\n"))
    report(f"names {name}", code == 1 and words in out, f"exit {code}, wanted {words!r}\n{out}")
if shutil.which("latexmk") and shutil.which("lualatex"):
    jobs = [("builds: slides, then its own check", ["talk.pdf", "check", "clean", "check"], None, None), ("builds: speaker's pages", ["notes"], None, None),
            ("builds: handout and sheet", ["handout", "sheet"], None, None),
            ("builds: the dense size", ["talk.pdf"], lambda t: swap(t, "\\usetheme{talk}", "\\usetheme[dense]{talk}"), None),
            ("an unknown number stops the build", ["talk.pdf"], lambda t: swap(t, "From \\numu{demo.old}", "From \\numu{demo.lost}"), "No number 'demo.lost'"),
            ("a long title is reported", ["check"], lambda t: swap(t, "{The title is the result, not the topic}", "{A title that says far more than one line of a slide can ever hold at this size}"), "Title of slide 2 is too long"),
            ("marks, topic pages, bars with words", ["talk.pdf"], lambda t: swap(swap(swap(t, "\\begin{document}", "\\definemark{Model}{ink2}\n\\begin{document}"), "\\section{The answer}", "\\topic{The answer}{one\\\\two}"), "\\valuebar{20}", "\\valuebar[over half]{20}").replace("name=verdict", "mark=Model,name=verdict"), None)]
    with ThreadPoolExecutor(3) as pool:
        for name, ok, detail in pool.map(build, jobs):
            report(name, ok, detail)
else:
    print("latexmk or lualatex missing: the seven build checks were NOT RUN")
print(f"{len(failures)} failed" if failures else "all passed")
sys.exit(bool(failures))
