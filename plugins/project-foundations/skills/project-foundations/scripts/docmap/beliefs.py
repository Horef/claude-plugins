"""Beliefs (`docs/BELIEFS.md`): what the project thinks now and on what evidence; check warnings, `get B3`, `needing_look()`.

One `## B3. <answer>` entry per question, with `Label:`, `Holds for:`, `For:`, `Against:`, `Would change it:`, `Checked:`
and, when overturned, `Overturned by:`. A ledger entry says `Bears on: B3 (weakens)` or `Bears on: none (<reason>)`.
The script checks structure and shows each piece of evidence's extent; it never judges how strong a claim is."""
from __future__ import annotations

import datetime
import re
from typing import NamedTuple

from . import ctx
from .ctx import listed, mask_markdown
from .ids import corrections, entry_label, ledger_refs, ledger_schemes
from .lang_py import file_summary
from .lifecycle import results_entries, runs_index_ids


LABELS = ("established", "plausible", "open", "overturned")
EVIDENCE = ("for", "against", "overturned by")   # fields whose items are references with an extent
BELIEF_HEADING = re.compile(r"^##[ \t]+\**(B\d+)\**[.:]?(?:[ \t]+(.*))?$")
BELIEF_KEYS = "label|holds for|for|against|would change it|checked|overturned by"
FIELD = re.compile(r"^([ \t]*)(?:[-*+][ \t]+)?\*{0,2}(" + BELIEF_KEYS + r")\*{0,2}[ \t]*:\*{0,2}[ \t]*(.*)$", re.I)
BEARS = re.compile(r"(?:^[ \t]*(?:[-*+][ \t]+)?|[|;][ \t]*)\*{0,2}bears on\*{0,2}[ \t]*:\*{0,2}[ \t]*([^|\n]*)", re.I | re.M)
BID = re.compile(r"(?<![A-Za-z0-9_-])B\d+(?![A-Za-z0-9_-])")
FILLER = {"a", "an", "and", "any", "be", "is", "it", "need", "needed", "needs", "of", "or", "some", "the", "this", "would"}


class Belief(NamedTuple):
    ident: str
    line: int
    title: str
    text: str                      # the whole entry as written
    fields: dict[str, str]         # lower-case key -> value, continuation lines joined

    @property
    def label(self) -> str:
        words = self.fields.get("label", "").strip(" *_`.").lower().split()
        return words[0].strip(".,;") if words else ""


class Item(NamedTuple):
    ref: str
    extent: str | None             # None: no parentheses at all


def beliefs_present() -> bool:
    return bool(ctx.CFG["beliefs"]) and (ctx.ROOT / ctx.CFG["beliefs"]).is_file()


def fields_of(lines: list[str]) -> dict[str, str]:
    out, key, indent = {}, None, 0
    for ln in lines:
        if m := FIELD.match(ln):
            key, indent = m.group(2).lower(), len(m.group(1))
            out[key] = m.group(3).strip()
        elif key and ln.strip() and not ln.startswith("#"):
            item = re.match(r"^([ \t]*)[-*+][ \t]+(.*)$", ln)
            if item and len(item.group(1)) <= indent and not FIELD.match(ln):
                if out[key] or len(item.group(1)) < indent:   # a sibling item, not a nested list of this field
                    key = None
                    continue
            out[key] += ("; " if item and out[key] else " ") + (item.group(2) if item else ln).strip()
        else:
            key = None
    return {k: v.strip() for k, v in out.items()}


def belief_entries() -> list[Belief]:
    if not beliefs_present():
        return []
    text = mask_markdown((ctx.ROOT / ctx.CFG["beliefs"]).read_text(encoding="utf-8"), fences=True, comments=True)
    out, cur = [], None
    for n, ln in enumerate([*text.split("\n"), "# end"], 1):
        if not re.match(r"^#{1,2} ", ln):
            if cur:
                cur[3].append(ln)
            continue
        if cur:
            ident, line, title, body = cur
            out.append(Belief(ident, line, title, "\n".join(body).rstrip(), fields_of(body[1:])))
        m = BELIEF_HEADING.match(ln)
        cur = (m.group(1), n, (m.group(2) or "").strip(), [ln]) if m else None
    return out


