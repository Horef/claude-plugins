"""Mechanical lint for a GUI: load the page in headless Chrome and report faults you should not need to find by eye.

    python lint_ui.py PAGE [--widths 390,800,1280] [--themes light,dark] [--height 900] [--json]
                           [--wait-for CSS] [--settle MS] [--max-controls N] [--max-words N]
                           [--max-boxes N] [--max-notices N] [--max-sizes N] [--max-colors N]
                           [--max-weights N] [--type-scale 12,14,16,...]
    python lint_ui.py PAGE PAGE ... [options]        several pages, the same options, ONE browser start
    python lint_ui.py --batch JOBS.json [--json]     one browser start for jobs with their own options

PAGE is an HTML file or a URL (a Streamlit app on http://localhost:8501 works: it waits until the DOM is
stable). Every width x theme is loaded fresh (dark = emulated prefers-color-scheme) and checked in-page
(checks live in lint_ui.js). A problem prints as `width theme: kind: selector: detail`; the same problem seen
in several combinations is merged into one line (`390,800 light,dark: ...`).

IFRAMES: the checks also run inside every displayed iframe the browser lets the page reach, i.e. same-origin,
sibling file:// and srcdoc frames, nested up to 3 deep (a Streamlit `components.html` viewer is one). A problem inside a frame is
printed with the frame in front of its selector, `iframe#2 (title or src) > div.panel`, and carries a "frame" key
in --json. Each frame gets its own DENSITY line: its first screen is the part of it that shows in the top
viewport (zero when it sits below the fold), and the --max-* limits apply to each frame separately. A
cross-origin or sandboxed frame cannot be read: it gets a `frame-skipped` note (density numbers exclude it) and
is NOT checked, so lint its own URL. Console errors and exceptions of frames are reported once, without a frame name.

Kinds: page-hscroll, text-overflow (text runs out of its box), text-clipped (cut off by overflow/ellipsis/
line-clamp), small-text (< 12px), low-contrast (< 4.5:1, or < 3:1 for >= 24px or >= 18.66px bold; text over
an image or gradient is only a `contrast-unknown` note), no-accessible-name, small-target (< 24x24),
console-error, exception, overlap (text boxes overlapping), nested-disclosure (an expander inside an expander: <details>
or Streamlit st.expander), duplicate-text (the same sentence of 3+ words shown twice on the first screen; buttons and links
are not compared), off-scale-text (only with --type-scale: a first-screen text size not in the list), density (a --max-*
limit exceeded).

DENSITY is also printed for the first screen (scroll 0, --height tall): visible controls (navigation - nav,
role=navigation, a Streamlit sidebar - counted apart and not judged by --max-controls), words, distinct
bordered/filled boxes, notice/alert-like elements, distinct text sizes, font weights and text colours. These are a
report (with calm-screen notes above 11 boxes, 4 text sizes, 3 text colours or 2 weights), not problems, unless you pass
--max-controls / --max-words / --max-boxes / --max-notices / --max-sizes / --max-colors / --max-weights (no defaults).

BATCH: starting headless Chrome costs about 3 s, so many pages or many option sets are best linted in one run.
Several PAGEs share the options on the command line. --batch JOBS.json holds a JSON list of jobs, each a list of
the same command-line arguments (`[["a.html", "--widths", "390"], ["b.html", "--max-notices", "2"]]`), so every
job keeps its own options; a job may name several pages. Each job is checked exactly as a run of its own would be
(every width x theme loaded fresh); only the browser start is shared. Text output puts `== PAGE ==` before each
page's report and ends with a count; --json prints {"ok", "results": [{"page", "ok", "exit", "problems",
"notes", "density", "warnings", "error"}]} with one result per page. A page that cannot be loaded gets exit 2 and
an "error" in its result and the batch goes on; the batch's exit code is 2 if any page was not run, else 1 if any
page has a problem, else 0.

Exit codes: 0 clean, 1 at least one problem, 2 not run (no browser, or the page cannot be loaded).
Standard library only. --json prints {"ok", "problems", "notes", "density"} with one entry per width x theme
(for a single page; a batch prints the "results" form above).
"""
import argparse
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser import Browser, BrowserUnavailable, CDPError, LoadError, to_url  # noqa: E402

JS = (Path(__file__).resolve().parent / "lint_ui.js").read_text()
FRAMES_JS = (Path(__file__).resolve().parent / "lint_frames.js").read_text()
MAX_PER_KIND = 15


