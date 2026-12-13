#!/usr/bin/env python3
"""strange-loop: observations, reflection queue and integrity checks for skills that improve themselves (stdlib only).

The protocol is plain Markdown (see the strange-loop SKILL.md); this script only makes it cheap and checkable.
A "unit" is a skill folder or a plugin root that holds a LEARNINGS.md; its version lives in the nearest
.claude-plugin/plugin.json above it, its history in CHANGELOG.md beside LEARNINGS.md.

  python loop.py where                       which genome (source checkout) this resolves to, and why
  python loop.py note UNIT KIND "TEXT" [--where SECTION] [--harness H] [--context C] [--same O3 | --new]
                                             record an observation; a near-identical open one of the same kind bumps its
                                             ×count; if other ones (any kind, open or resolved) are close, lists them and
                                             exits 1: rerun with --same O3 (recurrence: ×N and a dated detail; a resolved
                                             O3 is reopened as a new open line carrying its count) or --new
  python loop.py show UNIT O3 [O4 ...]       an observation by id, open or resolved, with the CHANGELOG lines citing it
                                             and the earlier fixes of the same lesson that did not hold
  python loop.py status [UNIT]               open observations per unit, which are ripe, budget use, fixes that held
                                             (UNIT: the fixes that did not hold, wins by section)
  python loop.py usage [UNIT] [--days 90 | --since DATE] [--all] [--home DIR | --transcripts DIR ...]
                                             what of each skill sessions used (Claude Code, Codex, Copilot, Kiro, agy
                                             logs, kept in a ledger past their deletion): loads, files read, script
                                             subcommands run, and what was never used; work in the genome left out
  python loop.py judge UNIT CASE --old A1 --old A2 --new B1 --new B2   blind packets, one per pair of runs
  python loop.py digest                      at most a few lines for a session-start hook; silent when nothing is ripe
  python loop.py check [--base REF]          CI gate: manifests, versions, changelogs, learnings format, budgets;
                                             with --base, a plugin changed since REF must have bumped its version
                                             (LEARNINGS.md, CHANGELOG.md and evals/ changes are exempt), no commit may
                                             edit existing eval lines together with the code they grade (staged
                                             changes audited as the next commit, the rest of the uncommitted tree
                                             warned about), and no LEARNINGS id or CHANGELOG version may disappear
  python loop.py eval UNIT                   run UNIT's evals/run.py (if present) and list its cases
  python loop.py eval [UNIT ...] [--all | --changed [--base REF]] [--skip A,B] [-j N]
                                             several units: --all = every unit, --changed = units with files changed since
                                             the merge base with REF (default origin/main, else main; committed, uncommitted,
                                             untracked), -j N in parallel; one output block per unit, then a summary table
                                             (pass / not run (exit 2) / FAIL); exit 1 if any FAIL, else 0
  python loop.py judge UNIT CASE --old FILE --new FILE [--out DIR]
                                             write a blind A/B packet for one judged case; the key goes to a separate file
  python loop.py bump UNIT patch|minor|major "SUMMARY" [--obs O3,O4] [--obs O5]
                                             bump the version, prepend a CHANGELOG entry, resolve the observations
                                             (`--obs last` = the newest open one)
  python loop.py new NAME --description "..." --category general|personal [--from DIR [--dry-run] [--exclude GLOB]] [--mod]
                                             add a skill (or, with --mod, a hooks-only plugin) to the genome: manifest,
                                             marketplace entry, README row, SKILL.md with the Learning loop section,
                                             LEARNINGS, CHANGELOG, evals; --from DIR copies an existing skill folder in
                                             (--dry-run lists its files first, --exclude leaves expressions out)
  python loop.py absorb [FILE|-]             move inbox lines, or "Observations for <unit>" blocks pasted from a chat
                                             reply (FILE, or - for stdin), into the genome's LEARNINGS files
  python loop.py sync [--no-push]            close the loop on this machine: absorb the inbox, commit observation-only
                                             changes, pull (LEARNINGS merge as a union), renumber duplicate ids (drop open copies of resolved ones), push
  python loop.py hook                        session start: `sync` first if ~/.config/strange-loop/auto_sync says on,
                                             then `digest`; never fails
  python loop.py pack UNIT [--out DIR]       zip a skill folder for upload (claude.ai), as dist/<unit>-<version>.zip
  python loop.py link TARGET [--only A,B]    symlink the genome's skill folders into a harness's skills folder

Genome resolution, first hit wins: --genome PATH, $STRANGE_LOOP_GENOME, the nearest folder above the current
directory with .claude-plugin/marketplace.json, the path in ~/.config/strange-loop/genome, the marketplace above this
script. The session-start hook (hook, digest) puts the configured path before the current directory, unless that is a
git worktree of it. `note` for a unit the current directory's marketplace lacks goes to the configured genome.
Write commands print the absolute path they wrote.
Installed plugin copies under ~/.claude/plugins are never treated as the genome (updates overwrite them).
With no genome, `note` writes to ~/.config/strange-loop/inbox.md and `absorb` moves the lines later.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

KINDS = ("failure", "friction", "misled", "missing", "workaround", "win", "wish")
RIPE_KINDS = {"failure", "misled"}       # one is enough to deserve a reflection
RIPE_COUNT = 2                           # or any observation seen this many times
RIPE_OPEN = 5                            # or this many open observations in one unit
CLOSE_MIN = 0.30                        # `note`: an open observation at least this close (see closeness) is offered as a recurrence
CLOSE_SHOW = 3                           # how many of the closest are listed
DETAIL_MAX = 100                         # characters of a recurrence's detail kept on the line
STALE_DAYS = 180                         # an open observation older than this is confirmed or rejected
SKILL_MAX_LINES = 500                    # Agent Skills guidance: keep SKILL.md under ~500 lines
SKILL_MAX_BYTES = 25_000                 # ... and under ~25 KB: lines can be 1.5 KB long, so bytes measure the real cost
DESCRIPTION_MAX = 1024                   # Agent Skills spec limit for the description field
USE_WHEN = re.compile(r"\buse (?:it |this(?: skill)? )?(?:when|whenever|for|to|if|after|before|on|in)\b", re.I)
PY_FLOOR = (3, 12)                       # the owner's Python floor: unit scripts may use 3.12 syntax, nothing newer
PY_STATED = re.compile(r"\bPython (3)\.(\d+)\s*(?:\+|or newer|or later|and up)", re.I)
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
OBS = re.compile(r"^- (O\d+) (\d{4}-\d{2}-\d{2}) \[([a-z]+)\] (.+?)(?: ×(\d+))?(?: → (.+?))?\s*$")
CHANGE_HEAD = re.compile(r"^## (\d+\.\d+\.\d+)\b")
CONFIG = Path(os.environ.get("STRANGE_LOOP_CONFIG", Path.home() / ".config" / "strange-loop"))
INBOX = CONFIG / "inbox.md"
TODAY = _dt.date.today().isoformat()

NOTE_CMD = 'python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note'
CATEGORIES = ("general", "personal")
LOOP_SECTION = """## Learning loop

This skill improves itself from use. When a step here misleads you, is missing, needs a workaround, or clearly pays off, record one line (`<kind>`: failure, friction, misled, missing, workaround, win or wish):

- If `~/.config/strange-loop/genome` exists, run this (in claude.ai, on the connected computer):
  `{cmd} {name} <kind> "<section>: <what happened, what would have helped>" --harness <harness> --context "<context>"`
- Otherwise, only if the person takes part in improving their skills (their standing instructions say so), end your reply with a block headed `Observations for {name}` holding the line `- <YYYY-MM-DD> [<kind>] <section>: <text> (<harness>, <context>)`; if not, add nothing about it, except one line when the skill clearly failed.
"""
SKILL_TEMPLATE = """---
name: {name}
description: "{description}"
---

# {title}

TODO(new): one paragraph - what this skill is for, when to use it, and what it is not for.

## Steps

TODO(new): the procedure, as numbered steps an agent can follow cold. Put long references in `references/` and code in `scripts/`, and name them here.

""" + LOOP_SECTION
CASES_TEMPLATE = """# Judged cases: {name}

Each case: a task, the rubric a blind judge applies, and where the case came from. Replace the TODOs before the first release; add a case for every `failure` observation.

## TODO(new): a typical task
**Task:** TODO(new): what a user asks, with any inputs.
**Good looks like:**
- TODO(new): 3-6 observable criteria.
**Origin:** the skill's purpose.

## Trigger: should fire
**Task:** TODO(new): two or three requests that should load this skill.
**Good looks like:** {name} is loaded.

## Trigger: should not fire
**Task:** TODO(new): two or three nearby requests that should not.
**Good looks like:** {name} is not loaded.
"""

LEARNINGS_TEMPLATE = """# Learnings: {name}

Observations from use, written by the agents that used this {what}; the strange-loop skill turns them into changes.
One line each: `- O<n> <date> [<kind>] <section>: <what happened, what would have helped> (<harness>, <context>)`.
Kinds: failure, friction, misled, missing, workaround, win, wish. ` ×N` = seen N times; ` → <version>` = resolved there.

## Open

## Resolved
"""


# ---------------------------------------------------------------- locating things
def _is_installed_copy(p: Path) -> bool:
    try:
        p.resolve().relative_to((Path.home() / ".claude" / "plugins").resolve())
        return True
    except ValueError:
        return False


def _marketplace_root(start: Path) -> Path | None:
    for d in [start, *start.parents]:
        if (d / ".claude-plugin" / "marketplace.json").is_file() and not _is_installed_copy(d):
            return d
    return None


def _same_repo(a: Path, b: Path) -> bool:
    """True when a and b are checkouts (worktrees) of one git repository."""
    def common(p):
        try:
            r = subprocess.run(["git", "-C", str(p), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                               capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return Path(r.stdout.strip()).resolve() if r.returncode == 0 and r.stdout.strip() else None
    ca = common(a)
    return ca is not None and ca == common(b)


def configured_genome() -> Path | None:
    cfg = CONFIG / "genome"
    text = cfg.read_text(encoding="utf-8").strip() if cfg.is_file() else ""
    return Path(text).expanduser() if text else None


CWD_WHY = ("git worktree of the configured genome (current directory)", "marketplace above the current directory")


def find_genome(explicit: str | None = None, prefer_cwd: bool = True) -> tuple[Path | None, str]:
    """The genome to work on and why. A marketplace above the current directory wins over the configured clone
    (O24: a fixture or scratch genome must never send writes to the real one); prefer_cwd=False (the session-start
    hook, a machine routine) keeps the configured clone unless the current directory is a worktree of it."""
    if explicit:
        return Path(explicit).expanduser(), "--genome"
    env = os.environ.get("STRANGE_LOOP_GENOME")
    if env:
        return Path(env).expanduser(), "$STRANGE_LOOP_GENOME"
    configured = configured_genome()
    here = _marketplace_root(Path.cwd())
    if here and configured and here.resolve() == configured.resolve():
        return configured, str(CONFIG / "genome")
    if here:
        same = configured is not None and _same_repo(here, configured)
        if prefer_cwd or configured is None or same:
            return here, CWD_WHY[0] if same else CWD_WHY[1]
    if configured:
        return configured, str(CONFIG / "genome")
    root = _marketplace_root(Path(__file__).resolve().parent)
    return (root, "marketplace above this script's location") if root else (None, "not found")


def plugin_dirs(genome: Path) -> list[Path]:
    base = genome / "plugins"
    return sorted(p for p in base.iterdir() if (p / ".claude-plugin" / "plugin.json").is_file()) if base.is_dir() else []


def units(genome: Path) -> dict[str, Path]:
    """Unit name -> folder holding its LEARNINGS.md (skill folders first, then plugin roots)."""
    out: dict[str, Path] = {}
    for plug in plugin_dirs(genome):
        for skill in sorted((plug / "skills").glob("*/SKILL.md")):
            out.setdefault(skill.parent.name, skill.parent)
        if (plug / "LEARNINGS.md").is_file() or not (plug / "skills").is_dir():
            out.setdefault(plug.name, plug)
    return out


def plugin_of(unit_dir: Path) -> Path | None:
    for d in [unit_dir, *unit_dir.parents]:
        if (d / ".claude-plugin" / "plugin.json").is_file():
            return d
    return None


def read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(p: Path, data: dict) -> None:
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def frontmatter(p: Path) -> dict[str, str]:
    text = p.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    fm = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if m:
            fm[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return fm


def learning_footer(body: str) -> str | None:
    """The `## Learning loop` section up to the skill's own `###` sub-sections (or the next `##`), stripped."""
    m = re.search(r"^## Learning loop[ \t]*$", body, re.M)
    if not m:
        return None
    rest = body[m.start():]
    stop = re.search(r"^#{2,3} (?!Learning loop)", rest[3:], re.M)
    return (rest[: stop.start() + 3] if stop else rest).strip()


