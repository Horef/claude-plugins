"""The `start` command: the first thing a session reads, within a token budget.

Purpose and goals, work and open questions, jobs in flight, what other branches and worktrees hold, beliefs that need a
look, this machine's standing permissions, and where to look further. It reads the clock, git and the local file, so its
output is never written into a tracked file.
"""
from __future__ import annotations

import datetime
import importlib.util
import re
import sys
from pathlib import Path

from . import ctx
from .ctx import DATE, git_out, git_run, parse_flags, self_cmd, tokens, tracked_files
from .ids import entry_label, label_key
from .lifecycle import decisions_index, results_entries, superseded_ids
from .status_block import work_rows
from .work import cut, goals, is_plan_path, open_questions, purpose, read_masked, section

BRANCHES_SHOWN = 8
TEXT_CUT = 200
PLACEHOLDER = re.compile(r"^\s*(?:(?:[-*+]|\d+\.)\s+)?<(?!https?:)[^>]*>")   # a template's line nobody filled in


def cell_rows(lines: list[str]) -> list[tuple[str, list[str]]]:
    """(line, cells) of the table rows, separators left out."""
    from .check import table_cells
    return [(ln.strip(), table_cells(ln)) for ln in lines if ln.strip().startswith("|") and not re.fullmatch(r"[\s:|-]+", ln.strip())]


def status_section(name: str) -> list[str]:
    """The hand-written lines under a STATUS heading (the generated block is not read), placeholders left out."""
    return [ln.rstrip() for _n, ln in section(read_masked(ctx.CFG["status"]), name) if ln.strip() and not PLACEHOLDER.match(ln)]


def in_flight() -> list[str]:
    """The In flight rows as written, under their table's header; [] when there is none."""
    lines = status_section("in flight")
    rows = cell_rows(lines)
    data = [ln for ln, cells in rows[1:] if cells and not cells[0].startswith("<")]
    other = [ln for ln in lines if ln.strip().startswith(("-", "*"))]
    return ([rows[0][0], *data] if data else []) + other


def default_branch() -> str | None:
    remote = git_out("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD").strip()
    wanted = [remote.partition("/")[2], git_out("config", "init.defaultBranch").strip(), "main", "master"]
    have = set(git_out("for-each-ref", "--format=%(refname:short)", "refs/heads/").splitlines())
    return next((b for b in wanted if b and b in have), None)


def plans_touched(ref: str, base: str | None, tree: str | None) -> list[str]:
    """The plan files a branch changes since it left the default branch, and those changed but not committed in its worktree."""
    found = set(git_out("diff", "--name-only", f"{base}...{ref}").splitlines()) if base else set()
    if tree and Path(tree).is_dir():
        for ln in git_out("-C", tree, "status", "--porcelain", "--untracked-files=all").splitlines():
            found.add(ln[3:].split(" -> ")[-1].strip('"'))
    return sorted(f for f in found if is_plan_path(f))


def elsewhere() -> list[str]:
    """Other worktrees and local branches not merged into the default branch: plans touched and last commit, newest first."""
    base = default_branch()
    here = git_out("rev-parse", "--show-toplevel").strip()
    mine = git_out("symbolic-ref", "--quiet", "--short", "HEAD").strip()
    trees, held = [], set()
    for block in git_out("worktree", "list", "--porcelain").strip().split("\n\n"):
        t = dict(ln.partition(" ")[::2] for ln in block.splitlines())
        path = t.get("worktree")
        if not path or "bare" in t or "prunable" in t or Path(path).resolve() == Path(here or ".").resolve():
            continue
        branch = t.get("branch", "").removeprefix("refs/heads/")
        held.add(branch)
        trees.append((branch or t.get("HEAD", "")[:8], branch or t.get("HEAD", ""), path))
    if base:
        open_ = git_out("for-each-ref", f"--no-merged=refs/heads/{base}", "--format=%(refname:short)", "refs/heads/").splitlines()
        trees += [(b, b, None) for b in open_ if b not in held and b != mine]
    rows = []
    for name, ref, path in trees:
        when = git_out("log", "-1", "--format=%as", ref, "--").strip()
        touched = plans_touched(ref, base, path)
        rows.append((when, name, f"- {name}" + (f" (worktree {path})" if path else "") + f", last commit {when or 'none'}"
                     + (f"; plans: {', '.join(touched)}" if touched else "")))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    out = [r[2] for r in rows[:BRANCHES_SHOWN]]
    return out + ([f"(+{len(rows) - BRANCHES_SHOWN} more: `git branch -v`, `git worktree list`)"] if len(rows) > BRANCHES_SHOWN else [])


def beliefs_to_weigh() -> list[str]:
    if not importlib.util.find_spec(f"{__package__}.beliefs"):
        return []
    return importlib.import_module(f"{__package__}.beliefs").needing_look()