def lint(page_arg, widths, themes, height=900, wait_for=None, settle=800, timeout=15, limits=None, type_scale=None,
         browser=None):
    """Run every width x theme. Returns (problems, notes, density, warnings); each problem is a dict with
    width, theme, kind, selector, detail. Pass a started `browser` to reuse it (batch mode); otherwise one is
    started and closed here."""
    if browser is None:
        with Browser() as b:
            return lint(page_arg, widths, themes, height, wait_for, settle, timeout, limits, type_scale, b)
    limits = limits or {}
    problems, notes, density, warnings = [], [], [], []
    url = to_url(page_arg)
    page = browser.page or browser.new_page()
    for w, theme in itertools.product(widths, themes):
        page.set_view(w, height, 1.0, theme)
        page.goto(url)
        r = page.settle(settle, timeout, wait_for)
        if r.get("waitFor") is False:
            warnings.append("%d %s: --wait-for %r never became visible" % (w, theme, wait_for))
        elif r.get("timedOut"):
            warnings.append("%d %s: page still changing after %ds; checked anyway" % (w, theme, timeout))
        entries = page.evaluate("(%s)(%s, %s)" % (FRAMES_JS, JS, json.dumps({})))
        page.pump(0.15)
        tag = {"width": w, "theme": theme}
        for e in entries:
            frame = e["frame"]
            if "skipped" in e:
                notes.append(dict(tag, kind="frame-skipped", selector=frame, detail=e["skipped"], frame=frame))
                continue
            res = e["result"]
            for p in res["problems"]:
                problems.append(dict(tag, frame=frame, **p))
            for n in res["notes"]:
                notes.append(dict(tag, frame=frame, **n))
            if not res["density"]:
                continue
            d = dict(tag, frame=frame, onFirstScreen=e["onFirstScreen"], **res["density"])
            density.append(d)
            for key, label, val in (
                ("controls", "visible controls", d["controls"]),
                ("words", "visible words", d["words"]),
                ("boxes", "bordered/filled boxes", d["boxes"]),
                ("notices", "notices/alerts", d["notices"]),
                ("sizes", "distinct text sizes", len(d["textSizes"])),
                ("colors", "distinct text colours", len(d["textColors"])),
                ("weights", "distinct font weights", len(d.get("textWeights", []))),
            ):
                lim = limits.get(key)
                if lim is not None and val > lim:
                    extra = ""
                    if key == "notices" and d["noticeSelectors"]:
                        extra = " (" + ", ".join(d["noticeSelectors"]) + ")"
                    problems.append(dict(tag, kind="density", frame=frame, selector="first screen",
                                         detail="%d %s on the first screen, limit %d%s" % (val, label, lim, extra)))
            if type_scale:
                for size in d["textSizes"]:
                    if size not in type_scale:
                        problems.append(dict(tag, kind="off-scale-text", frame=frame, selector="first screen",
                                             detail="%dpx text is not on the type scale %s" % (size, ",".join(map(str, type_scale)))))
            for key, label, val, lim in (
                ("boxes", "bordered/filled boxes", d["boxes"], 11),
                ("sizes", "distinct text sizes", len(d["textSizes"]), 4),
                ("colors", "distinct text colours", len(d["textColors"]), 3),
                ("weights", "distinct font weights", len(d.get("textWeights", [])), 2),
            ):
                if limits.get(key) is None and val > lim:
                    notes.append(dict(tag, kind="calm-screen", frame=frame, selector="first screen",
                                      detail="%d %s on the first screen (target <= %d)" % (val, label, lim)))
        for kind, loc, text in page.console_problems():
            problems.append(dict(tag, kind=kind, selector=loc, detail=text[:200], frame=None))
        warnings.extend("%d %s: %s" % (w, theme, t) for t in page.warnings())
    return problems, notes, density, warnings


def _prefix(combos, widths, themes):
    ws = sorted({c[0] for c in combos})
    ts = [t for t in themes if t in {c[1] for c in combos}]
    return "%s %s" % (",".join(map(str, ws)), ",".join(ts))


def shown_selector(it):
    return it["selector"] if not it.get("frame") or it["kind"] == "frame-skipped" else "%s > %s" % (it["frame"], it["selector"])


