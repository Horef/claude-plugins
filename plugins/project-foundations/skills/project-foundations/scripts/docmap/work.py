"""Direction and work: the brief's purpose and goals, plan headers, questions with ids, and what `check` says about them.

The brief (`brief`) holds a `Purpose` section and ranked `Goals` (`G1`, `G2`, the letter from `goal_prefix`; the order in the
file is the rank). A plan (a
live doc matching `plan_globs`) says in the lines before its first `## ` what it serves and where it stands: `Serves`,
`Question`, `State`, `Next`, `Who`, and optionally `Order` (a number that places it among the plans of its goal). A question is asked on a line of its own in a live plan or the brief (`Ask <ID> (<who>,
<date>): text`) and closed by an accepted entry of a ledger with ids that says `Answers: <ID>`.
"""
from __future__ import annotations

import fnmatch
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from . import ctx
from .ctx import listed, mask_markdown, matches, under
from .ids import index_ids, live_docs, table_ids
from .lifecycle import doc_status, lifecycle_docs, results_entries, superseded_ids


HEADER_KEYS = ("serves", "question", "state", "next", "who", "order")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_MARK = r"(?:(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?)"
BOLD = r"(?:\*\*|__)?"
HEADER_LINE = re.compile(rf"^\s*(?:[-*+]\s+)?{BOLD}({'|'.join(HEADER_KEYS)}){BOLD}\s*:{BOLD}\s*(.*)$", re.I)
QUESTION_ID = r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-Q\d+"
ASK_START = rf"^\s*{LIST_MARK}?{BOLD}(?i:ask){BOLD}\s+{BOLD}"
ASK = re.compile(ASK_START + rf"({QUESTION_ID}){BOLD}\s*\((.+?),\s*(\d{{4}}-\d{{2}}-\d{{2}})\){BOLD}\s*:{BOLD}\s*(.*)$")
ASK_LIKE = re.compile(ASK_START + r"(?:[\w-]*[Qq]\d+\b|\([^)]*\d{4}-\d{2}-\d{2}\)).*:")   # meant as a question, not readable
ANSWERS = re.compile(rf"^\s*(?:[-*+]\s+)?{BOLD}(?i:answers){BOLD}\s*:{BOLD}(.*)$")
NOT_ACCEPTED = re.compile(r"(provisional|proposed|proposal|pending|draft|rejected|withdrawn|deprecated|superseded)", re.I)
UNCONFIRMED = re.compile(r"(provisional|proposed|proposal|pending|draft)", re.I)   # an answer someone still has to confirm


def read_masked(path: str) -> list[str]:
    """A doc's lines without generated blocks, code fences and HTML comments (line numbers kept); [] when it does not exist."""
    p = ctx.ROOT / path
    if not p.is_file():
        return []
    return mask_markdown(p.read_text(encoding="utf-8", errors="replace"), fences=True, comments=True).split("\n")


def goal_id() -> str:
    """The pattern of a goal id: `goal_prefix` and a number."""
    prefix = str(ctx.CFG["goal_prefix"])
    if not prefix:
        sys.exit('docmap: goal_prefix is empty; set it to the letters that open a goal id (the default is "G")')
    return re.escape(prefix) + r"\d+"


def cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rstrip(" ,;:(") + "..."


# ---------------------------------------------------------------- the brief
def section(lines: list[str], name: str) -> list[tuple[int, str]]:
    """(line number, line) under the first heading that starts with `name`, up to the next heading of its level or above."""
    out, level = [], 0
    for n, ln in enumerate(lines, 1):
        h = HEADING.match(ln)
        if level and h and len(h.group(1)) <= level:
            break
        if level:
            out.append((n, ln))
        elif h and re.match(rf"{name}\b", h.group(2).strip("*_ "), re.I):
            level = len(h.group(1))
    return out


