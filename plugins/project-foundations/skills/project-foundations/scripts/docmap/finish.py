"""`finish`: what a change still owes. It compares the work with a base revision, does what is mechanical (`update`),
lists what only the author can do, shows the nearest existing code to anything new, and asks what no diff answers."""
from __future__ import annotations

import ast
import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from . import beliefs
from . import ctx
from .ctx import CODE_EXT, LAUNCHER, RETIRED, STATUS_LINE, git_out, git_run, mask_markdown, matches, parse_flags, self_cmd, strip_block, tracked_files, under
from .docs import code_dirs
from .git_ops import _regenerate, heal_generated_conflicts
from .hints import merge_base
from .ids import corrections, entry_label, live_docs, uncorrected_citations
from .lang_py import FUNC, file_summary, is_test_file, module_name
from .lifecycle import (
    DECIDED_BY, PROVENANCE_FIELDS, decisions_index, doc_status, entry_dates, lifecycle_docs, repo_people, results_entries,
    results_index, supersessions,
)
from .nearest import Index, code_files, source_units
from .variants import declared_in
from .work import live_plans, plan_header


FINISH_USAGE = "usage: docmap.py finish [--base REF] [--staged]"
ITEMS, NEIGHBOURS = 5, 3          # "Did you know" shows this many new things, each with this many existing ones


def questions() -> str:
    """What only the author knows; it names the beliefs page only where the project keeps one (O112), and asks for what the
    person said in passing (O120) and for the points of a long message that got no answer (O131): no file shows either."""
    kept = beliefs.beliefs_present()
    return ("Three questions a diff cannot answer:\n"
            "  - Was a choice made between alternatives? Then it is a D entry.\n"
            "  - Did something users see change? Then README, guide or CHANGELOG.\n"
            f"  - Did a goal{' or a belief' if kept else ''} move, or did the person say something about aims, preferences or what "
            f"counts as success? Then {'BELIEFS or ' if kept else ''}BRIEF; what has no place yet goes there in their words, "
            "under `Said by the owner`. Of several points in one message each is done, answered, declined with a reason, "
            "or written there, ending `(open)`.")


class Change(NamedTuple):
    status: str            # A (added or untracked), M, D or R
    path: str              # the path now (for D: the one deleted)
    old: str | None        # the path at the base, None for an added file


