"""Generated docs and doc lookups: folder tables, MAP.md, indexes, archive README, facts table; get, find, depends, stats, local, runs."""
from __future__ import annotations

import os
import re
import sys
from collections import defaultdict
from pathlib import Path

from . import ctx
from .ctx import (
    BEGIN, CODE_EXT, END, RETIRED, STATUS_LINE, git_out, mask_markdown, matches, replace_block, self_cmd,
    short, tokens, tracked_files, under,
)
from .ids import corrected_mark, correction_lines, corrections, entry_at, entry_label, id_label
from .lang_py import analyse, file_summary, importers, stub_targets
from .lifecycle import doc_status, lifecycle_docs, results_index, short_title
from .status_block import page as status_page


FOLDER_TABLE_HEAD = "| Entry | What it is | Imported by |"
NOT_SENTENCE_END = r"(?<!\bet al)(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bcf)(?<!\bFig)(?<!\bFigs)(?<!\bEq)(?<!\bMr)(?<!\bDr)(?<!\bSt)"


def readme_description(d: str) -> str:
    p = ctx.ROOT / d / "README.md"
    if not p.exists():
        return ""
    text = mask_markdown(p.read_text(encoding="utf-8"))
    for para in re.split(r"\n\s*\n", text):
        s = " ".join(ln for ln in para.splitlines() if not STATUS_LINE.match(ln.strip()) and not re.match(r"^\s*Updated\b", ln)).strip()
        s = " ".join(s.split())
        if s and not s.startswith("#"):
            first = re.split(NOT_SENTENCE_END + r"\.\s+(?=[A-Z(\[`\"'\d])", s, maxsplit=1)[0]
            return "" if "TODO(docmap)" in s else first.rstrip(".") + "."
    return ""


# ---------------------------------------------------------------- generation
def code_dirs(files: list[str]) -> list[str]:
    """Folders that directly hold a code file, plus folders whose README already carries docmap's folder table
    (so existing tables stay current; delete the generated block from a README to opt that folder out)."""
    dirs = set()
    for f in files:
        d = Path(f).parent.as_posix()
        if d in ("", "."):
            continue
        if Path(f).suffix in CODE_EXT:
            dirs.add(d)
        elif Path(f).name == "README.md":
            text = (ctx.ROOT / f).read_text(encoding="utf-8", errors="replace")
            if BEGIN in text and FOLDER_TABLE_HEAD in text:
                dirs.add(d)
    return sorted(d for d in dirs if not matches(d, ctx.CFG["readme_exempt"]) and not under(d, ctx.CFG["archive_dir"]))


def folder_table(d: str, files, mods_by_path, imp, life: set[str] = frozenset(), stubs: dict[str, str] | None = None) -> str:
    """The generated table of a folder README; with a Status column when the folder holds lifecycle docs (`life`).
    `stubs`: the run's stub_targets (computed here only when a caller has not)."""
    if stubs is None:
        stubs = stub_targets({m.name: m for m in mods_by_path.values()})
    entries = set()
    for f in files:
        parent = Path(f).parent.as_posix()
        if parent == d and Path(f).name != "README.md":
            entries.add((Path(f).name, f))
        elif f.startswith(d + "/") and parent != d:
            entries.add((f[len(d) + 1:].split("/")[0] + "/", d + "/" + f[len(d) + 1:].split("/")[0]))
    with_status = any(full in life for _, full in entries)
    rows = [FOLDER_TABLE_HEAD + (" Status |" if with_status else ""), "|---|---|---|" + ("---|" if with_status else "")]
    for name, full in sorted(entries, key=lambda e: (not e[0].endswith("/"), e[0].lower())):
        if name.endswith("/"):
            desc, used = readme_description(full), ""
        else:
            desc = file_summary(full, mods_by_path)
            m = mods_by_path.get(full)
            used = short(imp.get(m.name, ())) if m else ""
            if m and m.name in stubs:
                used = f"stub for `{stubs[m.name]}`"
        state = ""
        if with_status and full in life:
            st = doc_status(full)
            state = st[0] if st else "no Status line"
        rows.append(f"| `{name}` | {desc.replace('|', '/') or '—'} | {used} |" + (f" {state} |" if with_status else ""))
    return "\n".join(rows)


ACCEPTED = re.compile(r"<!-- docmap:accepted-read-total (\d+) -->")