# ---------------------------------------------------------------- LEARNINGS.md
class Learnings:
    def __init__(self, path: Path, name: str):
        self.path, self.name = path, name
        if not path.exists():
            what = "skill" if (path.parent / "SKILL.md").exists() else "plugin"
            path.write_text(LEARNINGS_TEMPLATE.format(name=name, what=what), encoding="utf-8")
        self.lines = path.read_text(encoding="utf-8").splitlines()

    def section(self, title: str) -> tuple[int, int]:
        """(index of the heading, index after the section's last line)."""
        start = next((i for i, l in enumerate(self.lines) if l.strip().lower() == f"## {title}"), None)
        if start is None:
            self.lines += ["", f"## {title}"]
            start = len(self.lines) - 1
        end = next((i for i in range(start + 1, len(self.lines)) if self.lines[i].startswith("## ")), len(self.lines))
        return start, end

    def entries(self, title: str) -> list[tuple[int, re.Match]]:
        s, e = self.section(title)
        return [(i, m) for i in range(s + 1, e) if (m := OBS.match(self.lines[i]))]

    def bad_lines(self) -> list[str]:
        bad = []
        for title in ("open", "resolved"):
            s, e = self.section(title)
            bad += [l for l in self.lines[s + 1:e] if l.startswith("- ") and not OBS.match(l)]
        return bad

    def next_id(self) -> str:
        ids = [int(m.group(1)[1:]) for t in ("open", "resolved") for _, m in self.entries(t)]
        return f"O{max(ids, default=0) + 1}"

    def close(self, text: str, limit: int = CLOSE_SHOW, threshold: float = CLOSE_MIN) -> list[tuple[float, re.Match]]:
        """The observations (any kind, open or resolved) closest to `text`, best first, at or above `threshold`.
        A resolved one that comes back is a recurrence too (O26): `--same` reopens it."""
        lines = [m for t in ("open", "resolved") for _, m in self.entries(t)]
        scored = sorted(((closeness(m.group(4), text), m) for m in lines), key=lambda t: -t[0])
        return [(sc, m) for sc, m in scored[:limit] if sc >= threshold]

    def reopened_as(self, oid: str) -> str | None:
        """The open line that reopened the resolved observation `oid`, if any."""
        return next((m.group(1) for _, m in self.entries("open") if re.search(rf"\breopens {oid}\b", m.group(4))), None)

    def came_back(self, oid: str) -> re.Match | None:
        """The line (open or resolved) that reopened `oid`: a lesson that recurred after it was resolved (O27)."""
        return next((m for t in ("open", "resolved") for _, m in self.entries(t)
                     if re.search(rf"\breopens {oid}\b", m.group(4))), None)

    def fixes(self) -> list[tuple[re.Match, re.Match | None]]:
        """Each observation resolved by a version (a fix, not rejected or moved), with the line that reopened it, if
        any: a fix that did not hold (O27, after Yu et al. 2026: the record of what missed is what helps later passes)."""
        return [(m, self.came_back(m.group(1))) for _, m in self.entries("resolved")
                if m.group(6) and re.match(r"\d+\.\d+\.\d+", m.group(6))]

    def reopen(self, m: re.Match, text: str) -> tuple[str, int]:
        """A resolved lesson recurs: a new open line carries its text, count + 1 and `reopens O<n>`; the resolved
        line stays as it is (history is append-only)."""
        n = int(m.group(5) or 1) + 1
        oid = self.next_id()
        _, e = self.section("open")
        while e > 0 and not self.lines[e - 1].strip():
            e -= 1
        self.lines.insert(e, f"- {oid} {TODAY} [{m.group(3)}] {m.group(4)} [+{TODAY} {detail(text)}; reopens {m.group(1)}] ×{n}")
        self.save()
        return oid, n

    def duplicate(self, kind: str, text: str) -> str | None:
        """Id of an open observation of the same kind that is a near-identical restatement of `text`."""
        return next((m.group(1) for _, m in self.entries("open") if m.group(3) == kind and similar(m.group(4), text)), None)

    def add(self, kind: str, text: str, same: str | None = None, new: bool = False) -> tuple[str, int]:
        """Append an observation, or bump the count of `same` / a near-identical open one (unless `new`).

        Returns (id, count). With `same`, the new date and a short detail are appended to that line before ×N."""
        for i, m in self.entries("open"):
            if new:
                break
            if m.group(1) == same or (same is None and m.group(3) == kind and similar(m.group(4), text)):
                n = int(m.group(5) or 1) + 1
                body = m.group(4) + (f" [+{TODAY} {detail(text)}]" if same else "")
                self.lines[i] = f"- {m.group(1)} {m.group(2)} [{m.group(3)}] {body} ×{n}"
                self.save()
                return m.group(1), n
        oid = self.next_id()
        _, e = self.section("open")
        while e > 0 and not self.lines[e - 1].strip():
            e -= 1
        self.lines.insert(e, f"- {oid} {TODAY} [{kind}] {text}")
        self.save()
        return oid, 1

    def resolve(self, ids: list[str], version: str) -> list[str]:
        moved = []
        for i, m in sorted(self.entries("open"), reverse=True):
            if m.group(1) in ids:
                moved.append(self.lines.pop(i).split(" → ")[0] + f" → {version}")
        _, e = self.section("resolved")
        s, _ = self.section("resolved")
        insert_at = s + 1
        while insert_at < len(self.lines) and not self.lines[insert_at].strip():
            insert_at += 1
        for line in reversed(moved):
            self.lines.insert(insert_at, line)
        self.save()
        return [l.split()[1] for l in moved]

    def renumber(self) -> list[str]:
        """Give later duplicates of an id (two machines both wrote O12) the next free ids. Returns 'old->new'.

        An open line that is the same observation as the resolved one with its id (a merge brought back the open
        copy of an observation a branch resolved) is dropped: the resolved entry keeps the record."""
        seen, changes, drop = set(), [], []
        resolved = {m.group(1): m.group(1, 2, 3, 4) for _, m in self.entries("resolved")}
        nxt = int(self.next_id()[1:])
        for title in ("resolved", "open"):           # resolved ids are cited in CHANGELOGs: they keep theirs
            for i, m in self.entries(title):
                oid = m.group(1)
                if title == "open" and resolved.get(oid) == m.group(1, 2, 3, 4):
                    drop.append(i)
                    changes.append(f"{oid} dropped (already resolved)")
                elif oid in seen:
                    new = f"O{nxt}"
                    nxt += 1
                    self.lines[i] = self.lines[i].replace(f"- {oid} ", f"- {new} ", 1)
                    changes.append(f"{oid}->{new}")
                    seen.add(new)
                else:
                    seen.add(oid)
        for i in sorted(drop, reverse=True):
            del self.lines[i]
        if changes:
            self.save()
        return changes

    def save(self) -> None:
        self.path.write_text("\n".join(self.lines).rstrip() + "\n", encoding="utf-8")


def words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 3}


def similar(a: str, b: str, threshold: float = 0.6) -> bool:
    wa, wb = words(re.sub(r"\(.*?\)\s*$", "", a)), words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= threshold


STOPWORDS = frozenset("""the and for with that this was were been are its into than then when what which who how can will would
could should have has had does did done also only just more most some any all each other such over after before about while
there their they them these those very not but from you your our out one two get got let use used using here step steps""".split())


