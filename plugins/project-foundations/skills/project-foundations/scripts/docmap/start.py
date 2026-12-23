"""The `start` command: the first thing a session reads, within a token budget.

Purpose and goals, jobs in flight, blockers, this machine's standing permissions, open questions and work, what other
branches and worktrees hold, beliefs that need a look, and where to look further. Over budget it shortens before it drops,
and it never drops what a session must not miss. It reads the clock, git and the local file, so its output is never written
into a tracked file.
"""
from __future__ import annotations

import datetime
import importlib.util
import re
import sys
from pathlib import Path
from typing import NamedTuple

from . import ctx
from .ctx import DATE, git_out, git_run, parse_flags, self_cmd, tokens, tracked_files
from .ids import entry_label, label_key
from .lifecycle import decisions_index, results_entries, superseded_ids
from .status_block import work_rows
from .work import cut, goals, is_plan_path, open_questions, parked_plans, purpose, read_masked, said, section

BRANCHES_SHOWN = 8
PARKED_SHOWN = 3   # parked plans named; STATUS has them all
TEXT_CUT = 200   # characters of a work line's State or Next, or a question's text, when nothing has to be shortened
UNCONFIRMED_GRANT = re.compile(r"inferred|unconfirmed|(?<!re-)\bconfirm\b|not\s+(?:yet\s+)?(?:been\s+)?confirmed", re.I)
PLACEHOLDER = re.compile(r"^\s*(?:(?:[-*+]|\d+\.)\s+)?<(?!https?:)[^>]*>")   # a template's line nobody filled in


def cell_rows(lines: list[str]) -> list[tuple[str, list[str]]]:
    """(line, cells) of the table rows, separators left out."""
    from .check import table_cells
    return [(ln.strip(), table_cells(ln)) for ln in lines if ln.strip().startswith("|") and not re.fullmatch(r"[\s:|-]+", ln.strip())]


def status_section(name: str) -> list[str]:
    """The hand-written lines under a STATUS heading (the generated block is not read), placeholders left out."""
    return [ln.rstrip() for _n, ln in section(read_masked(ctx.CFG["status"]), name) if ln.strip() and not PLACEHOLDER.match(ln)]


def in_flight() -> list[str]:
    """The In flight section as written: its paragraphs, and each table under its header. A template's placeholders and a
    table without a filled row are left out."""
    out, table = [], []
    for ln in [*status_section("in flight"), ""]:
        if ln.strip().startswith("|"):
            table.append(ln)
            continue
        if rows := cell_rows(table):
            if data := [row for row, cells in rows[1:] if cells and not cells[0].startswith("<")]:
                out += [rows[0][0], *data]
        table = []
        if ln:
            out.append(ln)
    return out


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
    """The rows of the local file's `Standing permissions` table; an ended or unreadable one says to ask again, and one that
    says it was inferred or not confirmed says to ask first: neither counts as granted."""
    rows = cell_rows([ln for _n, ln in section(read_masked(ctx.CFG["local"]), "standing permissions")])
    granted = section(read_masked("AGENTS.md"), "what you may do")
    none = ["none recorded: ask before anything the rules say to ask about"
            + ("; what AGENTS.md grants under \"What you may do\" holds without a row here" if granted else "")]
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
        elif UNCONFIRMED_GRANT.search(f"{row.get('given by', '')} {until}"):
            ends = until if until.lower().startswith("until") else f"until {until or 'not said'}"
            out.append(f"- UNCONFIRMED: ask first ({text}; {ends})")
        elif date or until.strip("*_ .").lower() == "until withdrawn":
            out.append(f"- {text}; until {date.group(1) if date else 'withdrawn'}")
        elif event := re.fullmatch(r"until\s+(\S+\s+\S.*)", until.strip("*_ ."), re.I):
            out.append(f"- {text}; until {event.group(1)} (an event: check that it has not happened)")
        else:
            out.append(f"- NO READABLE END (Until: \"{until}\"; give a date, \"until <event>\" or \"until withdrawn\"): ask again ({text})")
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


