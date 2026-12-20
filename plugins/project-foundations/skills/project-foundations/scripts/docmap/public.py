"""The public module: `export` generates a public tree from the private repository (allowlist, renames, private blocks, a leak check, never a push); `check` runs the same leak check as warnings."""
from __future__ import annotations

import os
import posixpath
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from . import ctx
from .ctx import HOME_PATH, git_out, git_run, mask_markdown, parse_flags, plural
from .users import LINK, SCHEME


__all__ = ["cmd_export", "public_check"]

USAGE = ("usage: export --to DIR [--ref REF] [--dry-run [--worktree]]   (DIR: the public repository's folder; --to may come from [tool.docmap.public].target; "
         "--dry-run --worktree plans the working tree instead of a commit)")
KEYS = {"include", "exclude", "rename", "people", "leak_patterns", "leak_allow", "target"}
LIST_KEYS = ("include", "exclude", "people", "leak_patterns", "leak_allow")
PRIVATE_START, PRIVATE_END = "<!-- private:start -->", "<!-- private:end -->"
URL = re.compile(r"https?://\S+")
TABLE_HEADER = re.compile(r"^\s*\[\[?\s*[\w\"'. -]+\s*\]\]?\s*(?:#.*)?$")   # a TOML table header line (a row of a multi-line array has commas or values)
CONFIG_FILES = {"pyproject.toml": re.compile(r"^\s*\[\s*tool\s*\.\s*docmap\s*\.\s*public\s*(?:\.[^\]]*)?\]\s*(?:#.*)?$"),
                "docmap.toml": re.compile(r"^\s*\[\s*public\s*(?:\.[^\]]*)?\]\s*(?:#.*)?$")}
PATH_TOKEN = re.compile(r"(?<![\w~/-])[\w.-]+(?:/[\w.-]+)+")
HOW_TO_CONFIGURE = ('configure it in pyproject.toml (or docmap.toml with [public]):\n\n[tool.docmap.public]\n'
                    'include = ["src/**", "tests/**", "docs/guide/**", "README.md", "LICENSE"]   # allowlist of globs\n'
                    'rename = {"docs/public/AGENTS.md" = "AGENTS.md"}                               # optional: private path = public path\n'
                    '\nsee references/public.md in the project-foundations skill')


@dataclass
class Entry:
    """One file of the public tree: where it comes from, its content after private blocks are removed, and the text the leak check reads."""
    src: str
    data: bytes
    scan: str | None   # None: binary, not checked; private-block lines are blank so line numbers match the source
    mode: str = "100644"
    note: str = ""     # what the export changed in the file besides private blocks (shown in the plan)


# ---------------------------------------------------------------- configuration and file selection
def glob_match(path: str, pat: str) -> bool:
    import fnmatch
    return fnmatch.fnmatchcase(path, pat) or (pat.startswith("**/") and fnmatch.fnmatchcase(path, pat[3:]))


def split_allow(entry: str) -> tuple[str | None, str]:
    """('glob', 'regex') for a leak_allow entry `glob:regex`; (None, regex) for a plain regex. The text before the first colon is a glob
    when it has no whitespace or regex-only characters and the colon is not a URL scheme's; wrap a plain regex that has a colon in `(?:...)`."""
    head, sep, tail = entry.partition(":")
    if sep and head and not re.search(r"[\s\\()+^$|{}]", head) and not tail.startswith("//"):
        return head, tail
    return None, entry