def content_words(s: str) -> set[str]:
    """Lower-case content words of an observation, lightly stemmed; the trailing (harness, context) and recurrence
    details are not part of the lesson."""
    s = re.sub(r"\s\[\+\d{4}-\d{2}-\d{2}[^\]]*\]", " ", re.sub(r"\([^()]*\)\s*$", "", s))
    out = set()
    for w in re.findall(r"[a-z0-9]+", s.lower()):
        if len(w) < 3 or w in STOPWORDS:
            continue
        for suf in ("ing", "ed", "es", "s"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                w = w[:-len(suf)]
                break
        out.add(w)
    return out


def closeness(a: str, b: str) -> float:
    """0..1: Dice overlap of the content words of two observations. Long, differently worded reports of one lesson
    still share its key terms; a short new note is matched against a long line by its share of its own words
    (weighted down, and only from four words up, so tiny notes do not match everything)."""
    wa, wb = content_words(a), content_words(b)
    if not wa or not wb:
        return 0.0
    common = len(wa & wb)
    if common < 3:                      # two shared words are a topic, not a lesson
        return 0.0
    score = 2 * common / (len(wa) + len(wb))
    if min(len(wa), len(wb)) >= 4:
        score = max(score, 0.75 * common / min(len(wa), len(wb)))
    return score


def detail(text: str) -> str:
    """A short single-line detail for a recurrence mark: no brackets, cut at a word boundary."""
    t = " ".join(re.sub(r"[\[\]()]", "", text).split())
    if len(t) <= DETAIL_MAX:
        return t
    return t[:DETAIL_MAX].rsplit(" ", 1)[0] + "..."


def wins_by_section(learn: "Learnings") -> list[tuple[str, int]]:
    """`win` observations (open and resolved, with their ×N) counted per section, most first (O3): the rules that
    earned their place, for the forgetting step (section 6)."""
    counts: dict[str, int] = {}
    for t in ("open", "resolved"):
        for _, m in learn.entries(t):
            if m.group(3) == "win":
                head, sep, _ = m.group(4).partition(":")
                sec = head.strip() if sep and len(head) <= 40 else "(no section)"
                counts[sec] = counts.get(sec, 0) + int(m.group(5) or 1)
    return sorted(counts.items(), key=lambda kv: -kv[1])


def is_ripe(m: re.Match) -> bool:
    """Notes from reading count like notes from use (owner, 2026-11-15)."""
    return m.group(3) in RIPE_KINDS or int(m.group(5) or 1) >= RIPE_COUNT


# ---------------------------------------------------------------- commands
def need_genome(args) -> Path:
    g, why = find_genome(args.genome, prefer_cwd=not getattr(args, "configured_first", False))
    if not g or not g.is_dir():
        sys.exit(f"strange-loop: no genome found ({why}); set $STRANGE_LOOP_GENOME or write its path to {CONFIG / 'genome'}")
    return g


def need_unit(genome: Path, name: str) -> Path:
    us = units(genome)
    if name not in us:
        sys.exit(f"strange-loop: unknown unit {name!r}; known: {', '.join(us) or 'none'}")
    return us[name]


def cmd_where(args):
    g, why = find_genome(args.genome)
    print(f"genome: {g.resolve()} ({why})" if g else f"genome: none ({why}); notes go to {INBOX}")
    configured = configured_genome()
    if g and configured and g.resolve() != configured.resolve() and why != CWD_WHY[0]:
        print(f"  not the configured genome {configured} ({CONFIG / 'genome'}); the session-start hook still syncs that one")
    if g and g.is_dir():
        for name, d in units(g).items():
            print(f"  {name}: {d.relative_to(g)}")


def cmd_note(args):
    if args.kind not in KINDS:
        sys.exit(f"strange-loop: kind must be one of {', '.join(KINDS)}")
    text = " ".join(args.text.split())
    if args.where:
        text = f"{args.where}: {text}"
    ctx = ", ".join(x for x in (args.harness, args.context) if x)
    if ctx:
        text += f" ({ctx})"
    g, why = find_genome(args.genome)
    configured = configured_genome()
    if why in CWD_WHY and g and args.unit not in units(g) and configured and configured.is_dir() and args.unit in units(configured):
        g = configured                       # a unit only the person's genome has: its notes go there, not to the inbox
    if g and g.is_dir() and args.unit in units(g):
        d = units(g)[args.unit]
        learn = Learnings(d / "LEARNINGS.md", args.unit)
        where = (d / "LEARNINGS.md").resolve()
        if args.same and args.new:
            sys.exit("strange-loop: --same and --new exclude each other")
        same = args.same
        if same and same not in [m.group(1) for _, m in learn.entries("open")]:
            old = next((m for _, m in learn.entries("resolved") if m.group(1) == same), None)
            if old is None:
                sys.exit(f"strange-loop: --same {same}: no such observation in {args.unit}")
            same = learn.reopened_as(same)
            if same is None:                 # a resolved lesson came back (O26): reopen it, carrying its count
                oid, n = learn.reopen(old, text)
                print(f"{args.unit} {oid} reopens resolved {old.group(1)} (×{n}) in {where}")
                return
        if not (same or args.new or learn.duplicate(args.kind, text)):
            near = learn.close(text)
            if near:
                print(f"strange-loop: not written; {args.unit} already has close observation(s):")
                for sc, m in near:
                    state = f"resolved → {m.group(6)[:40]}" if m.group(6) else "open"
                    print(f"  {m.group(1)} [{m.group(3)}]{' ×' + m.group(5) if m.group(5) else ''} ({state}, closeness {sc:.2f}) "
                          f"{m.group(4)[:140]}")
                sys.exit("Same lesson again: rerun with --same O<n> (adds ×N and today's date and detail to that line, "
                         "the evidence the loop acts on; on a resolved id it reopens the lesson as a new open line with "
                         "its count). A different lesson: rerun with --new.")
        oid, n = learn.add(args.kind, text, same, args.new)
        print(f"{args.unit} {oid}" + (f" seen again (×{n})" if n > 1 else " recorded") + f" in {where}")
        return
    INBOX.parent.mkdir(parents=True, exist_ok=True)
    with INBOX.open("a", encoding="utf-8") as f:
        f.write(f"- [{args.unit}] {TODAY} [{args.kind}] {text}\n")
    print(f"{args.unit}: no writable source found; queued in {INBOX} (run `loop.py absorb` where the genome is)")


def unit_report(genome: Path, name: str, d: Path) -> tuple[list[re.Match], list[re.Match], list[str]]:
    lp = d / "LEARNINGS.md"
    learn = Learnings(lp, name) if lp.exists() else None
    opened = [m for _, m in learn.entries("open")] if learn else []
    ripe = [m for m in opened if is_ripe(m)]
    notes = []
    if learn and (fixes := learn.fixes()):
        notes.append(f"fixes held {sum(1 for _, back in fixes if back is None)}/{len(fixes)}")
    skill = d / "SKILL.md"
    if skill.exists():
        raw = skill.read_bytes()
        n = len(raw.decode("utf-8").splitlines())
        notes.append(f"SKILL.md {n}/{SKILL_MAX_LINES} lines, {len(raw) / 1000:.1f}/{SKILL_MAX_BYTES / 1000:.1f} KB")
        if reason := frontmatter(skill).get("size-exception"):
            notes.append(f"size-exception: {reason}")
    return opened, ripe, notes


def cmd_status(args):
    g = need_genome(args)
    for name, d in units(g).items():
        if args.unit and name != args.unit:
            continue
        opened, ripe, notes = unit_report(g, name, d)
        flag = "RIPE" if ripe or len(opened) >= RIPE_OPEN else "ok"
        print(f"{name} [{flag}]: {len(opened)} open, {len(ripe)} ripe; " + "; ".join(notes))
        for m in opened if args.unit else ripe:
            print(f"   {m.group(1)} [{m.group(3)}]{' ×' + m.group(5) if m.group(5) else ''} {m.group(4)[:110]}")
        if args.unit and (d / "LEARNINGS.md").exists():
            for m, back in Learnings(d / "LEARNINGS.md", name).fixes():
                if back is not None:   # read their CHANGELOG entries (`show`) before trying the same remedy again
                    print(f"   did not hold: {m.group(1)} ({m.group(6)}) came back as {back.group(1)}: {m.group(4)[:80]}")
            wins = wins_by_section(Learnings(d / "LEARNINGS.md", name))
            if wins:
                print("   wins: " + ", ".join(f"{s} ({n})" for s, n in wins))
    if INBOX.exists() and INBOX.read_text(encoding="utf-8").strip():
        print(f"inbox: {len(INBOX.read_text(encoding='utf-8').splitlines())} line(s) in {INBOX}; run `absorb`")


def cmd_digest(args):
    try:
        g, why = find_genome(args.genome, prefer_cwd=False)
        cfg = CONFIG / "genome"
        if cfg.is_file() and why == str(cfg) and not (g / ".claude-plugin" / "marketplace.json").is_file():
            print(f"strange-loop: {cfg} points to {g}, which is not a clone of the genome; notes queue in {INBOX} until it does.")
        out = []
        if g and g.is_dir():
            for name, d in units(g).items():
                opened, ripe, notes = unit_report(g, name, d)
                if ripe or len(opened) >= RIPE_OPEN:
                    top = max(opened, key=lambda m: (m.group(3) in RIPE_KINDS, int(m.group(5) or 1)))
                    out.append(f"{name}: {len(opened)} open ({len(ripe)} ripe), e.g. {top.group(1)} {top.group(4)[:80]}")
        inbox = INBOX.read_text(encoding="utf-8").splitlines() if INBOX.exists() else []
        if inbox:
            out.append(f"{len(inbox)} observation(s) waiting in {INBOX}")
        if g and (g / ".git").exists():
            pending = [l for l in git(g, "status", "--porcelain").splitlines() if l.endswith("LEARNINGS.md")]
            if pending:
                out.append(f"{len(pending)} LEARNINGS file(s) with observations not yet committed; `loop.py sync` shares them")
        if out:
            print("strange-loop: skills with lessons waiting for a reflection pass (the strange-loop skill, when the user "
                  "has time; do not interrupt the current task for it):")
            for line in out[:4]:
                print(f"- {line}")
    except Exception:  # a hook must never break a session
        pass


def changelog_versions(p: Path) -> list[str]:
    return [m.group(1) for l in p.read_text(encoding="utf-8").splitlines() if (m := CHANGE_HEAD.match(l))] if p.exists() else []


def is_bookkeeping(path: str) -> bool:
    """Files that record or test a unit without changing what its users get: no version bump needed."""
    return Path(path).name in ("LEARNINGS.md", "CHANGELOG.md") or "/evals/" in f"/{path}"


def git(genome: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(genome), *a], capture_output=True, text=True).stdout


def python_floor_warnings(g: Path, d: Path) -> list[str]:
    """O23: a unit's Python files must parse at the owner's floor (PY_FLOOR), and at the floor its SKILL.md states,
    if lower. ast's feature_version catches version-gated syntax (type parameters, t-strings, bare except tuples),
    not PEP 701 f-string quoting."""
    import ast
    import warnings as _w
    stated = PY_STATED.search((d / "SKILL.md").read_text(encoding="utf-8")) if (d / "SKILL.md").exists() else None
    floors = [PY_FLOOR] + ([(3, int(stated.group(2)))] if stated and (3, int(stated.group(2))) < PY_FLOOR else [])
    out = []
    for f in sorted(d.rglob("*.py")):
        if "__pycache__" in f.parts:
            continue
        try:
            src = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for fv in floors:
            try:
                with _w.catch_warnings():
                    _w.simplefilter("ignore")
                    ast.parse(src, filename=str(f), feature_version=fv)
            except SyntaxError as e:
                rel = f.relative_to(g)
                if fv == PY_FLOOR:
                    out.append(f"{rel}: syntax newer than Python {fv[0]}.{fv[1]}, the owner's floor ({e.msg}, line {e.lineno})")
                else:
                    out.append(f"{d.relative_to(g)}/SKILL.md: states Python {fv[0]}.{fv[1]}+ but {rel} needs newer syntax "
                               f"({e.msg}, line {e.lineno}); correct the stated version")
                break
    return out


def _removed_lines(g: Path, commit: str | tuple[str, ...], path: str) -> list[str]:
    """Lines a commit removed from `path` and did not add back (moves and no-newline-at-end churn cancel out).
    `commit` may instead be the `git diff` arguments of an uncommitted change set, e.g. ("--cached",) or ("HEAD",)."""
    from collections import Counter
    cmd = ("diff", *commit) if isinstance(commit, tuple) else ("show", "--format=", commit)
    diff = git(g, *cmd, "-U0", "--no-color", "--", path).splitlines()
    removed = Counter(l[1:].rstrip() for l in diff if l.startswith("-") and not l.startswith("---"))
    added = Counter(l[1:].rstrip() for l in diff if l.startswith("+") and not l.startswith("+++"))
    return [l for l in (removed - added).elements() if l.strip()]


ASSERTION = re.compile(r"\bassert\b|\b(?:assert\w*|check|expect|fail\w*)\s*\(")


def history_errors(g: Path, base: str) -> tuple[list[str], list[str]]:
    """Audit D15, per commit since `base`: an existing eval case or check edited in the same commit as the unit's
    code or SKILL.md (section 5, graders and graded); and, over the range, LEARNINGS ids or CHANGELOG versions that
    disappeared (kernel rule 3, history is append-only). Adding cases, and filling `loop.py new` placeholders, is fine.
    Edited lines of judged cases or assertion lines are errors; other edited lines of eval code (docstrings, runner
    plumbing, fixture text) are warnings, since they rarely change what is graded. Returns (errors, warnings)."""
    errs, warns = [], []

    def audit(label: str, files: list[str], rev, out_errs: list[str], hint: str, together: str = "in the same commit as",
              skip: set[str] = frozenset()) -> set[str]:
        """One change set (a commit, or the uncommitted changes): eval files edited together with the unit's code."""
        by_plugin: dict[str, list[str]] = {}
        for f in dict.fromkeys(files):
            if f.startswith("plugins/"):
                by_plugin.setdefault(f.split("/")[1], []).append(f)
        hit = set()
        for plugin, fs in by_plugin.items():
            evals = [f for f in fs if "/evals/" in f"/{f}" and f not in skip]
            code = [f for f in fs if not is_bookkeeping(f) and "/.claude-plugin/" not in f"/{f}"]
            if not (evals and code):
                continue
            for f in evals:
                edited = [l for l in _removed_lines(g, rev, f) if "TODO(new)" not in l]
                graded = edited if f.endswith(".md") else [l for l in edited if ASSERTION.search(l)]
                if edited:
                    hit.add(f)
                    (out_errs if graded else warns).append(
                        f"{label}: changes {len(graded or edited)} existing {'graded ' if graded else ''}line(s) of {f} "
                        f"{together} {plugin}'s code or SKILL.md ({code[0]}); {hint} (strange-loop section 5)")
        return hit

    for c in git(g, "rev-list", "--no-merges", "--reverse", f"{base}..HEAD").split():
        audit(f"commit {c[:9]}", git(g, "diff-tree", "--no-commit-id", "-r", "--name-only", c).splitlines(), c, errs,
              "edit cases and checks in a commit of their own")
    # O33: the rule binds commits, but check runs before committing too: the staged index is the next commit (an error
    # now, not after the commit is made), and the whole uncommitted tree would be if committed at once (a warning,
    # since it may still be split into two commits).
    names = ("--name-only", "--no-renames")
    staged = audit("staged changes (the next commit)", git(g, "diff", "--cached", *names).splitlines(), ("--cached",),
                   errs, "unstage one of them and commit the case or check edit on its own")
    audit("uncommitted changes (staged, unstaged, untracked)", git(g, "diff", "HEAD", *names).splitlines()
          + git(g, "ls-files", "--others", "--exclude-standard").splitlines(), ("HEAD",), warns,
          "commit the case or check edit on its own, or check --base fails after the commit",
          together="alongside uncommitted changes to", skip=staged)
    for f in git(g, "ls-tree", "-r", "--name-only", base, "--", "plugins").splitlines():
        name = Path(f).name
        if name not in ("LEARNINGS.md", "CHANGELOG.md"):
            continue
        old = git(g, "show", f"{base}:{f}")
        now = (g / f).read_text(encoding="utf-8") if (g / f).is_file() else ""
        pat = r"^- (O\d+) " if name == "LEARNINGS.md" else r"^## (\d+\.\d+\.\d+)\b"
        gone = sorted(set(re.findall(pat, old, re.M)) - set(re.findall(pat, now, re.M)))
        if gone:
            what = "observation(s)" if name == "LEARNINGS.md" else "version entr(ies)"
            errs.append(f"{f}: {what} {', '.join(gone)} deleted since {base}; history is append-only "
                        "(resolve observations instead, never rewrite CHANGELOG entries; kernel rule 3)")
    return errs, warns


