"""The `check` command: the CI gate over generated files, doc health, code headers and portability."""
from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

from . import ctx, variants, work
from .beliefs import belief_warnings
from .names import name_warnings
from .ctx import (
    CODE_EXT, DOCMAP_VERSION, HOME_PATH, LAUNCHER, MONTHS, git_out, git_run, mask_markdown, matches, self_cmd,
    listed, tracked_files, under,
)
from .docs import START, code_dirs, generated, read_total_limit, read_whole_costs, readme_description, shorter_map_hint
from .git_ops import conflicted, merged_worktrees, numbered_prefix, old_worklog_entries, worktrees_lacking_links
from .hints import diff_hints
from .ids import corrections, id_warnings, missing_result_citations, typed_id_warnings, uncorrected_citations, unknown_ignores
from .lang_py import file_summary
from .lifecycle import (
    decided_by_warnings, lifecycle_findings, max_retired_age, result_run_warnings, results_provenance_warnings, retired_docs,
    results_title_warnings, workflow_card_warnings,
)
from .public import public_check
from .search import sibling_warnings
from .users import guide_warnings, readme_status_warnings


HEADER_FORMS = "# // -- % ; /* /**"


def _version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def installed_skills() -> list[tuple[str, str]]:
    """(version, where) of every project-foundations copy installed on this machine: PROJECT_FOUNDATIONS_DIR (a skill folder),
    the strange-loop genome clone, and Claude Code's installed plugins in $CLAUDE_CONFIG_DIR, ~/.claude and ~/.claude-*."""
    found: list[tuple[str, str]] = []

    def skill_dir(d: Path, where: str) -> None:
        src = d / "scripts" / "docmap.py"
        try:
            if src.resolve() != LAUNCHER and (m := re.search(r'^DOCMAP_VERSION = "([\d.]+)"', src.read_text(encoding="utf-8"), re.M)):
                found.append((m.group(1), where))
        except OSError:
            pass
    if env := os.environ.get("PROJECT_FOUNDATIONS_DIR"):
        skill_dir(Path(env).expanduser(), "PROJECT_FOUNDATIONS_DIR")
    try:
        genome = Path((Path.home() / ".config" / "strange-loop" / "genome").read_text(encoding="utf-8").strip()).expanduser()
        skill_dir(genome / "plugins" / "project-foundations" / "skills" / "project-foundations", "the skills clone")
    except OSError:
        pass
    dirs = [Path(os.environ["CLAUDE_CONFIG_DIR"]).expanduser()] if os.environ.get("CLAUDE_CONFIG_DIR") else []
    try:
        dirs += [Path.home() / ".claude", *sorted(Path.home().glob(".claude-*"))]
    except OSError:
        pass
    for d in dict.fromkeys(dirs):
        try:
            data = json.loads((d / "plugins" / "installed_plugins.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for key, entries in (data.get("plugins") or {}).items() if isinstance(data, dict) else ():
            if key.split("@")[0] == "project-foundations":
                for e in entries if isinstance(entries, list) else []:
                    if isinstance(e, dict) and e.get("installPath"):
                        skill_dir(Path(e["installPath"]) / "skills" / "project-foundations", f"Claude Code ({d.name})")
    return found


def project_foundations_version() -> str:
    """The project's foundations version: [tool.docmap.foundations] version when recorded, else this copy's DOCMAP_VERSION."""
    rec = ctx.CFG.get("foundations") or {}
    v = rec.get("version") if isinstance(rec, dict) else None
    return v if isinstance(v, str) and re.fullmatch(r"\d+\.\d+(\.\d+)?", v) else DOCMAP_VERSION


def newer_docmap() -> str | None:
    """One info line when this machine has a newer project-foundations than the project uses (never in CI, never a warning)."""
    if os.environ.get("CI"):
        return None
    try:
        mine = project_foundations_version()
        newer = [(v, w) for v, w in installed_skills() if _version_key(v) > _version_key(mine)]
    except (OSError, ValueError):
        return None
    if not newer:
        return None
    v, where = max(newer, key=lambda x: _version_key(x[0]))
    return (f"info: this project uses project-foundations {mine}; the project-foundations skill has {v} on this machine ({where}). "
            "Tell the person once; upgrade only when they ask (\"upgrade project foundations\"). "
            "What changed, and what is optional: the skill's references/changes.md")


# Every warning has a class, read from its text so the modules that raise them stay simple (references/docmap-config.md):
#   fix:    mechanical or structural; any agent fixes it now, whoever caused it (with fix_as_errors, an error)
#   review: needs re-checking against the code or is time-based; never re-date or rotate without doing the check
#   owner:  needs the person's decision; list it under STATUS's "Waiting for the owner"
REVIEW = re.compile(r"no Status line in its first lines|Status current without a verified date|last verified \d+ days ago"
                    r"|, superseded by .+; update the claim|Works row\(s\) last verified|was expected to end"
                    r"|last changed \d+ commits ago|changed by \d+ lines since|has entries from earlier months"
                    r"|without naming the correction|not in the RESULTS log|naming no earlier entry"
                    r"|citing evidence that a later entry corrects|a belief and are not in its For/Against"
                    r"|with no uncorrected For evidence|missing or stock value|not checked for more than verify_max_days")
OWNER = re.compile(r"proposal open for \d+ days|parked for \d+ days|parked without a date|agents read it whole every time|files agents read whole at session start"
                   r"|AGENTS\.md is over \d+ lines|public export would leak|provenance; set results_provenance_since"
                   r"|has no Decided by line|no Decided by line and \d+ people|set results_title_since"
                   r"|over beliefs_max|AGENTS\.md is over \d+ bytes")
NOT_PROMOTED = re.compile(r" is missing; create it from | lacks .+ \(see |retired docs in live folders|which is merged into"
                          r"|lacking configured worktree_links|over readme_description_max|longer than results_title_max"
                          r"|`find` does not search it")   # an upgrade must not turn CI red over old text
# goals, plans, questions and variants (7.0): their key phrases live beside the messages
REVIEW = re.compile(f"{REVIEW.pattern}|{work.REVIEW_TEXT}")
OWNER = re.compile(f"{OWNER.pattern}|{work.OWNER_TEXT}|{variants.OWNER_TEXT}")
NOT_PROMOTED = re.compile(f"{NOT_PROMOTED.pattern}|{work.KEPT_TEXT}|{variants.KEPT_TEXT}")


def warning_class(msg: str) -> str:
    return "review" if REVIEW.search(msg) else "owner" if OWNER.search(msg) else "fix"


GROUPS = {"owner": "for the owner (a decision; list it once under STATUS's Waiting for the owner):",   # printed in this order
          "review": "review (re-check against the code before changing; never re-date or rotate without the check):",
          "fix": "fix now (mechanical; any agent, whoever caused it; a separate commit when it is not from your change):"}


def _status_works_missing(ln: str, files_set: set[str], basenames: set[str], mods: dict, pkg_tops: set[str]) -> list[str]:
    """Return missing path/module names cited inside backticks on a STATUS ## Works line."""
    missing = []
    non_mod_ext = CODE_EXT | {".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".csv",
                              ".png", ".svg", ".pdf", ".sh", ".html", ".css", ".lock", ".cfg", ".ini", ".in"}
    for span in re.findall(r"`([^`\n]+)`", ln):
        for raw in span.split():
            tok = raw.strip(",:;()[]'\"")
            if not tok or tok.startswith(("-", "/", "~", "http:", "https:")) or any(c in tok for c in "*<>{}$="):
                continue
            if "/" in tok:
                if Path(tok).suffix in CODE_EXT and tok not in files_set and not (ctx.ROOT / tok).exists():
                    missing.append(tok)
            elif Path(tok).suffix in CODE_EXT:
                if tok not in basenames and tok not in files_set and not (ctx.ROOT / tok).exists():
                    missing.append(tok)
            elif re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+", tok):
                if Path(tok).suffix.lower() in non_mod_ext:
                    continue
                top = tok.split(".")[0]
                if top in pkg_tops and tok not in mods:
                    rel = tok.replace(".", "/")
                    if not (ctx.ROOT / f"{rel}.py").exists() and not (ctx.ROOT / rel).is_dir() and not (ctx.ROOT / "src" / f"{rel}.py").exists():
                        missing.append(tok)
    return missing


def table_cells(row: str) -> list[str]:
    """Cells of a Markdown table row, split on unescaped pipes: a `|` after an even number of backslashes (GitHub splits
    inside code spans too)."""
    cells, cur, slashes = [], [], 0
    for ch in row.strip():
        if ch == "|" and slashes % 2 == 0:
            cells.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        slashes = slashes + 1 if ch == "\\" else 0
    cells.append("".join(cur))
    if cells and not cells[0].strip():
        cells = cells[1:]       # leading pipe
    if len(cells) > 1 and not cells[-1].strip():
        cells = cells[:-1]      # trailing pipe
    return [c.strip() for c in cells]


def iso_dates(text: str) -> list:
    """The valid YYYY-MM-DD dates in text, as datetime.date."""
    import datetime
    out = []
    for m in re.findall(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)", text):
        try:
            out.append(datetime.date.fromisoformat(m))
        except ValueError:
            pass
    return out


MONTH_RE = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"


def row_dates(text: str, today) -> list:
    """Dates in a STATUS cell: ISO, '29 Oct' / '29 October 2026', or 'Oct 29' / 'Oct 29, 2026' (no year: the latest such
    date not after today; 29 Feb then falls in the latest leap year). Lowercase 'may' is the verb, not the month."""
    import calendar, datetime
    out = iso_dates(text)
    day_first = r"(?<!\d)(?P<d>\d{1,2})\s+(?P<m>" + MONTH_RE[1:-1] + r")\b\.?(?:,?\s+(?P<y>\d{4}))?"
    month_first = r"\b(?P<m>" + MONTH_RE[1:-1] + r")\b\.?\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?\b(?!:)(?:,?\s+(?P<y>\d{4}))?"
    for pat in (day_first, month_first):
        for m in re.finditer(pat, text, re.I):
            if m.group("m") == "may":
                continue
            mon = next(i for name, i in MONTHS.items() if name.startswith(m.group("m").lower()[:3]))
            day, year = int(m.group("d")), int(m.group("y")) if m.group("y") else None
            if year is None:
                year = today.year if (mon, day) <= (today.month, today.day) else today.year - 1
                while mon == 2 and day == 29 and not calendar.isleap(year):
                    year -= 1
            try:
                out.append(datetime.date(year, mon, day))
            except ValueError:
                continue
    return out


def ledger_warnings(files: list[str], every: bool) -> list[str]:
    """One line per kind over the ledgers: `Corrects:` fields that name no earlier entry, live docs citing a corrected
    entry without its correction (O103), and citations of RESULTS entries that do not exist (O108)."""
    found, problems = corrections()
    out = []
    if problems:
        out.append(f"{len(problems)} Corrects/Weakens/Supersedes reference(s) naming no earlier entry (fix the id in a new "
                   f"entry, or the draft before committing): {listed(problems, every)}")
    if unknown := unknown_ignores():
        out.append(f"{len(unknown)} corrections_ignore item(s) that name no correction in the ledgers (write \"R30 by R33\": the "
                   f"corrected entry, then the one that names it; or remove the item): {listed(unknown, every)}")
    if bare := uncorrected_citations(files, found):
        out.append(f"{len(bare)} citation(s) of a corrected entry without naming the correction in the same paragraph, row "
                   f"or item (`get` the entry, then say what still holds): {listed(bare, every)}")
    if gone := missing_result_citations(files):
        out.append(f"{len(gone)} citation(s) of an entry that is not in the RESULTS log (never added, or another repository's: "
                   f"name it): {listed(gone, every)}")
    return out


def long_description_warnings(files: list[str], every: bool) -> list[str]:
    """One line for the folder README first sentences (what MAP.md shows) over readme_description_max (O96)."""
    limit = ctx.CFG["readme_description_max"]
    long = [(len(readme_description(d)), d) for d in code_dirs(files)]
    long = [f"`{d}/README.md` {n} characters" for n, d in sorted(long, key=lambda x: (-x[0], x[1])) if n > limit]
    if not long:
        return []
    return [f"{len(long)} folder description(s) over readme_description_max = {limit} characters (MAP.md and the parent "
            f"folder's table show the whole first sentence: make it short, move the rest below it): {listed(long, every)}"]


def cmd_check(args):
    base = args[args.index("--base") + 1] if "--base" in args[:-1] else None
    every = "--all" in args
    cmd = self_cmd()
    files = tracked_files()
    gen, mods = generated(files)
    errors, warnings = [], []   # warnings: (rank, text), printed by consequence: 0 version drift, 1 reading budgets,
    warn = lambda rank, msg: warnings.append((rank, msg))   # 2 merged worktrees, 3 lifecycle and STATUS, 4 ids
    for f in conflicted(files):
        errors.append(f"{f}: unresolved merge conflict (`update` resolves those inside generated content)")
    for path, text in gen.items():
        p = ctx.ROOT / path
        if not p.exists() or p.read_text(encoding="utf-8") != text:
            errors.append(f"{path}: generated content is stale; run `python {cmd} update`")
    for d in code_dirs(files):
        readme = ctx.ROOT / d / "README.md"
        if not readme.exists() or "TODO(docmap)" in readme.read_text(encoding="utf-8"):
            errors.append(f"{d}/README.md: missing or has no description (TODO(docmap))")
    for m in mods.values():
        if m.tree is None:
            errors.append(f"{m.path}: does not parse")
        elif not m.summary and not matches(m.path, ctx.CFG["docstring_exempt"]):
            errors.append(f"{m.path}: no module docstring (first line = what the file is for)")
    for f in files:  # other code files: want a header comment
        if Path(f).suffix in CODE_EXT - {".py"} and not file_summary(f, {}) and not matches(f, ctx.CFG["docstring_exempt"]) \
                and not under(f, ctx.CFG["archive_dir"]):
            errors.append(f"{f}: no header comment (the file's first line must be a comment: {HEADER_FORMS})")
    md_files = [f for f in files if f.endswith(".md")]
    for f in md_files:  # relative links
        text = (ctx.ROOT / f).read_text(encoding="utf-8", errors="replace")
        if matches(f, ctx.CFG["link_exempt"]) or under(f, ctx.CFG["archive_dir"]):
            continue
        text = mask_markdown(text, blocks=False, fences=True, inline=True)  # generated tables' links are checked too
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:|^#|^<", target):
                continue
            t = target.split("#")[0]
            if t and not exists_exact(ctx.ROOT / Path(f).parent / t):
                from .public import public_layout_link
                if public_layout_link(f, t):
                    continue
                errors.append(f"{f}: broken link -> {target}" + (" (letter case differs)" if (ctx.ROOT / Path(f).parent / t).exists() else ""))
    for ix in ctx.CFG["indexes"]:  # cited ids exist
        if "ids" not in ix or not (ctx.ROOT / ix["file"]).exists():
            continue
        defined = {m.group(1) for ln in (ctx.ROOT / ix["file"]).read_text(encoding="utf-8").splitlines()
                   if (m := re.match(ix["pattern"], ln))}
        for f in dict.fromkeys(md_files + ["AGENTS.md"]):  # AGENTS.md is usually in md_files already
            if (ctx.ROOT / f).exists() and not matches(f, ctx.CFG["id_missing_exempt"]):
                text = (ctx.ROOT / f).read_text(encoding="utf-8", errors="replace")
                # ids inside code (e.g. a `D01` label) or URLs (e.g. aclanthology.org/D19-3044) are not citations
                text = re.sub(r"https?://\S+", "", mask_markdown(text, blocks=False, fences=True, inline=True))
                for ref in set(re.findall(ix["ids"], text)):
                    if ref not in defined:
                        warn(4, f"{f}: cites {ref}, which is not in {ix['file']}")
    for w in id_warnings(files):  # one id, one meaning: bare citations of an id defined in several folders
        warn(4, w)
    if ctx.CFG["number_prefix_check"]:
        by_dir_num: dict[tuple[str, int], list[str]] = defaultdict(list)
        for f in files:
            if under(f, ctx.CFG["archive_dir"]):
                continue
            d = Path(f).parent.as_posix()
            if matches(d, ctx.CFG["number_prefix_exempt"]) or matches(f, ctx.CFG["number_prefix_exempt"]):
                continue
            if parsed := numbered_prefix(Path(f).name):
                by_dir_num[(d, parsed[0])].append(Path(f).name)
        for (d, num), names in sorted(by_dir_num.items()):
            if len({Path(n).stem for n in names}) > 1:
                both = ", ".join(names[:-1]) + f" and {names[-1]}" if len(names) > 2 else f"{names[0]} and {names[1]}"
                warn(4, f"{d}: {both} share the number {num} (rename one, or set number_prefix_exempt / number_prefix_check = false)")
    for w in typed_id_warnings(files) + result_run_warnings():  # O26: typed ids resolve + result run refs
        warn(4, w)
    for w in ledger_warnings(files, every):
        warn(4, w)
    for w in results_title_warnings(every) + long_description_warnings(files, every):
        warn(3, w)
    for w in results_provenance_warnings() + decided_by_warnings() + workflow_card_warnings(files) + readme_status_warnings(files) + guide_warnings(files):  # O25, O40, O56, O57
        warn(3, w)
    for module in (work, variants):   # goals, plan headers, questions, declared variants
        more_errors, more_warnings = module.findings(files, every)
        errors += more_errors
        for w in more_warnings:
            warn(3, w)
    for w in belief_warnings(every) + name_warnings(every):   # both silent unless the project has the file
        warn(3, w)
    for w in sibling_warnings():
        warn(3, w)
    public_errors, public_warnings = public_check()   # the public module: silent unless [tool.docmap.public] exists
    errors += public_errors
    for w in public_warnings:
        warn(3, w)
    status = ctx.ROOT / ctx.CFG["status"]
    if status.exists():  # STATUS keeps one short line per workstream and names live code in Works
        import datetime
        today = datetime.date.today()
        files_set = set(files)
        basenames = {Path(f).name for f in files}
        pkg_tops = {m.split(".")[0] for m in mods} | {f.split("/")[0] for f in files if "/" in f}
        section = ""
        table, old_works = None, []   # table: {line, cells, header, section, bad}

        def close_table():
            if table and table["bad"]:
                warn(3, f"{ctx.CFG['status']}:{table['line']}: table under '{table['section']}' has rows whose cell count differs from its "
                        f"header's {table['cells']} (lines {', '.join(map(str, table['bad']))}); a stray `|` splits a cell (escape it as \\|)")
        for n, ln in enumerate(mask_markdown(status.read_text(encoding="utf-8"), fences=True).splitlines(), 1):  # blocks and code are blank lines
            s = ln.strip()
            if not s.startswith("|"):
                close_table()
                table = None
            if s.startswith("#"):
                section = s.lstrip("#").strip().lower()
                continue
            separator = bool(re.fullmatch(r"[\s:|-]+", s))
            data_row = False
            if s.startswith("|"):
                cells = table_cells(s)
                if table is None:
                    table = {"line": n, "cells": len(cells), "header": [c.lower() for c in cells], "section": section, "bad": []}
                else:
                    data_row = not separator
                    if len(cells) != table["cells"]:
                        table["bad"].append(n)
                if data_row and section.startswith("in flight"):   # [compute] an In-flight row past its expected end
                    col = next((k for k, h in enumerate(table["header"]) if re.search(r"\bend\b", h)), len(table["header"]) - 1)
                    cell = cells[col] if col < len(cells) else ""
                    ends = [d for d in iso_dates(cell) if d < today]
                    if ends:
                        warn(3, f"{ctx.CFG['status']}:{n}: In-flight '{cells[0][:60]}' was expected to end {ends[0]}; run its health check, "
                                "report successes and failures, then update or remove the row")
            if section.startswith("works") and not separator and (data_row or not s.startswith("|")) and s:
                cells_text = " ".join(table_cells(s)[1:]) if s.startswith("|") else s   # verification cells only
                ds = row_dates(re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", cells_text), today)
                if ds and (today - max(ds)).days > ctx.CFG["verify_max_days"]:
                    old_works.append(n)
            if section.startswith("works") and not separator:
                for tok in _status_works_missing(ln, files_set, basenames, mods, pkg_tops):
                    warn(3, f"{ctx.CFG['status']}:{n}: Works names `{tok}`, which does not exist in the repo")
            if s.startswith("|"):
                if section != "workstreams" or re.fullmatch(r"[\s:|-]+", s):
                    continue  # other tables (Works, verification commands) may hold long cells
                w = " ".join(c.strip() for c in s.strip("|").split("|")).split()
            else:
                w = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", ln).split()
            if len(w) > ctx.CFG["status_line_max_words"]:
                warn(3, f"{ctx.CFG['status']}:{n}: a line of {len(w)} words (status_line_max_words = {ctx.CFG['status_line_max_words']}); "
                        "keep one short line per workstream and move the detail to the workstream's own folder or plan")
        close_table()
        if old_works:
            warn(3, f"{ctx.CFG['status']}: {len(old_works)} Works row(s) last verified more than verify_max_days = {ctx.CFG['verify_max_days']} days "
                    f"ago (lines {', '.join(map(str, old_works))}); re-run their checks and re-date them (a newer 'Updated' date does not verify them)")
    for rule in ctx.CFG["forbid"]:  # import boundaries
        for m in mods.values():
            if not (m.name == rule["source"] or m.name.startswith(rule["source"] + ".")):
                continue
            if any(m.name == e or m.name.startswith(e + ".") for e in rule.get("except", [])):
                continue
            for target, _name, line, top in m.imports:
                if top and any(target == b or target.startswith(b + ".") for b in rule["imports"]):
                    errors.append(f"{m.path}:{line}: imports {target} ({rule.get('reason', 'forbidden by [tool.docmap].forbid')})")
    if ctx.UNKNOWN_KEYS:
        warn(0, f"unknown config key(s) {', '.join(ctx.UNKNOWN_KEYS)} (a typo? or a key from a newer docmap); known keys: DEFAULTS in docmap.py "
                "or references/docmap-config.md")
    local, example = ctx.ROOT / ctx.CFG["local"], ctx.ROOT / ctx.CFG["local_example"]
    if local.exists() and (r := git_run("check-ignore", "-q", ctx.CFG["local"])) and r.returncode == 1:
        errors.append(f"{ctx.CFG['local']}: holds machine facts but is not git-ignored (add `*.local.md` to .gitignore)")
    if example.exists() and not os.environ.get("CI"):
        if not local.exists():
            warn(3, f"{ctx.CFG['local']} is missing; create it from {ctx.CFG['local_example']} (`python {cmd} local`)")
        elif missing := local_keys(example) - local_keys(local):
            warn(3, f"{ctx.CFG['local']} lacks {', '.join(sorted(missing))} (see {ctx.CFG['local_example']})")
    by_path, leaks = {m.path: m for m in mods.values()}, local_paths()
    for f in files:  # tracked files name AGENTS.local.md keys, never this machine's paths
        if matches(f, ctx.CFG["portable_exempt"]):
            continue
        if matches(f, ctx.CFG["portable"]):
            text = (ctx.ROOT / f).read_text(encoding="utf-8", errors="replace")
        elif Path(f).suffix in CODE_EXT:
            text = by_path[f].doc if f in by_path else file_summary(f, {})
        else:
            continue
        text = re.sub(r"https?://\S+", "", text)
        for hit in sorted(set(HOME_PATH.findall(text)) | {p for p in leaks if p in text}):
            if hit not in ctx.CFG["portable_allow"]:
                errors.append(f"{f}: machine-specific path {hit}; refer to the {ctx.CFG['local']} key instead")
    problems, notes = lifecycle_findings(files)
    for x in problems:
        errors.append(x) if ctx.CFG["lifecycle_strict"] else warn(3, x)
    for x in notes:
        warn(3, x)
    gone = retired_docs(files)
    held = work.held_docs(files, gone)   # an open question keeps its doc out of `archive`; warned above
    if retired := [f for f in gone if f not in held]:  # one line, not one per file; strict: an error once the grace period is over
        msg = f"{len(retired)} retired docs in live folders: `python {cmd} archive` lists them and where they would go"
        age = max_retired_age(retired, ctx.CFG["archive_grace_days"]) if ctx.CFG["lifecycle_strict"] else 0
        if age > ctx.CFG["archive_grace_days"]:
            errors.append(f"{msg}; the oldest was retired {age} days ago (archive_grace_days = {ctx.CFG['archive_grace_days']})")
        else:
            warn(3, msg)
    costs = read_whole_costs()
    total = sum(n for _, n, _ in costs)
    limit, acc = read_total_limit()
    for path, tokens, hint in costs:
        if tokens > ctx.CFG["read_max_tokens"] and not (acc and path == ctx.CFG["map"] and total <= limit):   # an accepted map may grow
            warn(1, f"{path}: about {tokens} tokens, and agents read it whole every time "
                            f"(read_max_tokens = {ctx.CFG['read_max_tokens']}, per file); {hint}")
    if total > limit:
        since = (f"grew more than read_growth_max = {ctx.CFG['read_growth_max']} past the accepted {acc}" if acc
                 else f"read_total_max_tokens = {ctx.CFG['read_total_max_tokens']}, all files together")
        short = shorter_map_hint()
        trim = (f"AGENTS.md, {ctx.CFG['local']} and what `start` prints"
                if any(p == START for p, _n, _h in costs) else f"AGENTS.md, {ctx.CFG['local']}, STATUS and the WORKLOG (`rotate --keep N`)")
        warn(1, f"files agents read whole at session start total about {total} tokens ({since}); "
                        f"`python {cmd} stats` shows each: trim {trim} first; " + (f"then: {short}" if short else
                        f"when they are lean, accept the size with `python {cmd} stats --accept` "
                        f"rather than collapsing the map below about half the files listed"))
    agents = ctx.ROOT / "AGENTS.md"
    if agents.exists() and len(agents.read_text(encoding="utf-8").splitlines()) > ctx.CFG["agents_max_lines"]:
        warn(1, f"AGENTS.md is over {ctx.CFG['agents_max_lines']} lines; move detail into folder READMEs or docs/")
    if agents.exists() and (size := len(agents.read_bytes())) > ctx.CFG["agents_max_bytes"]:
        warn(1, f"AGENTS.md is over {ctx.CFG['agents_max_bytes']} bytes ({size}; agents_max_bytes): it is in every prompt, so keep "
                "the rules needed before acting and move the rest to docs/MAINTENANCE.md")
    if (ctx.ROOT / ctx.CFG["worklog"]).exists() and old_worklog_entries():
        warn(1, f"{ctx.CFG['worklog']} has entries from earlier months; run `python {cmd} rotate`")
    try:
        if git_out("rev-parse", "--is-shallow-repository").strip() == "false":
            last = git_out("log", "-1", "--format=%H", "--", ctx.CFG["status"]).strip()
            if last:
                n = int(git_out("rev-list", "--count", f"{last}..HEAD").strip() or 0)
                if n > ctx.CFG["status_max_commits"]:
                    warn(3, f"{ctx.CFG['status']} last changed {n} commits ago; is the snapshot current?")
    except ValueError:
        pass
    if lacking := worktrees_lacking_links():
        warn(2, f"{len(lacking)} worktree(s) lacking configured worktree_links, so tests there skip what needs them; run "
                f"`python {cmd} worktrees link DIR`: " + listed([f"{path} ({', '.join(x)})" for path, x in lacking], every))
    for path, br, base, idle in merged_worktrees():  # O28: warnings alone let 21 merged worktrees pile up for days
        msg = (f"worktree {path} is on branch {br}, which is merged into {base}; remove it with `git worktree remove {path}`, "
               f"or every clean merged one with `python {cmd} worktrees --remove`")
        if idle > ctx.CFG["worktree_stale_days"]:
            errors.append(f"{msg}; idle {idle:.0f} day(s), over worktree_stale_days = {ctx.CFG['worktree_stale_days']}")
        else:
            warn(2, msg)
    if notice := newer_docmap():   # info only: not counted, never changes the exit code
        print(notice)
    for line in diff_hints(base) if base else []:
        print(line)
    by_class: dict[str, list[str]] = {c: [] for c in GROUPS}
    for _rank, w in sorted(warnings, key=lambda x: x[0]):
        cls = warning_class(w)
        if cls == "fix" and ctx.CFG["fix_as_errors"] and not NOT_PROMOTED.search(w):
            errors.append(f"{w} (fix_as_errors)")
        else:
            by_class[cls].append(w)
    for cls, ws in by_class.items():
        if ws:
            print(f"-- {GROUPS[cls]}")
            for w in ws:
                print(f"warning: {w}")
    for e in errors:
        print(f"error: {e}")
    n = sum(map(len, by_class.values()))
    split = ", ".join(f"{len(ws)} {'for the owner' if c == 'owner' else 'to ' + c}" for c, ws in by_class.items() if ws)
    print(f"docmap check: {len(errors)} error(s), {n} warning(s)" + (f" ({split})" if n else ""))
    sys.exit(1 if errors else 0)


def local_keys(p: Path) -> set[str]:
    return {m.group(1) for ln in p.read_text(encoding="utf-8").splitlines() if (m := re.match(r"^\s*[-*]\s*([A-Za-z][\w-]*)\s*:", ln))}


def local_paths() -> set[str]:
    """Absolute paths named in AGENTS.local.md (they must not appear in tracked files)."""
    p = ctx.ROOT / ctx.CFG["local"]
    text = p.read_text(encoding="utf-8") if p.exists() else ""
    return set(re.findall(r"(?<![\w~.:/])(/[^\s`'\",;)]{6,}|[A-Za-z]:\\[^\s`'\",;)]{4,})", text))


def exists_exact(p: Path) -> bool:
    """Path exists with exactly this letter case (macOS and Windows file systems ignore case; Linux CI does not)."""
    p = Path(os.path.normpath(p))
    if not p.exists():
        return False
    cur = Path(p.anchor)
    for part in p.parts[1:]:
        try:
            if part not in os.listdir(cur):
                return False
        except OSError:
            return True
        cur = cur / part
    return True
