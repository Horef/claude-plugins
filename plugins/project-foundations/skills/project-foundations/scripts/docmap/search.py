"""`find` and `get`: where something already is (code, workflows, names, decisions, other docs, sibling repos), and one entry by its id or name."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NamedTuple

from . import beliefs, names
from .ctx import RETIRED, git_run, mask_markdown, self_cmd, tracked_files, under
from . import ctx
from .docs import doc_entries, find_tier, load_structured
from .ids import corrected_mark, correction_lines, corrections, entry_at, id_label
from .lifecycle import doc_status
from .nearest import Index, is_test_unit
from .relevance import Text, content_words, counter, scores


SIBLING_HITS = 3   # code and doc hits shown per sibling, each
FEW_HITS = 5   # per section before "+N more"; --all, --code and --docs lift it
FIND_USAGE = """usage: docmap.py find WORDS [--all | --code | --docs]
  say what it should do; join other words for one idea with |, quoted: find "reuse|cache|repeat response|answer"
"""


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
    if len(args) > 1:   # `get floor twin`, unquoted
        whole = " ".join(args)
        ids = [r"[DRB]\d+[a-z]?", r"\d{4}-\d{2}-\d{2}"] + [ix["ids"] for ix in ctx.CFG["indexes"] if "ids" in ix]
        if joined := names.describe_name(whole) or (not any(re.fullmatch(p, a) for p in ids for a in args) and names.names_containing(whole)):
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
        elif text := names.describe_name(want) or names.names_containing(want):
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
    """Code units ranked for the query, an exact name first (`find clip_grad`, `find clip grad`), tests after the rest. The
    title is the name and the path; a unit says more when it has a description."""
    joined = {flat("".join(words)), *([flat(words[0])] if len(content_words(words)) == 1 else [])}
    units = index.units
    texts = [Text(f"{spaced(u.name)} {spaced(u.path)}", u.text) for u in units]
    ranked = [(score, u) for score, u in zip(scores(texts, words), units) if score > 0]
    ranked.sort(key=lambda x: (flat(x[1].name) not in joined, is_test_unit(x[1]), -x[0], x[1].path, x[1].line))
    return [f"{prefix}{u.path}:{u.line} {u.name} — {u.summary[:100] or '(no description)'}" for _s, u in ranked]


def spaced(name: str) -> str:
    """`ClipGrad`, `clip_grad` and `train/clip.py` as words, beside the name as written."""
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name).replace("_", " ").replace("/", " ")   # outside the f-string: Python 3.11 (O114)
    return f"{name} {words}"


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
    """Workflow cards and named commands, best first, retired cards last."""
    found, wf = [], ctx.CFG["workflows_dir"].rstrip("/")   # (retired, title, text, line to print)
    for f in files:
        if wf and under(f, wf) and f.endswith(".md") and Path(f).name != "README.md":
            text = (ctx.ROOT / f).read_text(encoding="utf-8", errors="replace")
            title = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#")), Path(f).stem)
            st = doc_status(f)
            retired = f" [{st[0]}]" if st and st[0] in RETIRED else ""
            found.append((bool(retired), f"{title} {spaced(f)}", text, f"{f}:1 {title} — workflow card{retired}"))
    found += [(False, "", text, f"{f}:{n} {text[:140]}") for f, n, text in command_lines()]
    ranked = zip(scores([Text(title, text) for _r, title, text, _l in found], words), found)
    return [x[3] for score, x in sorted(ranked, key=lambda r: (r[1][0], -r[0], r[1][3])) if score > 0]


def name_hits(words: list[str]) -> list[str]:
    """Rows of NAMES.md: the exact name first, then a name inside the query, then every word in the row, then a word of the name."""
    query, hits = " ".join(words), []
    for row in names.name_rows():
        each = [n.lower() for n in [row["name"], *row["names"]]]   # any of the names in the cell
        text = f"{each[0]} {row['what'].lower()}"
        rank = 0 if query in each else 1 if any(n in query for n in each) else 2 if all(w in text for w in words) else \
            3 if any(w in n.split() for n in each for w in words) else None
        if rank is not None:
            hits.append((rank, row["line"], f"{ctx.CFG['names']}:{row['line']} {row['name']} — {row['what'][:100]}"))
    return [h[2] for h in sorted(hits)]


class Hit(NamedTuple):
    score: float
    matched: int                   # content words of the query it holds
    tier: tuple[int, str]          # find_tier: live 0, retired or kept record 1, archive 2
    file: str
    line: int
    heading: str
    body: str


def doc_hits(docs: list[str], words: list[str], root: Path) -> list[Hit]:
    """Every doc entry holding a content word of the query, best first within its tier. An entry is one section, so a long
    log is judged entry by entry; its title counts more than its text, and length counts against it."""
    entries = [(f, ln, head, body) for f in docs for ln, head, body in doc_entries(str(root / f))]
    wanted = content_words(words)
    counts, tiers, out = [counter(w) for w in wanted], {}, []
    texts = [Text(f"{head} {spaced(f)}", body) for f, _ln, head, body in entries]
    for score, (f, ln, head, body) in zip(scores(texts, words), entries):
        if score <= 0:
            continue
        if f not in tiers:
            st = doc_status(str(root / f)) if root != ctx.ROOT else None
            tiers[f] = find_tier(f) if root == ctx.ROOT else (1, st[0]) if st and st[0] in RETIRED else (0, "")
        low = f"{head} {f} {body}".lower()
        out.append(Hit(score, sum(c(low) > 0 for c in counts), tiers[f], f, ln, head, body))
    out.sort(key=lambda h: (h.tier[0], -h.score, h.file, h.line))
    return out


def best_line(body: str, words: list[str]) -> str:
    counts = [counter(w) for w in content_words(words)]
    return max(body.splitlines() or [""], key=lambda ln: sum(c(ln.lower()) > 0 for c in counts)).strip()


def searched_docs(files: list[str]) -> list[str]:
    skip = {ctx.CFG["map"], ctx.CFG["names"]}
    wf = ctx.CFG["workflows_dir"].rstrip("/")
    return [f for f in files if f.endswith(".md")   # a folder's README says how to work there
            and (f.startswith("docs/") or "/" not in f or Path(f).name == "README.md" or under(f, ctx.CFG["archive_dir"]))
            and f not in skip and not (wf and under(f, wf) and Path(f).name != "README.md")]


def local_values() -> dict[str, str]:
    p = ctx.ROOT / ctx.CFG["local"]
    text = p.read_text(encoding="utf-8") if p.exists() else ""
    out = {}
    for m in re.finditer(r"^\s*[-*]\s*`?([A-Za-z][\w-]*)`?\s*:[ \t]*(.+?)\s*$", text, re.M):
        quoted = re.match(r"`([^`]+)`", m.group(2))   # only a value that opens with a backtick, not a command quoted in its note (O119)
        out[m.group(1)] = quoted.group(1) if quoted else m.group(2)
    return out


def sibling_path(name: str, local: dict[str, str]) -> tuple[Path | None, str]:
    """(the checkout of a sibling, "") or (None, what is wrong with its entry in AGENTS.local.md). A note in parentheses
    after the path is not part of it, whatever it quotes (O119)."""
    key = f"sibling_{name}"
    if key not in local:
        return None, f"no path in {ctx.CFG['local']} (add `- {key}: /path/to/checkout`)"
    value = local[key]
    for end in [len(value), *reversed([m.start() for m in re.finditer(r"\s+\(", value)])]:   # as written, then without what is in brackets
        path = (ctx.ROOT / Path(value[:end]).expanduser()).resolve()
        if path.is_dir():
            return path, ""
    return None, f"the path {key} in {ctx.CFG['local']} is not a folder"


def sibling_warnings() -> list[str]:
    """For `check`: the siblings `find` cannot search on this machine. Silent without a local file (CI, a fresh clone)."""
    if not (ctx.ROOT / ctx.CFG["local"]).is_file():
        return []
    local = local_values()
    return [f"sibling {e['name']}: {why}; `find` does not search it" for e in ctx.CFG["siblings"]
            if isinstance(e, dict) and e.get("name") and (why := sibling_path(e["name"], local)[1])]


def sibling_files(path: Path) -> list[str]:
    """The sibling's files, read-only: git's list, or the folder's content when it is no git repository."""
    r = git_run("-C", str(path), "ls-files", "--cached", "--others", "--exclude-standard")
    out = r.stdout.splitlines() if r is not None and r.returncode == 0 else \
        [p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file() and ".git" not in p.parts]
    return [f for f in out if (path / f).is_file()]