def split_top(value: str) -> list[str]:
    """The comma- or semicolon-separated items of a value, those inside brackets and backticks kept whole."""
    out, depth, code, cur = [], 0, False, ""
    for ch in value:
        code ^= ch == "`"
        if not code:
            depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(ch, 0)
            if ch in ",;" and depth <= 0:
                out.append(cur)
                cur = ""
                continue
        cur += ch
    return [x.strip() for x in [*out, cur] if x.strip(" .")]


def items(value: str) -> list[Item]:
    """The evidence items of a `For:` / `Against:` value: "R57 (8 runs, one start), tests/test_x.py (every commit)"."""
    out = []
    for raw in split_top(value):
        text = re.sub(r"\[[^\]]*\]\(([^)\s]+)\)", r"\1", raw).strip().rstrip(".")
        if re.match(r"(?i)(?:none|nothing)\b|[-\u2013\u2014]$", text):
            continue
        m = re.match(r"^(.*?)[ \t]*\((.*)\)[^()]*$", text, re.S)
        ref, extent = (m.group(1), m.group(2).strip()) if m else (text, None)
        out.append(Item(ref.strip(" *`"), extent))
    return out


def ledger() -> dict[str, tuple[str, int, str, str]]:
    """{label: (file, line, title, body)} of every entry of the configured indexes."""
    out = {}
    for ix in ctx.CFG["indexes"]:
        for line, ident, heading, body in results_entries(ix["file"], ix["pattern"]):
            m = re.match(ix["pattern"], heading)
            title = m.group(2) if m.lastindex and m.lastindex >= 2 else heading.lstrip("# ")
            out[entry_label(ix, ident)] = (ix["file"], line, re.sub(r"\s*\([^()]*\)\s*$", "", title.strip()), body)
    return out


def bears_on(body: str) -> list[tuple[list[str], str | None]]:
    """One (belief ids, reason of "none") per `Bears on:` line of an entry; the reason is "" when none is given, and None
    when the line names beliefs."""
    out = []
    for m in BEARS.finditer(mask_markdown(body, fences=True, comments=True)):
        value = m.group(1).strip().strip("*` ")
        if none := re.match(r"(?i)none\b", value):
            out.append(([], value[none.end():].strip(" ()[]:;,.-\u2013\u2014")))
        else:
            out.append((BID.findall(re.sub(r"\([^()]*\)", "", value)), None))
    return out


def ledger_label(ref: str, schemes) -> str | None:
    """"R57" for a reference that is one ledger entry ("R57", "RESULTS 57", "D5"), else None."""
    found = ledger_refs(ref, schemes)
    if found and found[0][0] == 0 and found[0][1] == len(ref) and len(found[0][3]) == 1:
        return found[0][2] + found[0][3][0]
    return None


def path_part(ref: str) -> str | None:
    """The file a reference names, or None when it is not written like a path."""
    path = re.sub(r"(?::\d+(?:-\d+)?|::.*|#.*)$", "", ref)
    return path if " " not in path and ("/" in path or re.search(r"\.[A-Za-z][A-Za-z0-9]{0,4}$", path)) else None


def dangling(ref: str, schemes, entries: dict, known: set[str], runs: set[str] | None) -> bool:
    """True when a reference is no ledger entry, belief, existing path, URL or known run id."""
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", ref):
        return False
    if label := ledger_label(ref, schemes):
        return label not in entries
    if BID.fullmatch(ref):
        return ref not in known
    if path := path_part(ref):
        base = (ctx.ROOT / ctx.CFG["beliefs"]).parent
        return not ((ctx.ROOT / path).exists() or (base / path).exists())
    return not ref or " " in ref or runs is not None and ref not in runs


def stock(value: str) -> bool:
    """True when nothing is left of a value after its stock phrases (belief_stock_phrases) and filler words."""
    text = value.lower()
    for phrase in sorted(ctx.CFG["belief_stock_phrases"], key=len, reverse=True):
        text = re.sub(r"(?<![\w/])" + re.escape(phrase.lower()) + r"(?![\w/])", " ", text)
    return not [w for w in re.findall(r"\w+", text) if w not in FILLER]


class Weighing(NamedTuple):
    """What the ledgers say about one belief's evidence."""
    unweighed: list[str]                  # entries saying `Bears on:` it that its For/Against do not name
    corrected: list[tuple[str, str]]      # (evidence, correcting entry the belief does not name)
    supported: bool                       # at least one `For` item that nothing corrects