def cmd_check(args):
    g = need_genome(args)
    errors, warnings = [], []
    mk = g / ".claude-plugin" / "marketplace.json"
    listed = {}
    try:
        for p in read_json(mk).get("plugins", []):
            listed[p.get("name")] = p
            if p.get("category") not in CATEGORIES:
                errors.append(f"marketplace: {p.get('name')}: category must be one of {', '.join(CATEGORIES)} (D8)")
            src = (g / p.get("source", "")).resolve()
            if not (src / ".claude-plugin" / "plugin.json").is_file():
                errors.append(f"marketplace: {p.get('name')}: source {p.get('source')} has no .claude-plugin/plugin.json")
    except (OSError, ValueError) as e:
        errors.append(f"marketplace.json: {e}")
    for plug in plugin_dirs(g):
        rel = plug.relative_to(g)
        try:
            meta = read_json(plug / ".claude-plugin" / "plugin.json")
        except ValueError as e:
            errors.append(f"{rel}/plugin.json: {e}")
            continue
        if meta.get("name") != plug.name:
            errors.append(f"{rel}: plugin.json name {meta.get('name')!r} differs from its folder")
        if not SEMVER.match(str(meta.get("version", ""))):
            errors.append(f"{rel}: plugin.json needs a version X.Y.Z")
        if not meta.get("description"):
            errors.append(f"{rel}: plugin.json has no description")
        if plug.name not in listed:
            errors.append(f"{rel}: not listed in .claude-plugin/marketplace.json")
        if args.base and SEMVER.match(str(meta.get("version", ""))):
            changed = [f for f in git(g, "diff", "--name-only", f"{args.base}...HEAD", "--", str(rel)).split()
                       if not is_bookkeeping(f)]
            old = git(g, "show", f"{args.base}:{rel}/.claude-plugin/plugin.json")
            old_v = json.loads(old).get("version") if old.strip() else None
            if changed and old_v == meta["version"]:
                errors.append(f"{rel}: changed since {args.base} ({len(changed)} file(s)) but still version {old_v}; "
                              "run `loop.py bump` (LEARNINGS, CHANGELOG and evals alone need no bump)")
    for name, d in units(g).items():
        rel = d.relative_to(g)
        skill = d / "SKILL.md"
        if skill.exists():
            fm = frontmatter(skill)
            if fm.get("name") != d.name:
                errors.append(f"{rel}/SKILL.md: frontmatter name {fm.get('name')!r} must equal the folder name")
            if not NAME_RE.match(fm.get("name", "")) or len(fm.get("name", "")) > 64:
                errors.append(f"{rel}/SKILL.md: name must be lowercase words joined by hyphens, at most 64 characters")
            desc = fm.get("description", "")
            if not desc or len(desc) > DESCRIPTION_MAX:
                errors.append(f"{rel}/SKILL.md: description must be 1-{DESCRIPTION_MAX} characters (has {len(desc)})")
            elif not USE_WHEN.search(desc):
                warnings.append(f"{rel}/SKILL.md: the description has no 'Use when ...' clause; say when to use the skill "
                                "(section 6), and add should-fire/should-not-fire trigger cases")
            n = len(skill.read_text(encoding="utf-8").splitlines())
            nbytes = skill.stat().st_size
            if not fm.get("size-exception"):   # a stated reason (front matter) excuses the size; `status` shows it
                if n > SKILL_MAX_LINES:
                    warnings.append(f"{rel}/SKILL.md: {n} lines (> {SKILL_MAX_LINES}); move detail into referenced files")
                if nbytes > SKILL_MAX_BYTES:
                    warnings.append(f"{rel}/SKILL.md: {nbytes} bytes (> {SKILL_MAX_BYTES}); move detail into referenced files")
            body = skill.read_text(encoding="utf-8")
            if "## Learning loop" not in body:
                warnings.append(f"{rel}/SKILL.md: no '## Learning loop' section, so users of the skill won't record lessons")
            elif NOTE_CMD not in body:
                warnings.append(f"{rel}/SKILL.md: the Learning loop section lacks the note command (template: `loop.py new`, "
                                "strange-loop section 8); without it notes land in installed copies and are lost")
            elif learning_footer(body) != LOOP_SECTION.format(cmd=NOTE_CMD, name=d.name).strip():
                warnings.append(f"{rel}/SKILL.md: the Learning loop footer differs from the template "
                                "(references/learning-loop-template.md); skill-specific hints go under '### Observations'")
        warnings += python_floor_warnings(g, d)
        for f in [d / "SKILL.md", d / "evals" / "cases.md"]:
            if f.exists() and "TODO(new):" in f.read_text(encoding="utf-8"):   # the placeholders, not prose about them
                warnings.append(f"{f.relative_to(g)}: still has TODO(new) placeholders from `loop.py new`")
        lp, cp = d / "LEARNINGS.md", d / "CHANGELOG.md"
        if not lp.exists():
            errors.append(f"{rel}: no LEARNINGS.md (create it with `loop.py note` or the template in the skill)")
        else:
            L = Learnings(lp, name)
            errors += [f"{rel}/LEARNINGS.md: malformed observation: {b[:90]}" for b in L.bad_lines()]
            ids = [m.group(1) for t in ("open", "resolved") for _, m in L.entries(t)]
            dup = {i for i in ids if ids.count(i) > 1}
            if dup:
                errors.append(f"{rel}/LEARNINGS.md: duplicate ids {', '.join(sorted(dup))}")
            both = sorted({m.group(1) for _, m in L.entries("open")} & {m.group(1) for _, m in L.entries("resolved")})
            if both:
                errors.append(f"{rel}/LEARNINGS.md: {', '.join(both)} is both open and resolved (a merge kept both): "
                              "remove the open line, or run `loop.py sync`")
            vers = set(changelog_versions(cp))
            for _, m in L.entries("resolved"):
                if not m.group(6):
                    errors.append(f"{rel}/LEARNINGS.md: resolved {m.group(1)} has no '→ <version>'")
                elif SEMVER.match(m.group(6)):
                    if m.group(6) not in vers:
                        errors.append(f"{rel}/LEARNINGS.md: {m.group(1)} resolved in {m.group(6)}, which CHANGELOG.md lacks")
                elif not re.match(r"^(rejected|moved): \S", m.group(6)):
                    errors.append(f"{rel}/LEARNINGS.md: {m.group(1)} must end '→ <version>', '→ rejected: <reason>' "
                                  "or '→ moved: <where>'")
            opened = L.entries("open")
            stale = [m.group(1) for _, m in opened if (_dt.date.today() - _dt.date.fromisoformat(m.group(2))).days > STALE_DAYS]
            if stale:
                warnings.append(f"{rel}: open observations older than {STALE_DAYS} days ({', '.join(stale)}): confirm or reject them")
            if len(opened) > 3 * RIPE_OPEN:
                warnings.append(f"{rel}: {len(opened)} open observations; a reflection pass is overdue")
        plug = plugin_of(d)
        if not cp.exists():
            errors.append(f"{rel}: no CHANGELOG.md")
        elif plug:
            v = read_json(plug / ".claude-plugin" / "plugin.json").get("version")
            top = (changelog_versions(cp) or [None])[0]
            if top != v:
                errors.append(f"{rel}/CHANGELOG.md: newest entry {top} but plugin.json says {v}")
    if args.base:
        h_err, h_warn = history_errors(g, args.base)
        errors += h_err
        warnings += h_warn
    for e in errors:
        print(f"error: {e}")
    for w in warnings:
        print(f"warning: {w}")
    print(f"strange-loop check: {len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1 if errors else 0)


def cmd_eval(args):
    g = need_genome(args)
    if args.units or args.all or args.changed or args.skip or args.jobs != 1:
        return eval_many(g, args)
    d = need_unit(g, args.unit)
    ev = d / "evals"
    cases = ev / "cases.md"
    if cases.exists():
        heads = [l[3:].strip() for l in cases.read_text(encoding="utf-8").splitlines() if l.startswith("## ")]
        print(f"{args.unit}: {len(heads)} judged case(s) in {cases.relative_to(g)}:")
        for h in heads:
            print(f"   {h}")
    runner = ev / "run.py"
    if runner.exists():
        print(f"running {runner.relative_to(g)}")
        sys.exit(subprocess.run([sys.executable, str(runner)], cwd=str(d)).returncode)
    if not cases.exists():
        sys.exit(f"{args.unit}: no evals/ yet; write at least one case before changing the skill's behaviour")


def changed_units(g: Path, base: str | None) -> tuple[dict[str, str], str]:
    """Unit -> first changed file, for units with files changed between the merge base with `base` and the working
    tree (committed, uncommitted, untracked). A file outside every unit folder but inside a plugin counts for each
    unit of that plugin."""
    def rev(r):
        return subprocess.run(["git", "-C", str(g), "rev-parse", "--verify", "-q", r + "^{commit}"], capture_output=True, text=True).returncode == 0
    ref = next((r for r in ([base] if base else ["origin/main", "main"]) if rev(r)), None)
    if ref is None:
        sys.exit(f"strange-loop: no base commit {base or 'origin/main or main'} to compare with (use --base REF)")
    mb = git(g, "merge-base", ref, "HEAD").strip() or ref
    top = Path(git(g, "rev-parse", "--show-toplevel").strip()).resolve()
    files = git(g, "diff", "--name-only", "--no-renames", mb).splitlines() + git(g, "ls-files", "--others", "--exclude-standard").splitlines()
    us = {n: d.resolve() for n, d in units(g).items()}
    out: dict[str, str] = {}
    for f in files:
        path = (top / f).resolve()
        hits = [(n, d) for n, d in us.items() if d == path or d in path.parents]
        # a skill folder inside a plugin root that is itself a unit: the deepest folder owns the file
        hits = [h for h in hits if not any(o[1] != h[1] and h[1] in o[1].parents for o in hits)]
        if not hits:
            plug = plugin_of(path.parent)
            hits = [(n, d) for n, d in us.items() if plug and (d == plug or plug in d.parents)]
        for n, _ in hits:
            out.setdefault(n, f)
    return out, ref


def eval_many(g: Path, args):
    """Several units, optionally in parallel: each runs as `loop.py eval UNIT` in a subprocess, its output is printed
    as one block when it finishes, then a summary table. Exit 1 if any unit failed, else 0 (not-run units, exit 2,
    are listed and never count as passes)."""
    import concurrent.futures as cf
    import time
    known = units(g)
    for n in args.units:
        need_unit(g, n)
    names = list(dict.fromkeys(args.units))
    if args.all:
        names += [n for n in known if n not in names]
    if args.changed:
        ch, ref = changed_units(g, args.base)
        if not ch:
            print(f"eval --changed: no unit has files changed since {ref}; nothing to run")
        for n, f in ch.items():
            print(f"changed: {n} ({f})")
        names += [n for n in known if n in ch and n not in names]
    skip = {s.strip() for a in (args.skip or []) for s in a.split(",") if s.strip()}
    for s_ in sorted(skip - set(known)):
        sys.exit(f"strange-loop: --skip names unknown unit {s_!r}; known: {', '.join(known)}")
    names = [n for n in names if n not in skip]
    if not names:
        if not args.changed:
            print("eval: no units to run")
        return
    jobs = max(1, args.jobs)
    script = str(Path(__file__).resolve())
    t0 = time.monotonic()

    def one(n):
        t = time.monotonic()
        r = subprocess.run([sys.executable, script, "--genome", str(g), "eval", n], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUNBUFFERED": "1"})
        return n, r.returncode, r.stdout + r.stderr, time.monotonic() - t

    results = {}
    with cf.ThreadPoolExecutor(max_workers=jobs) as ex:
        for fut in cf.as_completed([ex.submit(one, n) for n in names]):
            n, rc, text, secs = fut.result()
            results[n] = (rc, secs)
            print(f"===== eval {n} (exit {rc}, {secs:.0f}s) =====")
            print(text.rstrip())
            sys.stdout.flush()
    label = {0: "pass", 2: "not run (exit 2)"}
    print("\neval summary")
    w = max(len(n) for n in names)
    for n in names:
        rc, secs = results[n]
        print(f"  {n:<{w}}  {label.get(rc, f'FAIL (exit {rc})'):<18} {secs:5.1f}s")
    wall = time.monotonic() - t0
    failed = [n for n in names if results[n][0] not in (0, 2)]
    notrun = [n for n in names if results[n][0] == 2]
    print(f"  total wall-clock {wall:.1f}s, -j {jobs}")
    if notrun:
        print(f"not run: {' '.join(notrun)}")
    if failed:
        print(f"FAILED: {' '.join(failed)}")
        sys.exit(1)


def changelog_citing(log: list[str], oid: str) -> list[tuple[str | None, str]]:
    """(version, line) for each CHANGELOG line that cites `oid`."""
    out, version = [], None
    for line in log:
        if (h := CHANGE_HEAD.match(line)):
            version = h.group(1)
        elif re.search(rf"\b{oid}\b", line):
            out.append((version, line))
    return out


def cmd_show(args):
    """Look observations up by id (O26): the line, open or resolved, the CHANGELOG entries citing it, the line that
    reopened it, and back along `reopens` the earlier fixes that did not hold with their CHANGELOG entries (O27)."""
    g = need_genome(args)
    d = need_unit(g, args.unit)
    learn = Learnings(d / "LEARNINGS.md", args.unit)
    log = (d / "CHANGELOG.md").read_text(encoding="utf-8").splitlines() if (d / "CHANGELOG.md").exists() else []
    by_id = {m.group(1): (t, m) for t in ("open", "resolved") for _, m in learn.entries(t)}
    missing = []
    for oid in args.ids:
        if oid not in by_id:
            missing.append(oid)
            continue
        t, m = by_id[oid]
        print(f"{oid} [{t}] {m.string}")
        for version, line in changelog_citing(log, oid):
            print(f"   CHANGELOG {version}: {line[:300]}")
        back = learn.came_back(oid)
        if back:
            print(f"   came back as {back.group(1)} ({by_id[back.group(1)][0]})")
        seen, cur = {oid}, m
        while (r := re.search(r"\breopens (O\d+)\b", cur.group(4))) and r.group(1) in by_id and r.group(1) not in seen:
            prev = by_id[r.group(1)][1]
            seen.add(prev.group(1))
            print(f"   reopens {prev.group(1)}, whose fix in {prev.group(6) or '?'} did not hold")
            for version, line in changelog_citing(log, prev.group(1)):
                print(f"      CHANGELOG {version}: {line[:300]}")
            cur = prev
    if missing:
        sys.exit(f"strange-loop: no observation {', '.join(missing)} in {args.unit} ({(d / 'LEARNINGS.md').resolve()})")


def transcript_roots(extra: list[str] | None, home: Path | None = None) -> list[Path]:
    """Claude Code keeps each account's transcripts in <config dir>/projects: $CLAUDE_CONFIG_DIR, ~/.claude and
    every ~/.claude-*; `--transcripts` replaces them (an archive of older transcripts, another machine's copy)."""
    if extra:
        cands = [Path(e).expanduser() for e in extra]
    else:
        env = os.environ.get("CLAUDE_CONFIG_DIR") if home is None else None   # another home: its folders only
        cands = [Path(env).expanduser() / "projects"] if env else []
        home = home or Path.home()
        cands += [home / ".claude" / "projects"] + sorted(home.glob(".claude-*/projects"))
    out, seen = [], set()
    for c in cands:
        if c.is_dir() and (r := c.resolve()) not in seen:
            seen.add(r)
            out.append(c)
    return out


def unit_parts(d: Path) -> tuple[list[str], dict[str, set[str]]]:
    """A unit's files an agent opens on demand (references/, templates/) and its scripts with their subcommands
    (argparse subparser names and the keys of a `COMMANDS = {...}` table)."""
    files = sorted(p.relative_to(d).as_posix() for sub in ("references", "templates") if (d / sub).is_dir()
                   for p in (d / sub).rglob("*") if p.is_file())
    scripts = {}
    for py in sorted((d / "scripts").glob("*.py")) if (d / "scripts").is_dir() else []:
        text = py.read_text(encoding="utf-8", errors="replace")
        subs = set(re.findall(r"add_parser\(\s*[\"']([\w-]+)[\"']", text))
        if (t := re.search(r"^COMMANDS\s*=\s*\{(.*?)\}", text, re.S | re.M)):
            subs |= set(re.findall(r"[\"']([\w-]+)[\"']\s*:", t.group(1)))
        scripts[py.name] = subs
    return files, scripts


def claude_code_events(f: Path):
    """(session, timestamp, kind, value) from one Claude Code transcript: kind is load (a skill name), path (text that
    may name a skill file) or cmd (a shell command). Only the agent's tool calls and the person's slash commands."""
    sess = f.parent.parent.name if f.parent.name == "subagents" else f.stem
    with open(f, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"tool_use"' not in line and "<command-name>" not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            ts = str(rec.get("timestamp") or "")
            if rec.get("cwd"):
                yield sess, ts, "cwd", str(rec["cwd"])
            content = (rec.get("message") or {}).get("content")
            if isinstance(content, str):
                for name in re.findall(r"<command-name>/?([^<\s]+)</command-name>", content):
                    yield sess, ts, "load", name
                continue
            for b in content if isinstance(content, list) else []:
                if not isinstance(b, dict) or b.get("type") != "tool_use":
                    continue
                inp = b.get("input") or {}
                if b.get("name") == "Skill":
                    yield sess, ts, "load", str(inp.get("skill", ""))
                elif b.get("name") == "Bash":
                    yield sess, ts, "cmd", str(inp.get("command", ""))
                else:
                    yield sess, ts, "path", " ".join(str(inp.get(k, "")) for k in ("file_path", "path", "pattern"))


def _jsonl(f: Path):
    """Lines of a JSONL log, a zstd-compressed one (`.zst`: Codex compresses old sessions) included, as dicts."""
    if f.suffix == ".zst":
        try:
            from compression import zstd   # Python 3.14
            text = zstd.decompress(f.read_bytes()).decode("utf-8", "replace")
        except ImportError:
            p = subprocess.run(["zstd", "-dc", str(f)], capture_output=True)   # OSError when zstd is missing
            text = p.stdout.decode("utf-8", "replace")
        lines = text.splitlines()
    else:
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            yield rec


def codex_events(f: Path):
    """Codex CLI rollouts (~/.codex/sessions/**/rollout-*.jsonl[.zst]): shell commands sit in the JavaScript of
    `custom_tool_call` "exec" records as `tools.exec_command({cmd: "..."})`; a skill load is a read of its SKILL.md."""
    sess = f.name.split(".")[0]
    for rec in _jsonl(f):
        p = rec.get("payload") or {}
        if rec.get("type") == "session_meta":
            sess = str(p.get("id") or p.get("session_id") or sess)
            if p.get("cwd"):
                yield sess, str(rec.get("timestamp", "")), "cwd", str(p["cwd"])
        elif rec.get("type") == "response_item" and p.get("type") == "custom_tool_call" and p.get("name") == "exec":
            for lit in re.findall(r"exec_command\(\{\s*\"?cmd\"?\s*:\s*(\"(?:\\.|[^\"\\])*\")", str(p.get("input", ""))):
                try:
                    yield sess, str(rec.get("timestamp", "")), "cmd", json.loads(lit)
                except ValueError:
                    pass


def copilot_events(f: Path):
    """GitHub Copilot CLI (~/.copilot/session-state/<id>/events.jsonl): `skill.invoked` and `tool.execution_start`
    (bash command, view/grep path, skill name); results and messages are skipped."""
    sess = f.parent.name
    for rec in _jsonl(f):
        d, ts = rec.get("data") or {}, str(rec.get("timestamp", ""))
        if rec.get("type") == "session.start" and (d.get("context") or {}).get("cwd"):
            yield sess, ts, "cwd", str(d["context"]["cwd"])
        if rec.get("type") == "skill.invoked":
            yield sess, ts, "load", str(d.get("name", ""))
        elif rec.get("type") == "tool.execution_start":
            a = d.get("arguments") if isinstance(d.get("arguments"), dict) else {}
            tool = d.get("toolName")
            if tool == "skill":
                yield sess, ts, "load", str(a.get("skill", ""))
            elif tool == "bash":
                yield sess, ts, "cmd", str(a.get("command", ""))
            else:
                yield sess, ts, "path", " ".join(str(a.get(k, "")) for k in ("path", "paths", "pattern"))


def kiro_events(f: Path):
    """Kiro CLI (~/.kiro/sessions/<hash>/sess_<id>/messages.jsonl): `tool_call` records only; `disclose_context`
    loads a skill (when it completed), execute_bash/control_bash_process run commands, read_* name paths."""
    sess = f.parent.name
    try:
        for w in json.loads((f.parent / "session.json").read_text(encoding="utf-8")).get("workspacePaths") or []:
            yield sess, "", "cwd", str(w)
    except (OSError, ValueError, AttributeError):
        pass
    for rec in _jsonl(f):
        p, ts = rec.get("payload") or {}, str(rec.get("timestamp", ""))
        if p.get("type") != "tool_call":
            continue
        a = p.get("args") if isinstance(p.get("args"), dict) else {}
        tool = p.get("toolName")
        if tool == "disclose_context" and p.get("status") in ("completed", None):
            yield sess, ts, "load", str(a.get("name", ""))
        elif tool in ("execute_bash", "control_bash_process"):
            yield sess, ts, "cmd", str(a.get("command", ""))
        else:
            paths = [str(a.get("path", ""))] + [str(x.get("path", "")) for x in a.get("files") or [] if isinstance(x, dict)]
            yield sess, ts, "path", " ".join(paths)


def _pb_fields(buf: bytes) -> dict[int, list]:
    """Protobuf wire format, one level: field number -> values (ints for varints, bytes for length-delimited)."""
    out: dict[int, list] = {}
    i, n = 0, len(buf)

    def varint():
        nonlocal i
        shift = val = 0
        while True:
            b = buf[i]
            i += 1
            val |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                return val
    while i < n:
        key = varint()
        num, wt = key >> 3, key & 7
        if wt == 0:
            v = varint()
        elif wt == 2:
            ln = varint()
            v, i = buf[i:i + ln], i + ln
        elif wt == 1:
            v, i = buf[i:i + 8], i + 8
        elif wt == 5:
            v, i = buf[i:i + 4], i + 4
        else:
            break
        out.setdefault(num, []).append(v)
    return out


def agy_events(f: Path):
    """Antigravity CLI (~/.gemini/antigravity-cli/conversations/<id>.db): SQLite `steps` rows of step_type 132 are
    tool calls, the protobuf payload's field 5.4 = {2: tool name, 3: arguments as JSON}, 5.1.1 = epoch seconds.
    read_file names a path (a SKILL.md read is the skill load); run_command a command. Other step types are skipped
    (type 15 repeats the planned call)."""
    import sqlite3
    db = sqlite3.connect(f"file:{f.resolve()}?mode=ro", uri=True)
    try:
        rows = db.execute("select step_payload from steps where step_type = 132 order by idx").fetchall()
    finally:
        db.close()
    for (blob,) in rows:
        try:
            meta = _pb_fields(_pb_fields(blob)[5][0])
            call = _pb_fields(meta[4][0])
            secs = _pb_fields(meta[1][0])[1][0] if 1 in meta else 0
            ts = _dt.datetime.fromtimestamp(secs, _dt.timezone.utc).isoformat() if secs else ""
            tool = call[2][0].decode("utf-8", "replace")
            args = json.loads(call[3][0].decode("utf-8", "replace")) if 3 in call else {}
        except (KeyError, IndexError, ValueError, TypeError):
            continue
        if tool == "run_command":
            yield f.stem, ts, "cmd", str(args.get("CommandLine", ""))
        else:
            yield f.stem, ts, "path", str(args.get("Path", "")) if isinstance(args, dict) else ""


# Each harness: (name, the folders it keeps sessions in under a home folder, file glob, extractor of events).
HARNESS_LOGS = [
    ("claude-code", lambda home: [], "*.jsonl", claude_code_events),
    ("codex", lambda home: [home / ".codex/sessions", home / ".codex/archived_sessions"], "*.jsonl*", codex_events),
    ("copilot", lambda home: [home / ".copilot/session-state"], "events.jsonl", copilot_events),
    ("kiro", lambda home: [home / ".kiro/sessions"], "messages.jsonl", kiro_events),
    ("agy", lambda home: [home / ".gemini/antigravity-cli/conversations"], "*.db", agy_events),
]

PATH_RE = re.compile(r"/skills/([\w.-]+)/((?:references|templates)/[^\s\"'`;|&)<>]+|SKILL\.md)")
RUN_RE = re.compile(r"\bpython[\d.]*\s+(?:-\S+\s+)*[\"']?\S*?([\w-]+\.py)\b[\"']?((?:[ \t]+[^\s;&|]+){0,6})")
ASSIGN_RE = re.compile(r"(?:^|[;&|\n]\s*|\bexport\s+)([A-Za-z_]\w*)=(\"[^\"]*\"|'[^']*'|[^\s;&|]+)")


def in_genome(path: str, genome: Path | None, _cache: dict = {}) -> bool:
    """A working folder inside the genome or one of its worktrees (a marketplace with plugins/ above it, or a path that
    names the genome's folder): work on the skills, not use of them."""
    if path not in _cache:
        p, hit = Path(path), False
        for q in [p, *p.parents]:
            if (q / ".claude-plugin" / "marketplace.json").is_file() and (q / "plugins").is_dir():
                hit = True
                break
        _cache[path] = hit or bool(genome and genome.name in Path(path).parts)
    return _cache[path]


def session_records(harness: str, key: str, events, scripts: dict[str, set[str]], genome: Path | None = None) -> list[dict]:
    """One record per (file, day): loads, skill files read and script subcommands run. Shell variables carry across
    the session's commands (`L=.../loop.py` in one call, `python3 $L status` in the next)."""
    recs: dict[str, dict] = {}
    env: dict[str, str] = {}

    def rec(sess, ts):
        day = ts[:10] or "0000-00-00"
        return recs.setdefault(day, {"h": harness, "f": key, "s": sess, "d": day, "loads": [], "reads": {}, "runs": {}})

    in_g = False
    for sess, ts, kind, val in events:
        if kind == "cwd":
            in_g = in_g or in_genome(val, genome)
            continue
        r = rec(sess, ts)
        if kind == "load":
            name = val.split(":")[-1].strip("/")
            if name and name not in r["loads"]:
                r["loads"].append(name)
            continue
        if kind == "cmd":
            val = re.sub(r"\$\{?([A-Za-z_]\w*)\}?", lambda m: env.get(m.group(1), m.group(0)), val)
            for var, v in ASSIGN_RE.findall(val):
                env[var] = v.strip("\"'")
            for py, rest in RUN_RE.findall(val):
                if py in scripts:
                    sub = next((t.strip("\"'") for t in rest.split() if t.strip("\"'") in scripts[py]), "")
                    k = f"{py} {sub}".strip()
                    r["runs"][k] = r["runs"].get(k, 0) + 1
        for unit, rel in PATH_RE.findall(val):
            if rel == "SKILL.md":
                if unit not in r["loads"]:
                    r["loads"].append(unit)
            else:
                r["reads"][f"{unit}/{rel}"] = r["reads"].get(f"{unit}/{rel}", 0) + 1
    out = [r for r in recs.values() if r["loads"] or r["reads"] or r["runs"]]
    for r in out:
        r["g"] = in_g
    return out


USAGE_FORMAT = 2   # bump when session_records changes what a record holds


def usage_records(roots_cc: list[Path], home: Path | None, scripts: dict[str, set[str]],
                  genome: Path | None = None) -> tuple[list[dict], int]:
    """Records from every harness's logs, merged into the machine's usage ledger (CONFIG/usage.jsonl), so counts outlive
    the logs (Claude Code deletes transcripts after cleanupPeriodDays, 30 by default). Only files changed since the last
    scan are read again; their records replace the old ones."""
    ledger, state_p = CONFIG / "usage.jsonl", CONFIG / "usage-scan.json"
    try:
        state = json.loads(state_p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    old = []
    if state.get("_format") != USAGE_FORMAT:   # records written by an older loop.py: read every log again
        state = {"_format": USAGE_FORMAT}
        old = None
    if old is not None and ledger.exists():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            try:
                old.append(json.loads(line))
            except ValueError:
                pass
    fresh, rescanned, n = [], set(), 0
    for harness, roots, pattern, extract in HARNESS_LOGS:
        for root in (roots_cc if harness == "claude-code" else roots(home) if home else []):
            for f in sorted(root.rglob(pattern)) if root.is_dir() else ([root] if root.is_file() else []):
                n += 1
                key = f"{harness}:{f.resolve()}"
                m = f.stat().st_mtime
                if state.get(key) == m:
                    continue
                try:
                    fresh += session_records(harness, key, extract(f), scripts, genome)
                except Exception:                      # one unreadable log never stops the report
                    continue
                state[key] = m
                rescanned.add(key)
    records = [r for r in old or [] if r.get("f") not in rescanned] + fresh
    try:
        CONFIG.mkdir(parents=True, exist_ok=True)
        ledger.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in records), encoding="utf-8")
        state_p.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass
    return records, n


def cmd_usage(args):
    """What of each skill was used (O28): sessions that loaded it (Skill tool, slash command or a read of its SKILL.md),
    its references/templates read, its scripts' subcommands run (by script name, so a project's tools/docmap.py counts
    for project-foundations), and what was never used since the date. Counts come from the usage ledger, refreshed
    from every harness's local logs first."""
    g = need_genome(args)
    since = args.since or (_dt.date.today() - _dt.timedelta(days=args.days)).isoformat()
    us = {n: d for n, d in units(g).items() if not args.unit or n == args.unit}
    if args.unit and not us:
        need_unit(g, args.unit)
    parts = {n: unit_parts(d) for n, d in units(g).items()}
    scripts = {py: subs for _, sc in parts.values() for py, subs in sc.items()}
    script_unit = {py: n for n, (_, sc) in parts.items() for py in sc}
    # --transcripts alone reads only those folders; --home reads every harness's logs under another home folder
    home = Path(args.home).expanduser() if args.home else (None if args.transcripts else Path.home())
    records, n_files = usage_records(transcript_roots(args.transcripts, home), home, scripts, g)
    records = [r for r in records if r["d"] >= since]
    in_g = [r for r in records if r.get("g")]
    if not args.all:
        records = [r for r in records if not r.get("g")]
    loads: dict[str, set] = {n: set() for n in us}
    last: dict[str, str] = {}
    reads: dict[tuple[str, str], int] = {}
    runs: dict[tuple[str, str], int] = {}
    harnesses: dict[str, set] = {n: set() for n in us}
    for r in records:
        for name in r["loads"]:
            if name in loads:
                loads[name].add((r["h"], r["s"]))
                harnesses[name].add(r["h"])
                last[name] = max(last.get(name, ""), r["d"])
        for k, c in r["reads"].items():
            unit, rel = k.split("/", 1)
            reads[unit, rel] = reads.get((unit, rel), 0) + c
        for k, c in r["runs"].items():
            u = script_unit.get(k.split(" ")[0])
            if u:
                runs[u, k] = runs.get((u, k), 0) + c
    names = [h for h, *_ in HARNESS_LOGS] if home else ["claude-code"]
    print(f"usage since {since}: {len(records)} session-days from the ledger and {n_files} local log files "
          f"({', '.join(names)}); not counted: claude.ai chats, other machines (run usage there), and the parts of a "
          "SKILL.md (it loads whole)"
          + (f"; {len(in_g)} session-day{'' if len(in_g) == 1 else 's'} working in the genome itself "
             + ("counted (--all)" if args.all else "left out (--all counts them)") if in_g else ""))
    for n in us:
        unit_files, sc = parts[n]
        if not (us[n] / "SKILL.md").exists():
            print(f"{n}: a mod (always on, nothing to load; not tracked here)")
            continue
        by = f" ({', '.join(sorted(harnesses[n]))})" if harnesses[n] - {"claude-code"} else ""
        print(f"{n}: loaded in {len(loads[n])} session{'' if len(loads[n]) == 1 else 's'}{by}"
              + (f", last {last[n]}" if last.get(n) else ""))
        width = max([len(x) for x in unit_files] + [len(k) for (u, k) in runs if u == n] + [10])
        for rel in unit_files:
            if reads.get((n, rel)):
                print(f"   {rel:<{width}}  {reads[n, rel]}")
        for (u, k), c in sorted(runs.items()):
            if u == n:
                print(f"   {k:<{width}}  {c}")
        code = "\n".join((us[n] / "scripts" / py).read_text(encoding="utf-8", errors="replace") for py in sc)
        by_script = (us[n] / "templates").is_dir() and "templates" in code   # scripts that copy templates read them
        unused = [rel for rel in unit_files if not reads.get((n, rel)) and not (by_script and rel.startswith("templates/"))]
        if unused:
            print(f"   never used: {', '.join(unused)}")
        if by_script:
            print("   (templates/ is read by the unit's scripts: not counted)")
        never = [f"{py} {sub}" for py, subs in sc.items() for sub in sorted(subs) if not runs.get((n, f"{py} {sub}"))]
        never += [py for py, subs in sc.items() if not subs and not runs.get((n, py))]
        if never:
            print(f"   never run: {', '.join(never)}")


def cmd_judge(args):
    """Write the blind A/B packet for one judged case (O1): the case's task and rubric and the two outputs in random
    order, without saying which is new; the key goes to a separate file the judge never sees (section 4 step 6)."""
    import random
    import tempfile
    g = need_genome(args)
    d = need_unit(g, args.unit)
    cases = d / "evals" / "cases.md"
    if not cases.exists():
        sys.exit(f"strange-loop: {args.unit} has no evals/cases.md")
    blocks = re.split(r"(?m)^## ", cases.read_text(encoding="utf-8"))[1:]
    named = {b.splitlines()[0].strip(): b for b in blocks}
    want = args.case.lower()
    hits = [h for h in named if h.lower() == want] or [h for h in named if want in h.lower()]
    if len(hits) != 1:
        sys.exit(f"strange-loop: case {args.case!r} matches {len(hits)} of: {'; '.join(named)}")
    head = hits[0]
    body = "\n".join(l for l in named[head].splitlines()[1:] if not l.startswith("**Origin:**")).strip()
    if len(args.old) != len(args.new):
        sys.exit(f"strange-loop: {len(args.old)} --old and {len(args.new)} --new; give one of each per run")
    out = Path(args.out).expanduser() if args.out else Path(tempfile.mkdtemp(prefix=f"judge-{args.unit}-"))
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    many = len(args.old) > 1
    for run, (o, n) in enumerate(zip(args.old, args.new), 1):   # judged outputs vary: one packet per pair of runs
        outs = [("old", Path(o)), ("new", Path(n))]
        rng.shuffle(outs)
        parts = [f"# Blind comparison: {head}\n",
                 "Two outputs for the same task follow, in random order. Judge each against every criterion of the rubric "
                 "(met, partly, missed, with a quote as evidence), then say which output is better per criterion and "
                 "overall, or that they tie.\n", body + "\n"]
        for i, (_, p) in enumerate(outs, 1):
            parts.append(f"## Output {i}\n\n{p.read_text(encoding='utf-8').strip()}\n")
        packet, key = (out / f"packet-{run}.md", out / f"key-{run}.txt") if many else (out / "packet.md", out / "key.txt")
        packet.write_text("\n".join(parts), encoding="utf-8")
        key.write_text("".join(f"Output {i} = {label} ({p})\n" for i, (label, p) in enumerate(outs, 1))
                       + "Keep this file from the judge.\n", encoding="utf-8")
        print(f"packet: {packet.resolve()} (give only this to a fresh judge)\nkey: {key.resolve()} (keep aside)")
    if many:
        print("a fresh judge per packet; the new version wins the case only if it wins every pair (a split is a tie)")
    else:
        print("note: one run of each output; judged outputs vary, so give two --old and two --new (section 4 step 6)")


def bump_version(v: str, part: str) -> str:
    a, b, c = (int(x) for x in SEMVER.match(v).groups())
    return {"major": f"{a + 1}.0.0", "minor": f"{a}.{b + 1}.0", "patch": f"{a}.{b}.{c + 1}"}[part]


# A version constant in a plugin's code that its evals compare with plugin.json (O32): DOCMAP_VERSION = "5.24.0",
# export const VERSION = '0.47.1'. Only a *VERSION name holding exactly the old version is changed; evals/ and tests/
# are left alone (their fixtures may name versions on purpose).
VERSION_CONST = r"""^(\s*(?:export\s+)?(?:const\s+|let\s+|var\s+)?[A-Z0-9_]*VERSION\s*(?::\s*[\w.]+\s*)?=\s*)(['"]){}\2"""
CODE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".cjs"}


def bump_constants(plug: Path, old: str, new: str) -> list[str]:
    """Set every version constant equal to `old` in the plugin's code to `new`; return the files changed."""
    pattern = re.compile(VERSION_CONST.format(re.escape(old)), re.M)
    changed = []
    for f in sorted(plug.rglob("*")):
        rel = f.relative_to(plug)
        if (not f.is_file() or f.suffix not in CODE_SUFFIXES or {"evals", "tests", "__pycache__", "node_modules"} & set(rel.parts)):
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        out, n = pattern.subn(lambda m: f"{m.group(1)}{m.group(2)}{new}{m.group(2)}", text)
        if n:
            f.write_text(out, encoding="utf-8")
            changed.append(rel.as_posix())
    return changed


def cmd_bump(args):
    g = need_genome(args)
    d = need_unit(g, args.unit)
    plug = plugin_of(d)
    pj = plug / ".claude-plugin" / "plugin.json"
    meta = read_json(pj)
    old_version = meta.get("version", "0.0.0")
    new = bump_version(old_version, args.part)
    meta["version"] = new
    write_json(pj, meta)
    ids = [i.strip() for group in (args.obs or []) for i in group.split(",") if i.strip()]   # --obs may repeat (O22)
    if "last" in ids:
        opened = [m.group(1) for _, m in Learnings(d / "LEARNINGS.md", args.unit).entries("open")]
        if not opened:
            sys.exit(f"strange-loop: {args.unit} has no open observation for --obs last")
        last = max(opened, key=lambda i: int(i[1:]))
        ids = [last if i == "last" else i for i in ids]
    cp = d / "CHANGELOG.md"
    old = cp.read_text(encoding="utf-8") if cp.exists() else f"# Changelog: {args.unit}\n\nNewest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.\n"
    head, sep, rest = old.partition("\n## ")
    entry = f"## {new} ({TODAY})\n- {args.summary}" + (f" ({', '.join(ids)})" if ids else "") + "\n"
    cp.write_text(head.rstrip() + "\n\n" + entry + (("\n## " + rest) if sep else ""), encoding="utf-8")
    moved = Learnings(d / "LEARNINGS.md", args.unit).resolve(ids, new) if ids else []
    consts = bump_constants(plug, old_version, new)
    print(f"{plug.name} {new} in {plug.resolve()}; CHANGELOG updated" + (f"; resolved {', '.join(moved)}" if moved else "")
          + (f"; version constant in {', '.join(consts)}" if consts else ""))
    missing = set(ids) - set(moved)
    if missing:
        print(f"warning: not open in LEARNINGS.md: {', '.join(sorted(missing))}")


def cmd_new(args):
    """Add a skill or mod to the genome with every file the loop and the checks expect."""
    import shutil
    g = need_genome(args)
    name, desc = args.name, " ".join(args.description.split())
    if not NAME_RE.match(name) or len(name) > 64:
        sys.exit("strange-loop: the name must be lowercase words joined by hyphens, at most 64 characters")
    if not 0 < len(desc) <= DESCRIPTION_MAX or '"' in desc:
        sys.exit(f"strange-loop: the description must be 1-{DESCRIPTION_MAX} characters without double quotes; "
                 "say what the skill does and when to use it")
    plug = g / "plugins" / name
    if plug.exists():
        sys.exit(f"strange-loop: {plug} exists already")
    if args.source:                                                    # refuse a bad source before writing anything
        src = Path(args.source).expanduser()
        if not src.is_dir():
            sys.exit(f"strange-loop: {src} is not a folder")
        if not args.mod and not (src / "SKILL.md").is_file():
            sys.exit(f"strange-loop: {src} has no SKILL.md (for a mod folder, add --mod)")
    import fnmatch
    patterns = args.exclude or []

    def excluded(rel: Path) -> bool:                                   # a pattern matches the path or one of its folders
        paths = [rel.as_posix()] + [Path(*rel.parts[:i]).as_posix() for i in range(1, len(rel.parts))]
        return any(fnmatch.fnmatch(p, pat) for p in paths for pat in patterns)

    files = []
    if args.source:
        files = [f for f in sorted(src.rglob("*")) if f.is_file() and "__pycache__" not in f.relative_to(src).parts
                 and f.suffix != ".pyc" and f.name != ".DS_Store"]
    if args.dry_run:
        print(f"dry run: would create {plug.resolve()} ({'mod' if args.mod else 'skill'}, {args.category}); nothing written")
        if files:
            print("sort these files (strange-loop section 8: genome, not expressions), then rerun with --exclude GLOB "
                  "for each expression:")
            for f in files:
                rel = f.relative_to(src)
                print(f"  {f.stat().st_size:>9,d}  {rel}{'  (excluded)' if excluded(rel) else ''}")
        return
    version = "1.0.0" if args.source else "0.1.0"
    (plug / ".claude-plugin").mkdir(parents=True)
    write_json(plug / ".claude-plugin" / "plugin.json", {"name": name, "version": version, "description": desc, "license": "MIT"})
    unit = plug if args.mod else plug / "skills" / name
    unit.mkdir(parents=True, exist_ok=True)
    copied, left_out = [], []
    if args.source:
        for f in files:
            rel = f.relative_to(src)
            if excluded(rel):
                left_out.append(rel)
                continue
            (unit / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, unit / rel)
            copied.append((rel, f.stat().st_size))
        if (unit / "SKILL.md").is_file():
            body = (unit / "SKILL.md").read_text(encoding="utf-8")
            if "## Learning loop" not in body:
                (unit / "SKILL.md").write_text(body.rstrip() + "\n\n" + LOOP_SECTION.format(cmd=NOTE_CMD, name=name), encoding="utf-8")
    if args.mod and not (unit / "README.md").exists():
        (unit / "README.md").write_text(f"# {name}\n\n{desc}\n\nTODO(new): how it works and how to install it.\n", encoding="utf-8")
    if not args.source and not args.mod:
        title = name.replace("-", " ").capitalize()
        (unit / "SKILL.md").write_text(SKILL_TEMPLATE.format(name=name, description=desc, title=title, cmd=NOTE_CMD), encoding="utf-8")
    (unit / "evals").mkdir(exist_ok=True)
    if not (unit / "evals" / "cases.md").exists():
        (unit / "evals" / "cases.md").write_text(CASES_TEMPLATE.format(name=name), encoding="utf-8")
    Learnings(unit / "LEARNINGS.md", name)
    first = "Imported as found (copied with `loop.py new --from`)." if args.source else "Created with `loop.py new`."
    (unit / "CHANGELOG.md").write_text(f"# Changelog: {name}\n\nNewest first. Each entry cites the observations (O-ids in "
                                       f"LEARNINGS.md) or evals that justified it.\n\n## {version} ({TODAY})\n- {first}\n", encoding="utf-8")
    mk = g / ".claude-plugin" / "marketplace.json"
    data = read_json(mk)
    data.setdefault("plugins", []).append({"name": name, "source": f"./plugins/{name}", "description": desc, "category": args.category})
    write_json(mk, data)
    readme = g / "README.md"
    if readme.exists():
        lines = readme.read_text(encoding="utf-8").splitlines()
        head = next((i for i, l in enumerate(lines) if l.startswith(f"**{args.category.capitalize()}**")), None)
        if head is not None:
            sep = next(i for i in range(head, len(lines)) if lines[i].startswith("| ---"))   # the group's table
            end = sep
            while end + 1 < len(lines) and lines[end + 1].startswith("| ["):
                end += 1
            lines.insert(end + 1, f"| [{name}](plugins/{name}) | {desc} |")
            readme.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"created {plug.resolve()} ({'mod' if args.mod else 'skill'} {version}, {args.category}); "
          f"listed in the marketplace{' and README' if readme.exists() else ''}")
    if left_out:
        print(f"excluded {len(left_out)} file(s): {', '.join(str(r) for r in left_out)}")
    if copied:
        print(f"copied {len(copied)} file(s) - check the sort (strange-loop section 8: genome, not expressions); "
              "remove outputs of past tasks before the first commit:")
        for rel, size in copied:
            print(f"  {size:>9,d}  {rel}")
    print("next: fill the TODO(new) placeholders, write real eval cases, `loop.py check`, commit, push")