def accepted_read_total() -> int | None:
    """The session-start reading cost the project accepted with `stats --accept` (kept as a marker at the end of MAP.md), or None."""
    p = ctx.ROOT / ctx.CFG["map"]
    m = ACCEPTED.search(p.read_text(encoding="utf-8", errors="replace")) if p.exists() else None
    return int(m.group(1)) if m else None


def read_total_limit() -> tuple[int, int | None]:
    """(the total the warning fires above, the accepted size or None): the larger of read_total_max_tokens and the accepted
    size grown by read_growth_max, so the budget is a tripwire for runaway growth, not a cap the project must stay under (O60)."""
    acc = accepted_read_total()
    base = ctx.CFG["read_total_max_tokens"]
    return (max(base, int(acc * (1 + float(ctx.CFG["read_growth_max"])))) if acc else base), acc


def map_collapse(files, dirs) -> tuple[list[str], set[str], int]:
    """(folders MAP.md shows, those collapsed to one line, code files it lists by name)."""
    code = [f for f in files if Path(f).suffix in CODE_EXT]
    max_depth = ctx.CFG["map_depth"]
    listed = dirs if max_depth is None else [d for d in dirs if d.count("/") + 1 <= max_depth]
    code_per_dir: dict[str, int] = defaultdict(int)
    for f in code:
        code_per_dir[Path(f).parent.as_posix()] += 1
    # Above map_files_max, collapse folders one at a time (most directly listed files first, then deeper, then by path)
    # until the listed files fit; a big map costs every reader, and the folder READMEs list the files anyway.
    shown = {d: n for d, n in [(".", code_per_dir["."])] + [(d, code_per_dir[d]) for d in listed] if n}
    cap, n_listed, collapsed = ctx.CFG["map_files_max"], sum(shown.values()), set()
    for d in sorted(shown, key=lambda d: (-shown[d], -(d.count("/") if d != "." else -1), d)):
        if n_listed <= cap:
            break
        collapsed.add(d)
        n_listed -= shown[d]
    return listed, collapsed, n_listed


def shorter_map_hint() -> str:
    """What still shrinks a map that already lists fewer than half of the code files (collapsing more is then no help), or ""."""
    files = tracked_files()
    listed, _collapsed, n = map_collapse(files, code_dirs(files))
    total = sum(Path(f).suffix in CODE_EXT for f in files)
    if not total or 2 * n >= total:
        return ""
    longest = sorted(((len(readme_description(d)), d) for d in listed), key=lambda x: (-x[0], x[1]))[:3]
    return (f"the map already lists only {n} of {total} code files, so collapsing more is no option: shorten long folder "
            f"descriptions (longest: {', '.join(f'`{d}/` {k} characters' for k, d in longest if k)}) or accept the size "
            f"with `python {self_cmd()} stats --accept`")