class Shape(NamedTuple):
    """How much of the long texts is printed: the characters of State, Next and a question, or the question ids alone."""
    state: int = TEXT_CUT
    next: int = TEXT_CUT
    question: int = TEXT_CUT
    ids_only: bool = False


# the parts that are always printed, even over budget; every other part may be dropped, the last first
KEPT = ("Purpose", "Goals", "Said by the owner, not placed yet", "In flight", "Blockers", "Standing permissions", "Open questions")

EARLY = ("Last work log entry", "Newest decisions")   # left out before a work line is shortened to a stump (O119)


def work_line(p, shape: Shape) -> str:
    return (f"- [{', '.join(p.serves) or '-'}] {p.title}" + (" (proposal)" if p.status == "proposal" else "") + f" ({p.path})"
            + (f": {cut(p.header['state'], shape.state)}" if p.header.get("state") else "")
            + (f" | Next: {cut(p.header['next'], shape.next)}" if p.header.get("next") else "")
            + (f" | Who: {p.header['who']}" if p.header.get("who") else ""))


def question_line(q, shape: Shape) -> str:
    if shape.ids_only:
        return f"- {q.id} for {q.who}"
    return f"- {q.id} for {q.who} since {q.date} ({q.path}): {cut(q.text, shape.question)}" + (f" [{q.note}]" if q.note else "")


class Start(NamedTuple):
    """Everything `start` can print, read once; `parts` renders it in a given shape."""
    work: list
    questions: list
    rest: dict[str, list[str]]        # title -> lines of the parts that are never shortened

    def parts(self, shape: Shape) -> list[tuple[str, list[str]]]:
        """(title, lines) of every part that has something to say, in the order it is printed and, from the end, dropped."""
        shaped = {"Open questions": [question_line(q, shape) for q in self.questions],
                  "Work": [work_line(p, shape) for p in self.work]}
        out = []
        for title, lines in self.rest.items():
            lines = shaped.get(title.split(" (")[0], lines)
            if lines:
                out.append((title, lines))
        return out


def gather(files: list[str]) -> Start:
    brief, status = ctx.CFG["brief"], ctx.CFG["status"]
    rest = {f"Purpose ({brief})": [p] if (p := purpose()) else [],
            "Goals (in order)": [f"{g}. {t}" for g, t in goals()[0].items()],
            f"Said by the owner, not placed yet ({brief})": [cut(x, TEXT_CUT) for x in said()],
            f"In flight ({status}: run each row's check)": in_flight(),
            f"Blockers ({status})": status_section("blockers"),
            f"Standing permissions (this machine, {ctx.CFG['local']})": permissions(),
            "Open questions": [],
            "Work": [],
            f"Next actions ({status})": status_section("next actions"),
            "Parked plans": [f"{len(parked)}, listed with their reasons in {status}: " + ", ".join(p.path for p in parked[:PARKED_SHOWN])
                             + (", ..." if len(parked) > PARKED_SHOWN else "")] if (parked := parked_plans(files)) else [],
            "Other worktrees and unmerged branches": elsewhere(),
            "Beliefs needing a look": [f"- {x}" for x in beliefs_to_weigh()],
            "Last work log entry": last_worklog(),
            "Newest decisions": newest_decisions()}
    return Start(work_rows(files), open_questions(files)[0], rest)


def largest_that_fits(fits, low: int, high: int) -> int:
    """The largest n in [low, high] for which fits(n) holds, or `low` when none does."""
    while low < high:
        mid = (low + high + 1) // 2
        low, high = (mid, high) if fits(mid) else (low, mid - 1)
    return low