def cmd_pack(args):
    """Zip a skill folder for harnesses that take uploads (claude.ai): <unit>/SKILL.md at the top of the archive."""
    import zipfile
    g = need_genome(args)
    d = need_unit(g, args.unit)
    if not (d / "SKILL.md").exists():
        sys.exit(f"strange-loop: {args.unit} is not a skill (no SKILL.md); mods install as plugins")
    version = read_json(plugin_of(d) / ".claude-plugin" / "plugin.json").get("version", "0.0.0")
    out = Path(args.out or g / "dist").expanduser()
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{args.unit}-{version}.zip"
    skip = {"__pycache__", ".DS_Store"}
    n = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(d.rglob("*")):
            if f.is_file() and not skip & set(f.relative_to(d).parts) and f.suffix != ".pyc":
                z.write(f, Path(args.unit) / f.relative_to(d))
                n += 1
    print(f"{target} ({n} files, {target.stat().st_size / 1e6:.1f} MB)")


def cmd_link(args):
    """Symlink every skill folder of the genome into TARGET (a harness's skills folder), so it reads the genome live."""
    g = need_genome(args)
    target = Path(args.target).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    for name, d in units(g).items():
        if not (d / "SKILL.md").exists() or (args.only and name not in args.only.split(",")):
            continue
        link = target / name
        if link.is_symlink():
            if link.resolve() == d.resolve():
                print(f"ok      {link}")
                continue
            link.unlink()
        elif link.exists():
            print(f"skipped {link}: a real folder is there (an old copy?); move it away and run again")
            continue
        link.symlink_to(d.resolve(), target_is_directory=True)
        print(f"linked  {link} -> {d}")