def merge(items, widths, themes):
    """Group identical (kind, selector, detail) over width x theme. Returns [(prefix, item)]."""
    groups = {}
    for it in items:
        groups.setdefault((it["kind"], shown_selector(it), it["detail"]), []).append((it["width"], it["theme"]))
    out = []
    for (kind, sel, detail), combos in groups.items():
        ws, ts = {c[0] for c in combos}, {c[1] for c in combos}
        if len(set(combos)) == len(ws) * len(ts):          # a full width x theme block: one line
            out.append((_prefix(combos, widths, themes), kind, sel, detail, min(combos)))
        else:
            for c in sorted(set(combos)):
                out.append(("%d %s" % c, kind, sel, detail, c))
    order = {w: i for i, w in enumerate(widths)}
    out.sort(key=lambda x: (x[1], order.get(x[4][0], 99), themes.index(x[4][1]) if x[4][1] in themes else 9))
    return out


def print_report(problems, notes, density, warnings, widths, themes, height):
    for w in warnings:
        print("warning: " + w, file=sys.stderr)
    lines = merge(problems, widths, themes)
    per_kind = {}
    for prefix, kind, sel, detail, _ in lines:
        per_kind[kind] = per_kind.get(kind, 0) + 1
        if per_kind[kind] <= MAX_PER_KIND:
            print("%s: %s: %s: %s" % (prefix, kind, sel, detail))
    for kind, n in per_kind.items():
        if n > MAX_PER_KIND:
            print("... and %d more %s (use --json for all)" % (n - MAX_PER_KIND, kind))
    for prefix, kind, sel, detail, _ in merge(notes, widths, themes):
        print("note: %s: %s: %s: %s" % (prefix, kind, sel, detail))
    print("")
    print("DENSITY (first screen, %dpx tall; a report, not a verdict):" % height)
    for d in density:
        name = "" if not d.get("frame") else "  %s%s:" % (d["frame"], "" if d.get("onFirstScreen", True) else " [below the first screen]")
        nav = " (+%d navigation)" % d["navControls"] if d.get("navControls") else ""
        print("  %4d %-5s%s controls %d%s, words %d, boxes %d, notices %d, text sizes %d %s, text weights %d %s, text colours %d %s" % (
            d["width"], d["theme"], name, d["controls"], nav, d["words"], d["boxes"], d["notices"],
            len(d["textSizes"]), d["textSizes"], len(d.get("textWeights", [])), d.get("textWeights", []),
            len(d["textColors"]), " ".join(d["textColors"][:8])))
    print("")
    print("%d problem line(s)." % len(lines) if lines else "OK: no problems found.")


def build_parser():
    ap = argparse.ArgumentParser(description="Lint a GUI page for overflow, contrast, tiny text/targets, console errors and density.")
    ap.add_argument("pages", nargs="*", metavar="page", help="HTML file or URL (several: same options, one browser start)")
    ap.add_argument("--batch", metavar="JOBS.json", help="JSON list of jobs, each a list of command-line arguments "
                    "(pages and options); one browser start serves them all")
    ap.add_argument("--widths", default="390,800,1280", help="viewport widths in CSS px, comma separated")
    ap.add_argument("--themes", default="light,dark", help="light, dark or both")
    ap.add_argument("--height", type=int, default=900, help="viewport height = the 'first screen' for density")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--wait-for", metavar="CSS", help="wait until this selector is visible (slow JS apps)")
    ap.add_argument("--settle", type=int, default=800, help="ms the DOM must stay unchanged before checking")
    ap.add_argument("--timeout", type=int, default=15, help="max seconds to wait for the page to settle")
    ap.add_argument("--max-controls", type=int, help="problem if more visible controls on the first screen (navigation not counted)")
    ap.add_argument("--max-words", type=int, help="problem if more visible words on the first screen")
    ap.add_argument("--max-boxes", type=int, help="problem if more bordered/filled boxes on the first screen")
    ap.add_argument("--max-notices", type=int, help="problem if more notice/alert elements on the first screen")
    ap.add_argument("--max-sizes", type=int, help="problem if more distinct text sizes on the first screen")
    ap.add_argument("--max-colors", type=int, help="problem if more distinct text colours on the first screen")
    ap.add_argument("--max-weights", type=int, help="problem if more distinct font weights on the first screen")
    ap.add_argument("--type-scale", metavar="LIST", help="comma-separated allowed text sizes in px (e.g. 12,14,16,18,20,24,30); "
                    "other first-screen sizes are off-scale-text problems")
    return ap