def public_config() -> tuple[dict | None, list[str], list[str]]:
    """(config, errors, warnings): config is None when the module is off (no `public` table) or the table is invalid (errors say why)."""
    raw = ctx.CFG.get("public")
    if raw is None:
        return None, [], []
    if not isinstance(raw, dict):
        return None, ["[tool.docmap.public] must be a table"], []
    errors = [f"[tool.docmap.public].{k} must be a list of strings" for k in LIST_KEYS
              if k in raw and not (isinstance(raw[k], list) and all(isinstance(x, str) for x in raw[k]))]
    if "rename" in raw and not (isinstance(raw["rename"], dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in raw["rename"].items())):
        errors.append("[tool.docmap.public].rename must be a table of private path = public path")
    if "target" in raw and not isinstance(raw["target"], str):
        errors.append("[tool.docmap.public].target must be a string")
    if "include" not in raw:
        errors.append("[tool.docmap.public].include is required: the list of globs that may be exported (an allowlist)")
    if errors:
        return None, errors, []
    cfg = {"include": raw["include"], "exclude": raw.get("exclude", []), "rename": raw.get("rename", {}), "people": raw.get("people", []),
           "leak_patterns": raw.get("leak_patterns", []), "leak_allow": raw.get("leak_allow", []), "target": raw.get("target", "")}
    for key, pats in (("leak_patterns", cfg["leak_patterns"]), ("leak_allow", [split_allow(a)[1] for a in cfg["leak_allow"]])):
        for p in pats:
            try:
                re.compile(p)
            except re.error as exc:
                errors.append(f"[tool.docmap.public].{key}: bad regex {p!r}: {exc}")
    for dst in cfg["rename"].values():
        norm = posixpath.normpath(dst)
        if norm.startswith(("/", "..")) or norm.split("/")[0] == ".git" or norm == ".":
            errors.append(f"[tool.docmap.public].rename: {dst!r} is not a path inside the public tree")
    if errors:
        return None, errors, []
    return cfg, [], [f"[tool.docmap.public]: unknown key {k} (known: {', '.join(sorted(KEYS))})" for k in raw if k not in KEYS]


def select(paths: list[str], cfg: dict) -> tuple[dict[str, str], list[str]]:
    """({public path: source path}, problems): the allowlist minus excludes, then the renames (a rename moves its source, is exported even
    when include misses it, and wins over an included file with the target's name)."""
    present = set(paths)
    out = {p: p for p in paths if any(glob_match(p, g) for g in cfg["include"]) and not any(glob_match(p, g) for g in cfg["exclude"])}
    problems, seen = [], {}
    for src, dst in cfg["rename"].items():
        if src not in present:
            problems.append(f"rename: {src} is not a tracked file")
            continue
        dst = posixpath.normpath(dst)
        if dst in seen:
            problems.append(f"rename: {seen[dst]} and {src} both become {dst}")
            continue
        seen[dst] = src
        out.pop(src, None)
        out[dst] = src
    if not out:
        problems.append("nothing to export: include matches no tracked file")
    return dict(sorted(out.items())), problems


# ---------------------------------------------------------------- private blocks and the exported tree
def strip_private(text: str) -> tuple[str, str, list[tuple[int, str]]]:
    """(kept text, scan text, errors): lines from a `private:start` line to a `private:end` line (markers alone on their line, inclusive)
    are dropped from the kept text and blanked in the scan text, so scan line numbers match the source."""
    kept, scan, errors, opened = [], [], [], 0
    for n, line in enumerate(text.splitlines(keepends=True), 1):
        s = line.strip()
        if s == PRIVATE_START:
            if opened:
                errors.append((n, f"private:start inside the block opened at line {opened}"))
            else:
                opened = n
            scan.append("\n")
        elif s == PRIVATE_END:
            if not opened:
                errors.append((n, "private:end without a private:start"))
                kept.append(line)
                scan.append(line)
            else:
                opened = 0
                scan.append("\n")
        elif opened:
            scan.append("\n")
        else:
            kept.append(line)
            scan.append(line)
    if opened:
        errors.append((opened, "private:start is never closed (no private:end)"))
    return "".join(kept), "".join(scan), errors