# ---------------------------------------------------------------- what changed
def default_ref() -> str | None:
    """What a change is compared with: the remote's default branch where there is one (`start` needs the local branch instead)."""
    remote = git_out("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD").strip()
    for ref in (remote, git_out("config", "init.defaultBranch").strip(), "main", "master"):
        if ref and git_run("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode == 0:
            return ref
    return None


def base_revision(ref: str | None) -> tuple[str, str]:
    """(commit, why): the merge base with `ref`; without one, with the branch this one tracks under another name, else
    the default branch, else (on the default branch) its upstream, else HEAD."""
    if ref is not None:
        if (mb := merge_base(ref)) is None:
            sys.exit(f"finish: --base {ref}: not a git revision")
        return mb, f"merge base with {ref}"
    here = git_out("symbolic-ref", "--quiet", "--short", "HEAD").strip()
    upstream = git_out("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}").strip()
    default = default_ref()
    tracked = upstream if upstream and upstream.split("/", 1)[-1] != here else None
    other = default if default and default.split("/", 1)[-1] != here else None
    for target in (tracked, other, upstream):
        if target and (mb := merge_base(target)):
            return mb, f"merge base with {target}"
    if head := git_out("rev-parse", "--verify", "--quiet", "HEAD").strip():
        return head, "HEAD: no upstream or default branch to compare with"
    sys.exit("finish: this repository has no commit yet; commit once, then there is something to compare with")


def changes(base: str) -> list[Change]:
    """Every file that differs between `base` and the working tree: committed, staged, unstaged, untracked."""
    out, parts = {}, git_out("diff", "--name-status", "-M", "-z", "--relative", "--no-ext-diff", base).split("\0")
    i = 0
    while i < len(parts) - 1:
        code = parts[i][:1]
        if code in "RC":
            old, new = parts[i + 1], parts[i + 2]
            out[new] = Change("R" if code == "R" else "A", new, old if code == "R" else None)
            i += 3
        else:
            path = parts[i + 1]
            out[path] = Change(code if code in "AD" else "M", path, None if code == "A" else path)
            i += 2
    for path in git_out("ls-files", "--others", "--exclude-standard", "-z").split("\0"):
        if path:
            out[path] = Change("M", path, path) if path in out and out[path].status == "D" else Change("A", path, None)
    return [c for _p, c in sorted(out.items()) if not matches(c.path, ctx.CFG["exclude"])]


def text_now(path: str) -> str:
    try:
        return (ctx.ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def text_at(base: str, path: str) -> str:
    r = subprocess.run(["git", "show", f"{base}:./{path}"], capture_output=True, cwd=ctx.ROOT)
    return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else ""


def is_code(path: str) -> bool:
    return Path(path).suffix in CODE_EXT and not under(path, ctx.CFG["archive_dir"])


def public_defs(source: str) -> dict[str, int] | None:
    """{name: line} of a Python source's public top-level functions and classes, None when it does not parse."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return None
    return {n.name: n.lineno for n in tree.body if isinstance(n, (*FUNC, ast.ClassDef)) and not n.name.startswith("_")}


def some(found: list[str], n: int = 4) -> str:
    return ", ".join(found[:n]) + (f" (+{len(found) - n} more)" if len(found) > n else "")


# ---------------------------------------------------------------- still owed
def header_owed(diff: list[Change], files: list[str]) -> list[str]:
    out, folders = [], set(code_dirs(files))
    new = [c.path for c in diff if c.status in "AR" and is_code(c.path)]
    for path in new:
        if path.endswith(".py"):
            try:
                described = bool(ast.get_docstring(ast.parse(text_now(path))))
            except (SyntaxError, ValueError):
                continue   # `check` reports a file that does not parse
        else:
            described = bool(file_summary(path, {}))
        if not described and not matches(path, ctx.CFG["docstring_exempt"]):
            out.append(f"{path}: new code file without a header: say in its first comment or docstring what it is for")
    for d in sorted({Path(p).parent.as_posix() for p in new} & folders):
        readme = ctx.ROOT / d / "README.md"
        if not readme.exists() or "TODO(docmap)" in readme.read_text(encoding="utf-8"):
            out.append(f"{d}/README.md: the folder of new code has no description: write one paragraph on what it is for")
    return out


def mention_patterns(path: str, files: list[str]) -> list[tuple[re.Pattern, str | None]]:
    """(pattern, folder) for the ways a file is named: its path, its file name when no other file has it, its module's
    dotted name and the imports of it; `folder` limits a pattern to files of that folder (relative imports)."""
    name, folder = Path(path).name, Path(path).parent.as_posix()
    out = [(r"(?<![\w.-])" + re.escape(path) + r"(?![\w-])", None)]
    if name != "__init__.py" and not any(Path(f).name == name for f in files if f != path):
        out.append((r"(?<![\w.-])" + re.escape(name) + r"(?![\w-])", None))
    if path.endswith(".py"):
        dotted, stem = module_name(path), Path(path).stem
        if "." in dotted:
            package, last = dotted.rsplit(".", 1)
            out.append((r"(?<![\w.])" + re.escape(dotted) + r"(?![\w])", None))
            out.append((r"from\s+" + re.escape(package) + r"\s+import\s[^\n]*(?<![\w])" + re.escape(last) + r"(?![\w])", None))
        if stem != "__init__":
            out.append((r"(?m)^\s*(?:from\s+\.*" + re.escape(stem) + r"\s+import\b|from\s+\.+\s+import\s[^\n]*\b" + re.escape(stem)
                        + r"\b|import\s+" + re.escape(stem) + r"\b)", folder))
    return [(re.compile(p), d) for p, d in out]


def name_patterns(name: str, path: str) -> list[tuple[re.Pattern, str | None]]:
    """How a public function or class is named. A distinctive name (with _ or inner capitals) counts wherever it stands;
    a plain word only as code: in backticks, called, imported or qualified by its module."""
    stem, n = Path(path).stem, re.escape(name)
    if "_" in name.strip("_") or re.search(r"[a-z][A-Z]", name):
        return [(re.compile(r"(?<![\w])" + n + r"(?![\w])"), None)]
    return [(re.compile(p), None) for p in (rf"`{n}(?:\([^`]*\))?`", rf"(?<![\w.]){re.escape(stem)}\.{n}(?![\w])",
                                            rf"from\s+[\w.]*\b{re.escape(stem)}\s+import\s[^\n]*\b{n}\b")]


def mentions(corpus: dict[str, str], patterns) -> list[str]:
    """"file:line" of the first mention in each file of the corpus."""
    out = []
    for f, text in corpus.items():
        for rx, folder in patterns:
            if (folder is None or Path(f).parent.as_posix() == folder) and (m := rx.search(text)):
                out.append(f"{f}:{text.count(chr(10), 0, m.start()) + 1}")
                break
    return out


def gone_owed(base: str, diff: list[Change], files: list[str]) -> list[str]:
    """Deleted or renamed files and public functions that tests, docs, guide pages or workflow cards still name."""
    live = set(live_docs(files))
    corpus = {f: mask_markdown(t) if f.endswith(".md") else t for f in files if (f in live or is_code(f)) and (t := text_now(f))}
    out = []
    for c in diff:
        if c.status in "DR" and c.old and is_code(c.old):
            found = mentions({f: t for f, t in corpus.items() if f != c.old}, mention_patterns(c.old, files + [c.old]))
            if found:
                what = "deleted" if c.status == "D" else f"renamed to {c.path}"
                out.append(f"{c.old} {what} but still named in {some(found)}: update or remove those mentions")
    everywhere = None
    for c in diff:
        if c.status not in "MR" or not c.path.endswith(".py"):
            continue
        before, now = public_defs(text_at(base, c.old)), public_defs(text_now(c.path))
        if before is None or now is None:
            continue
        for name in sorted(set(before) - set(now)):
            if everywhere is None:
                everywhere = {n for f in files if f.endswith(".py") and is_code(f) for n in public_defs(text_now(f)) or ()}
            if name not in everywhere and (found := mentions(corpus, name_patterns(name, c.path))):
                out.append(f"{c.path} no longer defines {name}, which is still named in {some(found)}: update or remove those mentions")
    return out


def named_by_pages(diff: list[Change], files: list[str]) -> list[str]:
    """Workflow cards and guide pages that name changed code and were not touched themselves."""
    wf, guide = ctx.CFG["workflows_dir"].rstrip("/"), str(ctx.CFG["guide_dir"] or "").rstrip("/")
    changed = {c.path for c in diff}
    pages = {f: mask_markdown(text_now(f)) for f in live_docs(files)
             if f not in changed and (wf and under(f, wf) or guide and under(f, guide))}
    named: dict[str, list[str]] = {}
    for c in diff:
        if c.status in "MR" and is_code(c.path):
            for hit in mentions(pages, mention_patterns(c.path, files)):
                named.setdefault(hit.rsplit(":", 1)[0], []).append(c.path)
    return [f"{page}: names changed {some(code)}: read it against the change, and edit it where it no longer holds"
            for page, code in sorted(named.items())]


def new_entries(base: str, diff: list[Change]) -> list[tuple[dict, str, str, int, str]]:
    """(index, label, id, line, body) of the ledger entries that the base does not have."""
    changed = {c.path: c for c in diff}
    out = []
    for ix in ctx.CFG["indexes"]:
        if (c := changed.get(ix["file"])) is None or c.status == "D":
            continue
        old = {m.group(1) for ln in text_at(base, c.old).splitlines() if (m := re.match(ix["pattern"], ln))} if c.old else set()
        out += [(ix, entry_label(ix, i), i, line, body) for line, i, _h, body in results_entries(ix["file"], ix["pattern"]) if i not in old]
    return out


def entry_owed(new: list) -> list[str]:
    decisions = decisions_index()
    results = results_index()[0]
    mode = str(ctx.CFG["decided_by"]).lower()
    named = bool(decisions) and any(DECIDED_BY.search(b.replace("**", "")) for _l, _i, _h, b in
                                    results_entries(decisions["file"], decisions["pattern"]))
    decided = mode == "warn" or mode == "auto" and (named or len(repo_people()) > 1)
    out = []
    for ix, label, _ident, line, body in new:
        clean, where = body.replace("**", ""), f"{label} ({ix['file']}:{line})"
        if decided and decisions and ix["file"] == decisions["file"] and not DECIDED_BY.search(clean):
            out.append(f"{where}: new entry without Decided by: name who made the call")
        if ix["file"] == results and str(ctx.CFG["results_provenance"]).lower() != "off":
            if lacking := [name for name, rx in PROVENANCE_FIELDS if not rx.search(clean)]:
                out.append(f"{where}: new entry without provenance ({', '.join(lacking)}): add the fields")
        if beliefs.beliefs_present() and (ix["file"] == results or decisions and ix["file"] == decisions["file"]) and not beliefs.bears_on(body):
            out.append(f"{where}: new entry without `Bears on:`: name the belief (`Bears on: B3 (weakens)`) or `Bears on: none (<reason>)`")
    return out


def replaced_owed(new: list, files: list[str]) -> list[str]:
    """Live docs that still cite an entry which a new one corrects or supersedes, without naming the new one."""
    labels = {label for _ix, label, _i, _l, _b in new}
    subset: dict[str, dict[str, str]] = {}
    for target, sources in corrections()[0].items():
        for source in sources:
            if source in labels:
                subset.setdefault(target, {})[source] = ""
    for found in supersessions():
        for target, source in found.items():
            if source in labels:
                subset.setdefault(target, {})[source] = ""
    stale = uncorrected_citations(files, subset)
    return [f"{len(stale)} citation(s) of an entry that a new one corrects or supersedes: {some(stale)}: "
            "update the claim, or name the newer entry beside it"] if stale else []


def doc_change_day(base: str, path: str) -> datetime.date:
    """The day the doc last changed: today for uncommitted work, else the date of its last commit since the base."""
    if git_out("status", "--porcelain", "--", path).strip():
        return datetime.date.today()
    when = git_out("log", "-1", "--format=%cs", f"{base}..HEAD", "--", path).strip()
    return datetime.date.fromisoformat(when) if when else datetime.date.today()


def prose(text: str) -> list[str]:
    """A doc without generated blocks and its Status line: what a verification is about."""
    return [ln.rstrip() for ln in strip_block(text).splitlines() if ln.strip() and not STATUS_LINE.match(ln.strip())]


LINK_TARGET = re.compile(r"\]\([^)\s]*(?:\s+\"[^\"]*\")?\)|^\s*\[[^\]]+\]:\s*\S+|<https?://[^>]*>|https?://\S+")
# a path: two or more folders, one folder and a file with an extension or a trailing "/", or a bare file name of a known kind
PATH_TOKEN = re.compile(r"(?<![\w.~/-])(?:(?:~|\.{1,2})?/?(?:[\w.-]+/){2,}[\w.*-]*|(?:[\w.-]+/)+(?:[\w.*-]+\.[A-Za-z]\w{0,7}\b|(?![\w.*-]))"
                        r"|[\w.-]+\.(?:md|py|sh|js|ts|json|toml|yaml|yml|txt|csv|tex|pdf|svg|png|ipynb)\b)(?::\d+(?:-\d+)?)?")


def without_paths(lines: list[str]) -> list[str]:
    """Prose with link targets and file paths blanked: a change to these alone says nothing about what was verified."""
    return [PATH_TOKEN.sub("<path>", LINK_TARGET.sub("]()", ln)) for ln in lines]


def status_owed(base: str, diff: list[Change], files: list[str]) -> tuple[list[str], list[str]]:
    """(docs newly retired but not archived; info notes on changed docs whose verification date is older than the change).
    The date is a note and never owed: asking for it invites re-dating a doc that nobody checked."""
    life, out, notes = set(lifecycle_docs(files)), [], []
    for c in diff:
        if c.status == "D" or c.path not in life or not (st := doc_status(c.path)):
            continue
        state, _rest, date = st
        old = text_at(base, c.old) if c.old else ""
        if state == "current" and date and old and without_paths(prose(old)) != without_paths(prose(text_now(c.path))) \
                and not matches(c.path, ctx.CFG["archive_keep"]) and datetime.date.fromisoformat(date) < doc_change_day(base, c.path):
            notes.append(f"info: {c.path}: verified {date}, changed since: re-date it only if you checked the whole doc against its sources")
        before = next((m.group(1).lower() for ln in old.splitlines()[:15] if (m := STATUS_LINE.match(ln.strip()))), None)
        if state in RETIRED and before not in RETIRED and not matches(c.path, ctx.CFG["archive_keep"]):
            out.append(f"{c.path}: now {state} and still in a live folder: `python {self_cmd()} archive --apply` moves it")
    return out, notes


def state_and_next(text: str) -> dict[str, str]:
    return {k: v for k, v in plan_header(text.split("\n")).items() if k in ("state", "next")}


def plan_notes(base: str, diff: list[Change], files: list[str]) -> list[str]:
    """Info only: a plan that names changed code, or was edited, whose State and Next did not move."""
    changed = {c.path: c for c in diff}
    code = [c for c in diff if is_code(c.path)]
    out = []
    for plan in live_plans(files):
        f, now = plan.path, state_and_next(text_now(plan.path))
        if not now:
            continue
        c = changed.get(f)
        if c and (not c.old or state_and_next(text_at(base, c.old)) != now):
            continue
        page = {f: mask_markdown(text_now(f))}
        touched = [x.path for x in code if mentions(page, mention_patterns(x.path, files))]
        if touched or c:
            out.append(f"info: {f}: " + (f"names changed {some(touched)}" if touched else "edited")
                       + "; its State and Next did not change: update them if the work moved")
    return out


def worklog_owed(diff: list[Change]) -> list[str]:
    log = ctx.CFG["worklog"]
    if not (ctx.ROOT / log).exists() or not any(is_code(c.path) for c in diff):
        return []
    today = datetime.date.today().isoformat()
    month = f"{ctx.CFG['worklog_dir']}/{today[:7]}.md"
    heads = [ln for f in (log, month) for ln in text_now(f).splitlines() if ln.startswith("#")]
    if any(today in entry_dates(h) for h in heads):
        return []
    return [f"{log}: code changed and there is no entry for today: `python {self_cmd()} worklog \"TITLE\" BODY_FILE|-`"]


def authored(base: str, c: Change) -> bool:
    """False for a file whose only change is inside generated blocks: its old warnings are not this change's."""
    return not (c.status == "M" and c.path.endswith(".md") and strip_block(text_at(base, c.old)) == strip_block(text_now(c.path)))


def check_owed(base: str, diff: list[Change], said: list[str]) -> list[str]:
    """Every `check` error or fix-group warning about a file in the diff (a stale generated file always counts, and so
    does a link this change broke); what the lines above already say is left out."""
    r = subprocess.run([sys.executable, str(LAUNCHER), "check", "--all"], capture_output=True, text=True, cwd=ctx.ROOT)
    lines = r.stdout.splitlines()
    if not any(ln.startswith("docmap check:") for ln in lines):
        sys.exit(f"finish: `check` did not run to its end:\n{(r.stdout + r.stderr)[-2000:]}")
    paths = sorted({p for c in diff if authored(base, c) for p in (c.path, c.old) if p})
    gone = {Path(c.old).name for c in diff if c.status in "DR" and c.old}
    named = re.compile(r"(?<![\w./-])(?:" + "|".join(map(re.escape, paths)) + r")(?![\w/-])" if paths else r"(?!)")
    out, group = [], ""
    for ln in lines:
        if ln.startswith("-- "):
            group = ln[3:]
            continue
        error = ln.startswith("error: ")
        if not (error or ln.startswith("warning: ") and group.startswith("fix now")):
            continue
        msg = ln.split(": ", 1)[1]
        broken = re.search(r"broken link -> ([^\s#]+)", msg)
        if not (named.search(msg) or "generated content is stale" in msg or broken and Path(broken.group(1)).name in gone):
            continue
        if any(msg.split(":")[0] in s and ("no module docstring" in msg or "no header comment" in msg or "TODO(docmap)" in msg) for s in said):
            continue
        out.append(f"check: {only_about(msg, named)}")
    return out


def only_about(msg: str, named: re.Pattern) -> str:
    """An aggregated warning about an untouched file, cut to the items that name a file of this change."""
    head = re.match(r"(?:\S+: )?.*?: ", msg)
    if "; " not in msg or not head or named.match(msg):
        return msg
    items = msg[head.end():].split("; ")
    ours = [x for x in items if named.search(x)]
    return head.group(0) + "; ".join(ours) + " (the others are not from this change)" if ours and len(ours) < len(items) else msg


# ---------------------------------------------------------------- did you know
def new_units(base: str, diff: list[Change]) -> list:
    """The modules, classes and public functions that this change adds (also inside old files); tests left out."""
    out = []
    for c in diff:
        if c.status == "D" or not code_files([c.path]) or is_test_file(c.path):
            continue
        units = source_units(c.path, text_now(c.path))
        if c.status == "A":
            out += units
        else:
            had = {(u.kind, u.name) for u in source_units(c.old, text_at(base, c.old)) if u.kind != "module"}
            out += [u for u in units if u.kind != "module" and (u.kind, u.name) not in had]
    return out


def did_you_know(base: str, diff: list[Change], files: list[str]) -> list[str]:
    new = new_units(base, diff)
    if not new:
        return []
    added = {c.path for c in diff if c.status == "A"}
    skip = added | {(u.path, u.name) for u in new}
    index, floor = Index(files), ctx.CFG["nearest_min"]
    found = []
    for u in new:
        # its own file is left out: a near copy there is in front of the author, and shared path words would crowd out the rest
        declared = {v.path for v in declared_in(u.path)}   # said already, with its reason
        near = [(s, v) for s, v in index.rank(Counter(u.bag), skip | {u.path} | declared) if s >= floor and not is_test_file(v.path)][:NEIGHBOURS]
        if near:
            found.append((near[0][0], u, near))
    if not found:
        return []
    out = ["Did you know:"]
    for _top, u, near in sorted(found, key=lambda x: (-x[0], x[1].path, x[1].line))[:ITEMS]:
        out.append(f"  new {u.path}:{u.line} {u.name} is close to:")
        out += [f"    {v.path}:{v.line} {v.name} — {v.summary[:90] or '(no description)'} ({s:.2f})" for s, v in near]
    if len(found) > ITEMS:
        out.append(f"  ... +{len(found) - ITEMS} more new items with close code")
    out.append("  For each: extend what exists, or say `Variant of: <path> (<difference>; until <date or event>)` in the header.")
    return out


# ---------------------------------------------------------------- the command
def judge_staged(base: str, why: str) -> int:
    """Run `finish` on a throwaway clone holding exactly the index, so that nothing unstaged can clear anything."""
    tree = git_run("write-tree")
    if tree.returncode != 0:
        sys.exit(f"finish --staged: the index cannot be read ({tree.stderr.strip()}); resolve the conflicts and `git add` first")
    top, prefix = git_out("rev-parse", "--show-toplevel").strip(), git_out("rev-parse", "--show-prefix").strip()
    name, email = (git_out("log", "-1", "--format=%an%x00%ae").strip("\n").split("\0") + ["", ""])[:2]
    env = {**os.environ, "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email,   # HEAD's author: no new person in the log
           "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email}
    for key in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX"):   # set inside a git hook: they would point back
        env.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="docmap-staged-") as tmp:
        repo = Path(tmp) / Path(top).name

        def git(*args: str, cwd: Path = repo) -> str:
            r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env)
            if r.returncode != 0:
                sys.exit(f"finish --staged: git {args[0]} failed: {r.stderr.strip()}")
            return r.stdout.strip()

        git("clone", "-q", "--shared", "--no-checkout", top, str(repo), cwd=Path(tmp))
        commit = git("commit-tree", tree.stdout.strip(), "-p", git_out("rev-parse", "HEAD").strip(), "-m", "staged")
        git("checkout", "-q", "--detach", commit)
        root = repo / prefix
        local = ctx.ROOT / ctx.CFG["local"]
        if local.exists():
            shutil.copyfile(local, root / ctx.CFG["local"])
        launcher = root / self_cmd() if (ctx.ROOT / self_cmd()).resolve() == LAUNCHER and (root / self_cmd()).exists() else LAUNCHER
        return subprocess.run([sys.executable, str(launcher), "finish", "--base", base, "--snapshot", why], cwd=root, env=env).returncode


def cmd_finish(args):
    """What the work since the base still owes; exit 0 when nothing does, else 1."""
    pos, opts = parse_flags(args, FINISH_USAGE, valued=("--base", "--snapshot"), bools=("--staged",))
    if pos:
        sys.exit(FINISH_USAGE)
    base, why = base_revision(opts.get("--base"))
    snapshot = "--snapshot" in opts   # set by --staged for the run inside its clone of the index
    if "--staged" in opts:
        sys.stdout.flush()
        sys.exit(judge_staged(base, why))
    written = []
    if not snapshot:
        heal_generated_conflicts(tracked_files())
        written = sorted(_regenerate())
    diff = changes(base)
    short = git_out("rev-parse", "--short", base).strip()
    why = opts.get("--snapshot", why)
    commits = int(git_out("rev-list", "--count", f"{base}..HEAD").strip() or 0) - snapshot
    if not diff:
        print(f"finish: nothing changed since {short} ({why})")
        if commits > 0:
            print(questions())
        return
    what = "the index (staged)" if snapshot else "the working tree (committed, staged, unstaged, untracked)"
    print(f"finish: {what} against {short} ({why}): {len(diff)} changed file{'' if len(diff) == 1 else 's'}")
    if snapshot:
        print("Done for you: nothing (--staged judges the index; run `update`, then `git add` what it writes)")
    else:
        print("Done for you: " + (f"update wrote {some(written, 6)}" if written else "update had nothing to write"))
    files = tracked_files()
    new = new_entries(base, diff)
    retired, dated = status_owed(base, diff, files)
    owed = (header_owed(diff, files) + gone_owed(base, diff, files) + named_by_pages(diff, files) + entry_owed(new)
            + replaced_owed(new, files) + retired + worklog_owed(diff))
    owed += check_owed(base, diff, owed)
    print("Still owed:" if owed else "Still owed: nothing")
    for line in owed:
        print(f"  - {line}")
    for line in dated + plan_notes(base, diff, files):
        print(line)
    for line in did_you_know(base, diff, files):
        print(line)
    print(questions())
    sys.exit(1 if owed else 0)