def build_map(files, mods_by_path, imp, dirs) -> str:
    cmd = self_cmd()
    code = [f for f in files if Path(f).suffix in CODE_EXT]
    root_code = [f for f in code if Path(f).parent.as_posix() == "."]
    max_depth, cap = ctx.CFG["map_depth"], ctx.CFG["map_files_max"]
    listed, collapsed, n_listed = map_collapse(files, dirs)
    code_per_dir: dict[str, int] = defaultdict(int)
    for f in code:
        code_per_dir[Path(f).parent.as_posix()] += 1
    out = ["# Project map", "",
           f"Generated by `python {cmd} update`; do not edit by hand. Read this first, then the folder's"]
    if mods_by_path:  # the lookups read Python only
        out += [f"`README.md`, then the file's header docstring. Look code up with `python {cmd} where NAME` (definition",
                "and uses), `calls NAME` (callers and callees), `deps PATH` (module imports) or `map --budget 2000` (the most-used",
                "symbols of the repo)."]
    else:
        out.append("`README.md`, then the file's header docstring.")
    out.append("")
    if collapsed:
        k = len(collapsed)
        out += [f"{n_listed} of {len(code)} code files listed; {k} folder{'s' if k != 1 else ''} collapsed "
                f"(largest first, above `map_files_max` = {cap}); a collapsed folder's README lists its files.", ""]
    if root_code:
        if "." in collapsed:
            out.append(f"- **`.`** ({len(root_code)} files) — repo root")
        else:
            for f in root_code:
                m = mods_by_path.get(f)
                n = len(imp.get(m.name, ())) if m else 0
                used = f" · imported by {n}" if n else ""
                out.append(f"- `{f}` — {file_summary(f, mods_by_path) or '(no docstring)'}{used}")
    collapsed_dirs: dict[str, int] = defaultdict(int)
    collapsed_files: dict[str, int] = defaultdict(int)
    if max_depth is not None:
        listed_set = set(listed)
        for sub in dirs:
            if sub in listed_set:
                continue
            parts = sub.split("/")
            anc = next(("/".join(parts[:k]) for k in range(len(parts) - 1, 0, -1) if "/".join(parts[:k]) in listed_set), None)
            if anc is not None:
                collapsed_dirs[anc] += 1
                collapsed_files[anc] += code_per_dir[sub]
    for d in listed:
        depth = d.count("/")
        n_here = code_per_dir[d]
        n_sub = collapsed_dirs.get(d, 0)
        count = ""
        if n_sub:
            tot = n_here + collapsed_files[d]
            count = f" ({n_sub} folder{'s' if n_sub != 1 else ''}, {tot} file{'s' if tot != 1 else ''})"
        summary = readme_description(d) or "(no README)"
        if d in collapsed:
            summary += f" ({n_here} code files: see `{d}/README.md`)"
        out.append(f"{'  ' * depth}- **`{d}/`**{count} — {summary}")
        for f in [] if d in collapsed else files:
            if Path(f).parent.as_posix() == d and Path(f).suffix in CODE_EXT:
                m = mods_by_path.get(f)
                n = len(imp.get(m.name, ())) if m else 0
                used = f" · imported by {n}" if n else ""
                out.append(f"{'  ' * (depth + 1)}- `{Path(f).name}` — {file_summary(f, mods_by_path) or '(no docstring)'}{used}")
    hubs = sorted(((len(v), k) for k, v in imp.items()), reverse=True)[:10]
    if hubs:
        out += ["", "## Most imported modules (change with care)", ""]
        out += [f"- `{k}` — imported by {n}" for n, k in hubs]
    if ctx.CFG["forbid"]:
        out += ["", "## Enforced import boundaries", ""]
        out += [f"- `{r['source']}` must not import {', '.join(f'`{i}`' for i in r['imports'])} at module level"
                + (f" (except in {', '.join(f'`{e}`' for e in r.get('except', []))})" if r.get("except") else "")
                + (f": {r['reason']}" if r.get("reason") else "") for r in ctx.CFG["forbid"]]
    if (acc := accepted_read_total()) is not None:   # `stats --accept` survives every regeneration
        out += ["", f"<!-- docmap:accepted-read-total {acc} -->"]
    return "\n".join(out) + "\n"


def build_index(ix: dict, found: dict) -> str | None:
    """The generated table of one index: RESULTS titles cut at results_index_title_max, corrected entries marked."""
    p = ctx.ROOT / ix["file"]
    if not p.exists():
        return None
    rows = ["| ID | Entry |", "|---|---|"]
    results = ix["file"] == results_index()[0]
    for ln in mask_markdown(p.read_text(encoding="utf-8")).splitlines():
        m = re.match(ix["pattern"], ln)
        if m:
            title = short_title(m.group(2), ctx.CFG["results_index_title_max"]) if results else m.group(2)
            rows.append(f"| {m.group(1)} | {title.replace('|', '/')}{corrected_mark(found, entry_label(ix, m.group(1)))} |")
    return "\n".join(rows)


ARCHIVE_HEAD = "| File | Original path | Moved | Status |"


def archive_rows(text: str) -> dict[str, tuple[str, str]]:
    """{file: (original path cell, date moved)} from the generated table of an archive README."""
    block = re.search(re.escape(BEGIN) + r"(.*?)" + re.escape(END), text, re.S)
    out = {}
    for ln in (block.group(1).splitlines() if block else []):
        if m := re.match(r"^\| `([^`]+)` \| (.*?) \| (\d{4}-\d{2}-\d{2}) \|", ln):
            out[m.group(1)] = (m.group(2), m.group(3))
    return out


def archive_origin(f: str) -> tuple[str, str]:
    """(original path cell, date) for an archived file without a row yet: the rename that brought it here (git log),
    else the commit that added it, else today (not committed yet)."""
    import datetime
    out = [ln for ln in git_out("log", "-1", "--follow", "--diff-filter=R", "--name-status", "--format=%as", "--", f).splitlines() if ln.strip()]
    if len(out) >= 2 and len(cells := out[1].split("\t")) == 3 and cells[0].startswith("R"):
        return f"`{cells[1]}`", out[0].strip()
    added = git_out("log", "-1", "--diff-filter=A", "--format=%as", "--", f).strip()
    return "—", added or datetime.date.today().isoformat()


