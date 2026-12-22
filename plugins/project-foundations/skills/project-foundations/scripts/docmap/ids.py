"""Ids and ledger entries: id families (A1, L2, NB-H1) with their ambiguity and unresolved-id warnings (the `ids` command);
which ledger entry corrects which (`corrections`), and citations of corrected or missing entries."""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

from . import ctx
from .ctx import GENERATED_BLOCK, INLINE_CODE, RETIRED, git_out, git_run, mask_markdown, matches, self_cmd, tracked_files, under
from .lifecycle import append_only_log, doc_status, entry_dates, results_entries, results_index, runs_index_ids


ID_PAT = r"(?:[A-Z][A-Za-z0-9]*-)?[A-Z]+\d+(?:\.\d+)?[a-z]?"   # A1, H5f, R1.2, NB-H1
ID_HEADING = re.compile(r"^#{2,4}[ \t]+(" + ID_PAT + r")(?:[:.](?!\d)|[ \t]+[\u2014\u2013-](?=[ \t]))", re.M)   # "## A1: T", "## A1. T", "## A1 - T" (em/en dash too)
ID_BULLET = re.compile(r"^[-*][ \t]+(" + ID_PAT + r")[.:](?=\s|$)", re.M)
ID_CITE = re.compile(r"(?<![A-Za-z0-9_/-])(" + ID_PAT + r")(?![A-Za-z0-9_/-]|\.\d)")   # not NB-A1 for A1, not L2/3 for L2, not A1.2 for A1


def id_family(i: str) -> str:
    return re.sub(r"\d+(?:\.\d+)?[a-z]?$", "", i)


def id_key(i: str):
    m = re.match(r"(.*?)(\d+)(?:\.(\d+))?([a-z]?)$", i)
    return m.group(1), int(m.group(2)), int(m.group(3) or -1), m.group(4)


def id_range(ids, limit: int = 8) -> str:
    """'A1-A6' for runs of three or more consecutive plain ids of one family, the rest listed."""
    out, run = [], []
    plain = lambda i: re.fullmatch(r"(.*?[A-Z])(\d+)", i)
    for i in sorted(ids, key=id_key):
        p = plain(i)
        if p and run and plain(run[-1]).group(1) == p.group(1) and int(p.group(2)) == int(plain(run[-1]).group(2)) + 1:
            run.append(i)
            continue
        out += [f"{run[0]}-{run[-1]}"] if len(run) >= 3 else run
        run = [i] if p else []
        if not p:
            out.append(i)
    out += [f"{run[0]}-{run[-1]}"] if len(run) >= 3 else run
    return ", ".join(out[:limit]) + (f" (+{len(out) - limit} more)" if len(out) > limit else "")


def id_text(f: str) -> str:
    """A Markdown file without generated blocks, code fences and HTML comments; removed spans keep their line breaks,
    so line numbers still match the file."""
    return mask_markdown((ctx.ROOT / f).read_text(encoding="utf-8", errors="replace"), fences=True, comments=True)


def table_ids(text: str) -> list[str]:
    """First-column ids of Markdown tables whose header's first cell is `id`."""
    ids, in_table, id_col = [], False, False
    for ln in text.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            in_table = False
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not in_table:
            in_table, id_col = True, cells[0].strip("*` ").lower() == "id"
        elif id_col and not re.fullmatch(r"[\s:|-]+", s) and re.fullmatch(ID_PAT, c := cells[0].strip("*`[] ")):
            ids.append(c)
    return ids


def defined_ids(text: str) -> set[str]:
    """Ids a file defines (heading, bullet or id-table row) in a family it really numbers: two ids, or <family>1."""
    raw = set(ID_HEADING.findall(text)) | set(ID_BULLET.findall(text)) | set(table_ids(text))
    fams = defaultdict(set)
    for i in raw:
        fams[id_family(i)].add(i)
    return {i for fam, ids in fams.items() if len(ids) >= 2 or fam + "1" in ids for i in ids}


def index_ids(path: str, text: str) -> set[str]:
    """Ids the configured `indexes` define in this file: their `pattern`'s first group, where it looks like an id."""
    out = set()
    for ix in ctx.CFG["indexes"]:
        if ix["file"] == path:
            try:
                out |= {m.group(1) for m in re.finditer(ix["pattern"], text, re.M) if m.groups() and re.fullmatch(ID_PAT, m.group(1))}
            except re.error:
                pass
    return out


