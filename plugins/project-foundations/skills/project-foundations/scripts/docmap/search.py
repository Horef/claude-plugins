"""`find` and `get`: where something already is (code, workflows, names, decisions, other docs, sibling repos), and one entry by its id or name."""
from __future__ import annotations

import re
import sys
from pathlib import Path

from . import beliefs, names
from .ctx import RETIRED, git_run, mask_markdown, self_cmd, tracked_files, under
from . import ctx
from .docs import doc_entries, find_tier, load_structured
from .ids import corrected_mark, correction_lines, corrections, entry_at, id_label
from .lifecycle import doc_status
from .nearest import Index, is_test_unit


FEW_HITS = 5   # per section before "+N more"; --all, --code and --docs lift it
FIND_USAGE = "usage: docmap.py find WORDS [--all | --code | --docs]"


def cmd_get(args):
    """Print only the requested entries, so nobody has to read a whole log to see one decision. An id is looked up in the
    configured index whose `ids` regex matches it (by that index's `pattern`); D<n>, R<n>, B<n> (beliefs), worklog dates
    and names (NAMES.md) work too."""
    files = {"D": "docs/DECISIONS.md", "R": "docs/RESULTS.md"}
    for ix in ctx.CFG["indexes"]:
        if "DECISIONS" in ix["file"]:
            files["D"] = ix["file"]
        elif "RESULTS" in ix["file"]:
            files["R"] = ix["file"]
    worklogs = [ctx.CFG["worklog"]] + sorted(p.relative_to(ctx.ROOT).as_posix() for p in (ctx.ROOT / ctx.CFG["worklog_dir"]).glob("*.md")) \
        if (ctx.ROOT / ctx.CFG["worklog_dir"]).is_dir() else [ctx.CFG["worklog"]]
    found = corrections()[0]
    if len(args) > 1 and (joined := names.describe_name(" ".join(args))):   # `get floor twin`, unquoted
        print(joined)
        return
    for want in args:
        ix = next((ix for ix in ctx.CFG["indexes"] if "ids" in ix and re.fullmatch(ix["ids"], want)), None)
        if ix:
            path = ix["file"]
            line_re = re.compile(ix["pattern"])
            hit_ok = lambda first, want=want, line_re=line_re: (m := line_re.match(first)) is not None and m.group(1) == want
        elif m := re.match(r"^([DR])(\d+[a-z]?)$", want):
            path = files[m.group(1)]
            key = want if m.group(1) == "D" else m.group(2)
            pat = re.compile(rf"^#{{2,3}} {re.escape(key)}\.(?!\d)")
            hit_ok = lambda first, pat=pat: pat.match(first) is not None
        elif re.match(r"^\d{4}-\d{2}-\d{2}$", want):
            path, pat = None, re.compile(rf"^#{{2,3}} .*{re.escape(want)}")
            hit_ok = lambda first, pat=pat: pat.match(first) is not None
        elif re.fullmatch(r"B\d+", want) and beliefs.beliefs_present():
            print(beliefs.describe_belief(want) or f"{want}: not found")
            continue
        elif text := names.describe_name(want):
            print(text)
            continue
        else:
            fams = ["D<n>", "R<n>"] + [id_label(ix["ids"]) for ix in ctx.CFG["indexes"] if "ids" in ix]
            fams += ["B<n>"] * beliefs.beliefs_present()
            sys.exit(f"get: {want!r} is not one of {', '.join(dict.fromkeys(fams))} or a YYYY-MM-DD worklog date"
                     + (f", or a name in {ctx.CFG['names']}" if names.names_present() else ""))
        hits = [(p, ln, body) for p in ([path] if path else worklogs) if (ctx.ROOT / p).exists()
                for ln, head, body in doc_entries(p) if hit_ok(body.splitlines()[0])]
        if not hits:
            print(f"{want}: not found")
        for p, ln, body in hits:
            label = entry_at(p, ln)
            notes = "".join(f"{x}\n" for x in correction_lines(found, label)) if label else ""
            print(f"--- {p}:{ln}\n{notes}{body.rstrip()}\n")


# ---------------------------------------------------------------- find
def split_words(args) -> list[str]:
    return [w.lower() for a in args for w in a.split()]