def purpose() -> str:
    """The first paragraph or blockquote under `Purpose` in the brief, cut at start_purpose_max characters ("" when there is
    none, or only a template placeholder). A lead-in ending in ":" takes the blockquote after it along."""
    blocks, cur = [], []
    for _n, ln in [*section(read_masked(ctx.CFG["brief"]), "purpose"), (0, "")]:
        s = ln.strip()
        if cur and (not s or HEADING.match(ln) or s.startswith(">") != cur[0].startswith(">")):
            blocks.append(cur)
            cur = []
        if s and not HEADING.match(ln):
            cur.append(s)
    texts = [(b[0].startswith(">"), " ".join(t for x in b if (t := x.lstrip("> ").strip()))) for b in blocks]
    texts = [(q, t) for q, t in texts if t]
    if not texts:
        return ""
    text = texts[0][1]
    if text.endswith(":") and len(texts) > 1 and texts[1][0]:
        text += " " + texts[1][1]
    return "" if re.fullmatch(r"<[^>]*>", text) else cut(text, ctx.CFG["start_purpose_max"])


def goal_title(text: str) -> str:
    """The title in the text that follows a goal's id: up to "How we will know", a dash or the first sentence end."""
    t = text.strip().lstrip(".:)*_ \u2013\u2014-").strip()
    t = re.split(r"(?i:\s*\bhow we will know\b)|(?<=[\w)`\"'])\.(?:\s|$)|\s[\u2013\u2014]\s", t, maxsplit=1)[0]
    return t.strip(" *_.:;,\u2013\u2014-")


def goal_in(line: str) -> tuple[str, str] | None:
    """(id, title) of a line that opens a goal: a list item, a sub-heading or a table row starting with `G<n>`."""
    gid = goal_id()
    if line.startswith("|"):
        from .check import table_cells
        cells = table_cells(line)
        m = re.match(rf"^({gid})(?![\w-])(.*)$", cells[0].strip("*_` ")) if cells else None
        return (m.group(1), goal_title(m.group(2)) or (goal_title(cells[1]) if len(cells) > 1 else "")) if m else None
    m = re.match(rf"^(?: ?{LIST_MARK}|#{{2,6}}\s+)(.*)$", line)
    if not m:
        return None
    body = m.group(1)
    if bold := re.match(rf"(\*\*|__)({gid})(?![\w-])(.*?)\1(.*)$", body):   # "**G1. Title.** How ..." or "**G1.** Title"
        # what is bold is the title, full stops inside it too; a ")" is stripped only before it ("**G1)**"), not at its end
        whole = bold.group(3).lstrip(" .:;,)*_\u2013\u2014-").rstrip(" .:;,*_\u2013\u2014-")
        return bold.group(2), whole or goal_title(bold.group(4))
    plain = re.match(rf"({gid})(?![\w-])(.*)$", body)
    return (plain.group(1), goal_title(plain.group(2))) if plain else None


def goals() -> tuple[dict[str, str], list[str]]:
    """({goal id: title} in rank order, "brief:line G1" for every id used a second time)."""
    out, twice = {}, []
    for n, ln in section(read_masked(ctx.CFG["brief"]), "goals"):
        if (hit := goal_in(ln)) and not re.fullmatch(r"<[^>]*>", hit[1]):   # not a template's placeholder
            if hit[0] in out:
                twice.append(f"{ctx.CFG['brief']}:{n} {hit[0]}")
            else:
                out[hit[0]] = hit[1]
    return out, twice


def kept_up_goals() -> set[str]:
    """The goals whose entry in the brief says `Kept up by: <how>`: served by routine work, so no plan is owed (O110)."""
    out, current = set(), None
    for _n, ln in section(read_masked(ctx.CFG["brief"]), "goals"):
        current = hit[0] if (hit := goal_in(ln)) else current
        if current and re.search(r"\bkept up by\b\W{0,4}:\W{0,4}\w", ln, re.I):
            out.add(current)
    return out


def said() -> list[str]:
    """The lines under `Said by the owner` in the brief: remarks not placed yet (O120), a template's placeholder left out."""
    return [ln.strip() for _n, ln in section(read_masked(ctx.CFG["brief"]), "said by the owner")
            if re.match(r"\s*[-*+]\s+(?!<)\S", ln)]