def absorb_blocks(g: Path, text: str) -> tuple[int, list[str]]:
    """Add the lines of "Observations for <unit>" blocks (as chat-only agents write them) to the genome."""
    us, unit, done, skipped = units(g), None, 0, []
    for line in text.splitlines():
        head = re.match(r"^\W*observations for ([\w-]+)", line.strip(), re.I)
        if head:
            unit = head.group(1)
            continue
        m = re.match(r"^\s*- (?:O\S*\s+)?(\d{4}-\d{2}-\d{2}) \[([a-z]+)\] (.+)$", line)
        if m and unit in us and m.group(2) in KINDS:
            Learnings(us[unit] / "LEARNINGS.md", unit).add(m.group(2), f"{m.group(3).strip()} (noted {m.group(1)})")
            done += 1
        elif m:
            skipped.append(line.strip())
    return done, skipped


def cmd_absorb(args):
    g = need_genome(args)
    if args.file:
        text = sys.stdin.read() if args.file == "-" else Path(args.file).expanduser().read_text(encoding="utf-8")
        done, skipped = absorb_blocks(g, text)
        print(f"absorbed {done} observation(s)" + (f"; skipped {len(skipped)} (unknown unit or kind)" if skipped else ""))
        return
    if not INBOX.exists():
        print("inbox empty")
        return
    keep, done = [], 0
    us = units(g)
    for line in INBOX.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^- \[([^\]]+)\] (\d{4}-\d{2}-\d{2}) \[([a-z]+)\] (.+)$", line)
        if m and m.group(1) in us:
            Learnings(us[m.group(1)] / "LEARNINGS.md", m.group(1)).add(m.group(3), f"{m.group(4)} (noted {m.group(2)})")
            done += 1
        elif line.strip():
            keep.append(line)
    INBOX.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
    print(f"absorbed {done} observation(s); {len(keep)} left (unknown unit or malformed)")