def flat(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def section(title: str, lines: list[str], cap: int | None, more: str) -> None:
    """Print one result section: its count, at most `cap` hits and how to see the rest."""
    if not lines:
        return
    shown = lines if cap is None else lines[:cap]
    print(f"-- {title} ({len(lines)}" + (f", {len(shown)} shown; `{more}` lists all)" if len(shown) < len(lines) else ")"))
    for ln in shown:
        print(ln)


def code_hits(index: Index, words: list[str], prefix: str = "") -> list[str]:
    """Ranked code units for the query, exact name matches first, tests after the rest."""
    wanted = {flat(w) for w in words} | {flat("".join(words))}
    ranked = index.rank(" ".join(words))
    ranked.sort(key=lambda x: (flat(x[1].name) not in wanted, is_test_unit(x[1]), -x[0]))
    return [f"{prefix}{u.path}:{u.line} {u.name} — {u.summary[:100] or '(no description)'}" for _s, u in ranked]


def most_words(hits: list[tuple]) -> list[tuple]:
    """Hits (first item: words matched) holding every word, else those holding the most."""
    best = max((h[0] for h in hits), default=0)
    return [h for h in hits if h[0] == best]


def command_lines() -> list[tuple[str, int, str]]:
    """(file, line, text) of the commands the project names: AGENTS.md's command section, package scripts, Makefile targets."""
    out = []
    agents = ctx.ROOT / "AGENTS.md"
    if agents.exists():
        inside = False
        for n, ln in enumerate(mask_markdown(agents.read_text(encoding="utf-8")).splitlines(), 1):
            if ln.startswith("#"):
                inside = "command" in ln.lower()
            elif inside and "`" in ln:
                out.append(("AGENTS.md", n, ln.strip().lstrip("-*| ")))
    if (ctx.ROOT / "pyproject.toml").exists() and not (loaded := load_structured("pyproject.toml"))[1]:
        out += [("pyproject.toml", 1, f"`{k}` = {v}") for k, v in loaded[0].get("project", {}).get("scripts", {}).items()]
    if (ctx.ROOT / "package.json").exists() and not (loaded := load_structured("package.json"))[1]:
        scripts = loaded[0].get("scripts", {})
        out += [("package.json", 1, f"`{k}` = {v}") for k, v in (scripts.items() if isinstance(scripts, dict) else [])]
    if (ctx.ROOT / "Makefile").exists():
        lines = (ctx.ROOT / "Makefile").read_text(encoding="utf-8", errors="replace").splitlines()
        for n, ln in enumerate(lines, 1):
            if m := re.match(r"^([A-Za-z0-9_-][A-Za-z0-9_.-]*):(?!=)", ln):
                note = lines[n - 2].lstrip("# ") if n > 1 and lines[n - 2].startswith("#") else ""
                out.append(("Makefile", n, f"`make {m.group(1)}` {note}".rstrip()))
    return out


def workflow_hits(files: list[str], words: list[str]) -> list[str]:
    hits = []   # (words matched, order, line)
    wf = ctx.CFG["workflows_dir"].rstrip("/")
    for f in files:
        if wf and under(f, wf) and f.endswith(".md") and Path(f).name != "README.md":
            text = (ctx.ROOT / f).read_text(encoding="utf-8", errors="replace")
            low = f"{f} {text}".lower()
            if n := sum(w in low for w in words):
                title = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#")), Path(f).stem)
                st = doc_status(f)
                retired = f" [{st[0]}]" if st and st[0] in RETIRED else ""
                hits.append((n, bool(retired), f"{f}:1 {title} — workflow card{retired}"))
    for f, n_line, text in command_lines():
        if n := sum(w in text.lower() for w in words):
            hits.append((n, False, f"{f}:{n_line} {text[:140]}"))
    return [h[2] for h in sorted(most_words(hits), key=lambda h: h[1])]


def name_hits(words: list[str]) -> list[str]:
    """Rows of NAMES.md: the exact name first, then a name inside the query, then every word in the row, then a word of the name."""
    query, hits = " ".join(words), []
    for row in names.name_rows():
        low = row["name"].lower()
        text = f"{low} {row['what'].lower()}"
        rank = 0 if low == query else 1 if low in query else 2 if all(w in text for w in words) else \
            3 if any(w in low.split() for w in words) else None
        if rank is not None:
            hits.append((rank, row["line"], f"{ctx.CFG['names']}:{row['line']} {row['name']} — {row['what'][:100]}"))
    return [h[2] for h in sorted(hits)]


def doc_hits(docs: list[str], words: list[str], root: Path) -> list[tuple]:
    """(words matched, tier, occurrences, file, line, heading, best line, label) for every doc entry holding a word."""
    out = []
    for f in docs:
        tier = None
        for ln, head, body in doc_entries(str(root / f)):
            low = body.lower()
            if not (matched := sum(w in low for w in words)):
                continue
            if tier is None:
                if root == ctx.ROOT:
                    tier = find_tier(f)
                else:
                    st = doc_status(str(root / f))
                    tier = (1, st[0]) if st and st[0] in RETIRED else (0, "")
            best = max(body.splitlines(), key=lambda s: sum(s.lower().count(w) for w in words))
            out.append((matched, tier, sum(low.count(w) for w in words), f, ln, head, best.strip()))
    return out


def searched_docs(files: list[str]) -> list[str]:
    skip = {ctx.CFG["map"], ctx.CFG["names"]}
    wf = ctx.CFG["workflows_dir"].rstrip("/")
    return [f for f in files if f.endswith(".md") and (f.startswith("docs/") or "/" not in f or under(f, ctx.CFG["archive_dir"]))
            and f not in skip and not (wf and under(f, wf) and Path(f).name != "README.md")]


def local_values() -> dict[str, str]:
    p = ctx.ROOT / ctx.CFG["local"]
    text = p.read_text(encoding="utf-8") if p.exists() else ""
    out = {}
    for m in re.finditer(r"^\s*[-*]\s*`?([A-Za-z][\w-]*)`?\s*:[ \t]*(.+?)\s*$", text, re.M):
        quoted = re.search(r"`([^`]+)`", m.group(2))
        out[m.group(1)] = quoted.group(1) if quoted else m.group(2)
    return out


def sibling_files(path: Path) -> list[str]:
    """The sibling's files, read-only: git's list, or the folder's content when it is no git repository."""
    r = git_run("-C", str(path), "ls-files", "--cached", "--others", "--exclude-standard")
    out = r.stdout.splitlines() if r is not None and r.returncode == 0 else \
        [p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file() and ".git" not in p.parts]
    return [f for f in out if (path / f).is_file()]


def sibling_lines(words: list[str], code: bool, docs: bool) -> list[str]:
    """The three best hits of each sibling repository (`siblings` in the config, its path in AGENTS.local.md)."""
    out, local = [], local_values()
    for entry in ctx.CFG["siblings"]:
        if not isinstance(entry, dict) or not entry.get("name"):
            sys.exit('siblings must be a list of {name = "...", purpose = "..."} tables')
        name, purpose = entry["name"], entry.get("purpose", "")
        key, label = f"sibling_{name}", f"sibling {name}" + (f" ({purpose})" if purpose else "")
        if key not in local:
            out.append(f"{label}: no path in {ctx.CFG['local']} (add `- {key}: /path/to/checkout`)")
            continue
        path = (ctx.ROOT / Path(local[key]).expanduser()).resolve()
        if not path.is_dir():
            out.append(f"{label}: the path {key} in {ctx.CFG['local']} is not a folder")
            continue
        files = sibling_files(path)
        found_code = code_hits(Index(files, path), words, f"{name}:") if code else []
        found_docs = []
        if docs:
            hits = most_words(doc_hits([f for f in files if f.endswith(".md") and (f.startswith("docs/") or "/" not in f)], words, path))
            found_docs = [f"{name}:{h[3]}:{h[4]} {h[5][:90]}" + (f" [{h[1][1]}]" if h[1][1] else "")
                          for h in sorted(hits, key=lambda h: (h[1][0], -h[2], h[3], h[4]))]
        best = found_code[:3 - min(1, len(found_docs))]   # one place stays for a doc
        best += found_docs[:3 - len(best)]
        out += best or [f"{label}: nothing found"]
    return out


def cmd_find(args):
    """Where the words already are: code by purpose, workflows and commands, names, decisions and results, other docs
    (live first), then sibling repositories. A doc entry must hold every word; when none does, those with the most show.
    Words are split on whitespace inside each argument too."""
    flags = {a for a in args if a.startswith("--")}
    if flags - {"--all", "--code", "--docs"}:
        sys.exit(FIND_USAGE)
    words = split_words(a for a in args if a not in flags)
    if not words:
        sys.exit(FIND_USAGE)
    every = "--all" in flags
    code = every or "--code" in flags or "--docs" not in flags
    docs_on = every or "--docs" in flags or "--code" not in flags
    cap_code = None if every or "--code" in flags else FEW_HITS
    cap_docs = None if every or "--docs" in flags else FEW_HITS
    files, more = tracked_files(), f"find {' '.join(words)}"
    cmd = self_cmd()
    if code:
        section("Code", code_hits(Index(files), words), cap_code, f"{more} --code")
    total = 0
    if docs_on:
        section("Workflows and commands", workflow_hits(files, words), cap_docs, f"{more} --docs")
        section("Names", name_hits(words), cap_docs, f"{more} --docs")
        hits = most_words(doc_hits(searched_docs(files), words, ctx.ROOT))
        if hits and hits[0][0] < len(words):
            print(f"no doc entry has all of: {', '.join(words)}; showing those with {hits[0][0]} of {len(words)}")
        total, found = len(hits), corrections()[0]
        ledgers = {ix["file"] for ix in ctx.CFG["indexes"]}
        groups = {"Decisions and results": [], "Other docs": []}
        for h in sorted(hits, key=lambda h: (h[1][0], -h[2])):
            groups["Decisions and results" if h[3] in ledgers else "Other docs"].append(h)
        for title, group in groups.items():
            lines = []
            for n, (_m, (_rank, label), _score, f, ln, head, best) in enumerate(group):
                if cap_docs is not None and n >= cap_docs:
                    lines.append("")   # counted, never printed
                    continue
                entry = entry_at(f, ln)
                lines.append(f"{f}:{ln}  {f'[{label}] ' if label else ''}{head[:90]}"
                             f"{corrected_mark(found, entry) if entry else ''}\n      {best[:150]}")
            section(title, lines, cap_docs, f"{more} --docs")
    if ctx.CFG["siblings"]:
        print("-- Sibling repositories")
        for ln in sibling_lines(words, code, docs_on):
            print(ln)
    if docs_on:
        print(f"{total} entr{'y' if total == 1 else 'ies'}; `python {cmd} get D<n>` / `get R<n>` prints one entry, "
              "or read the file at the line shown")