def redefined_goals(files: list[str], ids: list[str]) -> list[str]:
    """"path:line G1" (or "path G1") where a live doc or an index, other than the brief and STATUS, also defines one of the
    goal ids: as a heading, a list item or an id-table row of its own."""
    if not ids:
        return []
    wanted = "|".join(map(re.escape, ids))
    opens = re.compile(rf"^(?:#{{2,4}}[ \t]+|[-*+][ \t]+|\d+[.)][ \t]+){BOLD}({wanted})(?![\w-]|\.\d){BOLD}(?=[ \t]*[.:)\u2013\u2014]|[ \t]+-[ \t])")
    own = {ctx.CFG["brief"], ctx.CFG["status"]}
    out = []
    for f in dict.fromkeys(live_docs(files) + [ix["file"] for ix in ctx.CFG["indexes"]]):
        if f in own or not (ctx.ROOT / f).is_file():
            continue
        text = "\n".join(read_masked(f))
        seen = {}
        for n, ln in enumerate(text.split("\n"), 1):
            if m := opens.match(ln):
                seen.setdefault(m.group(1), f"{f}:{n}")
        for i in (set(table_ids(text)) | index_ids(f, text)) & set(ids):
            seen.setdefault(i, f)
        out += [f"{where} {i}" for i, where in sorted(seen.items())]
    return out


# ---------------------------------------------------------------- plans
def folder_glob(path: str, pattern: str) -> bool:
    """A `plan_globs` match: `*` stays inside one folder (a plan folder's other files are its material, not plans); `**` as elsewhere."""
    if "**" in pattern:
        return matches(path, [pattern])
    a, b = path.split("/"), pattern.split("/")
    return len(a) == len(b) and all(fnmatch.fnmatch(x, y) for x, y in zip(a, b))


def is_plan_path(path: str) -> bool:
    plans = str(ctx.CFG["plans_dir"]).rstrip("/")
    globs = [*ctx.CFG["plan_globs"], f"{plans}/*.md", f"{plans}/*/README.md"]
    return path.endswith(".md") and not under(path, ctx.CFG["archive_dir"]) and any(folder_glob(path, g) for g in globs)


@dataclass
class Plan:
    path: str
    title: str
    status: str                       # current | proposal | parked | "" (no Status line)
    header: dict[str, str] = field(default_factory=dict)
    reason: str = ""                  # a parked plan: what its Status line says after "parked"

    @property
    def serves(self) -> list[str]:
        return list(dict.fromkeys(re.findall(rf"(?<![\w-]){goal_id()}(?![\w-])", self.header.get("serves", ""))))

    @property
    def order(self) -> float | None:
        """The number of the `Order` line, None without one (or with one that is no number: `check` says so)."""
        value = self.header.get("order", "").strip(" *_`").rstrip(".")
        return float(value) if re.fullmatch(r"-?\d+(?:\.\d+)?", value) else None


def plan_header(lines: list[str]) -> dict[str, str]:
    """`Key: value` lines before the first `## `; a value wrapped onto indented lines is joined."""
    out, key = {}, None
    for ln in lines:
        if ln.startswith("## "):
            break
        if m := HEADER_LINE.match(ln):
            key = m.group(1).lower()
            out.setdefault(key, m.group(2).strip())
        elif key and re.match(r"^ {2,}(?![-*+] |\d+[.)] )\S", ln):
            out[key] = f"{out[key]} {ln.strip()}".strip()
        else:
            key = None
    return out if out.keys() - {"order"} else {}   # `Order` alone does not make a doc a plan with a header


def plans(files: list[str]) -> list[Plan]:
    """The plans that are not retired: live ones (Status current or proposal), parked ones, and those with no Status line."""
    out, plans_readme = [], f"{str(ctx.CFG['plans_dir']).rstrip('/')}/README.md"
    for f in files:
        if not is_plan_path(f):
            continue
        st = doc_status(f)
        if st and st[0] in ctx.RETIRED:
            continue
        lines = read_masked(f)
        header = plan_header(lines)
        if f == plans_readme and not header:
            continue   # the folder's index, not a plan
        h1 = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), "")
        title = h1 or (Path(f).parent.name if Path(f).name == "README.md" else Path(f).stem)
        reason = re.sub(r"^\((.*)\)$", r"\1", st[1].strip(" .")) if st and st[0] == "parked" else ""
        out.append(Plan(f, title, st[0] if st else "", header, reason))
    return out