def strip_public_table(src: str, kept: str, scan: str) -> tuple[str, str, str, list[str]]:
    """(kept, scan, note, errors) for a config file that is exported: the [tool.docmap.public] table (pyproject.toml) or [public] (docmap.toml) holds the
    people list and the leak patterns, so it never leaves. Its lines are dropped from kept and blanked in scan (line numbers still match the source).
    A public table that is not a standalone table (inline, dotted keys) cannot be cut by lines: an error, never a quiet export of it."""
    rx = CONFIG_FILES.get(src)
    if rx is None:
        return kept, scan, "", []
    def table_lines(text: str) -> set[int]:
        drop, inside = set(), False
        for n, ln in enumerate(text.splitlines(), 1):
            if TABLE_HEADER.match(ln):
                inside = bool(rx.match(ln))
            if inside:
                drop.add(n)
        return drop
    drop_kept, drop_scan = table_lines(kept), table_lines(scan)
    kept2 = "".join(ln for n, ln in enumerate(kept.splitlines(keepends=True), 1) if n not in drop_kept)
    scan2 = "".join("\n" if n in drop_scan else ln for n, ln in enumerate(scan.splitlines(keepends=True), 1))
    try:
        import tomllib
        data = tomllib.loads(kept2)
    except ImportError:
        data = None
    except ValueError as exc:
        return kept, scan, "", [f"{src}: cannot remove the public table from the export ({exc}); fix the file or move [public] to docmap.toml outside include"]
    if data is not None and (data.get("tool", {}).get("docmap", {}) if src == "pyproject.toml" else data).get("public") is not None:
        return kept, scan, "", [f"{src}: holds the public configuration (people, leak patterns) in a form that cannot be removed from the export; "
                                f"write it as a standalone table, or put [public] in docmap.toml and keep that file out of include"]
    name = "tool.docmap.public" if src == "pyproject.toml" else "public"
    return kept2, scan2, (f"{src}: the [{name}] table ({len(drop_kept)} lines) is removed from the export" if drop_kept else ""), []


def decode_text(data: bytes) -> str | None:
    """The UTF-8 text of a file, or None for a binary file (a NUL in the first 8 KB, or not UTF-8)."""
    if b"\0" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def build_entries(plan: dict[str, str], read, modes: dict[str, str] | None = None) -> tuple[dict[str, Entry], list[str]]:
    """({public path: Entry}, errors) for a plan; `read(source)` gives a file's bytes. Unclosed private markers are errors."""
    entries, errors = {}, []
    for pub, src in plan.items():
        data = read(src)
        text = decode_text(data)
        mode = (modes or {}).get(src, "100644")
        if text is None:
            entries[pub] = Entry(src, data, None, mode)
            continue
        kept, scan, errs = strip_private(text)
        errors += [f"{src}:{n}: {msg}" for n, msg in errs]
        kept, scan, note, table_errors = strip_public_table(src, kept, scan)
        errors += table_errors
        entries[pub] = Entry(src, kept.encode("utf-8"), scan, mode, note)
    return entries, errors


# ---------------------------------------------------------------- the leak check
def private_paths() -> list[str]:
    """Repo paths of the private documents: status, worklog, every configured index, the run index, the local machine files."""
    runs = ctx.CFG.get("runs")
    runs_file = runs.get("out", "docs/RUNS.md") if isinstance(runs, dict) else "docs/RUNS.md"
    paths = [ctx.CFG["status"], ctx.CFG["worklog"], *(ix["file"] for ix in ctx.CFG["indexes"]), runs_file, ctx.CFG["local"], ctx.CFG["local_example"]]
    return list(dict.fromkeys(p for p in paths if p))


def private_doc_patterns() -> list[re.Pattern]:
    """Where a private document is named: its configured path (docs/STATUS.md, also behind ./ or ../), not its bare file name, which a tool's own
    cache file may share. Links that resolve to it are found separately, in leak_findings."""
    pats = [re.compile(r"(?<![\w~/-])(?:\.{1,2}/)*" + re.escape(posixpath.normpath(p)) + r"(?![\w-])") for p in private_paths()]
    wl = str(ctx.CFG["worklog_dir"] or "").rstrip("/")
    if wl:
        pats.append(re.compile(r"(?<![\w.-])" + re.escape(wl) + r"(?:/[\w./-]*)?(?![\w-])"))
    return pats