def id_scope(f: str) -> str:
    """The workstream subtree an id lives in: docs/<group>/<slug>/ below docs/, else the file's folder."""
    parts = Path(f).parts
    if parts[0] == "docs" and len(parts) >= 4:
        return "/".join(parts[:3]) + "/"
    d = Path(f).parent.as_posix()
    return "./" if d == "." else d + "/"


def id_files(files: list[str]) -> list[str]:
    """Markdown the id check reads: not generated, archived, superseded or historical, throwaway or under verify/."""
    out = []
    for f in files:
        if not f.endswith(".md") or f == ctx.CFG["map"] or matches(f, ctx.CFG["id_scan_exempt"]) or under(f, ctx.CFG["archive_dir"]):
            continue
        if Path(f).name.startswith("_") or "verify" in Path(f).parts[:-1]:
            continue
        if (st := doc_status(f)) and st[0] in ("superseded", "historical"):
            continue
        out.append(f)
    return out


def cite_exempt(i: str) -> bool:
    for e in ctx.CFG["id_cite_exempt"]:
        try:
            if i == e or re.fullmatch(e, i):
                return True
        except re.error:
            pass
    return False


def id_analysis(files: list[str]):
    """(defs {id: files}, ambiguous {id: scopes}, cites {(file, family): ids}, lines {(file, family): [(line, id)]}): ids
    defined in several scopes, and the files outside all of them that cite such an id bare, on a line that names none of
    the defining folders. Ids are read with code spans and URLs removed; the folder names on the raw line, so a slug in
    backticks (`docs/writeups/x/`) still counts."""
    texts = {f: id_text(f) for f in id_files(files)}
    defs = defaultdict(set)
    for f, t in texts.items():
        for i in defined_ids(t) | index_ids(f, t):
            defs[i].add(f)
    ambiguous = {i: sorted({id_scope(f) for f in fs}) for i, fs in defs.items() if len({id_scope(f) for f in fs}) > 1}
    cites, lines = defaultdict(set), defaultdict(list)
    for f, t in (texts.items() if ambiguous else []):
        if append_only_log(f):   # history: its entries are never edited, so a bare citation there cannot be fixed
            continue
        scope = id_scope(f)
        bare = re.sub(r"https?://\S+", "", re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", t)).splitlines()   # same line count as t
        for n, (raw, ln) in enumerate(zip(t.splitlines(), bare), 1):
            for i in sorted(set(ID_CITE.findall(ln)) & ambiguous.keys(), key=id_key):
                slugs = [s.rstrip("/").rsplit("/", 1)[-1] for s in ambiguous[i] if s != "./"]
                if scope in ambiguous[i] or cite_exempt(i) or any(re.search(r"(?<![\w-])" + re.escape(s) + r"(?![\w-])", raw, re.I) for s in slugs):
                    continue
                cites[(f, id_family(i))].add(i)
                lines[(f, id_family(i))].append((n, i))
    return defs, ambiguous, cites, lines


def id_warnings(files: list[str]) -> list[str]:
    """One warning per id family cited bare outside its defining folders; `ids FAMILY` lists every citation."""
    _, _ambiguous, cites, _lines = id_analysis(files)
    by_fam = defaultdict(set)
    for f, fam in cites:
        by_fam[fam].add(f)
    out = []
    for fam, fs in sorted(by_fam.items()):
        fs = sorted(fs)
        where = f"in {len(fs)} file{'' if len(fs) == 1 else 's'} ({'e.g. ' if len(fs) > 2 else ''}{', '.join(fs[:2])})"
        out.append(f"{fam} ids cited bare {where}: tag them or name the folder; `python {self_cmd()} ids {fam}` lists them")
    return out


TYPED_ID_DEF_HEADING = re.compile(r"^#{2,4}[ \t]+([A-Z][A-Za-z0-9_-]*\d+(?:\.\d+)?[a-z]?)(?:[:.\s\u2014\u2013-]|$)", re.M)
TYPED_ID_DEF_BULLET = re.compile(r"^[-*][ \t]+([A-Z][A-Za-z0-9_-]*\d+(?:\.\d+)?[a-z]?)(?:[.:]|\s|$)", re.M)


def typed_id_warnings(files: list[str]) -> list[str]:
    """Warn when a cited id of a configured `id_resolve` prefix has no definition in the docs (O26).
    Skips prefixes already verified by CFG['indexes'] so D-ids are never double-reported."""
    prefixes = [str(p).strip().rstrip("-") for p in (ctx.CFG.get("id_resolve") or []) if str(p).strip()]
    if not prefixes:
        return []
    covered = set()
    for ix in ctx.CFG["indexes"]:
        if "ids" in ix and (ctx.ROOT / ix["file"]).exists():
            lbl = id_label(ix["ids"])
            if lbl.endswith("<n>"):
                covered.add(lbl[:-3].rstrip("-"))
    active = [p for p in dict.fromkeys(prefixes) if p not in covered]
    if not active:
        return []
    md_files = [f for f in files if f.endswith(".md") and f != ctx.CFG["map"] and not under(f, ctx.CFG["archive_dir"])]
    defined: set[str] = set()
    for f in md_files:
        t = id_text(f)
        defined |= set(TYPED_ID_DEF_HEADING.findall(t)) | set(TYPED_ID_DEF_BULLET.findall(t)) | set(table_ids(t)) | index_ids(f, t)
    res_path, res_pat = results_index()
    for _ln, entry_id, _head, _body in results_entries(res_path, res_pat):
        defined.add(f"R{entry_id}")
        defined.add(f"R-{entry_id}")
    _runs_file, run_ids = runs_index_ids()
    defined |= run_ids
    pats = [re.compile(r"(?<![A-Za-z0-9_/-])(" + re.escape(p) + r"-?\d+(?:\.\d+)?[a-z]?)(?![A-Za-z0-9_/-]|\.\d)") for p in active]
    out = []
    for f in dict.fromkeys(md_files + (["AGENTS.md"] if (ctx.ROOT / "AGENTS.md").exists() else [])):
        if matches(f, ctx.CFG["id_missing_exempt"]):
            continue
        t = id_text(f)
        t = re.sub(r"https?://\S+", "", re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", t))
        missing = sorted({ref for pat in pats for ref in pat.findall(t) if ref not in defined and not cite_exempt(ref)})
        for ref in missing:
            out.append(f"{f}: cites {ref}, which has no definition in the docs")
    return out


def id_label(ids_re: str) -> str:
    """'A<n>' for an index's `ids` regex such as `\\bA[1-9]\\d*\\b`; the regex itself when it is not that simple."""
    core = ids_re.removeprefix("\\b").removesuffix("\\b")
    fam = re.sub(r"(?:\[[^\]]*\]|\\d)(?:[*+]|\{[^}]*\})?", "", core)
    return fam + "<n>" if re.fullmatch(r"[\w-]+", fam) else ids_re


# ---------------------------------------------------------------- ledger entries: corrections and citations
ENTRY_NUM = r"\d+[a-z]?(?![A-Za-z0-9_])"
NOT_A_COUNT = (r"(?!-[A-Za-z]|-\d{2}-\d{2}|[.,]\d|\s*%|\s+(?:of|ms|s|steps?|runs?|seeds?|cells?|percent|times|x)\b"   # "RESULTS 30, 4 of 5",
               r"|\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?"
               r"|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b)")   # "RESULTS 100, 2026-12-17", "R5, 12 May"
CORRECTION_LEAD = re.compile(r"[*_\s]*Corrections?\s+(to|of|from)\b")
CORRECTION_FIELD = re.compile(r"^(\s*)(?:[-*+]\s+)?\*{0,2}(?:Corrects|Weakens|Supersedes)\*{0,2}\s*:\*{0,2}(.*)$")
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+")
CORRECTION_WORDS = 200   # characters of the later entry's own words that `get` prints for one correction


def entry_label(ix: dict, ident: str) -> str:
    """How an entry of an index is cited: R<n> for a RESULTS log numbered without ids, else the id itself."""
    return f"R{ident}" if "ids" not in ix and "RESULTS" in ix["file"] else ident


def label_key(label: str) -> tuple[str, int, str]:
    m = re.match(r"(\D*)(\d*)(.*)", label)
    return m.group(1), int(m.group(2) or 0), m.group(3)


def ledger_schemes(r_ids: bool = True) -> list[tuple[str, re.Pattern, str]]:
    """(label prefix, what opens a citation, what may precede a further number of the same list) for every ledger:
    "RESULTS 50 and 54" and "R50, R54" for the results log (R<n> only when r_ids), "D5" for an index with such ids."""
    out = []
    for ix in ctx.CFG["indexes"]:
        if "ids" in ix:
            lbl = id_label(ix["ids"])
            if lbl.endswith("<n>"):
                pre = re.escape(lbl[:-3])
                out.append((lbl[:-3], re.compile(r"(?<![A-Za-z0-9_/-])" + pre + r"(?=\d)"), pre))
        elif "RESULTS" in ix["file"]:
            again = r"(?:RESULTS\s+)?(?:R(?=\d))?"
            out.append(("R", re.compile(r"\bRESULTS\s+(?:R(?=\d))?"), again))
            if r_ids:
                out.append(("R", re.compile(r"(?<![A-Za-z0-9_/.-])R(?=\d)"), again))
    return out


def number_list(text: str, pos: int, again: str) -> tuple[list[str], int]:
    """The entry numbers listed from `pos` ("50 and 54", "24-32", "8, 44, 46/49"; ranges expanded) and where the list ends."""
    first = re.compile(ENTRY_NUM).match(text, pos)
    if not first:
        return [], pos
    nums, end = [first.group()], first.end()
    rng = re.compile(r"\s*[-\u2013\u2014]\s*" + again + "(" + ENTRY_NUM + ")")
    sep = re.compile(r"\s*(?:,\s*and\b|,|\band\b|&|/|\+)\s*(?:to\s+)?" + again + "(" + ENTRY_NUM + ")" + NOT_A_COUNT)
    while True:
        if (m := rng.match(text, end)) and nums[-1].isdigit() and m.group(1).isdigit() and int(m.group(1)) > int(nums[-1]):
            lo, hi = int(nums[-1]), int(m.group(1))
            nums += [str(k) for k in range(lo + 1, min(hi, lo + 1000) + 1)]   # a typo such as "3-30000" stays bounded
        elif m := sep.match(text, end):
            nums.append(m.group(1))
        else:
            return nums, end
        end = m.end()


def ledger_refs(text: str, schemes) -> list[tuple[int, int, str, list[str]]]:
    """(start, end, prefix, numbers) of every ledger citation in `text`, in order, none inside another."""
    found = []
    for prefix, head, again in schemes:
        for m in head.finditer(text):
            nums, end = number_list(text, m.end(), again)
            if nums:
                found.append((m.start(), end, prefix, nums))
    out, last = [], 0
    for ref in sorted(found, key=lambda r: (r[0], -r[1])):
        if ref[0] >= last:
            out.append(ref)
            last = ref[1]
    return out


def cut_lead(text: str, colon: bool) -> int:
    """Where the opening phrase of a title or item ends: the first ";", sentence end or (colon) ":" outside brackets and code."""
    flat = INLINE_CODE.sub(lambda m: "x" * len(m.group()), text)
    depth = 0
    for i, ch in enumerate(flat):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif depth <= 0 and (ch == ";" or colon and ch == ":" or ch == "." and re.match(r"\.(?:\s+[A-Z]|\s*$)", flat[i:])):
            return i
    return len(text)


def one_line_words(text: str) -> str:
    s = " ".join(text.replace("**", "").split()).strip(" *_:")
    return s if len(s) <= CORRECTION_WORDS else s[:CORRECTION_WORDS - 3].rsplit(" ", 1)[0] + "..."


def correction_targets(lead: str, schemes) -> tuple[list[str], int]:
    """The entries a phrase "Correction(s) to|of|from ... RESULTS n" names, and where its list ends. Between the
    preposition and the ids only a path to them is allowed (nothing, or words ending in "of", "to", "in" or ":"), so
    "Correction to the script used since RESULTS 4" names none; "from" needs such words ("from X's review of ...")."""
    m = CORRECTION_LEAD.match(lead)
    refs = ledger_refs(lead, schemes) if m else []
    refs = [r for r in refs if r[0] >= m.end()] if m else []
    if not refs:
        return [], 0
    gap = lead[m.end():refs[0][0]].strip()
    if not (re.search(r"(?:\b(?:of|to|in)|:)$", gap) or not gap and m.group(1) != "from"):
        return [], 0
    targets, end = [], refs[0][0]
    for start, stop, prefix, nums in refs:
        if targets and not re.fullmatch(r"\s*(?:,|and|&|,\s*and)?\s*(?:to\s+)?", lead[end:start]):
            break
        targets += [prefix + n for n in nums]
        end = stop
    return targets, end


def body_blocks(lines: list[str]):
    """(first line, kind, content) of the list items, subheadings and paragraphs of an entry, wrapped lines joined."""
    cur, kind = [], ""
    for ln in [*lines, ""]:
        s = ln.strip()
        item = LIST_ITEM.match(ln)
        if cur and (not s or item or s.startswith(("#", "|")) or kind == "head"):
            yield cur[0], kind, " ".join([LIST_ITEM.sub("", cur[0], count=1).lstrip("# "), *(c.strip() for c in cur[1:])]).strip()
            cur = []
        if s:
            if not cur:
                kind = "item" if item else "head" if s.startswith("#") else "para"
            cur.append(ln)


def field_targets(value: str, schemes) -> list[tuple[list[str], str]]:
    """[(labels, words)] of a `Corrects:` / `Weakens:` / `Supersedes:` value: "R54 (what changed), RESULTS 50 and 52 (...)"."""
    out, pos, prefix, again = [], 0, None, None
    while True:
        pos = re.compile(r"(?:\s|[,;&+/*_.]|\band\b)*").match(value, pos).end()
        hit = next(((p, a, m.end()) for p, head, a in schemes if (m := head.match(value, pos))), None)
        if hit:
            prefix, again, at = hit
        elif prefix == "R":
            at = pos   # "RESULTS 54 (x), 50 (y)"
        else:
            break
        nums, end = number_list(value, at, again)
        if not nums:
            break
        words, rest = "", re.compile(r"[*_\s]*\(").match(value, end)
        if rest:
            depth, i = 1, rest.end()
            while i < len(value) and depth:
                depth += {"(": 1, ")": -1}.get(value[i], 0)
                i += 1
            words, end = value[rest.end():i - (0 if depth else 1)], i
        elif tail := re.compile(r"\s*(?::|\s[-\u2013\u2014]\s)\s*").match(value, end):
            words, end = value[tail.end():], len(value)
        out.append(([prefix + n for n in nums], words))
        pos = end
    return out


IGNORED_PAIR = re.compile(r"\s*(\S+)\s+by\s+(\S+)\s*")   # a `corrections_ignore` item: "R30 by R33"


def corrections() -> tuple[dict[str, dict[str, str]], list[str]]:
    """({corrected entry: {correcting entry: its words about it}}, problems) over every ledger in `indexes`, without the
    pairs of `corrections_ignore`. The one place this is read (`get`, `find`, `pack`, the index rows and `check` all use it)."""
    found, problems = stated_corrections()
    for item in ctx.CFG["corrections_ignore"]:
        if m := IGNORED_PAIR.fullmatch(str(item)):
            found.get(m.group(1), {}).pop(m.group(2), None)
    return {t: s for t, s in found.items() if s}, problems


def unknown_ignores() -> list[str]:
    """The `corrections_ignore` items that are no "<entry> by <entry>" pair that the ledgers state (a typo, or an entry
    that no longer names the other)."""
    if not ctx.CFG["corrections_ignore"]:
        return []
    found = stated_corrections()[0]
    return [str(item) for item in ctx.CFG["corrections_ignore"]
            if not ((m := IGNORED_PAIR.fullmatch(str(item))) and m.group(2) in found.get(m.group(1), {}))]


def stated_corrections() -> tuple[dict[str, dict[str, str]], list[str]]:
    """What the ledgers say, as `corrections` returns it, nothing left out. Two forms: a field line in the later
    entry (`- **Corrects:** R54 (what changed)`; Weakens, Supersedes), and wording that starts a title, subheading, list
    item or emphasised paragraph with "Correction(s) to|of|from ... RESULTS 50 and 54". An entry corrects only an earlier
    one (across ledgers: not one dated after it); a field that names anything else is reported in `problems`."""
    schemes = ledger_schemes()
    ledgers = []   # (ix, entries), entries = [(line, id, heading, body)]
    for ix in ctx.CFG["indexes"]:
        ledgers.append((ix, results_entries(ix["file"], ix["pattern"])))
    known = {entry_label(ix, ident): (ix["file"], max(entry_dates(heading), default=""))
             for ix, entries in ledgers for _ln, ident, heading, _b in entries}
    found, rank, problems = defaultdict(dict), {}, []

    def earlier(target: str, source: str) -> bool:
        if target not in known:
            return False
        if known[target][0] == known[source][0]:
            return label_key(target)[1:] < label_key(source)[1:]
        a, b = known[target][1], known[source][1]
        return not (a and b) or a <= b

    def add(target: str, source: str, words: str, strength: int) -> None:
        if earlier(target, source) and strength > rank.get((target, source), 0):
            found[target][source], rank[(target, source)] = one_line_words(words), strength

    for ix, entries in ledgers:
        for line, ident, heading, body in entries:
            source = entry_label(ix, ident)
            m = re.match(ix["pattern"], heading)
            title = m.group(2) if m.lastindex and m.lastindex >= 2 else heading.lstrip("# ")
            lead = title[:cut_lead(title, colon=False)]
            targets, end = correction_targets(lead, schemes)
            if targets:
                tail = re.sub(r"^[*_ ]*(?:\([^()]*\)\s*(?=:))?", "", title[end:])   # "... 5 (review, date): what"
                for t in targets:
                    add(t, source, tail[1:] if tail.startswith(":") else title, 1)
            lines = mask_markdown(body, fences=True, comments=True).split("\n")[1:]
            own = []   # list items that start by naming an entry ("RESULTS 91: the sign test is nominal"), or qualify one
            for _first, kind, text in body_blocks(lines):
                em = re.match(r"(\*\*|\*|__|_)(.+?)\1", text)
                if CORRECTION_LEAD.match(text) and (kind != "para" or em):
                    span = em.group(2) if em else text
                    stop = cut_lead(span, colon=True)
                    words = text[em.end():] if em else text[stop + 1:]
                    for t in correction_targets(span[:stop], schemes)[0]:
                        add(t, source, words if words.strip(" *_:.") else span[stop + 1:].strip() or title, 3)
                    continue
                named = re.sub(r"^[*_]*(?:Qualification (?:of|to) )?", "", text)
                if kind == "item" and (refs := ledger_refs(named, schemes)) and refs[0][0] == 0:
                    rest = named[refs[0][1]:]
                    about = refs if "Qualification" in text[:len(text) - len(named)] else refs[:1]
                    own.append(([r[2] + n for r in about for n in r[3]],   # "RESULTS 10's runs ..." keeps its subject
                                named if rest.startswith(("'", "\u2019")) else rest.lstrip("*_ ,:")))
            for labels, words in own:
                for t in labels:
                    if source in found.get(t, {}):   # a detail of a correction already found, never a new one
                        add(t, source, words, 2)
            raw = body.split("\n")
            for i, ln in enumerate(mask_markdown(body, fences=True, comments=True).split("\n")):
                if not (f := CORRECTION_FIELD.match(ln)):
                    continue
                value = f.group(2)
                for more in raw[i + 1:]:
                    if not more.strip() or len(more) - len(more.lstrip()) <= len(f.group(1)):
                        break
                    value += " ; " + LIST_ITEM.sub("", more, count=1).strip() if LIST_ITEM.match(more) else " " + more.strip()
                for labels, words in field_targets(value, schemes):
                    for t in labels:
                        add(t, source, words.strip() or title, 4)
                        if not earlier(t, source):
                            problems.append(f"{ix['file']}:{line + i}: {source} -> {t}")
    order = lambda d: dict(sorted(d.items(), key=lambda kv: label_key(kv[0])))
    return {t: order(s) for t, s in found.items()}, problems


def corrected_mark(found: dict, label: str) -> str:
    """" [corrected by R59]" for a corrected entry, "" for any other."""
    by = found.get(label)
    return f" [corrected by {', '.join(by)}]" if by else ""


def correction_lines(found: dict, label: str) -> list[str]:
    """One `CORRECTED by R59: ...` line per correcting entry, saying so when that one was corrected in turn (followed to the end)."""
    out = []
    for source, words in found.get(label, {}).items():
        chain, queue, seen = [], [source], {source}
        while queue:
            x = queue.pop(0)
            for y in found.get(x, {}):
                chain.append(f"{x} is itself corrected by {y}")
                if y not in seen:
                    seen.add(y)
                    queue.append(y)
        out.append(f"CORRECTED by {source}: {words}" + (f"  ({'; '.join(chain)}: `get` it too)" if chain else ""))
    return out


def entry_at(path: str, line: int) -> str | None:
    """The label of the ledger entry that holds this line of a file, or None."""
    for ix in ctx.CFG["indexes"]:
        if ix["file"] == path:
            for start, ident, _h, body in reversed(results_entries(path, ix["pattern"])):
                if start <= line:
                    return entry_label(ix, ident) if line <= start + body.count("\n") else None
    return None


def live_docs(files: list[str]) -> list[str]:
    """Markdown whose ledger citations are expected to hold today: no append-only log, generated, retired or archived
    file, kept record (archive_keep) or id_missing_exempt match."""
    skip = ctx.CFG["id_missing_exempt"] + ctx.CFG["archive_keep"] + ctx.CFG["link_exempt"]
    return [f for f in files if f.endswith(".md") and f not in (ctx.CFG["map"], ctx.CFG["facts_out"]) and not append_only_log(f)
            and not under(f, ctx.CFG["archive_dir"]) and not matches(f, skip)
            and not ((st := doc_status(f)) and st[0] in RETIRED)]


def doc_blocks(path: str):
    """(first line, text) of each paragraph, list item, table row and heading of a doc; generated blocks, code fences
    and HTML comments masked."""
    text = mask_markdown((ctx.ROOT / path).read_text(encoding="utf-8", errors="replace"), fences=True, comments=True)
    cur, start = [], 0
    for n, ln in enumerate([*text.split("\n"), ""], 1):
        s = ln.strip()
        if cur and (not s or s.startswith(("|", "#")) or LIST_ITEM.match(ln) or cur[-1].lstrip().startswith(("|", "#"))):
            yield start, "\n".join(cur)
            cur = []
        if s:
            start = start if cur else n
            cur.append(ln)


QUALIFIER_BEFORE = re.compile(r"(?:`(?P<a>[A-Za-z][\w.-]*)`(?:['\u2019]s)?|\b(?P<b>[A-Za-z][\w.-]*_[\w.-]*\w)(?:['\u2019]s)?"
                              r"|\b(?P<c>[A-Za-z][\w-]*)['\u2019]s|\bits)\s+$")
QUALIFIER_AFTER = re.compile(r"^\s*(?:there\b|(?:of|in|from)\s+(?:the\s+)?(?:`(?P<a>[A-Za-z][\w-]*)`|(?P<b>[A-Za-z][\w-]*_[\w-]+)(?![\w./])))")


def qualifier(text: str, start: int, end: int) -> str | None:
    """The other repository a citation is attributed to ("`x` RESULTS 2", "RESULTS 2 of x_v1", "its RESULTS 2"; "" when
    unnamed), or None for a citation of this project's ledger."""
    m = QUALIFIER_BEFORE.search(text[max(0, start - 80):start]) or QUALIFIER_AFTER.match(text[end:end + 80])
    if not m:
        return None
    name = next((v for v in m.groupdict().values() if v), "")
    return None if name.casefold() in (ctx.ROOT.resolve().name.casefold(), "results") else name


def cited(text: str, schemes):
    """(start, prefix, numbers, qualifier) of the ledger citations of a block, those inside inline code left out."""
    spans = [m.span() for m in INLINE_CODE.finditer(text)]
    for start, end, prefix, nums in ledger_refs(text, schemes):
        if not any(a <= start < b for a, b in spans):
            yield start, prefix, nums, qualifier(text, start, end)


def own_ids(path: str) -> set[str]:
    """The ids a doc numbers itself (headings, "X1." bullets, id tables) in a family it starts at 1: a roadmap's or a
    review's R1, R2, ... are not citations of the ledger. A bullet that only opens with "R54:" starts no family."""
    text = id_text(path)
    raw = set(ID_HEADING.findall(text)) | set(ID_BULLET.findall(text)) | set(table_ids(text))
    families = {id_family(i) for i in raw if i == id_family(i) + "1"}
    return {i for i in raw if id_family(i) in families}


def uncorrected_citations(files: list[str], found: dict) -> list[str]:
    """"file:line R54 without R59" for each live-doc citation of a corrected entry whose paragraph, table row or list
    item does not also name every entry that corrects it."""
    if not found:
        return []
    schemes, out = ledger_schemes(), []
    for f in live_docs(files):
        if f == ctx.CFG["beliefs"]:   # its own, stricter rule: the belief must name the correction (beliefs.py)
            continue
        if re.search(r"\d{4}-\d{2}-\d{2}", Path(f).name):   # a record of a day ("review_2026-12-22.md"): it is not rewritten
            continue
        local = None
        for first, text in doc_blocks(f):
            refs = [r for r in cited(text, schemes) if r[3] is None]
            named = {prefix + n for _s, _e, prefix, nums in ledger_refs(text, schemes) for n in nums}   # inline code counts
            for start, prefix, nums, _q in refs:
                for label in (prefix + n for n in nums):
                    missing = [c for c in found.get(label, {}) if c not in named]
                    if not missing or cite_exempt(label):
                        continue
                    local = {id_family(i) for i in own_ids(f)} if local is None else local
                    if prefix in local:
                        continue
                    out.append(f"{f}:{first + text[:start].count(chr(10))} {label} without {', '.join(missing)}")
    return list(dict.fromkeys(out))


def unpushed_messages() -> list[tuple[str, str]]:
    """(short id, message) of the commits not on the upstream branch yet; without an upstream, of the last results_cite_commits."""
    up = git_run("rev-parse", "--verify", "--quiet", "@{upstream}")
    span = ["@{upstream}..HEAD"] if up is not None and up.returncode == 0 else ["-n", str(ctx.CFG["results_cite_commits"])]
    out = git_out("log", "--format=%h%x1f%B%x1e", *span)
    return [tuple(c.strip("\n").split("\x1f", 1)) for c in out.split("\x1e") if "\x1f" in c]


def missing_result_citations(files: list[str]) -> list[str]:
    """"where RESULTS 140" for each live doc or unpushed commit message citing a RESULTS entry that does not exist.
    R<n> counts only when the log itself cites entries that way (or id_resolve lists R). Left out: a number attributed to
    another repository anywhere, a block that names such a repository, an R<n> some doc numbers itself (`own_ids`)."""
    path, pattern = results_index()
    entries = results_entries(path, pattern)
    if not entries or any("ids" in ix for ix in ctx.CFG["indexes"] if ix["file"] == path):
        return []   # an index with ids is checked by the cited-ids rule
    numbers = {m.group() for _l, i, _h, _b in entries if (m := re.match(r"\d+", i))}
    log = GENERATED_BLOCK.sub("", (ctx.ROOT / path).read_text(encoding="utf-8", errors="replace"))
    resolved = "R" in [str(p).rstrip("-") for p in ctx.CFG["id_resolve"]]   # then typed_id_warnings reports docs' R<n>
    r_ids = resolved or any(m in numbers for m in re.findall(r"(?<![A-Za-z0-9_/.-])R(\d+)\b", log))
    schemes = [s for s in ledger_schemes(r_ids) if s[0] == "R"]
    if not schemes:
        return []
    md = [f for f in files if f.endswith(".md") and f != ctx.CFG["map"]]
    defined = {i for f in md if f != path for i in own_ids(f)}
    live, commits = set(live_docs(files)), unpushed_messages()
    blocks = [(f, f in live, first, text) for f in md for first, text in doc_blocks(f)]
    blocks += [(f"commit {sha}", True, 0, text) for sha, msg in commits for text in re.split(r"\n\s*\n", msg)]
    hits, foreign, names = [], set(), set()
    for where, flag, first, text in blocks:
        for start, _prefix, nums, repo in cited(text, schemes):
            gone = [n for n in nums if re.match(r"\d+", n).group() not in numbers]   # "48a" is part (a) of entry 48
            if repo is not None:
                foreign.update(nums)
                if gone and repo:
                    names.add(repo)
                continue
            as_r = not text.startswith("RESULTS", start)
            for n in gone:
                label = f"R{n}" if as_r else f"RESULTS {n}"
                if flag and not (as_r and (resolved and not where.startswith("commit ") or f"R{n}" in defined)) and not cite_exempt(f"R{n}"):
                    hits.append((f"{where}:{first + text[:start].count(chr(10))}" if first else where, n, label, text))
    named = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, names)) + r")(?![\w-])") if names else None
    return list(dict.fromkeys(f"{where} {label}" for where, n, label, text in hits
                              if n not in foreign and not (named and named.search(text))))