def build_archive_readme(files, fresh: dict[str, tuple[str, str]] | None = None) -> tuple[str, str] | None:
    """(path, text) of archive_dir/README.md: a hand-written purpose line and a generated table, one row per archived
    file (original path, date moved, its Status line). Rows already in the table keep their path and date, so the table
    does not depend on git history (shallow CI clones); `fresh` gives them for files moved just now."""
    adir = ctx.CFG["archive_dir"].rstrip("/")
    if not (ctx.ROOT / adir).is_dir():
        return None
    path = f"{adir}/README.md"
    p = ctx.ROOT / path
    if not p.exists() and not any(under(f, adir) and f != path for f in files):
        return None   # an empty archive folder needs no README yet
    old = p.read_text(encoding="utf-8") if p.exists() else (
        "# Archive\n\nRetired docs (Status historical or superseded), kept for the record: moved here by "
        f"`python {self_cmd()} archive --apply` with the layout they had under `docs/`. Nothing here is current; "
        "the table says where each file came from and why it was retired.\n")
    prev = archive_rows(old) | {k[len(adir) + 1:]: v for k, v in (fresh or {}).items()}
    rows = [ARCHIVE_HEAD, "|---|---|---|---|"]
    for f in sorted(f for f in files if under(f, adir) and f != path):
        rel = f[len(adir) + 1:]
        orig, moved = prev.get(rel) or archive_origin(f)
        st = doc_status(f) if f.endswith(".md") else None
        status = f"{st[0]} {st[1]}".strip() if st else "—"
        rows.append(f"| `{rel}` | {orig} | {moved} | {status.replace('|', '/')} |")
    return path, replace_block(old, "\n".join(rows))


def generated(files):
    """Return {path: new_text} for everything `update` writes."""
    mods = analyse(files)
    by_path = {m.path: m for m in mods.values()}
    imp, stubs = importers(mods), stub_targets(mods)
    dirs = code_dirs(files)   # never under archive_dir: the archive README has its own table
    life = set(lifecycle_docs(files))
    out = {ctx.CFG["map"]: build_map(files, by_path, imp, dirs)}
    for d in dirs:
        p = ctx.ROOT / d / "README.md"
        old = p.read_text(encoding="utf-8") if p.exists() else \
            f"# {d}/\n\nTODO(docmap): one paragraph on what this folder is for and when to look here.\n"
        out[f"{d}/README.md"] = replace_block(old, folder_table(d, files, by_path, imp, life, stubs))
    if arch := build_archive_readme(files):
        out[arch[0]] = arch[1]
    facts = build_facts(files)
    if facts:
        out[ctx.CFG["facts_out"]] = facts
    if status := status_page(files):   # the block of STATUS, where it holds the markers
        out[status[0]] = status[1]
    found = corrections()[0]
    for ix in ctx.CFG["indexes"]:
        body = build_index(ix, found)
        if body:
            out[ix["file"]] = replace_block((ctx.ROOT / ix["file"]).read_text(encoding="utf-8"), body, after_first_para=True)
    return out, mods


def one_line(v) -> str:
    return " ".join(str(v).split())


def load_structured(f: str):
    """(data, error) of a JSON or TOML file; error is a short text when it cannot be read."""
    import json
    try:
        text = (ctx.ROOT / f).read_text(encoding="utf-8")
        if f.endswith(".json"):
            return json.loads(text), None
        if f.endswith(".toml"):
            import tomllib
            return tomllib.loads(text), None
    except ValueError:
        return None, "UNPARSEABLE FILE"
    return None, "UNSUPPORTED FILE (use json or toml)"


def fact_value(spec: dict) -> str:
    """One fact from a source file: `key` = dotted path into JSON/TOML, or `pattern` = regex with one group."""
    p = ctx.ROOT / spec["file"]
    if not p.exists():
        return "MISSING FILE"
    if "key" in spec:
        if p.suffix not in (".json", ".toml"):
            return "UNSUPPORTED FILE (use pattern)"
        data, err = load_structured(spec["file"])
        if err:
            return err
        v = dig(data, spec["key"])
        return "MISSING KEY" if v is None else one_line(v)
    m = re.search(spec["pattern"], p.read_text(encoding="utf-8"), re.M)
    return one_line(m.group(1)) if m else "NO MATCH"