def permissions() -> list[str]:
    """The rows of the local file's `Standing permissions` table; an ended or unreadable one says to ask again."""
    rows = cell_rows([ln for _n, ln in section(read_masked(ctx.CFG["local"]), "standing permissions")])
    none = ["none recorded: ask before anything the rules say to ask about"]
    if len(rows) < 2:
        return none
    head = [c.strip("*` ").lower() for c in rows[0][1]]
    missing = [c for c in ("what", "until") if c not in head]
    if missing:
        return [f"{ctx.CFG['local']}: the Standing permissions table has no {' or '.join(missing)} column "
                "(What | Limit | Until | Given by); treat nothing in it as granted"]
    today, out = datetime.date.today().isoformat(), []
    for _ln, cells in rows[1:]:
        row = {k: cells[i] if i < len(cells) else "" for i, k in enumerate(head)}
        if not row["what"] or row["what"].startswith("<"):
            continue
        text = row["what"] + "".join(f"; {label} {row[k]}" for k, label in (("limit", "limit:"), ("given by", "given by")) if row.get(k))
        until, date = row["until"], DATE.search(row["until"])
        if date and date.group(1) < today:
            out.append(f"- EXPIRED {date.group(1)}: ask again ({text})")
        elif date or until.strip("*_ .").lower() == "until withdrawn":
            out.append(f"- {text}; until {date.group(1) if date else 'withdrawn'}")
        else:
            out.append(f"- NO READABLE END (Until: \"{until}\"; give a date or \"until withdrawn\"): ask again ({text})")
    return out or none


def last_worklog() -> list[str]:
    return next(([ln[3:].strip()] for ln in read_masked(ctx.CFG["worklog"]) if ln.startswith("## ")), [])


def newest_decisions(n: int = 3) -> list[str]:
    ix = decisions_index()
    if not ix:
        return []
    gone, out = superseded_ids(), []
    for _line, ident, heading, _body in results_entries(ix["file"], ix["pattern"]):
        m = re.match(ix["pattern"], heading)
        title = m.group(2) if m.lastindex and m.lastindex >= 2 else heading.lstrip("# ")
        title = re.sub(r"\s*\([^()]*\)\s*$", "", title)
        out.append((label_key(entry_label(ix, ident))[1:], f"- {ident}. {title}" + (f" (superseded by {gone[ident]})" if ident in gone else "")))
    return [text for _k, text in sorted(out, reverse=True)[:n]]


def parts(files: list[str]) -> list[tuple[str, list[str]]]:
    """(title, lines) of every part that has something to say, in the order it is printed and, from the end, cut."""
    brief, status = ctx.CFG["brief"], ctx.CFG["status"]
    work = [f"- [{', '.join(p.serves) or '-'}] {p.title}" + (" (proposal)" if p.status == "proposal" else "") + f" ({p.path})"
            + (f": {cut(p.header['state'], TEXT_CUT)}" if p.header.get("state") else "")
            + (f" | Next: {cut(p.header['next'], TEXT_CUT)}" if p.header.get("next") else "")
            + (f" | Who: {p.header['who']}" if p.header.get("who") else "") for p in work_rows(files)]
    questions = [f"- {q.id} for {q.who} since {q.date} ({q.path}): {cut(q.text, TEXT_CUT)}" + (f" [{q.note}]" if q.note else "")
                 for q in open_questions(files)[0]]
    out = [(f"Purpose ({brief})", [p] if (p := purpose()) else []),
           ("Goals (in order)", [f"{g}. {t}" for g, t in goals()[0].items()]),
           ("Work", work),
           ("Open questions", questions),
           (f"In flight ({status}: run each row's check)", in_flight()),
           (f"Next actions ({status})", status_section("next actions")),
           (f"Blockers ({status})", status_section("blockers")),
           ("Other worktrees and unmerged branches", elsewhere()),
           ("Beliefs needing a look", [f"- {x}" for x in beliefs_to_weigh()]),
           (f"Standing permissions (this machine, {ctx.CFG['local']})", permissions()),
           ("Last work log entry", last_worklog()),
           ("Newest decisions", newest_decisions())]
    return [(t, lines) for t, lines in out if lines]


def cmd_start(args):
    """Print the session's start, cut from the end to fit --budget tokens (default start_max_tokens), saying what was cut."""
    usage = "usage: docmap.py start [--budget TOKENS]"
    pos, opts = parse_flags(args, usage, valued=("--budget",))
    value = str(opts.get("--budget", ctx.CFG["start_max_tokens"]))
    if pos or not value.isdigit() or int(value) < 1:
        sys.exit(usage)
    budget, cmd = int(value), f"python {self_cmd()}"
    r = git_run("rev-parse", "--git-dir")
    if r is None or r.returncode != 0:
        print("(not a git repository: worktrees and branches are not listed)")
    brief, missing = ctx.CFG["brief"], []
    if not purpose():
        missing.append(f"no Purpose in {brief}: ask the owner")
    if not goals()[0]:
        missing.append(f"no Goals in {brief}")
    footer = ([f"Missing: {'; '.join(missing)}."] if missing else []) + [
        f"Look further: `{cmd} find WORDS` (before writing a module or starting a run), `{cmd} get ID`; "
        f"before you stop: `{cmd} finish`."]
    shown = [(t, "\n".join([f"## {t}", *lines])) for t, lines in parts(tracked_files())]
    dropped = []
    join = lambda: "\n\n".join([text for _t, text in shown] + ([cut_note()] if dropped else []) + ["\n".join(footer)])
    cut_note = lambda: (f"Cut to fit --budget {budget}: {', '.join(reversed(dropped))} (`{cmd} start --budget {budget * 2}` "
                        "prints more).")
    while tokens(join()) > budget and len(shown) > 1:
        dropped.append(shown.pop()[0].split(" (")[0])
    if tokens(join()) > budget and shown:   # one part left and still too long: shorten it
        title, text = shown[0]
        room = max(0, len(text) - (tokens(join()) - budget) * 4 - 40)
        shown[0] = (title, text[:room].rstrip() + " ... (cut)")
    print(join())
