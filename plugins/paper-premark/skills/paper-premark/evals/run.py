"""Scripted evals for paper-premark: scripts/validate_marks.py on synthetic extract files (no DEVONthink needed).

Checks that a good spec passes, and that each failure the skill warns about is caught: a string occurring
twice, a missing string, a soft hyphen, a `***` redaction, a string on the wrong page, a phantom (doubled) page,
and that NBSP in the text is normalised. R8: strings that start or end mid-word and more than 8 red marks fail;
back-references at the start of a mark, comment tags that do not match the colour and skim-safe page numbers that
look 0-based warn. O5: the shipped default palette is the default, a user profile overrides it, a malformed one fails loudly. Run: python evals/run.py (exit 1 on any failure).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_marks.py"
BASE = "x-devonthink-item://ABC?page="
PHANTOM = "\n".join(f"Line {i} of the duplicated page text" for i in range(8))
EXTRACT = [
    {"link": BASE + "0", "text": "Neurons were recorded\nin visual cortex of mice.\nSee www.***.org for data.\nThe tuning is imposed on inputs."},
    {"link": BASE + "1", "text": "We\u00a0found that gain\nincreased in all cells.\nA pro\u00adduced effect.\nThe tuning is imposed on inputs.\nUnique closing remark."},
    {"link": BASE + "2", "text": "\n".join(f"{ln}\n{ln}" for ln in PHANTOM.split("\n"))},
]


def run(tmp: Path, marks: list[dict], name: str) -> subprocess.CompletedProcess:
    mf = tmp / f"{name}.json"
    mf.write_text(json.dumps(marks), encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), str(tmp / "extract.json"), str(mf)], capture_output=True, text=True)


def main() -> int:
    failures = []

    def expect(cond: bool, what: str, proc: subprocess.CompletedProcess | None = None):
        print(("ok   " if cond else "FAIL ") + what)
        if not cond:
            failures.append(what)
            if proc is not None:
                print((proc.stdout + proc.stderr)[-1500:])

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        os.environ["HOME"] = str(tmp / "home")  # no real ~/.config/paper-premark/profile.md can reach the cases
        (tmp / "extract.json").write_text(json.dumps(EXTRACT), encoding="utf-8")

        good = [
            {"page": 0, "string": "Neurons were recorded\nin visual cortex of mice.", "colour": "green"},
            {"page": 1, "string": "We found that gain\nincreased in all cells.", "colour": "red", "comment": "[RED · result 1]"},
            {"page": 1, "string": "Unique closing remark.", "colour": "yellow"},
            {"string": "recorded\nin visual", "colour": "ref"},
        ]
        p = run(tmp, good, "good")
        expect(p.returncode == 0 and "4/4 marks would match" in p.stdout, "valid spec passes (NBSP normalised, page optional)", p)

        cases = {
            "duplicate on two pages": ({"page": 0, "string": "The tuning is imposed on inputs."}, "occurs 2x in the document"),
            "string not in the text": ({"page": 0, "string": "Nothing like this"}, "not found"),
            "string on the wrong page": ({"page": 0, "string": "Unique closing remark."}, "found on page 1"),
            "soft hyphen in string": ({"page": 1, "string": "A pro\u00adduced effect."}, "soft hyphen"),
            "*** redaction": ({"page": 0, "string": "See www.***.org for data."}, "*** redaction"),
            "page missing from extract": ({"page": 9, "string": "Unique closing remark."}, "not in the extract"),
            "phantom page": ({"page": 2, "string": "Line 3 of the duplicated page text\nLine 3 of the duplicated page text"}, "phantom"),
            "empty string": ({"page": 0, "string": ""}, "empty string"),
            "string starting mid-word": ({"page": 0, "string": "ecorded\nin visual cortex"}, "starts mid-word"),
            "string ending mid-word": ({"page": 1, "string": "Unique closing rem"}, "ends mid-word"),
        }
        for name, (mark, needle) in cases.items():
            p = run(tmp, [good[2], mark], name.replace(" ", "_"))
            expect(p.returncode == 1 and needle in p.stdout and "1/2 marks would match" in p.stdout, f"fails on {name}", p)

        p = run(tmp, [{"page": 1, "string": "Unique closing remark.", "colour": "red"}] * 9, "red")
        expect("9 red marks" in p.stdout, "warns above 8 red marks")
        expect(p.returncode == 1 and "limit 8" in p.stdout, "more than 8 red marks fail (the hard limit)", p)

        # R8: rules the script can see the data for. Judgement rules warn and leave the exit code alone.
        back = {"page": 1, "string": "We found that gain\nincreased in all cells.", "colour": "green"}
        p = run(tmp, [back], "backref")
        expect(p.returncode == 0 and "back-reference" in p.stdout, "warns on a mark starting with a back-reference", p)
        p = run(tmp, [{**back, "comment": "[Context] Gain was raised in cells. [GREEN]"}], "backref_ctx")
        expect(p.returncode == 0 and "back-reference" not in p.stdout, "a [Context] comment silences the back-reference warning", p)
        p = run(tmp, [{"page": 1, "string": "Unique closing remark.", "colour": "red", "comment": "[GREEN · definition] x"}], "prefix")
        expect(p.returncode == 0 and "should start with [RED" in p.stdout, "warns when the comment tag does not match the colour", p)
        p = run(tmp, [{"page": 1, "string": "Unique closing remark.", "colour": "skim", "comment": "[SKIM-SAFE → until 'x' (p.1)] gist"}], "skimpage")
        expect(p.returncode == 0 and "1-based" in p.stdout, "warns when a skim-safe page number looks 0-based", p)

        # O6: parallel mark_record_text calls on one PDF -> 'saving failed'; a passing run says how to apply.
        p = run(tmp, good, "good_apply")
        last = p.stdout.strip().splitlines()[-1]
        expect(last.startswith("apply: 4 mark_record_text calls") and "one at a time" in last, "passing spec ends with the apply plan (calls one at a time)", p)
        p = run(tmp, [good[2], {"page": 0, "string": "Nothing like this"}], "bad_apply")
        expect("apply:" not in p.stdout, "failing spec prints no apply plan", p)

        (tmp / "bad.json").write_text("{not json", encoding="utf-8")
        p = subprocess.run([sys.executable, str(SCRIPT), str(tmp / "bad.json"), str(tmp / "good.json")], capture_output=True, text=True)
        expect(p.returncode == 2, "unreadable input exits 2", p)

        # Fixture (evals/fixtures/awkward.pdf and its extract): dropped symbols, one owner mark, a short doubled supplement page.
        fx = Path(__file__).resolve().parent / "fixtures" / "awkward-extract.json"
        fx_ok = [
            {"page": 0, "string": "Neurons were recorded in visual cortex of mice.", "colour": "green"},
            {"page": 1, "string": "The width was 0.42 0.03 mm and the rate 12 2 Hz.", "colour": "ref"},  # dropped symbols kept as in the layer
        ]
        fx_bad = {"page": 2, "string": "The fitted weights are given for each connection.", "colour": "yellow"}

        def run_fx(marks: list[dict], name: str) -> subprocess.CompletedProcess:
            mf = tmp / f"{name}.json"
            mf.write_text(json.dumps(marks), encoding="utf-8")
            return subprocess.run([sys.executable, str(SCRIPT), str(fx), str(mf)], capture_output=True, text=True)

        p = run_fx(fx_ok, "fx_ok")
        expect(p.returncode == 0 and "2/2 marks would match" in p.stdout, "fixture: marks on the clean pages pass", p)
        p = run_fx(fx_ok + [fx_bad], "fx_bad")
        expect(p.returncode == 1 and "phantom text layer" in p.stdout, "fixture: a short doubled page (5 long lines, 4 doubled) is called phantom", p)

        # O5: the colours come from a profile. Shipped default = the owner's palette; ~/.config overrides it; a bad profile fails loudly.
        profile_dir = tmp / "home" / ".config" / "paper-premark"
        owner = {"red": "#FC8C8C", "green": "#99FC8C", "yellow": "#FEE832", "blue": "#8CB9FC", "ref": "#808080", "skim": "#D3D3D3"}

        def palette(*extra: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, str(SCRIPT), "--palette", *extra], capture_output=True, text=True)

        def write_profile(text: str) -> None:
            profile_dir.mkdir(parents=True, exist_ok=True)
            (profile_dir / "profile.md").write_text(text, encoding="utf-8")

        p = palette()
        first = p.stdout.splitlines()[0]
        expect(p.returncode == 0 and all(h in p.stdout for h in owner.values()) and "limit 8" in p.stdout,
               "no user profile: the owner's palette (all six hex values, red limit 8) is the default", p)
        expect("shipped default" in first and "no ~/.config/paper-premark/profile.md" in first and "/home" not in first,
               "no user profile: the output says the shipped default is in use (no machine path)", p)
        three_red = [{"page": 1, "string": "Unique closing remark.", "colour": "red"}] * 3
        p = run(tmp, good, "good_default_profile")
        expect(p.returncode == 0 and p.stdout.startswith("palette: shipped default"), "a validation run names the palette in use on its first line", p)

        write_profile("# my colours\n- red: #AA0000, highlight, limit 2   # must understand\n- blue: #0000AA, underline\n")
        p = palette()
        out = p.stdout
        expect(p.returncode == 0 and "#AA0000" in out and "#0000AA" in out and "limit 2" in out and "#FC8C8C" not in out and "#8CB9FC" not in out,
               "a user profile overrides the layers it lists", p)
        expect("#99FC8C" in out and "#FEE832" in out and "layers kept from the shipped default: green, yellow, ref, skim" in out
               and "~/.config/paper-premark/profile.md" in out, "layers the user profile leaves out keep the shipped default, and the output says so", p)
        p = run(tmp, three_red, "three_red")
        expect(p.returncode == 1 and "3 red marks (limit 2" in p.stdout, "the user profile's limit replaces the default limit", p)
        write_profile("- red: #AA0000, highlight\n")
        p = run(tmp, [{"page": 1, "string": "Unique closing remark.", "colour": "red"}] * 9, "nine_red_no_limit")
        expect(p.returncode == 0, "a user red line without a limit drops the limit (the profile decides)", p)

        bad_profiles = {
            "not a hex": ("- red: crimson, highlight\n", "line 1"),
            "unknown layer": ("# x\n- purple: #800080, highlight\n", "unknown layer 'purple'"),
            "unknown markup": ("- green: #00FF00, circle\n", "markup must be highlight or underline"),
            "bad limit": ("- red: #AA0000, highlight, limit none\n", "cannot read 'limit none'"),
            "a layer twice": ("- red: #AA0000, highlight\n- red: #BB0000, highlight\n", "given twice"),
            "two layers one colour": ("- red: #99FC8C, highlight\n", "share #99FC8C"),
            "no layer lines": ("just some prose\n", "no layer lines"),
        }
        for name, (text, needle) in bad_profiles.items():
            write_profile(text)
            p = run(tmp, good, "bad_profile")
            expect(p.returncode == 2 and needle in p.stderr and "marks would match" not in p.stdout,
                   f"malformed profile ({name}) fails loudly with exit 2 and validates nothing", p)
        p = palette("--profile", str(tmp / "no-such-profile.md"))
        expect(p.returncode == 2 and "does not exist" in p.stderr and "palette:" not in p.stdout, "--profile with a missing file fails loudly (no fallback)", p)
        write_profile("- red: #AA0000, highlight, limit 2\n")
        other = tmp / "other.md"
        other.write_text("- yellow: #FFFF0A, highlight\n", encoding="utf-8")
        p = palette("--profile", str(other))
        expect(p.returncode == 0 and "#FFFF0A" in p.stdout and "#AA0000" not in p.stdout and "#FC8C8C" in p.stdout,
               "--profile names the file to use instead of ~/.config", p)
        (profile_dir / "profile.md").unlink()

    print(f"\n{len(failures)} failure(s)" if failures else "\nall ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