def weigh(all_beliefs: list[Belief], entries: dict) -> dict[str, Weighing]:
    schemes, found = ledger_schemes(), corrections()[0]
    bearing: dict[str, list[str]] = {}
    for label, (_f, _ln, _t, body) in entries.items():
        for ids, _reason in bears_on(body):
            for b in ids:
                bearing.setdefault(b, []).append(label)
    out = {}
    for b in all_beliefs:
        refs = {k: [ledger_label(i.ref, schemes) or i.ref for i in items(b.fields.get(k, ""))] for k in EVIDENCE}
        used = [r for k in EVIDENCE for r in refs[k]]
        # a correction is named when its id stands anywhere in the entry: in prose, in `code`, or as "RESULTS 59"
        named = set(used) | {prefix + n for _s, _e, prefix, nums in ledger_refs(b.text, schemes) for n in nums}
        named |= {c for r in used for c in found.get(r, {}) if re.search(r"(?<![A-Za-z0-9_-])" + re.escape(c) + r"(?![A-Za-z0-9_-])", b.text)}
        out[b.ident] = Weighing(
            unweighed=list(dict.fromkeys(x for x in bearing.get(b.ident, []) if x not in used)),
            corrected=[(r, c) for r in dict.fromkeys(used) for c in found.get(r, {}) if c not in named],
            supported=any(r not in found for r in refs["for"]))
    return out


def age(b: Belief) -> int | None:
    m = re.search(r"\d{4}-\d{2}-\d{2}", b.fields.get("checked", ""))
    try:
        return (datetime.date.today() - datetime.date.fromisoformat(m.group())).days if m else None
    except ValueError:
        return None


def belief_warnings(every: bool) -> list[str]:
    """One line per kind over BELIEFS.md and the `Bears on:` lines; nothing when the project has no beliefs file."""
    if not beliefs_present():
        return []
    f, table, entries = ctx.CFG["beliefs"], belief_entries(), ledger()
    schemes, known = ledger_schemes(), {b.ident for b in table}
    runs_file, run_ids = runs_index_ids()
    runs = run_ids if (ctx.ROOT / runs_file).exists() else None
    weighed = weigh(table, entries)
    twice, label, gone, bare, hollow, stale = [], [], [], [], [], []
    seen = set()
    for b in table:
        if b.ident in seen:
            twice.append(f"{b.ident} (line {b.line})")
        seen.add(b.ident)
        if b.label not in LABELS:
            label.append(f"{b.ident} ({b.label or 'no Label'})")
        # an overturned belief holds for nothing any more: it needs what overturned it, not its scope
        required = ["overturned by"] if b.label == "overturned" else ["holds for", "would change it"]
        hollow += [f"{b.ident} {k.capitalize()}" for k in required if stock(b.fields.get(k, ""))]
        for key in EVIDENCE:
            for item in items(b.fields.get(key, "")):
                if dangling(item.ref, schemes, entries, known, runs):
                    gone.append(f"{b.ident} {key.capitalize()}: {item.ref[:60]}")
                if key == "overturned by":
                    continue
                if item.extent is None:
                    bare.append(f"{b.ident} {key.capitalize()}: {item.ref[:60]}")
                elif stock(item.extent):
                    hollow.append(f"{b.ident} extent of {item.ref[:40]}")
        if b.label != "overturned":   # an overturned belief is a record: it is not re-checked
            days = age(b)
            if days is None:
                stale.append(f"{b.ident} (no Checked date)")
            elif days > ctx.CFG["verify_max_days"]:
                stale.append(f"{b.ident} ({days} days)")
    unknown, unreasoned = [], []
    for name, (file, line, _t, body) in entries.items():
        for ids, reason in bears_on(body):
            unknown += [f"{file}:{line} {name} -> {i}" for i in ids if i not in known]
            if reason == "" or reason is None and not ids:
                unreasoned.append(f"{file}:{line} {name}")
    corrected = [f"{b} {r} corrected by {c}" for b, w in weighed.items() for r, c in w.corrected]
    unweighed = [f"{b.ident} {x}" for b in table for x in weighed[b.ident].unweighed]
    unsupported = [b.ident for b in table if b.label == "established" and not weighed[b.ident].supported]
    live = sum(b.label != "overturned" for b in table)

    out = []

    def add(found: list[str], text: str) -> None:
        if found:
            out.append(f"{f}: {len(found)} {text}: {listed(list(dict.fromkeys(found)), every)}")

    add(twice, "belief id(s) used twice (give each belief its own B<n>)")
    add(label, "belief(s) without a Label of established, plausible, open or overturned")
    add(gone, "evidence reference(s) that do not exist (name a ledger id, B id, repo path, URL or run id)")
    add(bare, 'For/Against item(s) without their extent in parentheses, e.g. "R57 (8 runs, one start)"')
    add(unknown, "`Bears on:` line(s) naming a belief that does not exist (fix the id in a new entry, or add the belief)")
    add(unreasoned, "`Bears on:` line(s) that name neither a belief nor `none (<reason>)`")
    add(corrected, "belief(s) citing evidence that a later entry corrects, without naming it (weigh the correction, then name it)")
    add(unweighed, "entry(ies) that say `Bears on:` a belief and are not in its For/Against (weigh them there)")
    add(unsupported, "established belief(s) with no uncorrected For evidence (add some, or change the label)")
    add(hollow, "missing or stock value(s) in Holds for, Would change it or an extent (say what, concretely)")
    add(stale, f"belief(s) not checked for more than verify_max_days = {ctx.CFG['verify_max_days']} days (re-check, then set Checked)")
    if live > ctx.CFG["beliefs_max"]:
        out.append(f"{f}: {live} live beliefs, over beliefs_max = {ctx.CFG['beliefs_max']} (merge or retire some: nobody reads a long list)")
    return out