def cmd_ids(args):
    """Every id family (the letters before the number, with any folder tag), where its ids are defined, and the files
    that cite an id defined in several folders without saying which; families with such ids first. With a FAMILY
    argument: that family only, with every bare citation as file:line."""
    defs, ambiguous, cites, lines = id_analysis(tracked_files())
    fams = defaultdict(dict)
    for i, fs in defs.items():
        fams[id_family(i)][i] = fs
    citers = defaultdict(set)
    for (f, fam), _ids in cites.items():
        citers[fam].add(f)
    if args and args[0] not in fams:
        sys.exit(f"ids: no family {args[0]!r}; families: {', '.join(sorted(fams)) or 'none'}")
    for fam in sorted(fams, key=lambda f: (-sum(i in ambiguous for i in fams[f]), f)):
        if args and fam != args[0]:
            continue
        ids = fams[fam]
        scopes = sorted({id_scope(f) for fs in ids.values() for f in fs})
        print(f"{fam:<8} {len(ids):3d} id(s) in {len(scopes)} place(s): {', '.join(scopes[:4])}{', ...' if len(scopes) > 4 else ''}")
        amb = [i for i in ids if i in ambiguous]
        if amb:
            places = sorted({s for i in amb for s in ambiguous[i]})
            print(f"         defined in several places: {id_range(amb)} ({', '.join(places[:4])}{', ...' if len(places) > 4 else ''})")
            bare = sorted(f for f in citers[fam])
            print("         cited bare in: " + (", ".join(bare[:6]) + (", ..." if len(bare) > 6 else "") if bare else "nowhere outside those places"))
            if args:
                for (f, fm), hits in sorted(lines.items()):
                    if fm == fam:
                        for n, i in hits:
                            print(f"           {f}:{n}  {i}")
    if not fams:
        print("no ids defined (headings `## A1:` / `## A1 - T`, bullets `- A1.`, or the first column of an `id` table)")