def id_patterns(exported_sources: set[str]) -> list[re.Pattern]:
    """Regexes for the id families this repo defines: configured indexes' `ids`, RESULTS entries (R5), `id_resolve` prefixes and every
    family defined in a file that is not exported (only families the repo defines count, so a repo without decisions never flags "D3")."""
    from .ids import id_analysis, id_family
    from .lifecycle import results_entries, results_index
    tail = r"\d+(?:\.\d+)?[a-z]?(?![A-Za-z0-9_/]|\.\d)"
    before = r"(?<![A-Za-z0-9_/-])"
    out: dict[str, re.Pattern] = {}
    for ix in ctx.CFG["indexes"]:
        if "ids" in ix and (ctx.ROOT / ix["file"]).exists():
            try:
                out[ix["ids"]] = re.compile(ix["ids"])
            except re.error:
                pass
    res_file, res_pat = results_index()
    if results_entries(res_file, res_pat):
        out["R"] = re.compile(before + r"R-?" + tail)
    for p in ctx.CFG.get("id_resolve") or []:
        if str(p).strip():
            fam = str(p).strip().rstrip("-")
            out[fam + "-?"] = re.compile(before + re.escape(fam) + r"-?" + tail)
    defs, _amb, _cites, _lines = id_analysis(ctx.tracked_files())
    for i, files in defs.items():
        fam = id_family(i)
        if fam not in out and any(f not in exported_sources for f in files):
            out[fam] = re.compile(before + re.escape(fam) + tail)
    return list(out.values())


def parse_allow(entries: list[str]) -> list[tuple[str | None, re.Pattern]]:
    return [(g, re.compile(rx)) for g, rx in map(split_allow, entries)]


def leak_findings(cfg: dict, entries: dict[str, Entry], known: set[str]) -> tuple[list[str], list[str]]:
    """(findings, binary files not checked). A finding is `public-path:line: kind: match`; a guard, not a guarantee. `known` is every file
    of the private tree the export is taken from: a mention of one of them that the export lacks is a finding (`private path`)."""
    from .check import local_paths
    tree = set(entries)
    private = private_doc_patterns()
    ids = id_patterns({e.src for e in entries.values()})
    machine = [p for p in local_paths() if p not in ctx.CFG["portable_allow"]]
    people = [re.compile(r"(?<!\w)" + re.escape(p) + r"(?!\w)", re.I) for p in cfg["people"] if p.strip()]
    extra = [re.compile(p) for p in cfg["leak_patterns"]]
    allow = parse_allow(cfg["leak_allow"])
    own = {posixpath.normpath(p) for p in private_paths()}
    worklog_dir = str(ctx.CFG["worklog_dir"] or "").rstrip("/")
    is_private = lambda path: path in own or bool(worklog_dir and path.startswith(worklog_dir + "/"))
    hits: set[tuple[str, int, str, str]] = set()
    binary = []
    for pub, e in entries.items():
        if is_private(posixpath.normpath(e.src)):
            hits.add((pub, 1, "private doc", f"{e.src} is in the export"))
        if e.scan is None:
            binary.append(pub)
            continue
        for n, ln in enumerate(e.scan.splitlines(), 1):
            bare = URL.sub("", ln)
            for kind, rxs, text in (("private doc", private, ln), ("internal id", ids, bare), ("person", people, ln), ("leak pattern", extra, ln)):
                for rx in rxs:
                    hits.update((pub, n, kind, m.group(0)) for m in rx.finditer(text) if m.group(0))
            for m in HOME_PATH.finditer(bare):
                if m.group(0) not in ctx.CFG["portable_allow"]:
                    hits.add((pub, n, "machine path", m.group(0)))
            hits.update((pub, n, "machine path", p) for p in machine if p in bare)
            for m in PATH_TOKEN.finditer(bare):   # a file of the private repo that the public one lacks (a folder README pointing at docs/ARCHITECTURE.md)
                token = m.group(0).rstrip(".-")
                cands = {posixpath.normpath(token), posixpath.normpath(posixpath.join(posixpath.dirname(pub), token))}
                if not cands & tree and any(c in known and not is_private(c) for c in cands):
                    hits.add((pub, n, "private path", token))
        if pub.endswith((".md", ".markdown")):
            text = mask_markdown(e.scan, fences=True, inline=True, comments=True)
            for m in LINK.finditer(text):
                raw = (m.group(1) or m.group(2)).split("#")[0].split("?")[0]
                target = unquote(raw)
                if not target or SCHEME.match(target):
                    continue
                norm = posixpath.normpath(target.lstrip("/") if target.startswith("/") else posixpath.join(posixpath.dirname(pub), target))
                line = text.count("\n", 0, m.start()) + 1
                if is_private(norm):
                    hits.add((pub, line, "private doc", raw))
                if norm != "." and norm not in tree and not any(t.startswith(norm.rstrip("/") + "/") for t in tree):
                    hits.add((pub, line, "broken link", raw))
    broken = {(p, n, match) for p, n, kind, match in hits if kind == "broken link"}
    found = [f"{p}:{n}: {kind}: {match}" for p, n, kind, match in sorted(hits)
             if not (kind == "private path" and any(bp == p and bn == n and match in braw for bp, bn, braw in broken))
             and not any((g is None or glob_match(p, g)) and rx.fullmatch(match) for g, rx in allow)]
    return found, sorted(binary)