def live_plans(files: list[str]) -> list[Plan]:
    """The plans being worked on or proposed; a parked one is not (`parked_plans`)."""
    return [p for p in plans(files) if p.status in ("current", "proposal")]


def parked_plans(files: list[str]) -> list[Plan]:
    """Plans put on hold on purpose, `Status: parked (<date>: waits for <what>)` (O116): out of the work table, not retired."""
    return sorted((p for p in plans(files) if p.status == "parked"), key=lambda p: (p.title.casefold(), p.path))


# ---------------------------------------------------------------- ledger entries with ids
@dataclass
class Entry:
    id: str
    lines: list[str]                  # masked
    status: str
    superseded_by: str | None

    @property
    def accepted(self) -> bool:
        return not self.superseded_by and not NOT_ACCEPTED.match(self.status)


def entry_status(heading: str, lines: list[str]) -> str:
    """The status an entry states: the `status:` field of its heading, else a `Status:` line, else a "(provisional ...)"
    group in the heading; "" when it states none."""
    if m := re.search(r"\bstatus:\s*([^)]*)", heading, re.I):
        return m.group(1).strip(" *_")
    for ln in lines[1:]:
        if m := re.match(r"^\s*[-*]?\s*\**Status\**:?\**:?\s*(.*)$", ln, re.I):
            return m.group(1).strip(" *_")
    m = re.search(r"\(\s*(provisional|proposed|superseded by)\b[^)]*\)", heading, re.I)
    return m.group(1) if m else ""


def id_entries() -> list[Entry]:
    """Every entry of the ledgers with ids (DECISIONS): what can answer a question or accept a second variant."""
    gone, out = superseded_ids(), []
    for ix in ctx.CFG["indexes"]:
        if "ids" not in ix:
            continue
        for _line, ident, heading, body in results_entries(ix["file"], ix["pattern"]):
            lines = mask_markdown(body, fences=True, comments=True).split("\n")
            out.append(Entry(ident, lines, entry_status(heading, lines), gone.get(ident)))
    return out


# ---------------------------------------------------------------- questions
@dataclass
class Question:
    id: str
    who: str
    date: str
    text: str
    path: str
    line: int
    note: str = ""                    # why an answered question is still open
    reopened: bool = False


def asks_in(path: str) -> tuple[list[Question], list[int]]:
    """(the questions a doc asks, the numbers of its lines meant as a question that cannot be read)."""
    lines = read_masked(path)
    out, bad = [], []
    for i, ln in enumerate(lines):
        if m := ASK.match(ln):
            text = [m.group(4)]
            for more in lines[i + 1:]:   # a wrapped question
                s = more.strip()
                if not s or s.startswith(("#", "|", ">")) or re.match(rf"\s*{LIST_MARK}", more) or ASK.match(more):
                    break
                text.append(s)
            out.append(Question(m.group(1), m.group(2).strip(), m.group(3), " ".join(text).strip(), path, i + 1))
        elif ASK_LIKE.match(ln):
            bad.append(i + 1)
    return out, bad


def asking_docs(files: list[str]) -> list[str]:
    """Where a question is listed from: the live and the parked plans, and the brief."""
    brief = ctx.CFG["brief"]
    return list(dict.fromkeys([p.path for p in live_plans(files) + parked_plans(files)] + ([brief] if brief in files else [])))


def answers() -> dict[str, list[Entry]]:
    out = defaultdict(list)
    for e in id_entries():
        for ln in e.lines:
            if m := ANSWERS.match(ln):
                for q in re.findall(rf"(?<![\w-]){QUESTION_ID}(?![\w-])", m.group(1)):
                    out[q].append(e)
    return dict(out)