def settings(ap, a):
    """The checked options of one parsed job: {widths, themes, height, wait_for, settle, timeout, limits, type_scale}."""
    widths = [int(x) for x in a.widths.split(",") if x.strip()]
    themes = [x.strip() for x in a.themes.split(",") if x.strip()]
    if not widths or not themes or any(t not in ("light", "dark") for t in themes):
        ap.error("--widths needs numbers and --themes light and/or dark")
    try:
        type_scale = [int(x) for x in a.type_scale.split(",") if x.strip()] if a.type_scale else None
    except ValueError:
        ap.error("--type-scale needs whole numbers, e.g. 12,14,16,18,20,24,30")
    limits = {"controls": a.max_controls, "words": a.max_words, "boxes": a.max_boxes, "notices": a.max_notices,
              "sizes": a.max_sizes, "colors": a.max_colors, "weights": a.max_weights}
    return dict(widths=widths, themes=themes, height=a.height, wait_for=a.wait_for, settle=a.settle,
                timeout=a.timeout, limits=limits, type_scale=type_scale)


def load_jobs(ap, path):
    """[(page, settings)] from a --batch file: a JSON list of argument lists."""
    try:
        raw = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        ap.error("--batch %s: cannot read a JSON list of jobs (%s)" % (path, e))
    if not isinstance(raw, list) or not raw or not all(isinstance(j, list) and all(isinstance(x, str) for x in j) for j in raw):
        ap.error('--batch %s must hold a non-empty JSON list of jobs, each a list of argument strings, '
                 'e.g. [["a.html", "--widths", "390"], ["b.html"]]' % path)
    jobs = []
    for n, argv in enumerate(raw, 1):
        a = ap.parse_args(argv)
        if a.batch or a.json:
            ap.error("--batch job %d: --batch and --json belong on the command line, not inside a job" % n)
        if not a.pages:
            ap.error("--batch job %d names no page" % n)
        st = settings(ap, a)
        jobs.extend((pg, st) for pg in a.pages)
    return jobs


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.batch:
        if a.pages:
            ap.error("give pages or --batch, not both (put the pages inside the jobs)")
        jobs = load_jobs(ap, a.batch)
    else:
        if not a.pages:
            ap.error("give a page (HTML file or URL), or --batch JOBS.json")
        st = settings(ap, a)
        jobs = [(pg, st) for pg in a.pages]
    many = bool(a.batch) or len(jobs) > 1

    results = []
    try:
        with Browser() as browser:
            for page_arg, st in jobs:
                r = {"page": page_arg, "settings": st}
                try:
                    r["problems"], r["notes"], r["density"], r["warnings"] = lint(page_arg, browser=browser, **st)
                    r["exit"] = 1 if r["problems"] else 0
                except (LoadError, CDPError, ConnectionError, TimeoutError) as e:
                    if not many:
                        raise
                    r.update(problems=[], notes=[], density=[], warnings=[], exit=2, error=str(e))
                results.append(r)
    except (BrowserUnavailable, LoadError) as e:
        print("lint_ui.py: NOT RUN - %s" % e, file=sys.stderr)
        return 2
    except (CDPError, ConnectionError, TimeoutError) as e:
        print("lint_ui.py: NOT RUN - browser error: %s" % e, file=sys.stderr)
        return 2

    code = 2 if any(r["exit"] == 2 for r in results) else 1 if any(r["exit"] == 1 for r in results) else 0
    if a.json:
        def out(r):
            d = {"page": r["page"], "ok": r["exit"] == 0, "problems": r["problems"], "notes": r["notes"],
                 "density": r["density"], "warnings": r["warnings"]}
            if many:
                d["exit"] = r["exit"]
                if "error" in r:
                    d["error"] = r["error"]
            return d
        print(json.dumps({"ok": code == 0, "results": [out(r) for r in results]} if many else out(results[0]), indent=1))
    else:
        for r in results:
            if many:
                print("== %s ==" % r["page"])
            if "error" in r:
                print("NOT RUN - %s" % r["error"])
                print("")
                continue
            st = r["settings"]
            print_report(r["problems"], r["notes"], r["density"], r["warnings"], st["widths"], st["themes"], st["height"])
            if many:
                print("")
        if many:
            bad = sum(1 for r in results if r["exit"] == 1)
            nr = sum(1 for r in results if r["exit"] == 2)
            print("%d page(s): %d clean, %d with problems, %d not run." % (len(results), len(results) - bad - nr, bad, nr))
    return code


if __name__ == "__main__":
    sys.exit(main())