# ---------------------------------------------------------------- check
def worktree_files() -> list[str]:
    out = git_out("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    return sorted(f for f in set(out) if f and (ctx.ROOT / f).is_file() and not (ctx.ROOT / f).is_symlink())


def public_layout_link(page: str, target: str) -> bool:
    """True when a relative link that does not resolve in the private tree resolves in the public layout, so a doc written for the public repo
    passes `check`: the target is where a [public] rename puts a file (or a folder above one), or the page is itself renamed and its link reads
    from its public folder (to a rename target or to a file exported at its own path)."""
    raw = ctx.CFG.get("public")
    rename = raw.get("rename") if isinstance(raw, dict) else None
    if not isinstance(rename, dict):
        return False
    targets = {posixpath.normpath(v) for v in rename.values() if isinstance(v, str)}
    moved = rename.get(page)
    bases = [posixpath.dirname(page)] + ([posixpath.dirname(posixpath.normpath(moved))] if isinstance(moved, str) else [])
    for i, base in enumerate(bases):
        norm = posixpath.normpath(posixpath.join(base, target))
        if norm in targets or any(d.startswith(norm.rstrip("/") + "/") for d in targets) or (i and (ctx.ROOT / norm).exists()):
            return True
    return False


def public_check() -> tuple[list[str], list[str]]:
    """(errors, warnings) for `check`: configuration and private-marker errors; leak findings as warnings. Silent when the module is off."""
    cfg, errors, warnings = public_config()
    if cfg is None:
        return errors, []
    files = worktree_files()
    plan, problems = select(files, cfg)
    entries, marker_errors = build_entries(plan, lambda src: (ctx.ROOT / src).read_bytes())
    found, _binary = leak_findings(cfg, entries, set(files))
    return marker_errors, warnings + [f"public: {p}" for p in problems] + [f"public export would leak: {f}" for f in found]


# ---------------------------------------------------------------- export
def commit_tree(ref: str) -> dict[str, tuple[str, str]]:
    """{path: (mode, blob sha)} of the regular files at a commit (symlinks and submodules are skipped)."""
    r = subprocess.run(["git", "ls-tree", "-r", "-z", ref], capture_output=True, cwd=ctx.ROOT)
    out = {}
    for rec in r.stdout.decode("utf-8", errors="surrogateescape").split("\0"):
        if rec:
            meta, _, path = rec.partition("\t")
            mode, kind, sha = meta.split()
            if kind == "blob" and mode in ("100644", "100755"):
                out[path] = (mode, sha)
    return out


def read_blobs(shas: list[str]) -> dict[str, bytes]:
    shas = list(dict.fromkeys(shas))
    r = subprocess.run(["git", "cat-file", "--batch"], input=("\n".join(shas) + "\n").encode(), capture_output=True, cwd=ctx.ROOT)
    data, pos, out = r.stdout, 0, {}
    for sha in shas:
        nl = data.index(b"\n", pos)
        header = data[pos:nl].split()
        if len(header) != 3:
            sys.exit(f"export: git could not read blob {sha}")
        size = int(header[2])
        out[sha] = data[nl + 1: nl + 1 + size]
        pos = nl + 1 + size + 1
    return out


def current_files(dest: Path) -> dict[str, bytes]:
    """The files of the public folder, as {relative path: bytes}: never its .git, and, once it is a git repository, only the files that repository
    keeps (tracked, or untracked and not ignored), so the __pycache__ a release's test run leaves is neither counted nor removed."""
    out = {}
    if (dest / ".git").exists():
        r = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, cwd=dest)
        if r.returncode != 0:
            sys.exit(f"export: git could not list the files of {dest}: {r.stderr.decode(errors='replace').strip()}")
        for name in r.stdout.decode("utf-8", errors="surrogateescape").split("\0"):
            if name and (dest / name).is_file():
                out[name] = (dest / name).read_bytes()
    elif dest.is_dir():
        for root, dirs, names in os.walk(dest):
            if root == str(dest) and ".git" in dirs:
                dirs.remove(".git")
            for n in names:
                p = Path(root) / n
                out[p.relative_to(dest).as_posix()] = p.read_bytes() if p.is_file() else b""
    return out