def glob_facts(spec: dict, files: list[str] | None = None) -> list[tuple[str, str, str, str]]:
    """(file, label suffix, source key, value) per matching JSON/TOML file: one row per file when `key` (a dotted
    path) is given, else one row per top-level key matching the optional `keys` regex. A key that occurs in
    several files carries its file's stem in the label, so every label is unique."""
    import json
    paths = sorted(f for f in (files if files is not None else tracked_files()) if matches(f, [spec["files"]]))  # same glob rules as every other key
    if not paths:
        return [(spec["files"], "", "", "NO FILES MATCH")]
    rows = []
    for f in paths:
        data, err = load_structured(f)
        if err:
            rows.append((f, Path(f).stem, "", err))
        elif "key" in spec:
            v = dig(data, spec["key"])
            rows.append((f, Path(f).stem, spec["key"], "MISSING KEY" if v is None else one_line(json.dumps(v, default=str) if isinstance(v, (dict, list)) else v)))
        else:
            for k in sorted(data) if isinstance(data, dict) else []:
                if not spec.get("keys") or re.search(spec["keys"], k):
                    v = data[k]
                    rows.append((f, k, k, one_line(json.dumps(v, default=str) if isinstance(v, (dict, list)) else v)))
    seen = defaultdict(int)
    for f, label, src, _ in rows:
        if "key" not in spec and src:
            seen[label] += 1
    return [(f, f"{label} ({Path(f).stem})" if "key" not in spec and src and seen[label] > 1 else label, src, v)
            for f, label, src, v in rows]


def build_facts(files: list[str]) -> str | None:
    if not ctx.CFG["facts"]:
        return None
    rows = ["# Facts", "", f"Generated by `python {self_cmd()} update` from the files named below; do not edit. Docs cite this file "
            "(or the source) instead of copying these values, so a changed default changes in one place.", "", BEGIN,
            "| Fact | Value | Source | Note |", "|---|---|---|---|"]
    for name, spec in sorted(ctx.CFG["facts"].items()):
        if "files" in spec:  # one row per file (`key`) or per (file, top-level key)
            for f, label, src, v in glob_facts(spec, files):
                rows.append(f"| {name}{': ' + label if label else ''} | {v.replace('|', '/')} | {f}{f' `{src}`' if src else ''} | {spec.get('note', '')} |")
            continue
        src = spec["file"] + (f" `{spec['key']}`" if "key" in spec else "")
        rows.append(f"| {name} | {fact_value(spec).replace('|', '/')} | {src} | {spec.get('note', '')} |")
    return "\n".join(rows + [END, ""])


def dig(d, dotted: str):
    for k in dotted.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def read_whole_costs():
    """(path, tokens, hint) for the files the session-start routine reads whole."""
    hints = {"AGENTS.md": "move detail into folder READMEs or docs/",
             ctx.CFG["status"]: "STATUS is a snapshot: keep it to what is true now (history goes to WORKLOG)",
             ctx.CFG["worklog"]: "run `rotate` (or `rotate --keep N`), and keep entries to commands and results",
             ctx.CFG["map"]: "the map grows with the project: trim the other files first, then accept the size (`stats --accept`); "
                             "collapse folders (`map_files_max`, `map_depth`) only while most files stay listed"}
    if short := shorter_map_hint():
        hints[ctx.CFG["map"]] = f"the map grows with the project: trim the other files first; {short}"
    out = []
    for path in ("AGENTS.md", ctx.CFG["local"], ctx.CFG["status"], ctx.CFG["worklog"], ctx.CFG["map"]):
        p = ctx.ROOT / path
        if p.exists():
            out.append((path, tokens(p.read_text(encoding="utf-8", errors="replace")), hints.get(path, "")))
    return out


def doc_entries(path: str):
    """(line number, heading, text) for each `#`/`##`/`###` section of a Markdown file, generated blocks removed."""
    text = mask_markdown((ctx.ROOT / path).read_text(encoding="utf-8", errors="replace"))  # keeps line numbers true
    entries, head, start, buf = [], "(top)", 1, []
    for i, ln in enumerate(text.splitlines(), 1):
        if re.match(r"^#{1,3} ", ln):
            if buf:
                entries.append((start, head, "\n".join(buf)))
            head, start, buf = ln.lstrip("#").strip(), i, [ln]
        else:
            buf.append(ln)
    if buf:
        entries.append((start, head, "\n".join(buf)))
    return entries