def sibling_lines(words: list[str], code: bool, docs: bool) -> list[str]:
    """The best code and the best doc entries of each sibling repository (`siblings` in the config, its path in AGENTS.local.md)."""
    out, local = [], local_values()
    for entry in ctx.CFG["siblings"]:
        if not isinstance(entry, dict) or not entry.get("name"):
            sys.exit('siblings must be a list of {name = "...", purpose = "..."} tables')
        name, purpose = entry["name"], entry.get("purpose", "")
        label = f"sibling {name}" + (f" ({purpose})" if purpose else "")
        path, why = sibling_path(name, local)
        if path is None:
            out.append(f"{label}: {why}")
            continue
        files = sibling_files(path)
        found_code = code_hits(Index(files, path), words, f"{name}:") if code else []
        found_docs = []
        if docs:
            generated = ("docs/MAP.md", "docs/FACTS.md")
            hits = doc_hits([f for f in files if f.endswith(".md") and f not in generated
                             and (f.startswith("docs/") or "/" not in f or Path(f).name == "README.md")], words, path)
            found_docs = [f"{name}:{h.file}:{h.line} {h.heading[:90]}" + (f" [{h.tier[1]}]" if h.tier[1] else "") for h in hits]
        out += found_code[:SIBLING_HITS] + found_docs[:SIBLING_HITS] or [f"{label}: nothing found"]
    return out