def leak_summary(found: list[str]) -> str:
    """One line after a long list: findings per kind, then the files with the most, so the biggest fixes come first."""
    from collections import Counter
    kinds, files = Counter(), Counter()
    for f in found:
        parts = f.split(": ", 2)
        files[parts[0].rsplit(":", 1)[0]] += 1
        if len(parts) > 1:
            kinds[parts[1]] += 1
    top = ", ".join(f"{p} ({n})" for p, n in files.most_common(3))
    return ", ".join(f"{n} {k}" for k, n in kinds.most_common()) + (f"; most in {top}" if top else "")


def cmd_export(args):
    """Write the public tree of a commit into a public repository's folder, after the leak check; or, with --dry-run, print the plan.
    Never commits, tags or pushes: it prints the commands for the person."""
    cfg, errors, warnings = public_config()
    if cfg is None and not errors:
        sys.exit("export: the public module is off: no [tool.docmap.public] table; " + HOW_TO_CONFIGURE)
    if errors:
        sys.exit("export: " + "\nexport: ".join(errors))
    for w in warnings:
        print(f"warning: {w}")
    pos, opts = parse_flags(args, USAGE, valued=("--to", "--ref"), bools=("--dry-run", "--worktree"))
    to = opts.get("--to") or cfg["target"]
    if pos or not to:
        sys.exit(USAGE)
    dry, ref, worktree = bool(opts.get("--dry-run")), opts.get("--ref", "HEAD"), bool(opts.get("--worktree"))
    if worktree and (not dry or "--ref" in opts):
        sys.exit("export: --worktree plans the working tree and goes with --dry-run only, without --ref: a real export is exactly one commit or tag")
    dest = Path(to).expanduser()
    dest = dest if dest.is_absolute() else ctx.ROOT / dest
    dest = Path(os.path.normpath(dest))
    if dest == ctx.ROOT.resolve() or ctx.ROOT.resolve() in dest.resolve().parents or dest.resolve() in ctx.ROOT.resolve().parents:
        sys.exit(f"export: {dest} overlaps this repository; the public repository is a separate folder (outside this one)")
    sha = "working tree"
    if not worktree:
        r = git_run("rev-parse", "--verify", "-q", f"{ref}^{{commit}}")
        if r is None or r.returncode != 0:
            sys.exit(f"export: {ref} is not a commit or tag in this repository")
        sha = r.stdout.strip()
    dirty = "" if worktree else git_out("status", "--porcelain").strip()
    if dirty and not dry:
        sys.exit("export: the working tree has uncommitted or untracked changes; commit or stash them first (the export is exactly the commit, "
                 "so a dirty tree means you may not be exporting what you think):\n" + dirty)
    if not dry and not (dest / ".git").exists():
        sys.exit(f"export: {dest} is not a git repository; create it first: git init {shlex.quote(str(dest))}")
    if worktree:   # the tracked and untracked, not ignored files as they are on disk: iterate before committing and tagging
        files = worktree_files()
        tree = {f: ("100755" if (ctx.ROOT / f).stat().st_mode & 0o111 else "100644", "") for f in files}
        read = lambda src: (ctx.ROOT / src).read_bytes()
    else:
        tree = commit_tree(ref)
        files = sorted(tree)
    plan, problems = select(files, cfg)
    if problems:
        sys.exit("export: " + "\nexport: ".join(problems))
    if not worktree:
        blobs = read_blobs([tree[src][1] for src in plan.values()])
        read = lambda src: blobs[tree[src][1]]
    entries, marker_errors = build_entries(plan, read, {s: m for s, (m, _) in tree.items()})
    if marker_errors:
        sys.exit("export: " + "\nexport: ".join(marker_errors))
    found, binary = leak_findings(cfg, entries, set(files))
    existing = current_files(dest)
    new = {pub: e.data for pub, e in entries.items()}
    added, changed = sorted(p for p in new if p not in existing), sorted(p for p in new if p in existing and existing[p] != new[p])
    removed = sorted(p for p in existing if p not in new)
    label = ref if ref != "HEAD" else sha[:12]
    if dry:
        print(f"export plan: {'the working tree, uncommitted changes included' if worktree else f'{ref} ({sha[:12]})'} -> {dest}")
        print(f"{plural(len(new), 'file')} in the export: {len(added)} added, {len(changed)} changed, {len(removed)} removed, "
              f"{len(new) - len(added) - len(changed)} unchanged")
        for mark, group in (("+", added), ("~", changed), ("-", removed)):
            for p in group:
                print(f"  {mark} {p}")
        for e in entries.values():
            if e.note:
                print(f"note: {e.note}")
        if binary:
            print(f"binary files, not checked (review them by eye): {len(binary)}")
            for p in binary:
                print(f"  {p}")
        if not (dest / ".git").exists():
            print(f"note: {dest} is not a git repository yet; the real export needs one (git init {shlex.quote(str(dest))})")
        if dirty:
            print("note: the working tree has changes; the export uses the commit, not the working tree (--worktree plans the working tree)")
    if found:
        print(f"leaks: {plural(len(found), 'finding')} (fix the source, mark the lines as a private block, or add to leak_allow):")
        for f in found:
            print(f"  {f}")
        print("summary: " + leak_summary(found))
        if not dry:
            print("export refused: nothing was written")
        sys.exit(1)
    if dry:
        print("leaks: none found (a guard, not a guarantee: review comments, docstrings and binary files by eye)")
        print("dry run: nothing was written")
        return
    for p in removed:
        (dest / p).unlink()
    for pub, e in entries.items():
        target = dest / pub
        target.parent.mkdir(parents=True, exist_ok=True)
        if pub in added or pub in changed:
            target.write_bytes(e.data)
        target.chmod(0o755 if e.mode == "100755" else 0o644)
    for root, dirs, files in os.walk(dest, topdown=False):
        if root != str(dest) and ".git" not in Path(root).relative_to(dest).parts and not dirs and not files:
            os.rmdir(root)
    d = shlex.quote(str(dest))
    print(f"exported {plural(len(new), 'file')} of {ref} ({sha[:12]}) to {dest}: {len(added)} added, {len(changed)} changed, {len(removed)} removed")
    if binary:
        print(f"binary files, not checked (review them by eye): {', '.join(binary)}")
    for e in entries.values():
        if e.note:
            print(f"note: {e.note}")
    print("Next, by you (docmap never commits, tags or pushes): run the project's tests in the public folder first, then:")
    print(f"  git -C {d} add -A")
    print(f"  git -C {d} commit -m {shlex.quote('Release ' + label)}")
    rt = git_run("rev-parse", "-q", "--verify", f"refs/tags/{ref}")
    if ref != "HEAD" and rt is not None and rt.returncode == 0:
        print(f"  git -C {d} tag {shlex.quote(ref)}")
        print(f"  git -C {d} push origin HEAD {shlex.quote(ref)}")
    else:
        print(f"  git -C {d} push origin HEAD")