def start_text(budget: int, files: list[str]) -> str:
    """The session's start within `budget` tokens: the State of the work lines is shortened first, then their Next, then the
    question texts, each to start_cut_first characters; then the last work log entry and the newest decisions are left
    out; then the texts are shortened further, to start_cut_min (a work line cut to a stump sends its reader to STATUS, O119);
    then the rest is dropped, never what is in KEPT. What was done to it is said, and so is a result still over budget."""
    cmd, brief, missing = f"python {self_cmd()}", ctx.CFG["brief"], []
    r = git_run("rev-parse", "--git-dir")
    head = ["(not a git repository: worktrees and branches are not listed)"] if r is None or r.returncode != 0 else []
    if not purpose():
        missing.append(f"no Purpose in {brief}: ask the owner")
    if not goals()[0]:
        missing.append(f"no Goals in {brief}")
    pages = [f"{what}: {ctx.CFG[key]}" for key, what in (("beliefs", "What we think, and what not to try again"), ("names", "What the short names mean"))
             if (ctx.ROOT / ctx.CFG[key]).is_file()]
    footer = ([f"Missing: {'; '.join(missing)}."] if missing else []) + ([". ".join(pages) + "."] if pages else []) + [
        f"Look further: `{cmd} find WORDS` (before writing a module or starting a run), `{cmd} get ID`; "
        f"before you stop: `{cmd} finish`."]
    start = gather(files)
    last = min(ctx.CFG["start_cut_min"], TEXT_CUT)
    first = min(max(ctx.CFG["start_cut_first"], last), TEXT_CUT)

    def render(shape: Shape, dropped: list[str]) -> str:
        shown = [(t, lines) for t, lines in start.parts(shape) if t.split(" (")[0] not in dropped]
        out = head + ["\n".join([f"## {t}", *lines]) for t, lines in shown]
        done = []
        longest = {"state": max((len(p.header.get("state", "")) for p in start.work), default=0),
                   "next": max((len(p.header.get("next", "")) for p in start.work), default=0),
                   "question": max((len(q.text) for q in start.questions), default=0)}
        names = {"state": "work State", "next": "work Next", "question": "question texts"}
        done += [f"{names[k]} shortened to {getattr(shape, k)} characters" for k in names
                 if getattr(shape, k) < min(longest[k], TEXT_CUT) and not (k == "question" and shape.ids_only)
                 and not (k != "question" and "Work" in dropped)]
        done += ["questions as ids only"] if shape.ids_only and start.questions else []
        done += [f"left out: {', '.join(reversed(dropped))}"] if dropped else []
        if done:
            out.append(f"Cut to fit --budget {budget}: {'; '.join(done)} (`{cmd} start --budget {budget * 2}` prints more).")
        return "\n\n".join(out + ["\n".join(footer)])

    shape, dropped = Shape(), []
    fits = lambda s, d=(): tokens(render(s, list(d))) <= budget
    droppable = [t.split(" (")[0] for t, _lines in start.parts(shape) if t.split(" (")[0] not in KEPT]
    for floor, early in ((first, EARLY), (last, droppable)):
        for field in ("state", "next", "question"):
            if fits(shape, dropped):
                break
            high = getattr(shape, field)
            shape = shape._replace(**{field: largest_that_fits(lambda n: fits(shape._replace(**{field: n}), dropped), min(floor, high), high)})
        while droppable and droppable[-1] in early and not fits(shape, dropped):
            dropped.append(droppable.pop())
    if not fits(shape, dropped):
        shape = shape._replace(ids_only=True)
    text = render(shape, dropped)
    if tokens(text) > budget:
        text += (f"\nStill about {tokens(text)} tokens: purpose, goals, In flight, Blockers, standing permissions and the question "
                 "ids are always printed.")
    return text


def cmd_start(args):
    """Print the session's start within --budget tokens (default start_max_tokens), saying what was shortened or left out."""
    usage = "usage: docmap.py start [--budget TOKENS]"
    pos, opts = parse_flags(args, usage, valued=("--budget",))
    value = str(opts.get("--budget", ctx.CFG["start_max_tokens"]))
    if pos or not value.isdigit() or int(value) < 1:
        sys.exit(usage)
    print(start_text(int(value), tracked_files()))