def cmd_get(args):
    """Print only the requested entries, so nobody has to read a whole log to see one decision. An id is looked up in the
    configured index whose `ids` regex matches it (by that index's `pattern`); D<n>, R<n> and worklog dates always work."""
    files = {"D": "docs/DECISIONS.md", "R": "docs/RESULTS.md"}
    for ix in ctx.CFG["indexes"]:
        if "DECISIONS" in ix["file"]:
            files["D"] = ix["file"]
        elif "RESULTS" in ix["file"]:
            files["R"] = ix["file"]
    worklogs = [ctx.CFG["worklog"]] + sorted(p.relative_to(ctx.ROOT).as_posix() for p in (ctx.ROOT / ctx.CFG["worklog_dir"]).glob("*.md")) \
        if (ctx.ROOT / ctx.CFG["worklog_dir"]).is_dir() else [ctx.CFG["worklog"]]
    found = corrections()[0]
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
        else:
            fams = ["D<n>", "R<n>"] + [id_label(ix["ids"]) for ix in ctx.CFG["indexes"] if "ids" in ix]
            sys.exit(f"get: {want!r} is not one of {', '.join(dict.fromkeys(fams))} or a YYYY-MM-DD worklog date")
        hits = [(p, ln, body) for p in ([path] if path else worklogs) if (ctx.ROOT / p).exists()
                for ln, head, body in doc_entries(p) if hit_ok(body.splitlines()[0])]
        if not hits:
            print(f"{want}: not found")
        for p, ln, body in hits:
            label = entry_at(p, ln)
            notes = "".join(f"{x}\n" for x in correction_lines(found, label)) if label else ""
            print(f"--- {p}:{ln}\n{notes}{body.rstrip()}\n")


def find_tier(f: str) -> tuple[int, str]:
    """Rank of a doc in `find`: 0 live docs and the logs, 1 retired docs and kept records, 2 the archive."""
    if under(f, ctx.CFG["archive_dir"]):
        return 2, "archive"
    st = doc_status(f)
    if st and st[0] in RETIRED:
        return 1, st[0]
    if matches(f, ctx.CFG["archive_keep"]):
        return 1, "kept record"
    return 0, ""


def cmd_find(args):
    """Doc entries containing every word (case-insensitive): where to look, without reading whole files. Words are split
    on whitespace inside each argument too (`find "twin families"`); live docs and the logs rank first."""
    words = [w.lower() for a in args for w in a.split()]
    if not words:
        sys.exit("usage: docmap.py find WORDS")
    docs = [f for f in tracked_files() if f.endswith(".md") and (f.startswith("docs/") or "/" not in f or under(f, ctx.CFG["archive_dir"]))]
    hits, found = [], corrections()[0]
    for f in docs:
        tier = None
        for ln, head, body in doc_entries(f):
            low = body.lower()
            if all(w in low for w in words):
                tier = tier or find_tier(f)
                best = max(body.splitlines(), key=lambda s: sum(s.lower().count(w) for w in words))
                hits.append((tier, sum(low.count(w) for w in words), f, ln, head, best.strip()))
    for (_rank, label), score, f, ln, head, best in sorted(hits, key=lambda h: (h[0][0], -h[1]))[:20]:
        entry = entry_at(f, ln)
        print(f"{f}:{ln}  {f'[{label}] ' if label else ''}{head[:90]}{corrected_mark(found, entry) if entry else ''}\n      {best[:150]}")
    print(f"{len(hits)} entr{'y' if len(hits) == 1 else 'ies'}" + (" (top 20 shown)" if len(hits) > 20 else "")
          + "; `get D<n>` / `get R<n>` prints one entry, or read the file at the line shown")


DEPENDS = re.compile(r"^\s*[-*]\s*\*\*Depends on:?\*\*:?\s*(.+)$", re.M)