def settled(ident: str, found: dict[str, list[Entry]]) -> bool:
    return any(e.accepted for e in found.get(ident, ()))


def open_questions(files: list[str]) -> tuple[list[Question], dict[str, list[str]]]:
    """(the open questions, oldest first; {id asked in two places or more: ["path:line", ...]})."""
    found, asked = answers(), defaultdict(list)
    for f in asking_docs(files):
        for q in asks_in(f)[0]:
            asked[q.id].append(q)
    out = []
    for ident, places in asked.items():
        if settled(ident, found):
            continue
        q, entries = places[0], found.get(ident, [])
        unconfirmed = [e for e in entries if not e.superseded_by and UNCONFIRMED.match(e.status)]
        replaced = [e for e in entries if e.superseded_by or e.status.lower().startswith("superseded")]
        if unconfirmed:
            word = unconfirmed[-1].status.split()[0].strip(",;.").lower()
            how = "provisionally" if word == "provisional" else f"only as {word}"
            q.note = f"{unconfirmed[-1].id} answers it {how}: {q.who} must confirm"
        elif replaced:   # a rejected or withdrawn entry is no answer at all: the question just stays open
            e = replaced[-1]
            q.note = f"open again: {e.id} answered it, and {e.superseded_by or 'a later entry'}, which supersedes it, does not"
            q.reopened = True
        out.append(q)
    out.sort(key=lambda q: (q.date, q.id))
    return out, {i: [f"{q.path}:{q.line}" for q in qs] for i, qs in asked.items() if len(qs) > 1}


def held_docs(files: list[str], docs: list[str]) -> dict[str, list[str]]:
    """{doc: ids} for those of `docs` that ask a question which is still open and asked nowhere else that stays listed:
    retiring such a doc would lose the question."""
    asking = {d: qs for d in docs if d.endswith(".md") and (qs := asks_in(d)[0])}
    if not asking:
        return {}
    found, kept = answers(), {q.id for f in asking_docs(files) if f not in docs for q in asks_in(f)[0]}
    out = {d: list(dict.fromkeys(q.id for q in qs if q.id not in kept and not settled(q.id, found))) for d, qs in asking.items()}
    return {d: ids for d, ids in out.items() if ids}


# ---------------------------------------------------------------- check
# Key phrases of the messages below: check.py reads a warning's group, and what fix_as_errors leaves alone, from its text.
OWNER_TEXT = r"no live plan serves|have no header \(Serves|must confirm"
REVIEW_TEXT = r"open again"
KEPT_TEXT = (r"naming an unknown goal|without a Serves line|over plan_field_max|goal id\(s\) used twice|Ask line\(s\) without"
             r"|question nobody asked|but no Status line|also defined outside|Order that is no number")   # they can come from text that was there before the upgrade