def needing_look() -> list[str]:
    """"B3 <title>: R64 not yet weighed" for each belief with something to look at, most urgent first: new or corrected
    evidence, then established ones without support, then overdue checks; established before plausible before open."""
    table = belief_entries()
    if not table:
        return []
    weighed = weigh(table, ledger())
    out = []
    for b in table:
        w, reasons, rank = weighed[b.ident], [], 3
        if w.unweighed:
            reasons.append(f"{', '.join(w.unweighed)} not yet weighed")
            rank = 0
        for ref, by in w.corrected:
            reasons.append(f"{ref} corrected by {by}")
            rank = min(rank, 0)
        if b.label == "established" and not w.supported:
            reasons.append("established with no uncorrected support")
            rank = min(rank, 1)
        days = age(b)
        if b.label != "overturned" and (days is None or days > ctx.CFG["verify_max_days"]):
            reasons.append("never checked" if days is None else f"not checked for {days} days")
            rank = min(rank, 2)
        if reasons:
            order = LABELS.index(b.label) if b.label in LABELS else len(LABELS)
            out.append(((rank, order, -len(w.unweighed) - len(w.corrected), int(b.ident[1:])), f"{b.ident} {b.title}: {'; '.join(reasons)}"))
    return [line for _k, line in sorted(out)]


def describe_belief(ident: str) -> str | None:
    """What `get B3` prints: the entry, then one line per piece of evidence with its title and correction mark."""
    table = belief_entries()
    b = next((x for x in table if x.ident == ident), None)
    if not b:
        return None
    entries, schemes, found = ledger(), ledger_schemes(), corrections()[0]
    titles = {x.ident: x.title for x in table}
    lines = [f"--- {ctx.CFG['beliefs']}:{b.line}", b.text]

    def about(ref: str) -> str:
        if label := ledger_label(ref, schemes):
            if label not in entries:
                return "not found"
            mark = f" [corrected by {', '.join(found[label])}]" if label in found else ""
            return entries[label][2][:100] + mark
        if ref in titles:
            return titles[ref][:100]
        path = path_part(ref)
        if path and (ctx.ROOT / path).is_file():
            return file_summary(path, {})[:100]
        return ""

    rows = [f"  {key.capitalize():<13} {i.ref} ({i.extent or 'no extent'}){': ' + text if (text := about(i.ref)) else ''}"
            for key in EVIDENCE for i in items(b.fields.get(key, ""))]
    rows += [f"  not yet weighed: {x}: {about(x)}" for x in weigh([b], entries)[b.ident].unweighed]
    return "\n".join(lines + (["", "Evidence:", *rows] if rows else []))