def cmd_depends(args):
    """Decisions that hold only for a given model, platform, library or data version (their `**Depends on:**` line),
    superseded ones left out: after such a switch, the list to re-check (O30)."""
    words = [w.lower() for w in args]
    docs = [f for f in tracked_files() if f.endswith(".md") and f.startswith("docs/")]
    n = 0
    for f in docs:
        for ln, head, body in doc_entries(f):
            dep = DEPENDS.search(body)
            status = head + "\n" + "\n".join(l for l in body.splitlines() if re.match(r"^\s*[-*]?\s*\**status\b", l, re.I))
            if not dep or re.search(r"(?<!partly )superseded by\b", status, re.I):
                continue
            if words and not all(w in (head + " " + dep.group(1)).lower() for w in words):
                continue
            n += 1
            print(f"{f}:{ln}  {head[:90]}\n      depends on: {dep.group(1).strip()[:150]}")
    print(f"{n} decision{'' if n == 1 else 's'} with a Depends on line" + (" matching" if words else "")
          + "; re-check each one whose dependency changed (`get D<n>`), and supersede it if it no longer holds")


def cmd_stats(args):
    """Token estimates of what an agent reads: the session-start files (read whole) and the logs (read by entry).
    `stats --accept` records today's session-start total as the accepted size (a marker at the end of MAP.md), so `check`
    warns only when it grows past it by more than read_growth_max."""
    if "--accept" in args:
        mp = ctx.ROOT / ctx.CFG["map"]
        if not mp.exists():
            sys.exit(f"{ctx.CFG['map']} does not exist yet: run `python {self_cmd()} update` first")
        total = sum(n for _, n, _ in read_whole_costs())
        text = ACCEPTED.sub("", mp.read_text(encoding="utf-8")).rstrip("\n") + f"\n\n<!-- docmap:accepted-read-total {total} -->\n"
        mp.write_text(text, encoding="utf-8")
        print(f"accepted: the session-start files total about {total} tokens; check warns above "
              f"{max(ctx.CFG['read_total_max_tokens'], int(total * (1 + float(ctx.CFG['read_growth_max']))))} "
              f"(read_growth_max = {ctx.CFG['read_growth_max']}). Commit {ctx.CFG['map']}.")
        return
    print("Read whole at session start (per file: warning above read_max_tokens = %d; "
          "all files together: warning above read_total_max_tokens = %d):" % (ctx.CFG["read_max_tokens"], ctx.CFG["read_total_max_tokens"]))
    total = 0
    for path, n, _ in read_whole_costs():
        total += n
        print(f"  {n:7d}  {path}{'  <- over the per-file budget' if n > ctx.CFG['read_max_tokens'] else ''}")
    limit, acc = read_total_limit()
    note = f" (accepted {acc}, warning above {limit})" if acc else ""
    print(f"  {total:7d}  total{note}{'  <- over the total budget' if total > limit else ''}")
    print("Read by entry (`get`, `find`), never whole:")
    for path in sorted({ix["file"] for ix in ctx.CFG["indexes"]}):
        p = ctx.ROOT / path
        if p.exists():
            text = p.read_text(encoding="utf-8", errors="replace")
            idx = text.split(END)[0] if END in text else ""
            print(f"  {tokens(text):7d}  {path} ({len(doc_entries(path))} sections; its index alone {tokens(idx)})")
    big = sorted(((tokens((ctx.ROOT / f).read_text(encoding="utf-8", errors="replace")), f)
                  for f in tracked_files() if f.endswith(".md")), reverse=True)[:5]
    print("Largest Markdown files: " + ", ".join(f"{f} ({n})" for n, f in big))


def cmd_local(_args):
    """Print the machine facts that can be detected, as `- key: value` lines for AGENTS.local.md."""
    import datetime, getpass, platform, shutil
    ram = ""
    try:
        ram = f", {os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30:.0f} GB RAM"
    except (AttributeError, ValueError, OSError):  # Windows: no sysconf
        pass
    git_user = git_out("config", "user.name").strip()
    print(f"# Detected {datetime.date.today()} by `python {self_cmd()} local`; `python` is the interpreter that ran it.")
    print(f"# Check each value, ask the user for the keys in {ctx.CFG['local_example']} that are not here.")
    print(f"- machine: {platform.node()} ({platform.system()} {platform.release()}, {platform.machine()}, {os.cpu_count()} CPUs{ram})")
    print(f"- user: {getpass.getuser()}" + (f" (git: {git_user})" if git_user else ""))
    print(f"- python: {sys.executable} (Python {platform.python_version()})")
    print(f"- nvidia_gpu: {'yes (nvidia-smi found)' if shutil.which('nvidia-smi') else 'no'}")