def cmd_find(args):
    """Where the words already are: code by purpose, workflows and commands, names, decisions and results, other docs
    (live first), then sibling repositories. Doc entries holding every content word of the query show; when none does, the closest.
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
        hits, wanted = doc_hits(searched_docs(files), words, ctx.ROOT), content_words(words)
        whole = sum(h.matched == len(wanted) for h in hits)
        if hits and not whole:
            print(f"no doc entry has all of: {', '.join(wanted)}; showing the closest, best first")
        total, found = len(hits), corrections()[0]
        ledgers = {ix["file"] for ix in ctx.CFG["indexes"]}
        groups = {"Decisions and results": [], "Other docs": []}
        for h in hits:
            groups["Decisions and results" if h.file in ledgers else "Other docs"].append(h)
        for title, group in groups.items():
            lines = []
            for n, (_score, _m, (_rank, label), f, ln, head, body) in enumerate(group):
                if cap_docs is not None and n >= cap_docs:
                    lines.append("")   # counted, never printed
                    continue
                entry = entry_at(f, ln)
                lines.append(f"{f}:{ln}  {f'[{label}] ' if label else ''}{head[:90]}"
                             f"{corrected_mark(found, entry) if entry else ''}\n      {best_line(body, words)[:150]}")
            section(title, lines, cap_docs, f"{more} --docs")
    if ctx.CFG["siblings"]:
        print("-- Sibling repositories")
        for ln in sibling_lines(words, code, docs_on):
            print(ln)
    if docs_on:
        print(f"{total} entr{'y' if total == 1 else 'ies'}; `python {cmd} get D<n>` / `get R<n>` prints one entry, "
              "or read the file at the line shown")