def run_git(g: Path, *a: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(g), *a], capture_output=True, text=True, timeout=timeout)


def cmd_sync(args) -> int:
    """Share this machine's observations and receive everyone else's. Leaves all other uncommitted work alone."""
    g = need_genome(args)
    if not (g / ".git").exists():
        sys.exit(f"strange-loop: {g} is not a git checkout")
    quiet = getattr(args, "quiet", False)
    say = (lambda *_: None) if quiet else print
    net = 15 if quiet else 120                      # inside the session-start hook, never stall the session
    if INBOX.exists() and INBOX.read_text(encoding="utf-8").strip():
        cmd_absorb(argparse_ns(genome=args.genome, file=None, configured_first=getattr(args, "configured_first", False)))
    for name, d in units(g).items():
        if (d / "LEARNINGS.md").exists():
            Learnings(d / "LEARNINGS.md", name).renumber()
    status = run_git(g, "status", "--porcelain").stdout.splitlines()
    learn = [l[3:] for l in status if l[3:].endswith("LEARNINGS.md")]
    other = [l[3:] for l in status if not l[3:].endswith("LEARNINGS.md")]
    if learn:
        run_git(g, "add", "--", *learn)
        names = sorted({Path(p).parent.name for p in learn})
        run_git(g, "commit", "-q", "-m", f"observations: {', '.join(names)}", "--", *learn)
        say(f"committed observations in {len(learn)} LEARNINGS file(s)")
    if other:
        say(f"left alone: {len(other)} other uncommitted file(s) (work in progress)")
    if not run_git(g, "rev-parse", "--abbrev-ref", "@{u}").stdout.strip():
        say("no upstream branch: committed locally only")
        return 0
    pull = run_git(g, "pull", "--rebase", "--autostash", "-q", timeout=net)
    if pull.returncode != 0:
        run_git(g, "rebase", "--abort")
        say("pull failed (conflict outside LEARNINGS, or offline); nothing pushed:\n" + (pull.stderr.strip()[-400:]))
        return 1
    renamed = []
    for name, d in units(g).items():
        if (d / "LEARNINGS.md").exists():
            renamed += [f"{name} {c}" for c in Learnings(d / "LEARNINGS.md", name).renumber()]
    if renamed:
        run_git(g, "commit", "-q", "-m", "observations: renumber ids that two machines both used, drop resolved copies", "--",
                *[str(d / "LEARNINGS.md") for d in units(g).values() if (d / "LEARNINGS.md").exists()])
        say(f"renumbered or dropped duplicate ids: {', '.join(renamed)}")
    ahead = run_git(g, "rev-list", "--count", "@{u}..HEAD").stdout.strip()
    unit_work = [f for f in run_git(g, "log", "@{u}..HEAD", "--name-only", "--format=").stdout.split()
                 if not f.endswith("LEARNINGS.md")]
    if ahead not in ("", "0") and unit_work and not args.no_push:
        say(f"not pushed: local commits change {len(set(unit_work))} file(s) besides observations; "
            "push them yourself once `loop.py check` and the evals pass (AGENTS.md, D10)")
        return 0
    if ahead not in ("", "0") and not args.no_push:
        push = run_git(g, "push", "-q", timeout=net)
        say("pushed" if push.returncode == 0 else "push failed: " + push.stderr.strip()[-300:])
        return push.returncode
    say("up to date")
    return 0