def findings(files: list[str], every: bool) -> tuple[list[str], list[str]]:
    """(errors, warnings) over goals, plan headers and questions; one line per kind, nothing in a project that uses none."""
    errors, warnings = [], []
    say = lambda items, head: items and warnings.append(f"{head}: {listed(items, every)}")
    brief, limit = ctx.CFG["brief"], ctx.CFG["plan_field_max"]
    ranked, twice = goals()
    every_plan = plans(files)
    live = [p for p in every_plan if p.status in ("current", "proposal")]
    held = {g for p in every_plan if p.status == "parked" for g in p.serves} | kept_up_goals()
    headed = [p for p in live if p.header]
    say(twice, f"{len(twice)} goal id(s) used twice in {brief} (each goal needs its own id)")
    prefix = ctx.CFG["goal_prefix"]
    again = redefined_goals(files, list(ranked))
    say(again, f"{len(again)} goal id(s) of {brief} also defined outside it, so a bare id there is ambiguous (cite the goal "
               f"there instead of defining it again, or set goal_prefix, now \"{prefix}\", and renumber the goals)")
    unordered = [f"{p.path} (\"{cut(p.header['order'], 40)}\")" for p in headed if p.header.get("order") and p.order is None]
    say(unordered, f"{len(unordered)} plan header(s) with an Order that is no number, so ordered as if without one (write `Order: 1`)")
    unknown, no_serves, fields = [], [], []
    for p in headed:
        value = p.header.get("serves", "")
        if missing := [g for g in p.serves if g not in ranked]:
            unknown.append(f"{p.path} ({', '.join(missing)})")
        elif ranked and value and not p.serves:
            unknown.append(f"{p.path} (\"{cut(value, 40)}\" holds no goal id)")
        if ranked and not value:
            no_serves.append(p.path)
        bad = [f"{k.title()} missing" if not p.header.get(k) else f"{k.title()} {len(p.header[k])} characters"
               for k in ("state", "next") if not p.header.get(k) or len(p.header[k]) > limit]
        if bad:
            fields.append(f"{p.path} ({', '.join(bad)})")
    say(unknown, f"{len(unknown)} plan header(s) naming an unknown goal (name a {ctx.CFG['goal_prefix']}<n> listed under Goals in {brief}, or add it there)")
    say(no_serves, f"{len(no_serves)} plan header(s) without a Serves line while {brief} has goals (add `Serves: {ctx.CFG['goal_prefix']}<n>`)")
    say(fields, f"{len(fields)} plan header(s) with State or Next missing or over plan_field_max = {limit} characters "
                "(one short line each; the detail belongs in the plan's body)")
    unserved = [f"{g} {t}".strip() for g, t in ranked.items() if g not in held and not any(g in p.serves for p in headed)]
    say(unserved, f"{len(unserved)} goal(s) that no live plan serves (plan the work, drop or reorder the goal in {brief}, or say `Kept up by: <how>` in its entry when routine work serves it)")
    old = [p.path for p in live if not p.header] if headed or ranked else []
    say(old, f"{len(old)} live plan(s) have no header (Serves, Question, State, Next); add it so that STATUS lists them")
    listed_docs = set(lifecycle_docs(files))
    unlisted = [p.path for p in every_plan if not p.status and p.header and p.path not in listed_docs]
    say(unlisted, f"{len(unlisted)} plan(s) with a header but no Status line, so not listed (add `Status: current (verified DATE)`)")
    unreadable = [f"{f}:{n}" for f in asking_docs(files) for n in asks_in(f)[1]]
    say(unreadable, f"{len(unreadable)} Ask line(s) without a readable id, person or date, so the question is not listed (write "
                    "`Ask <AREA>-Q<n> (<who>, YYYY-MM-DD): <question>`)")
    open_, double = open_questions(files)
    errors += [f"{ident} is asked in two places ({', '.join(places)}): keep one, give the other question a new id"
               for ident, places in sorted(double.items())]
    if found := answers():
        known = {q.id for f in files if f.endswith(".md") for q in asks_in(f)[0]}
        ghosts = [f"{', '.join(dict.fromkeys(e.id for e in es))} answers {q}" for q, es in sorted(found.items()) if q not in known]
        say(ghosts, f"{len(ghosts)} answer(s) to a question nobody asked (fix the id, or keep the answered `Ask` line where it was asked)")
    unconfirmed = [f"{q.id}: {q.note}" for q in open_ if q.note and not q.reopened]
    say(unconfirmed, f"{len(unconfirmed)} question(s) still open: the answer is not an accepted decision")
    again = [f"{q.id}: {q.note}" for q in open_ if q.reopened]
    say(again, f"{len(again)} question(s) reopened by a supersession (give the superseding entry an `Answers:` line if it still "
               "answers them)")
    retired = [f for f in files if f.endswith(".md") and not under(f, ctx.CFG["archive_dir"])
               and (st := doc_status(f)) and st[0] in ctx.RETIRED]
    lost = [f"{f} ({', '.join(ids)})" for f, ids in held_docs(files, retired).items()]
    say(lost, f"{len(lost)} retired doc(s) holding an open question (answer it, or move its `Ask` line, id unchanged, to a live "
              "plan or the brief)")
    return errors, warnings
