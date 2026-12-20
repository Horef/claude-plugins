"""Test triage from `Serves:` lines (O92): the `tests-triage` command lists the test files and tools whose named subject is retired or gone."""
from __future__ import annotations

import re
from pathlib import Path

from . import ctx
from .code_cmds import is_collected, pytest_file_patterns
from .ctx import CODE_EXT, matches, tracked_files, under
from .lang_py import is_test_file
from .lifecycle import supersessions

HEAD_LINES = 40   # a Serves line sits in the file header: the first lines are read, not the whole file
SERVES = re.compile(r"""^\s*(?:(?:\#|//|--|;|\*|/\*|\"\"\"|''')\s*)*Serves:[ \t]*(.*?)\s*(?:\*/|\"\"\"|''')?\s*$""")
RETIRED_WORDS = ("historical", "superseded", "closed", "archived", "retired")   # first word of a Status value that retires its subject
ID_LIKE = re.compile(r"^[A-Za-z]+-?\d+[a-z]?$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def serves_targets(path: str) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """([(line, target)], [(line, problem)]) from the `Serves:` lines in the file's first lines. Several targets on one
    line are separated by commas; every Serves line of the file counts (a second line adds targets)."""
    found, bad = [], []
    lines = (ctx.ROOT / path).read_text(encoding="utf-8", errors="replace").splitlines()[:HEAD_LINES]
    for n, ln in enumerate(lines, 1):
        m = SERVES.match(ln)
        if not m:
            continue
        targets = [t.strip().strip("`") for t in m.group(1).split(",") if t.strip()]
        if not targets:
            bad.append((n, "an empty Serves line (name a decision id, or a doc path with #section)"))
        found += [(n, t) for t in targets]
    return found, bad


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces to hyphens."""
    s = re.sub(r"[`*_]", "", heading).strip().lower()
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", s))


def status_word(value: str) -> str | None:
    """The retiring word a Status value starts with ("closed (2026-11-02)", "historical", "superseded by D9"), else None."""
    m = re.match(r"\W*([a-z]+)", value.strip().lower())
    return m.group(1) if m and m.group(1) in RETIRED_WORDS else None


def entry_retirements(ix: dict) -> dict[str, str]:
    """{id: why retired} for the entries of one index whose status says superseded, historical (or closed, archived, retired)."""
    p, out = ctx.ROOT / ix["file"], {}
    if "pattern" not in ix or not p.exists():
        return out
    cur = None
    for ln in p.read_text(encoding="utf-8").splitlines():
        m = re.match(ix["pattern"], ln)
        if m:
            cur, value = m.group(1), (re.search(r"\bstatus:\s*([^)]*)", ln, re.I) or [None, ""])[1]
        elif cur and (sm := re.match(r"^\s*[-*]?\s*\**Status\**:?\**:?\s*(.*)$", ln, re.I)):
            value = sm.group(1).lstrip("* ")
        else:
            continue
        if w := status_word(value):
            out[cur] = value.strip().rstrip(".") if w == "superseded" else w
    return out


def defined_entries() -> tuple[dict[str, dict[str, str]], dict[str, set[str]]]:
    """({index file: {id: why retired}}, {index file: every id defined}) for the configured indexes."""
    retired, defined = {}, {}
    for ix in ctx.CFG["indexes"]:
        p = ctx.ROOT / ix["file"]
        if "pattern" not in ix or not p.exists():
            continue
        defined[ix["file"]] = {m.group(1) for ln in p.read_text(encoding="utf-8").splitlines() if (m := re.match(ix["pattern"], ln))}
        retired[ix["file"]] = entry_retirements(ix)
    full = supersessions()[0]   # also the older "(superseded by D7)" heading form
    for f, ids in defined.items():
        for i in ids & set(full):
            retired[f].setdefault(i, f"superseded by {full[i]}")
    return retired, defined


def id_problem(target: str, retired: dict, defined: dict) -> str | None:
    """Why an id target is retired or missing, None when it is live. Raises LookupError for a text that is no id."""
    for f, ids in defined.items():
        key = target[1:] if "RESULTS" in f.upper() and re.fullmatch(r"R\d+[a-z]?", target) else target   # R5 names RESULTS entry 5
        if key in ids:
            return f"{target} in {f} is {retired[f][key]}" if key in retired[f] else None
    if ID_LIKE.match(target):
        return f"{target} is not defined in any index ({', '.join(defined) or 'none configured'})"
    raise LookupError(target)


def doc_sections(text: str) -> list[tuple[str, str, list[str]]]:
    """[(heading text, anchor slug, the lines under it up to the next heading)] for the Markdown headings of a doc (fenced code skipped)."""
    out, fence = [], False
    for ln in text.splitlines():
        if re.match(r"^\s*(```|~~~)", ln):
            fence = not fence
        m = None if fence else HEADING.match(ln)
        if m:
            out.append((m.group(2), slug(m.group(2)), []))
        elif out:
            out[-1][2].append(ln)
    return out


def status_value(lines: list[str]) -> str | None:
    """The value of the first `Status:` line among these lines."""
    for ln in lines:
        m = re.match(r"^(?:>\s*|<!--\s*)?[-*]?\s*\**Status\**:?\**:?\s*(.*?)\s*(?:-->)?\s*$", ln.strip(), re.I)
        if m and re.match(r"^\**\s*status", ln.strip().lstrip(">-* <!"), re.I):
            return m.group(1).lstrip("* ")
    return None


def path_problem(target: str) -> str | None:
    """Why a doc or file target (`path` or `path#section`) is retired or missing, None when it is live."""
    path, _, anchor = target.partition("#")
    f = ctx.ROOT / path
    if not f.is_file():
        return f"{path} does not exist"
    if under(path, ctx.CFG["archive_dir"]):
        return f"{path} is in the archive ({ctx.CFG['archive_dir']})"
    if f.suffix.lower() != ".md":
        return f"a section of {path}: only Markdown has sections" if anchor else None
    text = f.read_text(encoding="utf-8", errors="replace")
    if (w := status_word(status_value(text.splitlines()[:15]) or "")):
        return f"{path} has Status {w}"
    if not anchor:
        return None
    sec = next(((h, b) for h, s, b in doc_sections(text) if s == anchor.lower()), None)
    if sec is None:
        return f"{path} has no section #{anchor}"
    head, body = sec
    value = (re.search(r"\bstatus:\s*([^)]*)", head, re.I) or [None, None])[1] or status_value([b for b in body if b.strip()][:6])
    if w := status_word(value or ""):
        return f"section #{anchor} of {path} has Status {w}"
    return None


def classify(target: str, retired: dict, defined: dict) -> tuple[str, str] | None:
    """('retired' | 'missing' | 'unreadable', reason) for a target that is not live, else None."""
    try:
        if "/" in target or "#" in target or "." in target.rsplit("/", 1)[-1] or target.endswith(".md"):
            why = path_problem(target)
        else:
            why = id_problem(target, retired, defined)
    except LookupError:
        return "unreadable", f"{target!r} is neither a decision/result id nor a doc path (write `Serves: D36` or `Serves: docs/plans/x.md#section`)"
    if why is None:
        return None
    return ("missing" if "does not exist" in why or "no section" in why or "not defined" in why else "retired"), why


def cmd_tests_triage(args):
    """List the test files and tools whose `Serves:` target is retired (a superseded or historical decision, a doc or plan
    section with Status closed, historical, archived or superseded, or a doc in the archive) or missing (no such id, file or
    section). Test files with no Serves line are only counted. Info only: the exit code is 0 whatever is listed."""
    if args:
        raise SystemExit("usage: docmap.py tests-triage    (takes no arguments; reads every file's `Serves:` line)")
    files = [f for f in tracked_files() if Path(f).suffix in CODE_EXT]
    patterns, _ = pytest_file_patterns()
    tests = [f for f in files if f.endswith(".py") and is_test_file(f) and is_collected(f, patterns)]
    retired, defined = defined_entries()
    groups: dict[str, list[str]] = {"retired": [], "missing": [], "unreadable": []}
    served = {"tests": 0, "tools": 0}
    for f in files:
        found, bad = serves_targets(f)
        if f in tests and not found and not bad:
            continue
        if found:
            served["tests" if f in tests else "tools"] += 1
        for n, why in bad:
            groups["unreadable"].append(f"{f}:{n}  {why}")
        for n, t in found:
            if (c := classify(t, retired, defined)):
                groups[c[0]].append(f"{f}:{n}  Serves: {t}  ->  {c[1]}")
    without = sum(1 for f in tests if not serves_targets(f)[0] and not serves_targets(f)[1])
    print(f"tests-triage (info only): {len(tests)} test file(s): {served['tests']} with a Serves line, {without} without (a count, not a finding); "
          f"{served['tools']} other file(s) with one")
    titles = {"retired": "subject retired: delete the file with its subject, or archive both (consolidation Part 3)",
              "missing": "target does not exist: fix the line, or the subject is gone and the file with it",
              "unreadable": "Serves line not understood"}
    for k, rows in groups.items():
        if rows:
            print(f"\n{titles[k]} ({len(rows)}):")
            print("\n".join("  " + r for r in rows))
    if not any(groups.values()):
        print("no file names a retired or missing subject")