def argparse_ns(**kw):
    import argparse
    return argparse.Namespace(**kw)


def cmd_hook(args):
    """Session start: optional automatic sync (opt-in), the usage ledger refreshed, then the digest. A hook must never
    break a session."""
    try:
        flag = CONFIG / "auto_sync"
        if flag.is_file() and flag.read_text(encoding="utf-8").strip().lower() in ("on", "yes", "true", "1"):
            g, _ = find_genome(args.genome, prefer_cwd=False)
            if g and (g / ".git").exists():
                before = run_git(g, "rev-parse", "HEAD").stdout.strip()
                cmd_sync(argparse_ns(genome=args.genome, no_push=False, quiet=True, configured_first=True))
                if run_git(g, "rev-parse", "HEAD").stdout.strip() != before:
                    print(f"strange-loop: synced the genome ({g}): this machine's observations shared, others' changes pulled.")
    except Exception:
        pass
    try:   # keep the usage ledger ahead of Claude Code's transcript cleanup; only changed logs are read
        g, _ = find_genome(args.genome, prefer_cwd=False)
        if g:
            scripts = {py: subs for d in units(g).values() for py, subs in unit_parts(d)[1].items()}
            usage_records(transcript_roots(None), Path.home(), scripts, g)
    except Exception:
        pass
    cmd_digest(args)


def main(argv: list[str]) -> None:
    import argparse
    ap = argparse.ArgumentParser(prog="loop.py", description=__doc__.split("\n")[0])
    ap.add_argument("--genome")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("where")
    p = sub.add_parser("note")
    p.add_argument("unit"); p.add_argument("kind"); p.add_argument("text")
    p.add_argument("--where"); p.add_argument("--harness"); p.add_argument("--context"); p.add_argument("--same")
    p.add_argument("--new", action="store_true")
    p = sub.add_parser("status"); p.add_argument("unit", nargs="?")
    sub.add_parser("digest")
    p = sub.add_parser("check"); p.add_argument("--base")
    p = sub.add_parser("eval"); p.add_argument("units", nargs="*", metavar="unit")
    p.add_argument("--all", action="store_true"); p.add_argument("--changed", action="store_true"); p.add_argument("--base")
    p.add_argument("--skip", action="append"); p.add_argument("-j", "--jobs", type=int, default=1)
    p = sub.add_parser("bump"); p.add_argument("unit"); p.add_argument("part", choices=["patch", "minor", "major"])
    p.add_argument("summary"); p.add_argument("--obs", action="append")
    p = sub.add_parser("show"); p.add_argument("unit"); p.add_argument("ids", nargs="+")
    p = sub.add_parser("usage"); p.add_argument("unit", nargs="?"); p.add_argument("--days", type=int, default=90)
    p.add_argument("--since"); p.add_argument("--transcripts", action="append"); p.add_argument("--home")
    p.add_argument("--all", action="store_true")
    p = sub.add_parser("judge"); p.add_argument("unit"); p.add_argument("case")
    p.add_argument("--old", required=True, action="append"); p.add_argument("--new", required=True, action="append")
    p.add_argument("--out")
    p.add_argument("--seed", type=int)
    p = sub.add_parser("absorb"); p.add_argument("file", nargs="?")
    p = sub.add_parser("sync"); p.add_argument("--no-push", action="store_true"); p.add_argument("--quiet", action="store_true")
    sub.add_parser("hook")
    p = sub.add_parser("pack"); p.add_argument("unit"); p.add_argument("--out")
    p = sub.add_parser("link"); p.add_argument("target"); p.add_argument("--only")
    p = sub.add_parser("new"); p.add_argument("name"); p.add_argument("--description", required=True)
    p.add_argument("--category", choices=list(CATEGORIES), required=True)
    p.add_argument("--from", dest="source"); p.add_argument("--mod", action="store_true")
    p.add_argument("--exclude", action="append"); p.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "eval":
        args.unit = args.units[0] if len(args.units) == 1 else None
        if not (args.units or args.all or args.changed):
            ap.error("eval: give a unit, several units, --all or --changed")
        if args.base and not args.changed:
            ap.error("eval: --base only goes with --changed")
        if len(args.units) == 1 and not (args.all or args.changed or args.skip or args.jobs != 1):
            args.units = []
    {"where": cmd_where, "note": cmd_note, "status": cmd_status, "digest": cmd_digest, "check": cmd_check,
     "eval": cmd_eval, "bump": cmd_bump, "show": cmd_show, "usage": cmd_usage, "judge": cmd_judge, "absorb": cmd_absorb, "pack": cmd_pack, "link": cmd_link, "new": cmd_new,
     "sync": lambda a: sys.exit(cmd_sync(a)), "hook": cmd_hook}[args.cmd](args)


if __name__ == "__main__":
    main(sys.argv[1:])
