#!/usr/bin/env python3
"""Project map, code lookups and doc-health checks for agents and humans (stdlib only, Python >= 3.11).

Installed by the project-foundations skill (source: its scripts/docmap.py; see DOCMAP_VERSION). Commands (run from the repository root):
  python tools/docmap.py update        regenerate docs/MAP.md, the generated block in every folder
                                       README.md, and the indexes in DECISIONS.md / RESULTS.md
  python tools/docmap.py check         CI gate: exit 1 if anything generated is stale or docs are broken
  python tools/docmap.py where NAME    where a class/function is defined, who imports it, where it is used
  python tools/docmap.py show PATH     a file's docstring, public symbols with signatures, importers
  python tools/docmap.py uses PATH     what a module imports from the repo and what imports it
  python tools/docmap.py calls NAME [--depth N]
                                       what a function/method/class calls in the repo and who calls it (file:line);
                                       NAME: func, Class.method, module.func or path.py:func; unresolved calls by name only
  python tools/docmap.py deps [PATH] [--mermaid]
                                       which modules under PATH import which; import cycles flagged
  python tools/docmap.py map [PATH] [--budget TOKENS]
                                       ranked repo map: the most-referenced symbols with signatures, within the budget
                                       (default 2000 tokens). calls/deps/map read Python only.
  python tools/docmap.py field NAME [PATH] [--writes|--reads] [--limit N]
                                       every write and read of an attribute or dict key NAME (dotted: training.lr) in the
                                       Python code, with the enclosing function, plus where JSON/TOML configs define it;
                                       alias: key. obj.name() is a method call, counted apart (see calls)
  python tools/docmap.py why TARGET [--limit N]
                                       why a function, Class.method, file or PATH:START-END exists: the commits that touched
                                       those lines (git log -L), the D/R ids they cite with titles, ledger entries naming it
  python tools/docmap.py tests-for PATH...
                                       the test files that import PATH, directly or through other modules
  python tools/docmap.py pack QUERY... [--files PATH...] [--budget TOKENS]
                                       one budgeted orientation brief for a topic: files, signatures, field flow, live
                                       decisions/results/facts, tests, recent commits; never over the budget
  python tools/docmap.py get ID...     print only these entries: D12 (DECISIONS), R5 (RESULTS), or a WORKLOG date
  python tools/docmap.py find WORDS    doc entries (decisions, results, worklog, docs) containing all the words;
                                       live docs first, retired docs, kept records and the archive last
  python tools/docmap.py depends [WORDS]  live decisions with a **Depends on:** line (matching the words): what to re-check after a model, platform or library switch
  python tools/docmap.py stats         what an agent reads: token estimates of the files it reads whole
  python tools/docmap.py rotate [--keep N]
                                       move WORKLOG entries from earlier months to docs/worklog/YYYY-MM.md;
                                       --keep N: keep only the newest N entries, whatever their month
  python tools/docmap.py worklog TITLE BODY_FILE|- [--status] [--no-rotate]
                                       add a dated entry at the top of WORKLOG.md; on the default branch of the
                                       main worktree it rotates earlier months and, above worklog_max_tokens, the
                                       oldest entries (elsewhere, or with --no-rotate, it prints the rotate command);
                                       --status also sets STATUS.md's 'Updated' date to today
  python tools/docmap.py runs          add local run manifests to the run index (docs/RUNS.md; needs [tool.docmap.runs])
  python tools/docmap.py local         print what can be detected about this machine, for AGENTS.local.md
  python tools/docmap.py worktrees [--remove]
                                       linked worktrees whose branch is merged; --remove removes the clean ones
                                       and deletes their branches (git branch -d). check: warning, error once idle
                                       longer than worktree_stale_days
  python tools/docmap.py docs [--all]  the audit queue: live (current, proposal) docs with their Status line, oldest
                                       verification first, then counts of retired docs and kept records; --all: every doc
  python tools/docmap.py next DIR      next free numeric prefix in DIR (keeps zero-padding; scans local branches and worktrees)
  python tools/docmap.py merge-fix     resolve conflicts in generated files, regenerate them and git-add; list other conflicts
  python tools/docmap.py merge-driver --install
                                       add merge=docmap to .gitattributes and set per-clone git config merge.docmap.driver
  python tools/docmap.py archive [--apply] [--no-rewrite-paths] [--dir PATH] [--legacy GLOB]
                                       retired docs (historical, superseded) in live folders and where they would go in
                                       archive_dir (dry run); --apply moves them with git mv, rewrites relative links and
                                       exact path mentions in live text files (code too; --no-rewrite-paths: links only;
                                       data and config files, archive_no_rewrite, are listed, never rewritten)
                                       and lists the bare names left to decide; --dir moves a whole folder;
                                       --legacy also takes files matching GLOB that have no Status line
  python tools/docmap.py ids [FAMILY]  every id family (A1, L2, NB-H1) with where it is defined and the files that cite
                                       an id defined in several folders without saying which; those first.
                                       FAMILY: only that family, with every bare citation as file:line
Configuration: optional [tool.docmap] table in pyproject.toml, or docmap.toml (same keys, top level).
"""
from __future__ import annotations

import ast, fnmatch, os, re, subprocess, sys, time
from collections import defaultdict
from pathlib import Path

DOCMAP_VERSION = "5.24.1"  # the project-foundations release this copy came from; compare with the skill's copy
ROOT = Path.cwd()
BEGIN, END = "<!-- docmap:begin (generated by tools/docmap.py; do not edit) -->", "<!-- docmap:end -->"


def self_cmd() -> str:
    """Repo-relative invocation path when docmap.py lives inside ROOT, else 'tools/docmap.py'."""
    try:
        return Path(__file__).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return "tools/docmap.py"
CODE_EXT = {".py", ".sh", ".js", ".ts", ".tsx", ".jsx", ".r", ".R", ".jl", ".m", ".go", ".rs", ".java", ".c", ".cpp", ".h", ".ps1"}
DEFAULTS = {
    "exclude": [],                      # globs never mapped (e.g. "references/**")
    "readme_exempt": [],                # dirs that need no README (globs)
    "docstring_exempt": [],             # files that need no header doc (globs)
    "link_exempt": ["docs/archive/*"],  # markdown whose relative links are historical
    "map": "docs/MAP.md",
    "agents_max_lines": 150,
    "status": "docs/STATUS.md", "worklog": "docs/WORKLOG.md", "worklog_dir": "docs/worklog",
    "status_max_commits": 8,            # warn if STATUS is older than this many commits
    "worktree_stale_days": 1,           # a merged worktree idle longer than this is an error, not a warning (O28)
    "number_prefix_check": True,        # warn when two files in one folder share a numeric prefix (O42)
    "number_prefix_exempt": [],         # folders or files (globs, e.g. "cluster" or "cluster/52_*") skipped by the numeric-prefix check
    "status_line_max_words": 80,        # warn when a bullet or paragraph line in STATUS is longer (detail belongs in the workstream's folder)
    "id_scan_exempt": ["docs/archive/*", "docs/worklog/*", "docs/WORKLOG.md", "backlog/*"],  # markdown whose ids are neither defined nor cited for the id check
    "id_cite_exempt": [],               # ids (or regexes, matched whole) never reported as ambiguous citations, e.g. domain words like "L4" or "V1"
    "id_missing_exempt": [],            # markdown whose citations of an index's ids are not checked against that index (legacy docs citing another ledger's D ids)
    "indexes": [{"file": "docs/DECISIONS.md", "pattern": r"^## (D\d+)\.\s*(.+)$", "ids": r"\bD[1-9]\d*\b"},
                {"file": "docs/RESULTS.md", "pattern": r"^#{2,3} (\d+[a-z]?)\.(?!\d)\s*(.+)$"}],  # "5.1" is a subsection, not an entry
    "forbid": [],                       # [{source="pkg", except=["pkg.adapters"], imports=["torch"], reason="..."}]
    "local": "AGENTS.local.md", "local_example": "AGENTS.local.example.md",  # machine facts (git-ignored) and their template
    "portable": ["AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md", ".github/instructions/*", ".kiro/steering/*",
                 "*README.md"],          # scanned for machine-specific paths, as is every code file's header
    "portable_exempt": [],              # globs skipped by that scan
    "portable_allow": [],               # paths that are facts about other code, e.g. an upstream hard-coded "/home/someone"
    # doc lifecycle: every doc matching `lifecycle` (minus generated/append-only files) starts with a line
    # "Status: current (verified YYYY-MM-DD) | proposal (YYYY-MM-DD) | superseded by <ref> | historical"
    "lifecycle": ["docs/*.md"],
    "lifecycle_exempt": [],             # globs; the map, STATUS, WORKLOG, run index and the indexed logs are always exempt
    "lifecycle_strict": False,          # True: missing or stale Status lines are errors, not warnings
    "verify_max_days": 60,              # warn when a "current" doc was last verified longer ago
    "proposal_max_days": 30,            # warn when a "proposal" is older (decided since? then supersede or mark current)
    "facts": {},                        # {name = {file, key | pattern, note}} or {files = glob, keys = regex} -> generated facts table
    "facts_out": "docs/FACTS.md",
    "map_files_max": 150,               # MAP.md lists files only up to this many code files; beyond, folders only
    "map_depth": None,                  # max folder depth in MAP.md (None = unlimited); deeper folders collapse into parent counts
    "read_max_tokens": 8000,            # warn when one file agents read whole (AGENTS, STATUS, WORKLOG, MAP) gets bigger
    "read_total_max_tokens": 12000,     # warn when all of those files together get bigger (what a session start costs)
    "worklog_max_tokens": None,         # `worklog` rotates the oldest entries above this; None: min(read_max_tokens, read_total_max_tokens // 2)
    # retiring docs (`archive`): historical/superseded docs move to archive_dir, same layout as under docs/
    "archive_dir": "docs/archive",
    "archive_no_rewrite": ["*.json", "*.jsonl", "*.yaml", "*.yml", "*.toml", "*.csv", "*.tsv", "*.ipynb", "*.xml",
                           "*.ini", "*.cfg", "*.lock", "*.ndjson", "*.jsonc", "*.conf", "*.properties", "*.plist", "*.sum",
                           "*.snap", "*.dvc"],  # archive lists path mentions here, never rewrites them: data and
                                                         # configs may carry content hashes (run ids, model identities)
    "archive_keep": ["docs/writeups/*/review/**", "docs/research/**", "docs/literature/**"],  # records of a live folder:
                                        # never moved, never due for re-verification, left out of the `docs` queue
    "archive_grace_days": 7,            # lifecycle_strict: retired docs left in live folders fail check this long after retiring
    "results_provenance": "warn",       # "warn" | "off": warn when a RESULTS.md entry lacks provenance fields (O25)
    "results_provenance_since": "",     # optional date (ISO or "28 November 2026"): skip result entries dated earlier than this (O25, O43)
    "results_provenance_since_id": None,  # optional entry number: skip result entries with a lower numeric id (O43)
    "runs_id_pattern": "",              # optional regex: only `Run:` values matching it whole are checked against the run index (O44)
    "id_resolve": [],                   # typed id prefixes to verify resolve to a definition in docs, e.g. ["O", "R", "RULE"] (O26)
    "workflows_dir": "docs/workflows",  # folder of workflow cards whose file paths, line ranges and churn are checked (O40)
    "workflow_churn_lines": 50,         # warn when a file cited by a workflow card changed by more lines since the card's date (O40)
}
STATUS_LINE = re.compile(r"^(?:>\s*)?\**Status\**:?\**:?\s*(current|proposal|superseded|historical)\b(.*)$", re.I)
DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")
HOME_PATH = re.compile(r"(?:/Users/|/home/)[\w.-]+|[A-Za-z]:\\Users\\[\w.-]+")
ENTRY_DATE = re.compile(
    r"\b(\d{1,2})(?:\s*[\u2013-]\s*(\d{1,2}))?\s+(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?,?\s+(\d{4})\b", re.I)
MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}


UNKNOWN_KEYS: list[str] = []   # configured keys this version does not know (a typo, or a newer docmap's key): `check` warns
EXTRA_KEYS = {"runs"}          # keys read with CFG.get(), so absent from DEFAULTS


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        import tomllib
    except ImportError:  # Python < 3.11: defaults only
        if "[tool.docmap" in ((ROOT / "pyproject.toml").read_text(encoding="utf-8") if (ROOT / "pyproject.toml").exists() else ""):
            print("warning: Python < 3.11 cannot read [tool.docmap]; using defaults", file=sys.stderr)
        return cfg
    for name, key in (("pyproject.toml", ("tool", "docmap")), ("docmap.toml", ())):
        p = ROOT / name
        if p.exists():
            data = tomllib.loads(p.read_text(encoding="utf-8"))
            for k in key:
                data = data.get(k, {})
            cfg.update(data)
            UNKNOWN_KEYS.extend(k for k in data if k not in DEFAULTS and k not in EXTRA_KEYS and k not in UNKNOWN_KEYS)
    return cfg


CFG = load_config()


def tracked_files() -> list[str]:
    r = git_run("ls-files", "--cached", "--others", "--exclude-standard")
    if r is not None and r.returncode == 0:
        out = r.stdout.splitlines()
    else:
        out = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
    files = sorted({f for f in out if (ROOT / f).is_file()})
    return [f for f in files if not any(fnmatch.fnmatch(f, g) for g in CFG["exclude"])]


def matches(path: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(path + "/", g) for g in globs)


def under(path: str, folder: str) -> bool:
    """True when path is the folder or lies inside it (repo-relative POSIX paths)."""
    folder = folder.rstrip("/")
    return path == folder or path.startswith(folder + "/")


def git_run(*args: str) -> subprocess.CompletedProcess | None:
    """A git command run at the repository root (never in whatever directory docmap was started from); None when git is missing."""
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, cwd=ROOT)
    except OSError:
        return None


def git_out(*args: str) -> str:
    """stdout of a git command run at the repository root, or '' when git fails or is missing."""
    r = git_run(*args)
    return r.stdout if r is not None and r.returncode == 0 else ""


RETIRED = ("historical", "superseded")


# ---------------------------------------------------------------- Python analysis
class Module:
    def __init__(self, path: str):
        self.path, self.name, self.summary, self.doc = path, module_name(path), "", ""
        self.symbols: list[tuple[str, str, int, str]] = []   # (kind, name, line, signature)
        self.imports: list[tuple[str, str | None, int, bool]] = []  # (module, name, line, toplevel)
        self.tree, self.import_nodes = None, []
        self.stub: str | None = None   # dotted module this file only forwards to (see stub_target)
        try:
            self.tree = ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path)
        except (SyntaxError, UnicodeDecodeError, ValueError):
            return
        self.stub = stub_target(self.tree)
        self.doc = ast.get_docstring(self.tree) or ""
        self.summary = self.doc.strip().splitlines()[0] if self.doc.strip() else ""
        for node in self.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                self.symbols.append(("def", node.name, node.lineno, f"{node.name}({ast.unparse(node.args)})"))
            elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                meths = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                         and (not n.name.startswith("_") or n.name == "__init__")]
                self.symbols.append(("class", node.name, node.lineno, f"{node.name}: " + ", ".join(meths)))
        top = set(map(id, self.tree.body))
        self.import_nodes = sorted((n for n in statements(self.tree.body) if isinstance(n, (ast.Import, ast.ImportFrom))),
                                   key=lambda n: (n.lineno, n.col_offset))
        for node in self.import_nodes:
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.imports.append((a.name, None, node.lineno, id(node) in top))
            elif isinstance(node, ast.ImportFrom):
                base = resolve_relative(self.name, node.module, node.level, path.endswith("__init__.py"))
                for a in node.names:
                    self.imports.append((base, a.name, node.lineno, id(node) in top))


def stub_target(tree) -> str | None:
    """The module a forwarding stub stands in for: `sys.modules[__name__] = importlib.import_module('pkg.mod')` (an assignment
    anywhere in the file, usually under `else:` of an `if __name__ == '__main__'` runpy branch), read from the syntax only."""
    for n in statements(tree.body):
        if not isinstance(n, ast.Assign) or not isinstance(n.value, ast.Call) or not n.value.args:
            continue
        f, arg = n.value.func, n.value.args[0]
        if not ((isinstance(f, ast.Attribute) and f.attr == "import_module") or (isinstance(f, ast.Name) and f.id == "import_module")):
            continue
        if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
            continue
        for t in n.targets:
            if (isinstance(t, ast.Subscript) and ast.unparse(t.value) == "sys.modules"
                    and isinstance(t.slice, ast.Name) and t.slice.id == "__name__"):
                return arg.value
    return None


def statements(body):
    """Every statement, nested ones included, without visiting expressions (imports are statements: much faster than ast.walk)."""
    for s in body:
        yield s
        for field in ("body", "orelse", "finalbody", "handlers", "cases"):
            sub = getattr(s, field, None)
            if isinstance(sub, list):
                yield from statements(sub)


def module_name(path: str) -> str:
    p = Path(path)
    parts = [p.stem] if p.name != "__init__.py" else []
    d = p.parent
    while (ROOT / d / "__init__.py").exists() and str(d) not in ("", "."):
        parts.insert(0, d.name)
        d = d.parent
    return ".".join(parts) or p.parent.name


def resolve_relative(mod: str, target: str | None, level: int, is_pkg: bool) -> str:
    if level == 0:
        return target or ""
    base = mod.split(".") if is_pkg else mod.split(".")[:-1]
    base = base[: len(base) - (level - 1)] if level > 1 else base
    return ".".join(base + ([target] if target else []))


class ModMap(dict):
    """The modules of one run, by dotted name; holds the stub table so it is computed once (see stub_targets)."""
    stub_cache: dict[str, str] | None = None


def analyse(files: list[str]) -> dict[str, Module]:
    mods: dict[str, Module] = ModMap()
    for f in files:
        if f.endswith(".py") and not under(f, CFG["archive_dir"]):   # archived code is history: not mapped or checked
            m = Module(f)
            if m.name in mods:  # two loose scripts with the same file name
                m.name = f[:-3].replace("/", ".")
            mods[m.name] = m
    return mods


def stub_targets(mods: dict[str, Module]) -> dict[str, str]:
    """{stub module: the repo module it forwards to}, chains of stubs followed; a stub whose target is not in the repo is left out."""
    if isinstance(mods, ModMap) and mods.stub_cache is not None:
        return mods.stub_cache
    out = {}
    for m in mods.values():
        t, hops = m.stub, 0
        while t in mods and mods[t].stub and hops < 8:
            t, hops = mods[t].stub, hops + 1
        if t in mods and t != m.name and not mods[t].stub:
            out[m.name] = t
    if isinstance(mods, ModMap):
        mods.stub_cache = out
    return out


def edges_via(mods: dict[str, Module], toplevel_only=False):
    """Yield (importer, imported_module, symbol_or_None, via_stub_or_None) for imports that resolve to repo modules; an import of
    a forwarding stub lands on the module it forwards to and names the stub in `via`."""
    stubs = stub_targets(mods)
    for m in mods.values():
        for target, name, _, top in m.imports:
            if toplevel_only and not top:
                continue
            sym = None
            if name and f"{target}.{name}" in mods:
                dst = f"{target}.{name}"
            elif target in mods:
                dst, sym = target, name
            else:  # longest repo prefix, e.g. "pkg.sub.thing" -> "pkg.sub"
                parts = target.split(".")
                dst = next((".".join(parts[:i]) for i in range(len(parts) - 1, 0, -1) if ".".join(parts[:i]) in mods), None)
                if dst is None:
                    continue
            yield (m.name, stubs[dst], sym, dst) if dst in stubs else (m.name, dst, sym, None)


def internal_edges(mods: dict[str, Module], toplevel_only=False):
    """Yield (importer, imported_module, symbol_or_None) for imports that resolve to repo modules (stubs followed)."""
    for src, dst, sym, _via in edges_via(mods, toplevel_only):
        yield src, dst, sym


def importer_list(mods: dict[str, Module], target: str, symbol: str | None = None) -> str:
    """'a.py, b.py (via stub old.py)' for the modules importing `target` (only through `symbol` when given), or '—'."""
    users = {}
    for src, dst, sym, via in edges_via(mods):
        if dst == target and src != dst and (symbol is None or sym == symbol):
            users.setdefault(mods[src].path, set())
            if via:
                users[mods[src].path].add(mods[via].path)
    return ", ".join(p + (f" (via stub {', '.join(sorted(v))})" if v else "") for p, v in sorted(users.items())) or "—"


def importers(mods):
    by = defaultdict(set)
    for src, dst, _ in internal_edges(mods):
        if src != dst:
            by[dst].add(src)
    return by


# ---------------------------------------------------------------- summaries
def file_summary(path: str, mods_by_path: dict[str, Module]) -> str:
    if path in mods_by_path:
        return mods_by_path[path].summary
    p = ROOT / path
    try:
        lines = p.read_text(encoding="utf-8").splitlines()[:30]
    except (UnicodeDecodeError, OSError):
        return ""
    if p.suffix == ".md":
        for ln in lines:
            if ln.startswith("#"):
                return ln.lstrip("# ").strip()
    if p.suffix in CODE_EXT or p.suffix in {".toml", ".yml", ".yaml", ".sbatch", ".cfg", ".ini"}:
        for i, ln in enumerate(lines):
            s = ln.strip()
            if s.startswith("#!") or not s:
                continue
            if s.startswith("/*"):
                return block_comment_summary(lines[i:])
            m = re.match(r"^(#|//|--|%|;)\s*(.+)", s)
            return m.group(2).strip() if m else ""
    return ""


def block_comment_summary(lines: list[str]) -> str:
    """First text of a `/* ... */` or `/** ... */` header (one line, or the first ` * text` line)."""
    for n, ln in enumerate(lines):
        t = ln.strip()
        if n == 0:
            t = re.sub(r"^/\*+!?\s*", "", t)
        ended = "*/" in t
        t = re.sub(r"\s*\*+/.*$", "", t)
        t = re.sub(r"^\*+\s?", "", t).strip()
        if t:
            return t
        if ended:
            return ""
    return ""


HEADER_FORMS = "# // -- % ; /* /**"
FOLDER_TABLE_HEAD = "| Entry | What it is | Imported by |"
NOT_SENTENCE_END = r"(?<!\bet al)(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bcf)(?<!\bFig)(?<!\bFigs)(?<!\bEq)(?<!\bMr)(?<!\bDr)(?<!\bSt)"


def readme_description(d: str) -> str:
    p = ROOT / d / "README.md"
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


def strip_block(text: str) -> str:
    """Text without generated blocks, their lines removed too: for comparing two versions (line numbers are not kept)."""
    return re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), "", text, flags=re.S)


GENERATED_BLOCK = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
FENCED_CODE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})[^\n]*\n(?:.*?^[ ]{0,3}\1[ \t]*$|.*\Z)", re.S | re.M)  # an open fence runs to the end
INLINE_CODE = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)


def mask_markdown(text: str, *, blocks: bool = True, fences: bool = False, inline: bool = False, comments: bool = False) -> str:
    """The one place Markdown spans are removed: generated blocks, fenced code (``` and ~~~), inline code spans and
    HTML comments, as chosen. A removed span keeps its line breaks, so line numbers still match the file."""
    blank = lambda m: "\n" * m.group(0).count("\n")
    for on, rx in ((blocks, GENERATED_BLOCK), (fences, FENCED_CODE), (comments, HTML_COMMENT), (inline, INLINE_CODE)):
        if on:
            text = rx.sub(blank, text)
    return text


def replace_block(text: str, body: str, after_first_para=False) -> str:
    block = f"{BEGIN}\n{body.rstrip()}\n{END}"
    if BEGIN in text and END in text:
        return GENERATED_BLOCK.sub(lambda _: block, text)
    if after_first_para:  # after the title and intro, before the first "## " entry (template has no blank line after the title)
        m = re.search(r"^## ", text, flags=re.M)
        if not m:
            return text.rstrip() + "\n\n" + block + "\n"
        return f"{text[:m.start()].rstrip()}\n\n{block}\n\n{text[m.start():]}".rstrip() + "\n"
    return text.rstrip() + "\n\n" + block + "\n"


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
            text = (ROOT / f).read_text(encoding="utf-8", errors="replace")
            if BEGIN in text and FOLDER_TABLE_HEAD in text:
                dirs.add(d)
    return sorted(d for d in dirs if not matches(d, CFG["readme_exempt"]) and not under(d, CFG["archive_dir"]))


def short(names, limit=4):
    names = sorted(names)
    out = ", ".join(f"`{n.split('.')[-1]}`" for n in names[:limit])
    return out + (f" (+{len(names) - limit})" if len(names) > limit else "")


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


def build_map(files, mods_by_path, imp, dirs) -> str:
    cmd = self_cmd()
    code = [f for f in files if Path(f).suffix in CODE_EXT]
    root_code = [f for f in code if Path(f).parent.as_posix() == "."]
    folders_only = len(code) > CFG["map_files_max"]  # a big map costs every reader; files are in the folder READMEs
    out = ["# Project map", "",
           f"Generated by `python {cmd} update`; do not edit by hand. Read this first, then the folder's"]
    if mods_by_path:  # the lookups read Python only
        out += [f"`README.md`, then the file's header docstring. Look code up with `python {cmd} where NAME` (definition",
                "and uses), `calls NAME` (callers and callees), `deps PATH` (module imports) or `map --budget 2000` (the most-used",
                "symbols of the repo)."]
    else:
        out.append("`README.md`, then the file's header docstring.")
    out.append("")
    if folders_only:
        out += [f"{len(code)} code files: folders only (above `map_files_max` = {CFG['map_files_max']}); "
                "each folder's README lists its files.", ""]
    if root_code:
        if folders_only:
            out.append(f"- **`.`** ({len(root_code)} files) — repo root")
        else:
            for f in root_code:
                m = mods_by_path.get(f)
                n = len(imp.get(m.name, ())) if m else 0
                used = f" · imported by {n}" if n else ""
                out.append(f"- `{f}` — {file_summary(f, mods_by_path) or '(no docstring)'}{used}")
    max_depth = CFG["map_depth"]
    listed = dirs if max_depth is None else [d for d in dirs if d.count("/") + 1 <= max_depth]
    collapsed_dirs: dict[str, int] = defaultdict(int)
    collapsed_files: dict[str, int] = defaultdict(int)
    if max_depth is not None:
        listed_set = set(listed)
        code_per_dir = defaultdict(int)
        for f in code:
            code_per_dir[Path(f).parent.as_posix()] += 1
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
        n_here = sum(1 for f in code if Path(f).parent.as_posix() == d)
        n_sub = collapsed_dirs.get(d, 0)
        if n_sub:
            tot = n_here + collapsed_files[d]
            count = f" ({n_sub} folder{'s' if n_sub != 1 else ''}, {tot} file{'s' if tot != 1 else ''})"
        else:
            count = f" ({n_here} files)" if folders_only and n_here else ""
        out.append(f"{'  ' * depth}- **`{d}/`**{count} — {readme_description(d) or '(no README)'}")
        for f in [] if folders_only else files:
            if Path(f).parent.as_posix() == d and Path(f).suffix in CODE_EXT:
                m = mods_by_path.get(f)
                n = len(imp.get(m.name, ())) if m else 0
                used = f" · imported by {n}" if n else ""
                out.append(f"{'  ' * (depth + 1)}- `{Path(f).name}` — {file_summary(f, mods_by_path) or '(no docstring)'}{used}")
    hubs = sorted(((len(v), k) for k, v in imp.items()), reverse=True)[:10]
    if hubs:
        out += ["", "## Most imported modules (change with care)", ""]
        out += [f"- `{k}` — imported by {n}" for n, k in hubs]
    if CFG["forbid"]:
        out += ["", "## Enforced import boundaries", ""]
        out += [f"- `{r['source']}` must not import {', '.join(f'`{i}`' for i in r['imports'])} at module level"
                + (f" (except in {', '.join(f'`{e}`' for e in r.get('except', []))})" if r.get("except") else "")
                + (f": {r['reason']}" if r.get("reason") else "") for r in CFG["forbid"]]
    return "\n".join(out) + "\n"


def build_index(path: str, pattern: str) -> str | None:
    p = ROOT / path
    if not p.exists():
        return None
    rows = ["| ID | Entry |", "|---|---|"]
    for ln in mask_markdown(p.read_text(encoding="utf-8")).splitlines():
        m = re.match(pattern, ln)
        if m:
            rows.append(f"| {m.group(1)} | {m.group(2).replace('|', '/')} |")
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
    adir = CFG["archive_dir"].rstrip("/")
    if not (ROOT / adir).is_dir():
        return None
    path = f"{adir}/README.md"
    p = ROOT / path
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
    out = {CFG["map"]: build_map(files, by_path, imp, dirs)}
    for d in dirs:
        p = ROOT / d / "README.md"
        old = p.read_text(encoding="utf-8") if p.exists() else \
            f"# {d}/\n\nTODO(docmap): one paragraph on what this folder is for and when to look here.\n"
        out[f"{d}/README.md"] = replace_block(old, folder_table(d, files, by_path, imp, life, stubs))
    if arch := build_archive_readme(files):
        out[arch[0]] = arch[1]
    facts = build_facts(files)
    if facts:
        out[CFG["facts_out"]] = facts
    for ix in CFG["indexes"]:
        body = build_index(ix["file"], ix["pattern"])
        if body:
            out[ix["file"]] = replace_block((ROOT / ix["file"]).read_text(encoding="utf-8"), body, after_first_para=True)
    return out, mods


def one_line(v) -> str:
    return " ".join(str(v).split())


def load_structured(f: str):
    """(data, error) of a JSON or TOML file; error is a short text when it cannot be read."""
    import json
    try:
        text = (ROOT / f).read_text(encoding="utf-8")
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
    p = ROOT / spec["file"]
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
    if not CFG["facts"]:
        return None
    rows = ["# Facts", "", f"Generated by `python {self_cmd()} update` from the files named below; do not edit. Docs cite this file "
            "(or the source) instead of copying these values, so a changed default changes in one place.", "", BEGIN,
            "| Fact | Value | Source | Note |", "|---|---|---|---|"]
    for name, spec in sorted(CFG["facts"].items()):
        if "files" in spec:  # one row per file (`key`) or per (file, top-level key)
            for f, label, src, v in glob_facts(spec, files):
                rows.append(f"| {name}{': ' + label if label else ''} | {v.replace('|', '/')} | {f}{f' `{src}`' if src else ''} | {spec.get('note', '')} |")
            continue
        src = spec["file"] + (f" `{spec['key']}`" if "key" in spec else "")
        rows.append(f"| {name} | {fact_value(spec).replace('|', '/')} | {src} | {spec.get('note', '')} |")
    return "\n".join(rows + [END, ""])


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
    return mask_markdown((ROOT / f).read_text(encoding="utf-8", errors="replace"), fences=True, comments=True)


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
    for ix in CFG["indexes"]:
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
        if not f.endswith(".md") or f == CFG["map"] or matches(f, CFG["id_scan_exempt"]) or under(f, CFG["archive_dir"]):
            continue
        if Path(f).name.startswith("_") or "verify" in Path(f).parts[:-1]:
            continue
        if (st := doc_status(f)) and st[0] in ("superseded", "historical"):
            continue
        out.append(f)
    return out


def cite_exempt(i: str) -> bool:
    for e in CFG["id_cite_exempt"]:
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


def lifecycle_docs(files: list[str]) -> list[str]:
    always = {CFG["map"], CFG["status"], CFG["worklog"], CFG["facts_out"]} | {ix["file"] for ix in CFG["indexes"]}
    always |= {f for f in files if f.startswith(CFG["worklog_dir"] + "/")}  # rotated WORKLOG months
    if isinstance(CFG.get("runs"), dict) and CFG["runs"].get("out"):
        always.add(CFG["runs"]["out"])
    return [f for f in files if f.endswith(".md") and matches(f, CFG["lifecycle"]) and f not in always
            and not matches(f, CFG["lifecycle_exempt"] + CFG["link_exempt"]) and not under(f, CFG["archive_dir"])]


def doc_status(path: str):
    """(state, rest of the Status line, date) from the first 15 lines, or None."""
    for ln in (ROOT / path).read_text(encoding="utf-8", errors="replace").splitlines()[:15]:
        m = STATUS_LINE.match(ln.strip())
        if m:
            d = DATE.search(m.group(2))
            return m.group(1).lower(), m.group(2).strip(), d.group(1) if d else None
    return None


def supersessions() -> tuple[dict[str, str], dict[str, str]]:
    """(full, partial), each {id: replacement}, for index entries. An entry is fully superseded only when its status
    says so: the `status:` field of its heading (`## D1. Title (2026-10-30; status: superseded by D7)`) or a `Status:` line
    whose value starts with "superseded by", or, in a heading without a status field, a "(superseded by D7)"
    group (the older form). Any other "superseded by D9" in the heading or Status line ("status: accepted;
    its X superseded by D9", "partly superseded by D9") is a partial supersession, which `check` does not warn about."""
    full, partial = {}, {}
    for ix in CFG["indexes"]:
        p = ROOT / ix["file"]
        if "ids" not in ix or not p.exists():
            continue
        by = re.compile(r"superseded by\s+(" + ix["ids"].removeprefix("\\b").removesuffix("\\b") + r")", re.I)
        cur = None
        for ln in p.read_text(encoding="utf-8").splitlines():
            m = re.match(ix["pattern"], ln)
            if m:
                cur = m.group(1)
                f = re.search(r"\bstatus:\s*([^)]*)", ln, re.I)
                # no status field: the older form "## D3. Title (superseded by D7)" stays full; "(partly superseded ...)" not
                h = re.search(r"\(\s*(superseded by[^)]*)\)", ln, re.I)
                value = f.group(1) if f else (h.group(1) if h else "")
            elif cur and (sm := re.match(r"^\s*[-*]?\s*\**Status\**:?\**:?\s*(.*)$", ln, re.I)):
                value = sm.group(1).lstrip("* ")
            else:
                continue
            if hit := by.search(ln):
                whole = by.match(value.strip())
                (full if whole else partial)[cur] = (whole or hit).group(1)
    return full, {i: r for i, r in partial.items() if i not in full}


def superseded_ids() -> dict[str, str]:
    """{id: replacement} for the fully superseded index entries (see `supersessions`)."""
    return supersessions()[0]


def marks_superseded(line: str, ref: str, repl: str | None = None) -> bool:
    """True when the line itself says `ref` is superseded: "supersed..." within 30 characters after it in the same
    sentence ("D3 (superseded by D9) said", "D3, now superseded"), right before it ("supersedes D3"), or "by <repl>"
    (its replacement) later in the same clause or table cell ("D3, whose X is superseded by D9", "D3 (by D9: ...)")."""
    r = re.escape(ref)
    return bool(re.search(rf"\b{r}\b[^.;\n]{{0,30}}?supersed", line, re.I) or re.search(rf"supersed\w*\s+(?:by\s+)?{r}\b", line, re.I)
                or (repl and re.search(rf"\b{r}\b[^.;|\n]*?\bby\s+{re.escape(repl)}\b", line, re.I)))


def lifecycle_findings(files: list[str]):
    """(problems, notes): Status-line problems and citations of fully superseded decisions in live docs. A line that
    says the cited id is superseded (`marks_superseded`) is not reported; another superseded id on that line still is.
    Kept records (`archive_keep`) never fall due: their age is not checked."""
    import datetime
    today, problems, notes = datetime.date.today(), [], []
    sup = superseded_ids()
    for f in lifecycle_docs(files):
        st = doc_status(f)
        if st is None:
            problems.append(f"{f}: no Status line in its first lines (current (verified DATE) | proposal | superseded by X | historical)")
            continue
        state, rest, date = st
        age = (today - datetime.date.fromisoformat(date)).days if date else None
        if matches(f, CFG["archive_keep"]):
            pass  # a finished record of a live folder: not re-verified, never expires
        elif state == "current" and age is None:
            problems.append(f"{f}: Status current without a verified date")
        elif state == "current" and age > CFG["verify_max_days"]:
            problems.append(f"{f}: last verified {age} days ago ({date}); re-check it against the code and decisions")
        elif state == "proposal" and age is not None and age > CFG["proposal_max_days"]:
            problems.append(f"{f}: proposal open for {age} days; if it was decided, supersede it or mark it current")
        if state in ("current", "proposal") and sup:
            text = mask_markdown((ROOT / f).read_text(encoding="utf-8"), fences=True, inline=True)
            for n, ln in enumerate(text.splitlines(), 1):
                for ref in sorted(set(re.findall(r"\b(?:" + "|".join(map(re.escape, sup)) + r")\b", ln))):
                    if marks_superseded(ln, ref, sup[ref]):
                        continue
                    notes.append(f"{f}:{n}: cites {ref}, superseded by {sup[ref]}; update the claim or say it is superseded")
    return problems, notes


def results_index() -> tuple[str, str]:
    """(file, pattern) for the RESULTS index from CFG['indexes'], falling back to the default."""
    for ix in CFG["indexes"]:
        if "RESULTS" in ix["file"]:
            return ix["file"], ix["pattern"]
    return "docs/RESULTS.md", r"^#{2,3} (\d+[a-z]?)\.(?!\d)\s*(.+)$"


def results_entries(path: str, pattern: str) -> list[tuple[int, str, str, str]]:
    """(line_no, entry_id, heading, body) for every entry matching `pattern` in `path` (generated blocks masked)."""
    p = ROOT / path
    if not p.exists():
        return []
    text = mask_markdown(p.read_text(encoding="utf-8", errors="replace"))
    rx = re.compile(pattern)
    entries, cur = [], None
    for n, ln in enumerate(text.splitlines(), 1):
        if m := rx.match(ln):
            if cur:
                entries.append((cur[0], cur[1], cur[2], "\n".join(cur[3])))
            cur = (n, m.group(1), ln, [ln])
        elif cur:
            cur[3].append(ln)
    if cur:
        entries.append((cur[0], cur[1], cur[2], "\n".join(cur[3])))
    return entries


PROVENANCE_FIELDS = (
    ("run/commit", re.compile(r"(?:^|[|;,]\s*|[-*]\s+)(?:run(?:\s*id)?|commit|rev(?:ision)?|git)\s*[:=]\s*[^|\s]", re.I | re.M)),
    ("config", re.compile(r"(?:^|[|;,]\s*|[-*]\s+)(?:config(?:\s*hash)?|cfg|params?)\s*[:=]\s*[^|\s]", re.I | re.M)),
    ("command", re.compile(r"(?:^|[|;,]\s*|[-*]\s+)(?:command|cmd)\s*[:=]\s*[^|\s]", re.I | re.M)),
    ("date", re.compile(r"(?:^|[|;,]\s*|[-*]\s+)date\s*[:=]\s*[^|\s]|\b\d{4}-\d{2}-\d{2}\b", re.I | re.M)),
    ("output", re.compile(r"(?:^|[|;,]\s*|[-*]\s+)(?:output(?:\s*path)?|artifacts?|results?\s*path|out(?:dir)?)\s*[:=]\s*[^|\s]", re.I | re.M)),
)


def entry_dates(text: str) -> list[str]:
    """ISO dates of a result entry's text: ISO as written, and 'D Month YYYY' / 'D Mon YYYY' (English; 'D-D Month' keeps the later day) (O43)."""
    found = DATE.findall(text)
    for m in ENTRY_DATE.finditer(text):
        month = next(i for name, i in MONTHS.items() if name.startswith(m.group(3).lower()[:3]))
        found.append(f"{int(m.group(4)):04d}-{month:02d}-{int(m.group(2) or m.group(1)):02d}")
    return found


def results_provenance_warnings() -> list[str]:
    """Warn on RESULTS.md entries missing provenance fields (run/commit, config, command, date, output).
    When `results_provenance_since` is unset, prints one summary warning so legacy logs are not flooded;
    when set (as a date, or as `results_provenance_since_id`), prints per-entry warnings only for entries dated on or after
    `since` and numbered from `since_id`."""
    if str(CFG.get("results_provenance", "warn")).lower() == "off":
        return []
    path, pattern = results_index()
    since = str(CFG.get("results_provenance_since") or "").strip()
    since = (entry_dates(since) or [since])[0] if since else ""
    try:
        since_id = int(CFG.get("results_provenance_since_id") or 0)
    except (TypeError, ValueError):
        since_id = 0
    out, missing_count = [], 0
    for line_no, entry_id, heading, body in results_entries(path, pattern):
        clean = body.replace("**", "")
        if since_id and (m := re.match(r"\d+", entry_id)) and int(m.group()) < since_id:
            continue
        if since:
            dates = entry_dates(heading) or entry_dates(clean)
            if dates and max(dates) < since:
                continue
        missing = [name for name, rx in PROVENANCE_FIELDS if not rx.search(clean)]
        if missing:
            if since or since_id:
                out.append(f"{path}:{line_no}: result entry {entry_id} missing provenance field(s): {', '.join(missing)}")
            else:
                missing_count += 1
    if not (since or since_id) and missing_count:
        import datetime
        today = datetime.date.today().isoformat()
        noun = "entry lacks" if missing_count == 1 else "entries lack"
        out.append(f'{path}: {missing_count} result {noun} provenance; set results_provenance_since = "{today}" '
                   f'to check only new ones, or results_provenance = "off"')
    return out


TYPED_ID_DEF_HEADING = re.compile(r"^#{2,4}[ \t]+([A-Z][A-Za-z0-9_-]*\d+(?:\.\d+)?[a-z]?)(?:[:.\s\u2014\u2013-]|$)", re.M)
TYPED_ID_DEF_BULLET = re.compile(r"^[-*][ \t]+([A-Z][A-Za-z0-9_-]*\d+(?:\.\d+)?[a-z]?)(?:[.:]|\s|$)", re.M)


def runs_index_ids() -> tuple[str, set[str]]:
    """(runs_file, run_ids) parsed from the run index table (docs/RUNS.md or [tool.docmap.runs].out)."""
    rc = CFG.get("runs")
    runs_file = rc.get("out", "docs/RUNS.md") if isinstance(rc, dict) else "docs/RUNS.md"
    p = ROOT / runs_file
    if not p.exists():
        return runs_file, set()
    ids, in_table, col = set(), False, 0
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            in_table = False
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not in_table:
            in_table = True
            col = next((i for i, h in enumerate(cells) if h.strip("*` ").lower() in ("run", "run_id", "run id", "id")), 0)
        elif not re.fullmatch(r"[\s:|-]+", s) and col < len(cells):
            val = cells[col].strip("*`[] ")
            if val:
                ids.add(val)
    return runs_file, ids


def typed_id_warnings(files: list[str]) -> list[str]:
    """Warn when a cited id of a configured `id_resolve` prefix has no definition in the docs (O26).
    Skips prefixes already verified by CFG['indexes'] so D-ids are never double-reported."""
    prefixes = [str(p).strip().rstrip("-") for p in (CFG.get("id_resolve") or []) if str(p).strip()]
    if not prefixes:
        return []
    covered = set()
    for ix in CFG["indexes"]:
        if "ids" in ix and (ROOT / ix["file"]).exists():
            lbl = id_label(ix["ids"])
            if lbl.endswith("<n>"):
                covered.add(lbl[:-3].rstrip("-"))
    active = [p for p in dict.fromkeys(prefixes) if p not in covered]
    if not active:
        return []
    md_files = [f for f in files if f.endswith(".md") and f != CFG["map"] and not under(f, CFG["archive_dir"])]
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
    for f in dict.fromkeys(md_files + (["AGENTS.md"] if (ROOT / "AGENTS.md").exists() else [])):
        if matches(f, CFG["id_missing_exempt"]):
            continue
        t = id_text(f)
        t = re.sub(r"https?://\S+", "", re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", t))
        missing = sorted({ref for pat in pats for ref in pat.findall(t) if ref not in defined and not cite_exempt(ref)})
        for ref in missing:
            out.append(f"{f}: cites {ref}, which has no definition in the docs")
    return out


def result_run_warnings() -> list[str]:
    """Warn when a RESULTS.md entry names a Run id that is not in the run index (docs/RUNS.md) (O26)."""
    runs_file, known_runs = runs_index_ids()
    if not (ROOT / runs_file).exists():
        return []
    res_path, res_pat = results_index()
    if not (ROOT / res_path).exists():
        return []
    # an explicit `Run:` / `Run id:` field; a value in backticks must close right after the id (`scv1 run ...` is a command)
    run_re = re.compile(r"(?:^|[|;,]\s*|[-*]\s+)run(?:\s*id)?\s*[:=]\s*(?:`([A-Za-z0-9_./-]+)`|([A-Za-z0-9_./-]+))", re.I | re.M)
    try:
        id_pattern = re.compile(str(CFG.get("runs_id_pattern") or "")) if CFG.get("runs_id_pattern") else None
    except re.error:
        id_pattern = None
    acronyms = not any(r.isalpha() and r.isupper() for r in known_runs)  # then an all-caps word (ELSC) is a cluster or host name
    out = []
    for line_no, entry_id, _head, body in results_entries(res_path, res_pat):
        clean = body.replace("**", "")
        for run_id in dict.fromkeys(a or b for a, b in run_re.findall(clean)):
            if run_id.startswith("<") or run_id in known_runs:
                continue
            if "/" in run_id or re.search(r"\.[A-Za-z][A-Za-z0-9]{0,4}$", run_id):  # a path or file, never a run id
                continue
            if id_pattern and not id_pattern.fullmatch(run_id) or not id_pattern and acronyms and run_id.isalpha() and run_id.isupper():
                continue
            out.append(f"{res_path}:{line_no}: result entry {entry_id} references run '{run_id}', which is not in {runs_file}")
    return out


WF_RANGE_RE = re.compile(r"(?<![A-Za-z0-9_./:-])([A-Za-z0-9_./-]+\.[A-Za-z0-9]+):L?(\d+)(?:-L?(\d+))?(?![A-Za-z0-9_.-])")
WF_LINK_RE = re.compile(r"\]\(([^)#\s]+)#L(\d+)(?:-L?(\d+))?\)")
WF_PATH_RE = re.compile(r"`([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.[A-Za-z0-9]+)`")


def workflow_card_warnings(files: list[str]) -> list[str]:
    """Verify workflow cards under `workflows_dir`: file paths exist, line ranges stay within EOF,
    and referenced files have not changed by more than `workflow_churn_lines` since the card's date (O40)."""
    wf_dir = str(CFG.get("workflows_dir") or "").strip().rstrip("/")
    if not wf_dir:
        return []
    cards = [f for f in files if f.endswith(".md") and under(f, wf_dir) and Path(f).name.lower() != "readme.md"]
    if not cards:
        return []
    churn_limit = int(CFG.get("workflow_churn_lines", 50) or 0)
    out, line_counts, churn_cache = [], {}, {}

    def file_lines(rel: str) -> int:
        if rel not in line_counts:
            line_counts[rel] = len((ROOT / rel).read_text(encoding="utf-8", errors="replace").splitlines())
        return line_counts[rel]

    def file_churn(rel: str, since: str) -> int:
        key = (rel, since)
        if key not in churn_cache:
            total = 0
            for ln in git_out("log", f"--since={since}", "--numstat", "--format=", "--", rel).splitlines():
                parts = ln.split("\t")
                if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                    total += int(parts[0]) + int(parts[1])
            churn_cache[key] = total
        return churn_cache[key]

    for card in cards:
        st = doc_status(card)
        if st and st[0] in RETIRED:
            continue
        card_date = st[2] if st else None
        in_files_sec, seen_files = False, set()
        for n, ln in enumerate(mask_markdown((ROOT / card).read_text(encoding="utf-8", errors="replace"), fences=True).splitlines(), 1):
            s = ln.strip()
            if s.startswith("#"):
                in_files_sec = "files to read" in s.lower()
                continue
            refs: list[tuple[str, int | None, int | None]] = []
            for m in WF_RANGE_RE.finditer(ln):
                refs.append((m.group(1), int(m.group(2)), int(m.group(3)) if m.group(3) else None))
            for m in WF_LINK_RE.finditer(ln):
                target = m.group(1)
                if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
                    continue
                cand = (Path(card).parent / target).resolve()
                try:
                    rel = cand.relative_to(ROOT.resolve()).as_posix()
                except ValueError:
                    rel = target
                refs.append((rel, int(m.group(2)), int(m.group(3)) if m.group(3) else None))
            matched_paths = {r[0] for r in refs}
            if in_files_sec:
                for m in WF_PATH_RE.finditer(ln):
                    if m.group(1) not in matched_paths:
                        refs.append((m.group(1), None, None))
            for rel, start, end in refs:
                p = ROOT / rel
                if not p.is_file():
                    out.append(f"{card}:{n}: workflow card references missing file `{rel}`")
                    continue
                seen_files.add(rel)
                if start is not None:
                    n_lines = file_lines(rel)
                    hi = end if end is not None else start
                    rng = f"{start}-{end}" if end is not None else str(start)
                    if start < 1 or (end is not None and end < start):
                        out.append(f"{card}:{n}: invalid line range {rng} in `{rel}`")
                    elif hi > n_lines:
                        out.append(f"{card}:{n}: line range {rng} in `{rel}` points past EOF ({n_lines} lines)")
        if card_date and churn_limit > 0:
            for rel in sorted(seen_files):
                ch = file_churn(rel, card_date)
                if ch > churn_limit:
                    out.append(f"{card}: `{rel}` changed by {ch} lines since {card_date} (workflow_churn_lines = {churn_limit}); re-check its line ranges")
    return out


# ---------------------------------------------------------------- commands
CONFLICT_RE = re.compile(r"^<{7} [^\n]*\n(.*?)(?:^\|{7}[^\n]*\n.*?)?^={7}\n(.*?)^>{7} [^\n]*\n", re.M | re.S)


def conflicted(files) -> list[str]:
    """Tracked text files that still hold git merge-conflict markers."""
    out = []
    for f in files:
        if not f.endswith((".md", ".py", ".toml", ".txt", ".json", ".yml", ".yaml")):
            continue
        try:
            text = (ROOT / f).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if "<<<<<<< " in text and CONFLICT_RE.search(text):
            out.append(f)
    return out


def heal_generated_conflicts(files) -> tuple[list[str], list[str]]:
    """After merging branches that each ran `update`: resolve conflicts that lie only inside generated content
    (whole generated files such as docs/MAP.md, or the docmap blocks of other files) by taking one side, so the
    regeneration that follows rewrites them. Conflicts in hand-written text are left for a person.
    Returns (healed, left)."""
    whole = {CFG["map"], CFG["facts_out"]}
    if isinstance(CFG.get("runs"), dict) and CFG["runs"].get("out"):
        whole.add(CFG["runs"]["out"])
    healed, left = [], []
    for f in conflicted(files):
        text = (ROOT / f).read_text(encoding="utf-8")
        ours = CONFLICT_RE.sub(lambda m: m.group(1), text)
        theirs = CONFLICT_RE.sub(lambda m: m.group(2), text)
        if f in whole or (BEGIN in ours and strip_block(ours) == strip_block(theirs)):
            (ROOT / f).write_text(ours, encoding="utf-8")
            healed.append(f)
        else:
            left.append(f)
    return healed, left


def _regenerate() -> set[str]:
    written = set()
    for _ in range(3):  # new READMEs feed their parents' tables, so repeat until nothing changes
        files = tracked_files()
        changed = False
        for path, text in generated(files)[0].items():
            p = ROOT / path
            if not p.exists() or p.read_text(encoding="utf-8") != text:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
                written.add(path)
                changed = True
        if not changed:
            break
    return written


def cmd_update(_args):
    healed, left = heal_generated_conflicts(tracked_files())
    written = _regenerate()
    for path in sorted(written):
        print(f"updated {path}")
    print(f"{len(written)} file(s) updated")
    if healed:
        print("resolved merge conflicts in generated content (now regenerated; `git add` them): " + ", ".join(healed))
    if left:
        print("merge conflicts in hand-written text, left for you to resolve: " + ", ".join(left))


def cmd_merge_fix(_args):
    """Resolve conflicts in generated files by taking one side, regenerating, and staging them; leave other conflicts."""
    healed, left = heal_generated_conflicts(tracked_files())
    written = _regenerate()
    unmerged = set(git_out("diff", "--name-only", "--diff-filter=U").splitlines())
    to_add = sorted(set(healed) | (written & unmerged))
    if to_add:
        subprocess.run(["git", "add", "--", *to_add], cwd=ROOT, check=False)
        print("resolved, regenerated and staged: " + ", ".join(to_add))
    else:
        print("no generated-file conflicts to resolve")
    if left:
        print("merge conflicts in hand-written text, left untouched: " + ", ".join(left))


def cmd_merge_driver(args):
    """Install (.gitattributes + per-clone git config) or report the optional git merge driver for generated files."""
    targets = [CFG["map"], CFG["facts_out"]]
    if isinstance(CFG.get("runs"), dict) and CFG["runs"].get("out"):
        targets.append(CFG["runs"]["out"])
    attrs_path = ROOT / ".gitattributes"
    if "--install" not in args:
        drv = git_out("config", "--get", "merge.docmap.driver").strip()
        print(f"merge.docmap.driver: {drv or '(not set; per-clone)'}")
        print(f".gitattributes: {'present' if attrs_path.exists() else 'missing'}; pass --install to configure")
        return
    existing = attrs_path.read_text(encoding="utf-8").splitlines() if attrs_path.exists() else []
    added = []
    for t in targets:
        line = f"{t} merge=docmap"
        if line not in existing:
            existing.append(line)
            added.append(line)
    if added or not attrs_path.exists():
        attrs_path.write_text("\n".join(existing).rstrip() + "\n", encoding="utf-8")
    subprocess.run(["git", "config", "merge.docmap.driver", "true"], cwd=ROOT, check=True)
    print(f".gitattributes: added {len(added)} line(s); set per-clone git config merge.docmap.driver = true")
    print(f"run `python {self_cmd()} update` after merges to regenerate")


def newer_docmap() -> str | None:
    """The skill's DOCMAP_VERSION when the person's clone of the skills (strange-loop genome) has a newer one."""
    try:
        genome = Path((Path.home() / ".config" / "strange-loop" / "genome").read_text(encoding="utf-8").strip()).expanduser()
        src = genome / "plugins" / "project-foundations" / "skills" / "project-foundations" / "scripts" / "docmap.py"
        if src.resolve() == Path(__file__).resolve() or os.environ.get("CI"):
            return None
        m = re.search(r'^DOCMAP_VERSION = "([\d.]+)"', src.read_text(encoding="utf-8"), re.M)
        key = lambda v: tuple(int(x) for x in v.split("."))
        return m.group(1) if m and key(m.group(1)) > key(DOCMAP_VERSION) else None
    except (OSError, ValueError):
        return None


def merged_worktrees() -> list[tuple[str, str, str, float]]:
    """Linked worktrees whose branch is already merged into the main worktree's branch: (path, branch, base, idle days).
    Agents add worktrees for parallel work and forget them once the branch is merged (owner, 2026-11-09; again O28).
    Idle days: since the branch last moved (newest reflog entry, else its tip commit)."""
    try:
        out = subprocess.run(["git", "worktree", "list", "--porcelain"], capture_output=True, text=True, cwd=ROOT)
    except OSError:
        return []
    if out.returncode != 0:
        return []
    trees = [dict(ln.split(" ", 1) if " " in ln else (ln, "") for ln in block.splitlines())
             for block in out.stdout.strip().split("\n\n") if block.strip()]
    if len(trees) < 2 or not trees[0].get("branch"):
        return []
    base = trees[0]["branch"].removeprefix("refs/heads/")
    found = []
    for t in trees[1:]:
        br = t.get("branch", "").removeprefix("refs/heads/")
        if not br or "locked" in t or "prunable" in t or br == base:
            continue
        if subprocess.run(["git", "merge-base", "--is-ancestor", br, base], capture_output=True, cwd=ROOT).returncode != 0:
            continue
        # O21: skip freshly created worktrees with no commits on their branch (tip still sits at its fork point).
        reflog = subprocess.run(["git", "reflog", "show", "--format=%gs", br], capture_output=True, text=True, cwd=ROOT)
        entries = [ln.strip() for ln in reflog.stdout.splitlines() if ln.strip()]
        if len(entries) == 1 and entries[0].startswith("branch: Created from"):
            continue
        if not entries:
            b_sha = subprocess.run(["git", "rev-parse", br], capture_output=True, text=True, cwd=ROOT).stdout.strip()
            m_sha = subprocess.run(["git", "rev-parse", base], capture_output=True, text=True, cwd=ROOT).stdout.strip()
            if b_sha and b_sha == m_sha:
                continue
        moved = subprocess.run(["git", "reflog", "show", "-1", "--date=unix", "--format=%gd", f"refs/heads/{br}"],
                               capture_output=True, text=True, cwd=ROOT).stdout
        m = re.search(r"@\{(\d+)\}", moved)
        when = int(m.group(1)) if m else int(subprocess.run(["git", "log", "-1", "--format=%ct", br], capture_output=True,
                                                            text=True, cwd=ROOT).stdout.strip() or time.time())
        found.append((t["worktree"], br, base, max(0.0, (time.time() - when) / 86400)))
    return found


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
                if Path(tok).suffix in CODE_EXT and tok not in files_set and not (ROOT / tok).exists():
                    missing.append(tok)
            elif Path(tok).suffix in CODE_EXT:
                if tok not in basenames and tok not in files_set and not (ROOT / tok).exists():
                    missing.append(tok)
            elif re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+", tok):
                if Path(tok).suffix.lower() in non_mod_ext:
                    continue
                top = tok.split(".")[0]
                if top in pkg_tops and tok not in mods:
                    rel = tok.replace(".", "/")
                    if not (ROOT / f"{rel}.py").exists() and not (ROOT / rel).is_dir() and not (ROOT / "src" / f"{rel}.py").exists():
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


def retired_docs(files: list[str]) -> list[str]:
    """Lifecycle docs whose Status is historical or superseded, outside archive_dir and archive_keep: what `archive` moves."""
    return [f for f in lifecycle_docs(files) if not matches(f, CFG["archive_keep"]) and (st := doc_status(f)) and st[0] in RETIRED]


def max_retired_age(retired: list[str], stop: int) -> int:
    """Days since the oldest of these docs got its Status line (git log of that line, else the file's last commit),
    stopping early once one is older than `stop`. A doc that is untracked, or whose Status line changed since HEAD, was
    retired today. Needs full history: in a shallow clone (CI's default fetch-depth 1) every doc looks recent."""
    import datetime
    today, oldest = datetime.date.today(), 0
    dirty = {}
    for ln in git_out("status", "--porcelain", "--", *retired).splitlines():   # one call for all of them
        if len(ln) > 3:
            dirty[ln[3:].strip().strip('"').split(" -> ")[-1]] = ln[:2]
    for f in retired:
        if dirty.get(f) == "??":
            continue
        if f in dirty and any(STATUS_LINE.match(d[1:].strip()) for d in git_out("diff", "-U0", "HEAD", "--", f).splitlines()
                              if d[:1] in "+-" and not d.startswith(("+++", "---"))):
            continue
        line = next((ln.strip() for ln in (ROOT / f).read_text(encoding="utf-8", errors="replace").splitlines()[:15]
                     if STATUS_LINE.match(ln.strip())), "")
        when = (git_out("log", "-1", "--format=%as", "-S" + line, "--", f).strip() if line else "") \
            or git_out("log", "-1", "--format=%as", "--", f).strip()
        if when:
            oldest = max(oldest, (today - datetime.date.fromisoformat(when)).days)
        if oldest > stop:
            break
    return oldest


def cmd_check(_args):
    cmd = self_cmd()
    files = tracked_files()
    gen, mods = generated(files)
    errors, warnings = [], []   # warnings: (rank, text), printed by consequence: 0 version drift, 1 reading budgets,
    warn = lambda rank, msg: warnings.append((rank, msg))   # 2 merged worktrees, 3 lifecycle and STATUS, 4 ids
    for f in conflicted(files):
        errors.append(f"{f}: unresolved merge conflict (`update` resolves those inside generated content)")
    for path, text in gen.items():
        p = ROOT / path
        if not p.exists() or p.read_text(encoding="utf-8") != text:
            errors.append(f"{path}: generated content is stale; run `python {cmd} update`")
    for d in code_dirs(files):
        readme = ROOT / d / "README.md"
        if not readme.exists() or "TODO(docmap)" in readme.read_text(encoding="utf-8"):
            errors.append(f"{d}/README.md: missing or has no description (TODO(docmap))")
    for m in mods.values():
        if m.tree is None:
            errors.append(f"{m.path}: does not parse")
        elif not m.summary and not matches(m.path, CFG["docstring_exempt"]):
            errors.append(f"{m.path}: no module docstring (first line = what the file is for)")
    for f in files:  # other code files: want a header comment
        if Path(f).suffix in CODE_EXT - {".py"} and not file_summary(f, {}) and not matches(f, CFG["docstring_exempt"]) \
                and not under(f, CFG["archive_dir"]):
            errors.append(f"{f}: no header comment (the file's first line must be a comment: {HEADER_FORMS})")
    md_files = [f for f in files if f.endswith(".md")]
    for f in md_files:  # relative links
        text = (ROOT / f).read_text(encoding="utf-8", errors="replace")
        if matches(f, CFG["link_exempt"]) or under(f, CFG["archive_dir"]):
            continue
        text = mask_markdown(text, blocks=False, fences=True, inline=True)  # generated tables' links are checked too
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:|^#|^<", target):
                continue
            t = target.split("#")[0]
            if t and not exists_exact(ROOT / Path(f).parent / t):
                errors.append(f"{f}: broken link -> {target}" + (" (letter case differs)" if (ROOT / Path(f).parent / t).exists() else ""))
    for ix in CFG["indexes"]:  # cited ids exist
        if "ids" not in ix or not (ROOT / ix["file"]).exists():
            continue
        defined = {m.group(1) for ln in (ROOT / ix["file"]).read_text(encoding="utf-8").splitlines()
                   if (m := re.match(ix["pattern"], ln))}
        for f in dict.fromkeys(md_files + ["AGENTS.md"]):  # AGENTS.md is usually in md_files already
            if (ROOT / f).exists() and not matches(f, CFG["id_missing_exempt"]):
                text = (ROOT / f).read_text(encoding="utf-8", errors="replace")
                # ids inside code (e.g. a `D01` label) or URLs (e.g. aclanthology.org/D19-3044) are not citations
                text = re.sub(r"https?://\S+", "", mask_markdown(text, blocks=False, fences=True, inline=True))
                for ref in set(re.findall(ix["ids"], text)):
                    if ref not in defined:
                        warn(4, f"{f}: cites {ref}, which is not in {ix['file']}")
    for w in id_warnings(files):  # one id, one meaning: bare citations of an id defined in several folders
        warn(4, w)
    if CFG["number_prefix_check"]:
        by_dir_num: dict[tuple[str, int], list[str]] = defaultdict(list)
        for f in files:
            if under(f, CFG["archive_dir"]):
                continue
            d = Path(f).parent.as_posix()
            if matches(d, CFG["number_prefix_exempt"]) or matches(f, CFG["number_prefix_exempt"]):
                continue
            if parsed := numbered_prefix(Path(f).name):
                by_dir_num[(d, parsed[0])].append(Path(f).name)
        for (d, num), names in sorted(by_dir_num.items()):
            if len({Path(n).stem for n in names}) > 1:
                listed = ", ".join(names[:-1]) + f" and {names[-1]}" if len(names) > 2 else f"{names[0]} and {names[1]}"
                warn(4, f"{d}: {listed} share the number {num} (rename one, or set number_prefix_exempt / number_prefix_check = false)")
    for w in typed_id_warnings(files) + result_run_warnings():  # O26: typed ids resolve + result run refs
        warn(4, w)
    for w in results_provenance_warnings() + workflow_card_warnings(files):  # O25 provenance + O40 workflow cards
        warn(3, w)
    status = ROOT / CFG["status"]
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
                warn(3, f"{CFG['status']}:{table['line']}: table under '{table['section']}' has rows whose cell count differs from its "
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
                        warn(3, f"{CFG['status']}:{n}: In-flight '{cells[0][:60]}' was expected to end {ends[0]}; run its health check, "
                                "report successes and failures, then update or remove the row")
            if section.startswith("works") and not separator and (data_row or not s.startswith("|")) and s:
                cells_text = " ".join(table_cells(s)[1:]) if s.startswith("|") else s   # verification cells only
                ds = row_dates(re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", cells_text), today)
                if ds and (today - max(ds)).days > CFG["verify_max_days"]:
                    old_works.append(n)
            if section.startswith("works") and not separator:
                for tok in _status_works_missing(ln, files_set, basenames, mods, pkg_tops):
                    warn(3, f"{CFG['status']}:{n}: Works names `{tok}`, which does not exist in the repo")
            if s.startswith("|"):
                if section != "workstreams" or re.fullmatch(r"[\s:|-]+", s):
                    continue  # other tables (Works, verification commands) may hold long cells
                w = " ".join(c.strip() for c in s.strip("|").split("|")).split()
            else:
                w = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", ln).split()
            if len(w) > CFG["status_line_max_words"]:
                warn(3, f"{CFG['status']}:{n}: a line of {len(w)} words (status_line_max_words = {CFG['status_line_max_words']}); "
                        "keep one short line per workstream and move the detail to the workstream's own folder or plan")
        close_table()
        if old_works:
            warn(3, f"{CFG['status']}: {len(old_works)} Works row(s) last verified more than verify_max_days = {CFG['verify_max_days']} days "
                    f"ago (lines {', '.join(map(str, old_works))}); re-run their checks and re-date them (a newer 'Updated' date does not verify them)")
    for rule in CFG["forbid"]:  # import boundaries
        for m in mods.values():
            if not (m.name == rule["source"] or m.name.startswith(rule["source"] + ".")):
                continue
            if any(m.name == e or m.name.startswith(e + ".") for e in rule.get("except", [])):
                continue
            for target, _name, line, top in m.imports:
                if top and any(target == b or target.startswith(b + ".") for b in rule["imports"]):
                    errors.append(f"{m.path}:{line}: imports {target} ({rule.get('reason', 'forbidden by [tool.docmap].forbid')})")
    if newer := newer_docmap():
        warn(0, f"tools/docmap.py is {DOCMAP_VERSION}; the project-foundations skill has {newer}: "
                        "follow its Upgrade procedure (step 6b) to bring this project up to date")
    if UNKNOWN_KEYS:
        warn(0, f"unknown config key(s) {', '.join(UNKNOWN_KEYS)} (a typo? or a key from a newer docmap); known keys: DEFAULTS in docmap.py "
                "or references/docmap-config.md")
    local, example = ROOT / CFG["local"], ROOT / CFG["local_example"]
    if local.exists() and (r := git_run("check-ignore", "-q", CFG["local"])) and r.returncode == 1:
        errors.append(f"{CFG['local']}: holds machine facts but is not git-ignored (add `*.local.md` to .gitignore)")
    if example.exists() and not os.environ.get("CI"):
        if not local.exists():
            warn(3, f"{CFG['local']} is missing; create it from {CFG['local_example']} (`python {cmd} local`)")
        elif missing := local_keys(example) - local_keys(local):
            warn(3, f"{CFG['local']} lacks {', '.join(sorted(missing))} (see {CFG['local_example']})")
    by_path, leaks = {m.path: m for m in mods.values()}, local_paths()
    for f in files:  # tracked files name AGENTS.local.md keys, never this machine's paths
        if matches(f, CFG["portable_exempt"]):
            continue
        if matches(f, CFG["portable"]):
            text = (ROOT / f).read_text(encoding="utf-8", errors="replace")
        elif Path(f).suffix in CODE_EXT:
            text = by_path[f].doc if f in by_path else file_summary(f, {})
        else:
            continue
        text = re.sub(r"https?://\S+", "", text)
        for hit in sorted(set(HOME_PATH.findall(text)) | {p for p in leaks if p in text}):
            if hit not in CFG["portable_allow"]:
                errors.append(f"{f}: machine-specific path {hit}; refer to the {CFG['local']} key instead")
    problems, notes = lifecycle_findings(files)
    for x in problems:
        errors.append(x) if CFG["lifecycle_strict"] else warn(3, x)
    for x in notes:
        warn(3, x)
    if retired := retired_docs(files):  # one line, not one per file; strict: an error once the grace period is over
        msg = f"{len(retired)} retired docs in live folders: `python {cmd} archive` lists them and where they would go"
        age = max_retired_age(retired, CFG["archive_grace_days"]) if CFG["lifecycle_strict"] else 0
        if age > CFG["archive_grace_days"]:
            errors.append(f"{msg}; the oldest was retired {age} days ago (archive_grace_days = {CFG['archive_grace_days']})")
        else:
            warn(3, msg)
    costs = read_whole_costs()
    for path, tokens, hint in costs:
        if tokens > CFG["read_max_tokens"]:
            warn(1, f"{path}: about {tokens} tokens, and agents read it whole every time "
                            f"(read_max_tokens = {CFG['read_max_tokens']}, per file); {hint}")
    total = sum(n for _, n, _ in costs)
    if total > CFG["read_total_max_tokens"]:
        warn(1, f"files agents read whole at session start total about {total} tokens "
                        f"(read_total_max_tokens = {CFG['read_total_max_tokens']}, all files together); "
                        f"see `python {cmd} stats` for the biggest, and shrink them "
                        f"(`rotate --keep N` for the WORKLOG)")
    agents = ROOT / "AGENTS.md"
    if agents.exists() and len(agents.read_text(encoding="utf-8").splitlines()) > CFG["agents_max_lines"]:
        warn(1, f"AGENTS.md is over {CFG['agents_max_lines']} lines; move detail into folder READMEs or docs/")
    if (ROOT / CFG["worklog"]).exists() and old_worklog_entries():
        warn(1, f"{CFG['worklog']} has entries from earlier months; run `python {cmd} rotate`")
    try:
        if git_out("rev-parse", "--is-shallow-repository").strip() == "false":
            last = git_out("log", "-1", "--format=%H", "--", CFG["status"]).strip()
            if last:
                n = int(git_out("rev-list", "--count", f"{last}..HEAD").strip() or 0)
                if n > CFG["status_max_commits"]:
                    warn(3, f"{CFG['status']} last changed {n} commits ago; is the snapshot current?")
    except ValueError:
        pass
    for path, br, base, idle in merged_worktrees():  # O28: warnings alone let 21 merged worktrees pile up for days
        msg = (f"worktree {path} is on branch {br}, which is merged into {base}; remove it with `git worktree remove {path}`, "
               f"or every clean merged one with `python {cmd} worktrees --remove`")
        if idle > CFG["worktree_stale_days"]:
            errors.append(f"{msg}; idle {idle:.0f} day(s), over worktree_stale_days = {CFG['worktree_stale_days']}")
        else:
            warn(2, msg)
    for _rank, w in sorted(warnings, key=lambda x: x[0]):
        print(f"warning: {w}")
    for e in errors:
        print(f"error: {e}")
    print(f"docmap check: {len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1 if errors else 0)


def local_keys(p: Path) -> set[str]:
    return {m.group(1) for ln in p.read_text(encoding="utf-8").splitlines() if (m := re.match(r"^\s*[-*]\s*([A-Za-z][\w-]*)\s*:", ln))}


def local_paths() -> set[str]:
    """Absolute paths named in AGENTS.local.md (they must not appear in tracked files)."""
    p = ROOT / CFG["local"]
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


def relink(text: str, src_dir: Path, dst_dir: Path) -> str:
    """Rewrite relative Markdown links in text moved from src_dir to dst_dir (both relative to the repo root)."""
    def fix(m):
        target = m.group(2)
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:|^#|^<|^/", target):
            return m.group(0)
        path, _, frag = target.partition("#")
        new = os.path.relpath(os.path.normpath(src_dir / path), dst_dir).replace(os.sep, "/")
        return f"{m.group(1)}({new}{'#' + frag if frag else ''})"
    masked, restore = mask_code(text)  # examples in fences and inline code stay as written, as in rewrite_links
    return restore(re.sub(r"(\])\(([^)\s]+)\)", fix, masked))


def find_module(arg: str, mods) -> Module | None:
    arg = arg.removeprefix("./")
    return next((m for m in mods.values() if m.path == arg or m.name == arg), None)


def cmd_where(args):
    name = args[0]
    mods = analyse(tracked_files())
    defs = [(m, s) for m in mods.values() for s in m.symbols if s[1] == name]
    if not defs:
        print(f"no top-level definition of {name!r}")
    for m, (kind, _n, line, sig) in defs:
        print(f"defined: {m.path}:{line}  {kind} {sig}")
        print("imported by: " + importer_list(mods, m.name, name))
    refs = []
    for m in mods.values():
        if m.tree is None:
            continue
        for node in ast.walk(m.tree):
            hit = (isinstance(node, ast.Name) and node.id == name) or (isinstance(node, ast.Attribute) and node.attr == name)
            if hit:
                refs.append(f"{m.path}:{node.lineno}")
    print(f"references ({len(refs)}):")
    for r in sorted(set(refs), key=lambda s: (s.split(':')[0], int(s.split(':')[1])))[:200]:
        print(f"  {r}")


def cmd_show(args):
    files = tracked_files()
    mods = analyse(files)
    m = find_module(args[0], mods)
    if not m:
        print(file_summary(args[0], {}) or "not a Python module in the repository; read the file directly")
        return
    print(f"{m.path}  (module {m.name})\n\n{m.doc or '(no docstring)'}\n")
    if m.name in (stubs := stub_targets(mods)):
        print(f"forwarding stub: imports of it count for {mods[stubs[m.name]].path}; read that file\n")
    for kind, n, line, sig in m.symbols:
        print(f"  {line:>5}  {kind} {sig}")
    print("\nimported by: " + importer_list(mods, m.name))


def cmd_uses(args):
    mods = analyse(tracked_files())
    m = find_module(args[0], mods)
    if not m:
        sys.exit(f"{args[0]}: not a Python module in the repository")
    out = {}
    for src, dst, _, via in edges_via(mods):
        if src == m.name and dst != m.name:
            out.setdefault(mods[dst].path, set()).update({mods[via].path} if via else ())
    print("imports from the repo: " + (", ".join(p + (f" (via stub {', '.join(sorted(v))})" if v else "") for p, v in sorted(out.items())) or "—"))
    print("imported by: " + importer_list(mods, m.name))


# ---------------------------------------------------------------- code graph: calls, deps, map (Python only)
FUNC = (ast.FunctionDef, ast.AsyncFunctionDef)
DEFS = {ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef}
SKIP = {ast.Constant, ast.Load, ast.Store, ast.Del, ast.Pass, ast.alias, str, int, type(None)} | \
    {c for c in vars(ast).values() if isinstance(c, type) and issubclass(c, (ast.operator, ast.unaryop, ast.cmpop, ast.boolop))}
BUILTINS = set(dir(__import__("builtins")))
TYPE_METHODS = set().union(*(dir(t) for t in (dict, list, str, set, bytes, tuple)))  # x.get(), x.items(): too common to guess


class Def:
    def __init__(self, key, mod, qual, kind, node, cls=None):
        self.key, self.mod, self.qual, self.kind, self.node, self.cls = key, mod, qual, kind, node, cls
        self.line, self.end = node.lineno, getattr(node, "end_lineno", node.lineno)
        if kind == "class":
            bases = ", ".join(ast.unparse(b) for b in node.bases)
            self.sig = f"class {node.name}" + (f"({bases})" if bases else "")
        else:
            ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
            self.sig = f"def {node.name}({ast.unparse(node.args)}){ret}"
        if len(self.sig) > 110:
            self.sig = self.sig[:107] + "..."


class Graph:
    """Definitions, resolved references and import edges of the repository's Python modules, built once per run.

    A reference is resolved through the module's imports (re-exports followed), `self`/`cls` in methods (base classes
    in the repo followed), `x = Class(...)` in the same function and `self.x.method()` where __init__ sets
    `self.x = Class(...)`. Anything else is kept by name only, never guessed."""

    def __init__(self, mods: dict[str, Module]):
        self.mods = mods
        self.stubs = stub_targets(mods)  # an import of a forwarding stub resolves to the module it forwards to
        self.defs: dict[str, Def] = {}
        self.scope: dict[str, dict[str, str]] = {}   # module -> local name -> dotted target
        self.refs = []      # (owner key, owner module, target key, line, is_call)
        self.byname = []    # (owner key, owner module, name, line, text): calls not resolved
        self.other = defaultdict(list)  # owner key -> external/builtin-free dotted names it calls
        for m in mods.values():
            if m.tree is not None:
                self.scope[m.name] = self._scope(m)
                self._collect(m.tree.body, m.name, "", None)
        self.bases = {k: [b for b in (self._resolve_static(d.mod, x) for x in d.node.bases) if b in self.defs]
                      for k, d in self.defs.items() if d.kind == "class"}
        self.attr_types = {k: self._init_attrs(d) for k, d in self.defs.items() if d.kind == "class"}
        for m in mods.values():
            if m.tree is not None:
                self._scan(m.name, m.name, m.tree, None)

    # -- definitions and module scopes
    def _collect(self, body, mod, prefix, cls):
        for n in body:
            if isinstance(n, FUNC + (ast.ClassDef,)):
                qual = prefix + n.name
                kind = "class" if isinstance(n, ast.ClassDef) else ("method" if cls else "def")
                self.defs[f"{mod}.{qual}"] = Def(f"{mod}.{qual}", mod, qual, kind, n, cls)
                self._collect(n.body, mod, qual + ".", f"{mod}.{qual}" if kind == "class" else None)
            elif isinstance(n, (ast.If, ast.Try, ast.With)):  # definitions under `if TYPE_CHECKING:`, try/except imports
                for part in ("body", "orelse", "finalbody"):
                    self._collect(getattr(n, part, []), mod, prefix, cls)
                for h in getattr(n, "handlers", []):
                    self._collect(h.body, mod, prefix, cls)

    def _scope(self, m: Module) -> dict[str, str]:
        names = {}
        for node in m.import_nodes:
            if isinstance(node, ast.Import):
                for a in node.names:
                    names[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
            elif isinstance(node, ast.ImportFrom):
                base = resolve_relative(m.name, node.module, node.level, m.path.endswith("__init__.py"))
                for a in node.names:
                    if a.name != "*":
                        names[a.asname or a.name] = f"{base}.{a.name}" if base else a.name
        for n in m.tree.body:
            if isinstance(n, FUNC + (ast.ClassDef,)):
                names[n.name] = f"{m.name}.{n.name}"
        return names

    def canon(self, dotted: str, depth=0):
        """('def', key) | ('mod', name) | ('ext', dotted) | ('unres', dotted) for a dotted name."""
        parts = dotted.split(".")
        for i in range(len(parts), 0, -1):
            if ".".join(parts[:i]) in self.stubs:
                dotted = ".".join([self.stubs[".".join(parts[:i])]] + parts[i:])
                parts = dotted.split(".")
                break
        if dotted in self.defs:
            return "def", dotted
        if dotted in self.mods:
            return "mod", dotted
        for i in range(len(parts) - 1, 0, -1):
            mod = ".".join(parts[:i])
            if mod not in self.mods:
                continue
            rest = parts[i:]
            head = f"{mod}.{rest[0]}"
            if head in self.defs and len(rest) >= 2 and self.defs[head].kind == "class":
                k = self.method(head, rest[1])
                return ("def", k) if k and len(rest) == 2 else ("unres", dotted)
            target = self.scope.get(mod, {}).get(rest[0])
            if target and target != head and depth < 8:  # re-exported: follow the import
                return self.canon(".".join([target] + rest[1:]), depth + 1)
            return "unres", dotted
        return "ext", dotted

    def method(self, cls_key: str, name: str, seen=None):
        if f"{cls_key}.{name}" in self.defs:
            return f"{cls_key}.{name}"
        seen = seen or set()
        for b in self.bases.get(cls_key, []):
            if b not in seen:
                seen.add(b)
                k = self.method(b, name, seen)
                if k:
                    return k
        return None

    def _init_attrs(self, cls: Def) -> dict[str, str]:
        """{attribute: repo class} for `self.attr = RepoClass(...)` (also annotated) in the class's __init__."""
        init = next((n for n in cls.node.body if isinstance(n, FUNC) and n.name == "__init__"), None)
        out = {}
        for n in statements(init.body) if init else ():
            if isinstance(n, ast.Assign):
                targets, value = n.targets, n.value
            elif isinstance(n, ast.AnnAssign) and n.value is not None:
                targets, value = [n.target], n.value
            else:
                continue
            k = self._resolve_static(cls.mod, value.func) if isinstance(value, ast.Call) else None
            if k and self.defs[k].kind == "class":
                for t in targets:
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                        out[t.attr] = k
        return out

    def attr_class(self, cls_key: str, attr: str, seen=None) -> str | None:
        """The repo class `self.attr` holds in `cls_key` or its repo base classes, when __init__ sets it to RepoClass(...)."""
        if attr in self.attr_types.get(cls_key, {}):
            return self.attr_types[cls_key][attr]
        seen = seen or {cls_key}
        for b in self.bases.get(cls_key, []):
            if b not in seen:
                seen.add(b)
                if k := self.attr_class(b, attr, seen):
                    return k
        return None

    def _resolve_static(self, mod, expr):
        parts = dotted_parts(expr)
        if not parts or parts[0] not in self.scope.get(mod, {}):
            return None
        kind, k = self.canon(".".join([self.scope[mod][parts[0]]] + parts[1:]))
        return k if kind == "def" else None

    # -- references inside each owner (module body, class body, function body)
    def _scan(self, owner, mod, node, cls):
        """Resolve the references owned by `node` (not those inside nested defs), then scan the nested defs."""
        inner, callee, items, nested, local, types = set(), set(), [], [], set(), {}
        if isinstance(node, FUNC):
            a = node.args
            local = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs} | {x.arg for x in (a.vararg, a.kwarg) if x}
        stack = list(node.body)
        while stack:
            n = stack.pop()
            t = type(n)
            if t in SKIP:
                continue
            if t in DEFS:
                nested.append(n)
                stack.extend(n.decorator_list + (n.bases if isinstance(n, ast.ClassDef) else []))
                continue
            if t is ast.Attribute:
                inner.add(id(n.value))
            elif t is ast.Call:
                callee.add(id(n.func))
            elif t is ast.Assign and isinstance(node, FUNC) and len(n.targets) == 1 \
                    and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Call):
                k = self._resolve_static(mod, n.value.func)  # x = Class(...): x.method() resolves
                if k and self.defs[k].kind == "class":
                    types[n.targets[0].id] = k
            if t is ast.Name or t is ast.Attribute:
                ctx = type(n.ctx)
                if ctx is ast.Load:
                    if id(n) not in inner:
                        items.append(n)
                elif t is ast.Name and isinstance(node, FUNC):
                    local.add(n.id)
                if t is ast.Name:
                    continue
            for f in n._fields:  # ast.iter_child_nodes, inlined: this loop is most of the run time
                v = getattr(n, f, None)
                if type(v) is list:
                    stack.extend(v)
                elif isinstance(v, ast.AST):
                    stack.append(v)
        key_of = {n.name: f"{mod}.{n.name}" if owner == mod else f"{owner}.{n.name}" for n in nested}
        here = key_of if isinstance(node, FUNC) else {}  # functions and classes defined in this function
        for n in items:
            self._ref(owner, mod, n, id(n) in callee, cls, local, types, here)
        for n in nested:
            key = key_of[n.name]
            self._scan(key, mod, n, key if isinstance(n, ast.ClassDef) else (cls if isinstance(node, ast.ClassDef) else None))

    def _ref(self, owner, mod, n, is_call, cls, local, types, here):
        parts = dotted_parts(n)
        text = ".".join(parts) if parts else ast.unparse(n)
        line = n.lineno
        if not parts:  # e.g. f(x).g(): only the attribute name is known
            if is_call and isinstance(n, ast.Attribute):
                self.byname.append((owner, mod, n.attr, line, text))
            return
        first, target = parts[0], None
        if first in ("self", "cls") and cls and first in local and len(parts) == 2:
            target = self.method(cls, parts[1])
        elif first == "self" and cls and first in local and len(parts) == 3:  # self.repo.fetch(): self.repo = Repo() in __init__
            held = self.attr_class(cls, parts[1])
            target = self.method(held, parts[2]) if held else None
        elif first in here and first not in local:
            target = here[first] if len(parts) == 1 else self.method(here[first], parts[1]) if len(parts) == 2 else None
        elif first in types and len(parts) == 2:
            target = self.method(types[first], parts[1])
        elif first in local and first not in types:
            if is_call and len(parts) > 1:
                self.byname.append((owner, mod, parts[-1], line, text))
            return
        elif first in self.scope.get(mod, {}):
            kind, k = self.canon(".".join([self.scope[mod][first]] + parts[1:]))
            if kind == "def":
                target = k
            elif kind == "ext":
                if is_call:
                    self.other[owner].append(k)
                return
            elif kind == "mod":
                return
        elif first in BUILTINS and len(parts) == 1:
            return
        if target:
            self.refs.append((owner, mod, target, line, is_call))
        elif is_call:
            self.byname.append((owner, mod, parts[-1], line, text))


def dotted_parts(expr):
    if isinstance(expr, ast.Name):
        return [expr.id]
    if isinstance(expr, ast.Attribute):
        head = dotted_parts(expr.value)
        return head + [expr.attr] if head else None
    return None


def find_defs(g: Graph, name: str) -> list[Def]:
    if ":" in name:  # path.py:Qual.name
        path, _, qual = name.partition(":")
        return [d for d in g.defs.values() if g.mods[d.mod].path == path.removeprefix("./") and d.qual == qual]
    if name in g.defs:
        return [g.defs[name]]
    return sorted((d for d in g.defs.values() if d.key.endswith("." + name)), key=lambda d: d.key)


def owner_label(g: Graph, owner: str, mod: str) -> str:
    return "module level" if owner == mod else f"in {owner[len(mod) + 1:]}"


def cmd_calls(args):
    try:
        depth = int(args[args.index("--depth") + 1]) if "--depth" in args else 1
        name = next(a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--depth"))
    except (IndexError, ValueError, StopIteration):
        sys.exit("usage: docmap.py calls NAME [--depth N]")
    files = tracked_files()
    g = Graph(analyse(files))
    found = find_defs(g, name)
    if not found:
        other = [f for f in files if Path(f).suffix in CODE_EXT - {".py"}
                 and re.search(rf"\b{re.escape(name.split('.')[-1])}\b", (ROOT / f).read_text(encoding="utf-8", errors="replace"))]
        hint = f"; it appears in {', '.join(other[:5])}: calls reads Python only, grep those files" if other else ""
        sys.exit(f"no Python definition of {name!r}{hint}")
    if len(found) > 5:
        print(f"{len(found)} definitions match {name!r}; qualify it (module.name, Class.method or path.py:name):")
        for d in found:
            print(f"  {d.key}  {g.mods[d.mod].path}:{d.line}")
        return
    by_owner, by_target = defaultdict(list), defaultdict(list)
    for r in g.refs:
        by_owner[r[0]].append(r)
        by_target[r[2]].append(r)
    unres = defaultdict(list)
    for b in g.byname:
        unres[b[0]].append(b)

    owned = {}

    def owners_of(key):  # a class's calls include its methods'
        if key not in owned:
            d = g.defs[key]
            owned[key] = {key} | ({k for k in g.defs if k.startswith(key + ".")} if d.kind == "class" else set())
        return owned[key]

    def callees(key, level, seen, pad):
        hits, called = defaultdict(set), set()
        for o in owners_of(key):
            for _o, _m, t, line, call in by_owner[o]:
                if t not in owners_of(key):
                    hits[t].add(line)
                    called |= {t} if call else set()
        for t in sorted(hits):
            d = g.defs[t]
            print(f"{pad}{t}  {g.mods[d.mod].path}:{d.line}  (line {', '.join(map(str, sorted(hits[t])[:6]))})"
                  + ("" if t in called else "  (reference, not a call)"))
            if level < depth and t not in seen:
                seen.add(t)
                callees(t, level + 1, seen, pad + "    ")

    def callers(key, level, seen, pad):
        rows = sorted({(g.mods[m].path, line, o, m, call) for k in owners_of(key) for o, m, _t, line, call in by_target[k]
                       if o not in owners_of(key)})
        for path, line, o, m, call in rows[:200]:
            print(f"{pad}{path}:{line}  {owner_label(g, o, m)}" + ("" if call else "  (reference, not a call)"))
            if level < depth and o != m and o not in seen:
                seen.add(o)
                callers(o, level + 1, seen, pad + "    ")
        if len(rows) > 200:
            print(f"{pad}... {len(rows) - 200} more")

    names_by_short = defaultdict(list)
    for k, d in g.defs.items():
        names_by_short[d.qual.split(".")[-1]].append(k)
    for d in found:
        print(f"{d.key}  {d.sig}  {g.mods[d.mod].path}:{d.line}-{d.end}")
        print("calls:" if depth == 1 else f"calls (depth {depth}):")
        callees(d.key, 1, {d.key}, "  ")
        mine = [b for o in owners_of(d.key) for b in unres[o]]
        ub = sorted({(b[2], b[4]) for b in mine if b[2] in names_by_short and b[2] not in TYPE_METHODS})
        common = sorted({b[2] for b in mine if b[2] in TYPE_METHODS})
        if ub:
            print("  by name only (not resolved; could be one of):")
            for short_name, text in ub:
                cands = names_by_short[short_name]
                print(f"    {text}()  -> " + ", ".join(cands[:4]) + (f" (+{len(cands) - 4})" if len(cands) > 4 else ""))
        common = [c for c in common if c in names_by_short]
        if common:
            print("  not guessed (dict/list/str method names that the repo also defines): "
                  + ", ".join(f".{c}()" for c in common))
        ext = sorted({x for o in owners_of(d.key) for x in g.other[o]})
        if ext:
            print("  outside the repo: " + ", ".join(ext[:12]) + (f" (+{len(ext) - 12})" if len(ext) > 12 else ""))
        print("called by:")
        callers(d.key, 1, {d.key}, "  ")
        short_name = d.qual.split(".")[-1]
        ob = sorted({(g.mods[b[1]].path, b[3], b[0], b[1], b[4]) for b in g.byname if b[2] == short_name})
        if ob:
            print(f"  by name only (calls of .{short_name}() that could not be resolved):")
            for path, line, o, m, text in ob[:50]:
                print(f"    {path}:{line}  {owner_label(g, o, m)}  {text}()")
        print()


def scope_mods(mods, path):
    path = (path or "").removeprefix("./").rstrip("/")
    return {k: m for k, m in mods.items() if not path or m.path == path or m.path.startswith(path + "/")}


def sccs(nodes, edges):
    """Strongly connected components with more than one node (import cycles), Tarjan's algorithm, iterative."""
    index, low, on, stack, out, counter = {}, {}, set(), [], [], [0]
    for start in sorted(nodes):
        if start in index:
            continue
        work = [(start, iter(sorted(edges.get(start, ()))))]
        index[start] = low[start] = counter[0]; counter[0] += 1; stack.append(start); on.add(start)
        while work:
            v, it = work[-1]
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]; counter[0] += 1; stack.append(w); on.add(w)
                    work.append((w, iter(sorted(edges.get(w, ())))))
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == index[v]:
                    comp = []
                    while True:
                        w = stack.pop(); on.discard(w); comp.append(w)
                        if w == v:
                            break
                    if len(comp) > 1:
                        out.append(sorted(comp))
    return out


def cmd_deps(args):
    mermaid = "--mermaid" in args
    path = next((a for a in args if not a.startswith("--")), "")
    mods = analyse(tracked_files())
    inside = scope_mods(mods, path)
    if not inside:
        sys.exit(f"no Python modules under {path or 'the repository'!r}: deps reads Python imports only")
    edges, top = defaultdict(set), set()
    for src, dst, _ in internal_edges(mods, toplevel_only=True):
        top.add((src, dst))
    for src, dst, _ in internal_edges(mods):
        if src != dst:
            edges[src].add(dst)
    prefix = []
    if len(inside) > 1:  # shared dotted prefix of the module names, shown once
        for parts in zip(*(k.split(".") for k in inside)):
            if len(set(parts)) > 1:
                break
            prefix.append(parts[0])

    def label(k):
        p = k.split(".")
        if prefix and p == prefix:
            return "__init__"
        return ".".join(p[len(prefix):]) if k in inside and len(p) > len(prefix) else k

    inner = {k: {d for d in edges.get(k, ()) if d in inside} for k in inside}
    cycles_top = sccs(inside, {k: {d for d in v if (k, d) in top} for k, v in inner.items()})
    cycles_all = [c for c in sccs(inside, inner) if not any(set(c) <= set(t) for t in cycles_top)]
    if mermaid:
        ids = {k: f"m{i}" for i, k in enumerate(sorted(inside))}
        print("graph LR")
        for k in sorted(inside):
            print(f'  {ids[k]}["{label(k)}"]')
        for k in sorted(inside):
            for d in sorted(inner[k]):
                print(f"  {ids[k]} {'-->' if (k, d) in top else '-.->'} {ids[d]}")
        for c in cycles_top:
            for k in c:
                print(f"  style {ids[k]} stroke:#c00,stroke-width:2px")
        return
    print(f"deps of {path or 'the repository'}: {len(inside)} modules" + (f", names relative to {'.'.join(prefix)}" if prefix else "")
          + "  (~ = imported inside a function)")
    for k in sorted(inside):
        ins = [("" if (k, d) in top else "~") + label(d) for d in sorted(inner[k])]
        outs = [("" if (k, d) in top else "~") + d for d in sorted(edges.get(k, set()) - set(inside))]
        line = f"  {label(k)} -> " + (", ".join(ins) or "—")
        if outs:
            line += "   | outside: " + ", ".join(outs)
        print(line)
    imp = importers(mods)
    users = sorted({u for k in inside for u in imp.get(k, ()) if u not in inside})
    print("imported from outside by: " + (", ".join(users[:20]) + (f" (+{len(users) - 20})" if len(users) > 20 else "") or "—"))
    for c in cycles_top:
        print("import cycle (top-level imports): " + " <-> ".join(label(k) for k in c))
    for c in cycles_all:
        print("cycle through function-level imports: " + " <-> ".join(label(k) for k in c))
    if not cycles_top and not cycles_all:
        print("no import cycles")


def cmd_map(args):
    try:
        budget = int(args[args.index("--budget") + 1]) if "--budget" in args else 2000
    except (IndexError, ValueError):
        sys.exit("usage: docmap.py map [PATH] [--budget TOKENS]")
    path = next((a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--budget")), "")
    files = tracked_files()
    mods = analyse(files)
    g = Graph(mods)
    inside = scope_mods(mods, path)
    if not inside:
        sys.exit(f"no Python modules under {path or 'the repository'!r}: map reads Python only")
    ref_files, ref_count = defaultdict(set), defaultdict(int)
    for owner, mod, target, _line, _call in g.refs:
        if owner != target and not owner.startswith(target + "."):
            ref_files[target].add(mods[mod].path)
            ref_count[target] += 1
    imp = importers(mods)

    def score(k):
        d = g.defs[k]
        return (len(ref_files[k]), ref_count[k], len(imp.get(d.mod, ())))

    def mappable(d):  # top-level functions and classes, and methods of top-level classes
        if d.kind == "method":
            return d.qual.count(".") == 1 and (ref_count[d.key] or not d.qual.split(".")[-1].startswith("_"))
        return "." not in d.qual and (ref_count[d.key] or not d.qual.startswith("_"))

    cands = [k for k, d in g.defs.items() if d.mod in inside and mappable(d)]
    cands.sort(key=lambda k: (tuple(-x for x in score(k)), k))
    skipped = sum(1 for f in files if Path(f).suffix in CODE_EXT - {".py"} and (not path or f.startswith(path.rstrip("/") + "/")))

    def render(n):
        chosen = set(cands[:n])
        for k in list(chosen):
            if g.defs[k].cls:
                chosen.add(g.defs[k].cls)
        per_file = defaultdict(list)
        for k in chosen:
            per_file[g.defs[k].mod].append(k)
        order = sorted(per_file, key=lambda m: (-max(score(k)[0] for k in per_file[m]), -len(imp.get(m, ())), mods[m].path))
        out = []
        for m in order:
            mo = mods[m]
            out.append(f"{mo.path}" + (f"  (imported by {len(imp[m])})" if imp.get(m) else "") + (f": {mo.summary[:80]}" if mo.summary else ""))
            for k in sorted(per_file[m], key=lambda k: g.defs[k].line):
                d = g.defs[k]
                used = f"  [{len(ref_files[k])} files]" if ref_files[k] else ""
                out.append(f"  {'  ' if d.cls else ''}{d.line}: {d.sig}{used}")
        rest = len(cands) - n
        if rest > 0:
            out.append(f"... {rest} more symbols; raise --budget or narrow PATH")
        if skipped:
            out.append(f"({skipped} non-Python code files not mapped: not supported)")
        return "\n".join(out)

    lo, hi = 0, len(cands)
    while lo < hi:  # the largest number of top-ranked symbols whose rendering fits the budget
        mid = (lo + hi + 1) // 2
        if tokens(render(mid)) <= budget:
            lo = mid
        else:
            hi = mid - 1
    text = render(lo)
    print(text if tokens(text) <= budget else text[: budget * 4])


def entry_month(heading: str):
    h = heading.lower()
    if m := re.search(r"(\d{4})-(\d{2})-\d{2}", h):
        return int(m.group(1)), int(m.group(2))
    if m := re.search(r"\b\d{1,2}(?:\s*[–-]\s*\d{1,2})?\s+(" + "|".join(MONTHS) + r")\s+(\d{4})", h):
        return int(m.group(2)), MONTHS[m.group(1)]
    return None


def split_worklog(text: str):
    parts = re.split(r"(?m)^(?=## )", text)
    head, entries, month = parts[0], [], None
    for e in parts[1:]:
        month = entry_month(e.splitlines()[0]) or month   # undated sections belong to the entry above
        entries.append((month, e))
    return head, entries


def old_worklog_entries():
    import datetime
    today = datetime.date.today()
    _, entries = split_worklog((ROOT / CFG["worklog"]).read_text(encoding="utf-8"))
    return [e for e in entries if e[0] and e[0] < (today.year, today.month)]


def cmd_rotate(args):
    """Move old WORKLOG entries to docs/worklog/YYYY-MM.md: earlier months, or with --keep N all but the newest N."""
    import datetime
    today = datetime.date.today()
    n_keep = None
    if args:
        if len(args) != 2 or args[0] != "--keep" or not args[1].isdigit() or int(args[1]) < 1:
            sys.exit("usage: docmap.py rotate [--keep N]  (N >= 1: keep the newest N entries, move the rest)")
        n_keep = int(args[1])
    p = ROOT / CFG["worklog"]
    head, entries = split_worklog(p.read_text(encoding="utf-8"))
    if n_keep is None:
        movable = [bool(mo and mo < (today.year, today.month)) for mo, _ in entries]
    else:  # newest first: everything after the first N entries moves, whatever its month
        movable = [bool(mo and i >= n_keep) for i, (mo, _) in enumerate(entries)]
    keep = [e for (mo, e), mv in zip(entries, movable) if not mv]
    old = defaultdict(list)
    for (mo, e), mv in zip(entries, movable):
        if mv:
            old[mo].append(e)
    if not old:
        print("nothing to rotate")
    for (y, mth), es in sorted(old.items()):
        f = ROOT / CFG["worklog_dir"] / f"{y}-{mth:02d}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        prev = f.read_text(encoding="utf-8").split("\n", 2)[2].strip() if f.exists() else ""
        moved = relink("".join(es), Path(CFG["worklog"]).parent, Path(CFG["worklog_dir"])).rstrip()
        f.write_text(f"# Work log, {y}-{mth:02d}\n\n" + moved + ("\n\n" + prev if prev else "") + "\n", encoding="utf-8")
        print(f"moved {len(es)} entr{'y' if len(es) == 1 else 'ies'} to {f.relative_to(ROOT)}")
    pointer = f"Earlier months: `{CFG['worklog_dir']}/YYYY-MM.md`."
    if pointer not in head:
        head = head.rstrip() + f"\n\n{pointer}\n\n"
    p.write_text((head + "".join(keep)).rstrip() + "\n", encoding="utf-8")


def worklog_budget() -> int:
    """worklog_max_tokens, or by default min(read_max_tokens, read_total_max_tokens // 2)."""
    v = CFG.get("worklog_max_tokens")
    return v if v is not None else min(CFG["read_max_tokens"], CFG["read_total_max_tokens"] // 2)


def rotation_allowed() -> tuple[bool, str]:
    """(True, '') in the main worktree on the default branch (or outside git); else (False, why). Rotating writes two
    files (WORKLOG.md and a month file), so doing it on parallel branches doubles their merge conflicts."""
    gd, common = git_out("rev-parse", "--absolute-git-dir").strip(), git_out("rev-parse", "--git-common-dir").strip()
    if not gd:
        return True, ""
    cp = Path(common) if Path(common).is_absolute() else ROOT / common
    if Path(gd).resolve() != cp.resolve():
        return False, "a linked worktree"
    br = git_out("symbolic-ref", "--quiet", "--short", "HEAD").strip()
    if not br:
        return False, "detached HEAD"
    remote = git_out("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD").strip()
    default = {remote.split("/", 1)[1]} if "/" in remote else {"main", "master", git_out("config", "init.defaultBranch").strip()} - {""}
    return (True, "") if br in default else (False, f"branch {br}, not the default branch")


def cmd_worklog(args):
    """Insert a dated entry at the top of WORKLOG.md in the date style its newest entry uses (ISO by default); then, on
    the default branch of the main worktree, rotate earlier months and, above worklog_max_tokens, the oldest entries."""
    import datetime
    status, no_rotate = "--status" in args, "--no-rotate" in args
    args = [a for a in args if a not in ("--status", "--no-rotate")]
    if len(args) != 2:
        sys.exit("usage: docmap.py worklog TITLE BODY_FILE|- [--status] [--no-rotate]  (body from a file, or - for stdin)")
    title, src = args
    body = (sys.stdin.read() if src == "-" else Path(src).read_text(encoding="utf-8")).strip()
    if not body:
        sys.exit("worklog: the entry body is empty; say what changed, the commands and results, and what is next")
    today = datetime.date.today()
    p = ROOT / CFG["worklog"]
    head, entries = split_worklog(p.read_text(encoding="utf-8") if p.exists() else "# Work log\n\n")
    first = entries[0][1].splitlines()[0] if entries else ""
    long = bool(re.search(r"\b\d{1,2}\s+(" + "|".join(MONTHS) + r")\s+\d{4}", first.lower()))
    date = f"{today.day} {today.strftime('%B')} {today.year}" if long else today.isoformat()
    sep = m.group(1) if (m := re.search(r"\d{4}(\s+[-–—:]\s+)", first)) else " - "
    entry = f"## {date}{sep}{title.strip()}\n\n{body}\n\n"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text((head.rstrip() + "\n\n" + entry + "".join(e for _, e in entries)).rstrip() + "\n", encoding="utf-8")
    print(f"added '## {date}{sep}{title.strip()}' to {CFG['worklog']}")
    ok, why = (False, "--no-rotate") if no_rotate else rotation_allowed()
    cmd = self_cmd()
    hints = []   # off the default branch: one line naming every rotation that was held back
    if old_worklog_entries():
        if ok:
            cmd_rotate([])
        else:
            hints.append(("has entries from earlier months", f"`python {cmd} rotate`"))
    budget = worklog_budget()
    head, entries = split_worklog(p.read_text(encoding="utf-8"))
    if tokens(head + "".join(e for _, e in entries)) > budget:
        n, total = 0, tokens(head)
        for _, e in entries:
            total += tokens(e)
            if total > budget and n:
                break
            n += 1
        if n < len(entries):
            if ok:
                print(f"{CFG['worklog']} is over worklog_max_tokens = {budget}: keeping the newest {n} entr{'y' if n == 1 else 'ies'}")
                cmd_rotate(["--keep", str(n)])
            else:
                hints = [(w, c) for w, c in hints if "earlier months" not in w]   # --keep N moves those too
                hints.append((f"is over worklog_max_tokens = {budget}", f"`python {cmd} rotate --keep {n}`"))
    if hints:
        print(f"not rotated ({why}): {CFG['worklog']} {' and '.join(w for w, _ in hints)}; "
              f"on the default branch run {' then '.join(c for _, c in hints)}")
    if status:
        s = ROOT / CFG["status"]
        text = s.read_text(encoding="utf-8") if s.exists() else ""
        new, n = re.subn(r"(Updated\s+)(\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4})",
                         lambda m: m.group(1) + (f"{today.day} {today.strftime('%B')} {today.year}"
                                                 if not m.group(2)[0:4].isdigit() else today.isoformat()), text, count=1)
        if n:
            s.write_text(new, encoding="utf-8")
            print(f"set the 'Updated' date in {CFG['status']}; overwrite the snapshot lines that changed")
        else:
            print(f"{CFG['status']} has no 'Updated <date>' line; update it by hand")


def dig(d, dotted: str):
    for k in dotted.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def cmd_runs(_args):
    """Merge every local run manifest into the committed run index. Rows for runs that exist only on
    another machine (e.g. the cluster) are kept, so the index accumulates across machines."""
    import json
    rc = CFG.get("runs")
    if not rc:
        sys.exit('configure [tool.docmap.runs]: manifests = "outputs/**/manifest.json", columns = {run = "run_id", ...}')
    cols, out = rc["columns"], ROOT / rc.get("out", "docs/RUNS.md")
    names = list(cols)
    rows = {}
    if out.exists():
        for ln in out.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if ln.startswith("|") and len(cells) == len(names) + 1 and cells[0] not in (names[0], "---"):
                rows[cells[-1]] = cells  # keyed by path: run ids repeat across experiments
    for mf in sorted(ROOT.glob(rc["manifests"])):
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        vals = []
        for n in names:
            v = dig(data, cols[n])
            v = "" if v is None else str(v)
            vals.append(v[:10] if re.fullmatch(r"[0-9a-f]{20,}", v) else v.replace("|", "/"))
        path = mf.parent.relative_to(ROOT).as_posix()
        rows[path] = vals + [path]
    order = sorted(rows.values(), key=lambda r: r[1] if len(r) > 1 else "", reverse=True)
    text = ["# Run index", "",
            f"Generated by `python {self_cmd()} runs` from run manifests; newest first. Run outputs are not committed,",
            "so rows from other machines are kept. Cite runs by id in RESULTS.md and WORKLOG.md.", "",
            "| " + " | ".join(names + ["path"]) + " |", "|" + "---|" * (len(names) + 1)]
    text += ["| " + " | ".join(r) + " |" for r in order]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(text) + "\n", encoding="utf-8")
    print(f"{out.relative_to(ROOT)}: {len(order)} run(s)")


def tokens(text: str) -> int:
    """Rough token estimate (about 4 characters per token for English prose and code)."""
    return len(text) // 4


def read_whole_costs():
    """(path, tokens, hint) for the files the session-start routine reads whole."""
    hints = {"AGENTS.md": "move detail into folder READMEs or docs/",
             CFG["status"]: "STATUS is a snapshot: keep it to what is true now (history goes to WORKLOG)",
             CFG["worklog"]: "run `rotate` (or `rotate --keep N`), and keep entries to commands and results",
             CFG["map"]: "lower `map_files_max` (folders only) or set `map_depth` (collapse deeper folders)"}
    out = []
    for path in ("AGENTS.md", CFG["local"], CFG["status"], CFG["worklog"], CFG["map"]):
        p = ROOT / path
        if p.exists():
            out.append((path, tokens(p.read_text(encoding="utf-8", errors="replace")), hints.get(path, "")))
    return out


def doc_entries(path: str):
    """(line number, heading, text) for each `#`/`##`/`###` section of a Markdown file, generated blocks removed."""
    text = mask_markdown((ROOT / path).read_text(encoding="utf-8", errors="replace"))  # keeps line numbers true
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


def id_label(ids_re: str) -> str:
    """'A<n>' for an index's `ids` regex such as `\\bA[1-9]\\d*\\b`; the regex itself when it is not that simple."""
    core = ids_re.removeprefix("\\b").removesuffix("\\b")
    fam = re.sub(r"(?:\[[^\]]*\]|\\d)(?:[*+]|\{[^}]*\})?", "", core)
    return fam + "<n>" if re.fullmatch(r"[\w-]+", fam) else ids_re


def cmd_get(args):
    """Print only the requested entries, so nobody has to read a whole log to see one decision. An id is looked up in the
    configured index whose `ids` regex matches it (by that index's `pattern`); D<n>, R<n> and worklog dates always work."""
    files = {"D": "docs/DECISIONS.md", "R": "docs/RESULTS.md"}
    for ix in CFG["indexes"]:
        if "DECISIONS" in ix["file"]:
            files["D"] = ix["file"]
        elif "RESULTS" in ix["file"]:
            files["R"] = ix["file"]
    worklogs = [CFG["worklog"]] + sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / CFG["worklog_dir"]).glob("*.md")) \
        if (ROOT / CFG["worklog_dir"]).is_dir() else [CFG["worklog"]]
    for want in args:
        ix = next((ix for ix in CFG["indexes"] if "ids" in ix and re.fullmatch(ix["ids"], want)), None)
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
            fams = ["D<n>", "R<n>"] + [id_label(ix["ids"]) for ix in CFG["indexes"] if "ids" in ix]
            sys.exit(f"get: {want!r} is not one of {', '.join(dict.fromkeys(fams))} or a YYYY-MM-DD worklog date")
        hits = [(p, ln, body) for p in ([path] if path else worklogs) if (ROOT / p).exists()
                for ln, head, body in doc_entries(p) if hit_ok(body.splitlines()[0])]
        if not hits:
            print(f"{want}: not found")
        for p, ln, body in hits:
            print(f"--- {p}:{ln}\n{body.rstrip()}\n")


def find_tier(f: str) -> tuple[int, str]:
    """Rank of a doc in `find`: 0 live docs and the logs, 1 retired docs and kept records, 2 the archive."""
    if under(f, CFG["archive_dir"]):
        return 2, "archive"
    st = doc_status(f)
    if st and st[0] in RETIRED:
        return 1, st[0]
    if matches(f, CFG["archive_keep"]):
        return 1, "kept record"
    return 0, ""


def cmd_find(args):
    """Doc entries containing every word (case-insensitive): where to look, without reading whole files. Words are split
    on whitespace inside each argument too (`find "twin families"`); live docs and the logs rank first."""
    words = [w.lower() for a in args for w in a.split()]
    if not words:
        sys.exit("usage: docmap.py find WORDS")
    docs = [f for f in tracked_files() if f.endswith(".md") and (f.startswith("docs/") or "/" not in f or under(f, CFG["archive_dir"]))]
    hits = []
    for f in docs:
        tier = None
        for ln, head, body in doc_entries(f):
            low = body.lower()
            if all(w in low for w in words):
                tier = tier or find_tier(f)
                best = max(body.splitlines(), key=lambda s: sum(s.lower().count(w) for w in words))
                hits.append((tier, sum(low.count(w) for w in words), f, ln, head, best.strip()))
    for (_rank, label), score, f, ln, head, best in sorted(hits, key=lambda h: (h[0][0], -h[1]))[:20]:
        print(f"{f}:{ln}  {f'[{label}] ' if label else ''}{head[:90]}\n      {best[:150]}")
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


def cmd_stats(_args):
    """Token estimates of what an agent reads: the session-start files (read whole) and the logs (read by entry)."""
    print("Read whole at session start (per file: warning above read_max_tokens = %d; "
          "all files together: warning above read_total_max_tokens = %d):" % (CFG["read_max_tokens"], CFG["read_total_max_tokens"]))
    total = 0
    for path, n, _ in read_whole_costs():
        total += n
        print(f"  {n:7d}  {path}{'  <- over the per-file budget' if n > CFG['read_max_tokens'] else ''}")
    print(f"  {total:7d}  total{'  <- over the total budget' if total > CFG['read_total_max_tokens'] else ''}")
    print("Read by entry (`get`, `find`), never whole:")
    for path in sorted({ix["file"] for ix in CFG["indexes"]}):
        p = ROOT / path
        if p.exists():
            text = p.read_text(encoding="utf-8", errors="replace")
            idx = text.split(END)[0] if END in text else ""
            print(f"  {tokens(text):7d}  {path} ({len(doc_entries(path))} sections; its index alone {tokens(idx)})")
    big = sorted(((tokens((ROOT / f).read_text(encoding="utf-8", errors="replace")), f)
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
    print(f"# Check each value, ask the user for the keys in {CFG['local_example']} that are not here.")
    print(f"- machine: {platform.node()} ({platform.system()} {platform.release()}, {platform.machine()}, {os.cpu_count()} CPUs{ram})")
    print(f"- user: {getpass.getuser()}" + (f" (git: {git_user})" if git_user else ""))
    print(f"- python: {sys.executable} (Python {platform.python_version()})")
    print(f"- nvidia_gpu: {'yes (nvidia-smi found)' if shutil.which('nvidia-smi') else 'no'}")


def cmd_docs(args):
    """The audit queue: live lifecycle docs (current, proposal, or no Status line) outside archive_keep, oldest
    verification first, then counts of the retired docs and kept records; --all lists every lifecycle doc."""
    show_all = "--all" in args
    rows, retired, kept = [], 0, 0
    for f in lifecycle_docs(tracked_files()):
        st = doc_status(f)
        if not show_all and matches(f, CFG["archive_keep"]):
            kept += 1
            continue
        if not show_all and st and st[0] in RETIRED:
            retired += 1
            continue
        rows.append((st[2] if st and st[2] else "0000-00-00", f, f"{st[0]} {st[1]}".strip() if st else "NO STATUS LINE"))
    for date, f, st in sorted(rows):
        print(f"{date}  {f}: {st}")
    if not show_all:
        cmd = self_cmd()
        print(f"{retired} retired (historical/superseded)" + (f": `python {cmd} archive` moves them out of the live folders" if retired else ""))
        print(f"{kept} kept records (archive_keep)" + (f"; `python {cmd} docs --all` lists every doc" if retired or kept else ""))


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

COMPANION_EXT = {".pdf", ".png", ".svg", ".jpg", ".jpeg", ".webp", ".html", ".docx", ".pptx"}   # rendered artifacts of a doc


def archive_plan(files: list[str], dirs: list[str], legacy: list[str]) -> tuple[list[tuple[str, list[tuple[str, str]]]], dict[str, str]]:
    """([(why, [(src, dst), ...]), ...], {folder: new folder}): one group per retired doc (with its same-stem companions), per --legacy file and
    per --dir folder. Destinations keep the layout under docs/ inside archive_dir; on a collision the name (of the doc
    and its companions, or of the folder) gets -YYYY-MM, then -YYYY-MM-2 ..., never overwriting."""
    import datetime
    adir, stamp = CFG["archive_dir"].rstrip("/"), datetime.date.today().strftime("%Y-%m")
    taken, used, plan, folders = set(), set(), [], {}
    rel = lambda f: f[len("docs/"):] if f.startswith("docs/") else f
    free = lambda d: d not in taken and not (ROOT / d).exists() and not any(t.startswith(d + "/") for t in taken)

    def place(dst_of):   # dst_of(suffix) -> destinations; first suffix whose destinations are all free
        for k in range(0, 100):
            dsts = dst_of("" if k == 0 else f"-{stamp}" if k == 1 else f"-{stamp}-{k}")
            if all(free(d) for d in dsts):
                taken.update(dsts)
                return dsts
        sys.exit("archive: no free destination name")
    norm = lambda s: re.sub(r"^(\./)+", "", s.replace("\\", "/")).strip("/")
    kept_dirs = []
    for d in sorted({norm(d) for d in dirs}, key=lambda d: d.count("/")):   # outer folders first
        if not d or under(d, adir) or under(adir, d):
            sys.exit(f"archive --dir: {d or '.'!r} is {adir}, inside it or one of its parents; name a folder beside it")
        if any(under(d, k) for k in kept_dirs):
            print(f"(--dir {d} is inside --dir {next(k for k in kept_dirs if under(d, k))}: moved with it)")
            continue
        kept_dirs.append(d)
    for d in kept_dirs:
        members = [f for f in files if under(f, d) and not under(f, adir) and f not in used]
        if not members:
            sys.exit(f"archive --dir: {d!r} holds no files")
        target = f"{adir}/{rel(d)}"
        base = folders[d] = place(lambda sfx: [target + sfx])[0]
        plan.append((f"folder {d}/", [(f, base + f[len(d):]) for f in members]))
        used.update(members)
    picked = {f: f"{st[0]} {st[1]}".strip() for f in retired_docs(files) if (st := doc_status(f))}
    for g in (norm(g) for g in legacy):
        for f in files:
            if matches(f, [g]) and not under(f, adir) and not matches(f, CFG["archive_keep"]) and f not in picked:
                st = doc_status(f) if f.endswith(".md") else None
                if st is None or st[0] in RETIRED:
                    picked[f] = f"{st[0]} {st[1]}".strip() if st else f"no Status line (--legacy {g})"
    by_dir = defaultdict(list)
    for f in files:
        by_dir[Path(f).parent.as_posix()].append(f)
    for f, why in sorted(picked.items(), key=lambda kv: (not kv[0].endswith(".md"), kv[0])):   # docs first, then loose files
        if f in used:
            continue
        stem, parent = Path(f).stem, Path(f).parent.as_posix()
        group = [f] + (sorted(c for c in by_dir[parent] if c != f and Path(c).stem == stem and c not in used
                              and Path(c).suffix.lower() in COMPANION_EXT and not matches(c, CFG["archive_keep"]))
                       if f.endswith(".md") else [])   # only a doc brings its rendered copies (PDF, figures)
        dst_dir = Path(f"{adir}/{rel(f)}").parent.as_posix()
        dsts = place(lambda sfx: [f"{dst_dir}/{stem}{sfx}{Path(c).suffix}" for c in group])
        plan.append((why, list(zip(group, dsts))))
        used.update(group)
    return plan, folders


def moved_to(path: str, moved: dict[str, str]) -> str | None:
    """Where a repo path went: exact file moves, or anything inside a moved folder."""
    if path in moved:
        return moved[path]
    for src, dst in moved.items():
        if path.startswith(src + "/"):
            return dst + path[len(src):]
    return None


def mask_code(text: str):
    """(masked text, restore): generated blocks, fenced code blocks and inline code spans swapped for placeholders, so a
    rewrite leaves examples and generated content alone; restore(masked) puts them back."""
    keep = []

    def hold(m):
        keep.append(m.group(0))
        return f"\0{len(keep) - 1}\0"
    s = GENERATED_BLOCK.sub(hold, text)
    s = FENCED_CODE.sub(hold, s)
    s = INLINE_CODE.sub(hold, s)
    return s, lambda masked: re.sub(r"\0(\d+)\0", lambda m: keep[int(m.group(1))], masked)


def rewrite_links(text: str, old_dir: str, new_dir: str, moved: dict[str, str]) -> tuple[str, int]:
    """Relative Markdown links of a file that sat in old_dir and now sits in new_dir, pointed at the moved files'
    new places; links to files that did not move are re-relativised only when the file itself moved. Links inside
    code (fences, inline spans) and generated blocks are left as written."""
    count = 0

    def fix(m):
        nonlocal count
        target = m.group(2)
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:|^#|^<|^/", target):
            return m.group(0)
        path, sep, frag = target.partition("#")
        if not path:
            return m.group(0)
        old = os.path.normpath(os.path.join(old_dir, path)).replace(os.sep, "/")
        new = moved_to(old, moved)
        if new is None and old_dir == new_dir:
            return m.group(0)
        new_rel = os.path.relpath(new or old, new_dir or ".").replace(os.sep, "/") + ("/" if path.endswith("/") else "")
        if new_rel == path:
            return m.group(0)
        count += new is not None
        return f"{m.group(1)}({new_rel}{sep}{frag})"
    masked, restore = mask_code(text)
    return restore(re.sub(r"(\])\(([^)\s]+)\)", fix, masked)), count


PATH_TOKEN = re.compile(r"(?<![\w./~:-])((?:\.\.?/|[\w./-]*[\w-]/)[\w./-]*)")   # path-like tokens holding a "/"; not after
                                                                                # ":" (URLs, HEAD:path, host:path)
REWRITE_MAX_BYTES = 1_000_000                                       # bigger files are neither rewritten nor scanned
FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")


def text_file(f: str) -> str | None:
    """The file's text when it is a text file archive may touch: UTF-8, no NUL byte, at most REWRITE_MAX_BYTES; else None."""
    try:
        if (ROOT / f).stat().st_size > REWRITE_MAX_BYTES:
            return None
        raw = (ROOT / f).read_bytes()
        return None if b"\0" in raw else raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def resolve_mention(d: str, core: str, moved: dict[str, str]) -> tuple[str, str] | None:
    """(old repo path, rewritten token) when a path token names a moved file: as a repo-relative path (a leading ./ is
    allowed and kept) or relative to the citing file's folder d (./ and ../ kept in the new token)."""
    slash = "/" if core.endswith("/") else ""
    bare = core.rstrip("/")
    repo = re.sub(r"^(\./)+", "", bare)
    if not repo.startswith("../") and (new := moved_to(repo, moved)) is not None:
        return repo, (bare[: len(bare) - len(repo)] + new + slash)
    full = os.path.normpath(os.path.join(d, bare)).replace(os.sep, "/")
    if full.startswith("..") or (new := moved_to(full, moved)) is None:
        return None
    rel = os.path.relpath(new, d or ".").replace(os.sep, "/")
    if bare.startswith("./") and not rel.startswith("."):
        rel = "./" + rel
    return full, rel + slash


def rewrite_paths(f: str, text: str, moved: dict[str, str], record_only: bool = False):
    """Exact path mentions of moved files in a file that stays: the repo-relative path (`docs/X.md`, `./docs/X.md`, or
    anything under a moved folder `docs/briefs/`) or a relative path that resolves from the file's folder to a moved
    file (`../X.md`, `./X.md`), rewritten in the same prefix style. Tokens end at path boundaries, so `docs/X.md.bak`,
    `olddocs/X.md` and `HEAD:docs/X.md` do not match; bare file names are left alone. Generated blocks are skipped; in
    Markdown, fenced code blocks and inline code holding link syntax are not rewritten but reported as skipped (plain
    inline-code paths are rewritten). record_only: rewrite nothing, report every mention as skipped.
    Returns (new text, [(line, old token, new token)], [(line, old repo path, new repo path)] skipped)."""
    d = Path(f).parent.as_posix()
    d = "" if d == "." else d
    md = f.endswith(".md")
    hits, skipped = [], []

    def fix_line(n, ln, protect_all):
        spans = [] if protect_all or not md else [m.span() for m in INLINE_CODE.finditer(ln) if "](" in m.group(0)]

        def fix(m):
            tok = m.group(1)
            core = tok.rstrip(".")                      # "see docs/X.md." ends a sentence
            if not core or (r := resolve_mention(d, core, moved)) is None:
                return tok
            old_repo, new_tok = r
            if protect_all or any(s <= m.start() < e for s, e in spans):
                skipped.append((n, old_repo, moved_to(old_repo, moved)))
                return tok
            hits.append((n, core, new_tok))
            return new_tok + tok[len(core):]
        return PATH_TOKEN.sub(fix, ln)
    out, in_block, fence = [], False, None
    for n, ln in enumerate(text.split("\n"), 1):
        if BEGIN in ln or END in ln:   # generated blocks are left to `update`
            in_block = BEGIN in ln
            out.append(ln)
            continue
        if in_block:
            out.append(ln)
            continue
        in_code = False
        if md:
            m = FENCE.match(ln)
            if fence is None and m:
                fence, in_code = m.group(1), True
            elif fence is not None:
                in_code = True
                if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not ln.strip()[len(m.group(1)):].strip():
                    fence = None
        out.append(fix_line(n, ln, record_only or in_code))
    return "\n".join(out), hits, skipped


def no_rewrite_file(f: str) -> bool:
    """A data or config file (archive_no_rewrite, matched case-insensitively): archive lists its mentions, never rewrites them."""
    return matches(f, CFG["archive_no_rewrite"]) or matches(f.lower(), CFG["archive_no_rewrite"])


def path_rewrite_candidates(files: list[str], moved: dict[str, str]) -> list[str]:
    """Files whose path mentions `archive` rewrites: text files (`text_file`) that stay live: not moved, not archived,
    not retired, not an append-only log, not the generated map."""
    out = []
    for f in files:
        if moved_to(f, moved) or under(f, CFG["archive_dir"]) or append_only_log(f) or f == CFG["map"]:
            continue
        if text_file(f) is None:
            continue
        if f.endswith(".md") and (st := doc_status(f)) and st[0] in RETIRED:
            continue
        out.append(f)
    return out


def append_only_log(f: str) -> bool:
    """The append-only logs: the configured indexes (DECISIONS, RESULTS), the run index, the WORKLOG and its months."""
    runs = CFG["runs"].get("out", "docs/RUNS.md") if isinstance(CFG.get("runs"), dict) else None   # cmd_runs' default
    return f in {ix["file"] for ix in CFG["indexes"]} or f in (CFG["worklog"], runs) or under(f, CFG["worklog_dir"])


def archive_mentions(files: list[str], moved: dict[str, str], texts: dict[str, str] | None = None) -> tuple[list[tuple[str, int, str, str]], int]:
    """([(file, line, old path, new path)], n): plain or backtick mentions of moved paths (repo path or file name) left
    in live files (not moved, not archived, not retired), and the number of mentions in the append-only logs, which
    stay as written (history). Markdown links into the moved files or the archive are skipped (they are rewritten).
    `texts` gives the content of files rewritten in memory (the dry run)."""
    adir = CFG["archive_dir"].rstrip("/")
    names, count = {}, defaultdict(int)
    back = {dst: src for src, dst in moved.items()}
    for f in {back.get(f, f) for f in files} | {s for s in moved if Path(s).suffix}:   # each file once, under its old
        count[Path(f).name] += 1                                                     # path: dry run == --apply
    for src, dst in moved.items():
        names[src] = (src, dst)
        if Path(src).suffix and count[Path(src).name] <= 1:   # a file name alone counts only when no other file has it
            names.setdefault(Path(src).name, (src, dst))
    if not names:
        return [], 0
    pat = re.compile(r"(?<![\w./-])(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w/-]|\.\w)")
    out, history = [], 0
    for f in files:
        if moved_to(f, moved) or under(f, adir) or f == CFG["map"]:
            continue
        if f.endswith(".md") and (st := doc_status(f)) and st[0] in RETIRED:
            continue
        text = texts[f] if texts and f in texts else text_file(f)   # the same text-file test as the rewriter
        if text is None:
            continue
        text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
        d = Path(f).parent.as_posix()

        def drop_link(m):
            path = m.group(2).partition("#")[0]
            full = os.path.normpath(os.path.join("" if d == "." else d, path)).replace(os.sep, "/")
            return "" if moved_to(full, moved) or under(full, adir) else m.group(0)
        if f.endswith(".md"):   # real links are rewritten; links inside code stay, so they are listed
            masked, restore = mask_code(text)
            text = restore(re.sub(r"\[([^\]\n]*)\]\(([^)\s]+)\)", drop_link, masked))
        log = append_only_log(f)
        for n, ln in enumerate(text.splitlines(), 1):
            for m in pat.finditer(ln):
                if log:
                    history += 1
                    continue
                src, dst = names[m.group(1)]
                out.append((f, n, src, dst))
    return out, history


def cmd_archive(args):
    """Retire docs: list (default) or move (--apply) historical and superseded docs out of the live folders into
    archive_dir, with their same-stem companions; --dir PATH retires a whole folder, --legacy GLOB also takes files
    matching GLOB that have no Status line. --apply uses git mv, rewrites relative links and every exact path mention
    of a moved file in the live text files (--no-rewrite-paths: links only), updates the archive README and lists the
    mentions left to decide by hand (bare names, code examples, ref:path)."""
    import datetime
    apply, paths = "--apply" in args, "--no-rewrite-paths" not in args
    dirs, legacy, rest = [], [], [a for a in args if a not in ("--apply", "--no-rewrite-paths")]
    while rest:
        flag = rest.pop(0)
        if flag not in ("--dir", "--legacy") or not rest:
            sys.exit("usage: docmap.py archive [--apply] [--no-rewrite-paths] [--dir PATH]... [--legacy GLOB]...")
        (dirs if flag == "--dir" else legacy).append(rest.pop(0))
    cmd, files = self_cmd(), tracked_files()
    plan, folders = archive_plan(files, dirs, legacy)
    if not plan:
        print(f"nothing to archive: no historical or superseded docs outside {CFG['archive_dir']} and archive_keep")
        return
    pairs_all = [pair for _, pairs in plan for pair in pairs]
    moved = dict(pairs_all) | folders
    n_files = sum(len(pairs) for _, pairs in plan)
    for why, pairs in plan:
        print(f"{pairs[0][0]} -> {pairs[0][1]}  ({why[:100]})")
        for src, dst in pairs[1:]:
            print(f"    + {src} -> {dst}")
    folder = lambda f: "" if Path(f).parent.as_posix() == "." else Path(f).parent.as_posix()
    new_text, md_count, code_hits = {}, defaultdict(int), []   # rewritten content of the files that stay, before any move
    for f in files:
        if f.endswith(".md") and not moved_to(f, moved) and not under(f, CFG["archive_dir"]) \
                and not no_rewrite_file(f):   # the archive and archive_no_rewrite stay as written
            try:
                text, c = rewrite_links((ROOT / f).read_text(encoding="utf-8"), folder(f), folder(f), moved)
            except (OSError, UnicodeDecodeError):
                continue
            if c:
                new_text[f], md_count[f] = text, c
    skipped = []   # path mentions the rewriter leaves (code examples; everything under --no-rewrite-paths)
    data_left = []   # path mentions in data and config files (archive_no_rewrite): listed, never rewritten
    for f in path_rewrite_candidates(files, moved):
        keep = no_rewrite_file(f)
        text, hits, skip = rewrite_paths(f, new_text.get(f) or text_file(f), moved, record_only=not paths or keep)
        (data_left if keep else skipped).extend((f, n, old, new) for n, old, new in skip)
        if hits:
            new_text[f] = text
            if f.endswith(".md"):
                md_count[f] += len(hits)
            else:
                code_hits += [(f, n, old, new) for n, old, new in hits]
    no_rewrite = no_rewrite_file
    leftovers = lambda found: sorted(dict.fromkeys(m for m in found + skipped if not no_rewrite(m[0])), key=lambda m: (m[0], m[1]))
    mentions, history = archive_mentions(files, moved, new_text)
    by_key = {}
    for m in data_left + [m for m in mentions if no_rewrite(m[0])]:   # one entry per file, line and moved path
        by_key.setdefault((m[0], m[1], m[2]), m)
    data_left = sorted(by_key.values(), key=lambda m: (m[0], m[1]))
    mentions = leftovers(mentions)
    verb = "" if apply else "would be "
    left_label = "left to decide by hand (not rewritten: " + ("bare names, code examples, ref:path)" if paths else "--no-rewrite-paths)")
    counts = [f"rewritten in Markdown (links{' and paths' if paths else ''}): {verb}{sum(md_count.values())} in {len(md_count)} file(s)",
              f"rewritten in code and scripts: {verb}{len(code_hits)} in {len({h[0] for h in code_hits})} file(s)"
              + (" (run the tests)" if code_hits else "") + ("" if paths else " (--no-rewrite-paths)"),
              f"{left_label}: {len(mentions)} in {len({m[0] for m in mentions})} file(s)",
              f"not rewritten in data and config files (they may carry content hashes): {len(data_left)} in "
              f"{len({m[0] for m in data_left})} file(s)",
              f"{history} mention(s) in append-only logs left as history (DECISIONS, RESULTS, run index, WORKLOG)"]
    if not apply:
        print(f"{n_files} file(s) in {len(plan)} group(s) would move.")
        print("\n".join(c for c in counts if data_left or not c.startswith("not rewritten in data")))
        print(f"Run `python {cmd} archive --apply` (with the same options) to move them.")
        return
    tracked = set(git_out("ls-files").splitlines())
    for src, dst in pairs_all:
        (ROOT / dst).parent.mkdir(parents=True, exist_ok=True)
        if src in tracked:
            r = subprocess.run(["git", "mv", src, dst], capture_output=True, text=True, cwd=ROOT)
            if r.returncode != 0:
                sys.exit(f"archive: git mv {src} {dst} failed: {r.stderr.strip()} (files moved so far stay moved; see git status)")
        else:
            os.replace(ROOT / src, ROOT / dst)
    for f, text in new_text.items():
        (ROOT / f).write_text(text, encoding="utf-8")
    for src, dst in pairs_all:   # the moved docs' own relative links follow them
        if dst.endswith(".md"):
            sd, dd = Path(src).parent.as_posix(), Path(dst).parent.as_posix()
            try:
                old = (ROOT / dst).read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue   # not UTF-8: left byte for byte as it was
            new, _ = rewrite_links(old, "" if sd == "." else sd, dd, moved)
            if new != old:
                (ROOT / dst).write_text(new, encoding="utf-8")
    today = datetime.date.today().isoformat()
    files = tracked_files()
    if arch := build_archive_readme(files, {dst: (f"`{src}`", today) for src, dst in pairs_all}):
        (ROOT / arch[0]).write_text(arch[1], encoding="utf-8")
    print(f"moved {n_files} file(s); {arch[0] if arch else 'the archive README'} lists them")
    print(counts[0])
    print(counts[1])   # the same count lines as the dry run; the lists follow them
    for f, n, old, new in code_hits:
        print(f"  {f}:{n}: {old} -> {new}")
    mentions = leftovers(archive_mentions(files, moved)[0])
    print(f"{left_label}: {len(mentions)} in {len({m[0] for m in mentions})} file(s)")
    if mentions:
        print("  (point each to the new path, or drop it)")
    for f, n, src, dst in mentions:
        print(f"  {f}:{n}: {src} -> {dst}")
    if data_left:
        print(counts[3] + " (edit by hand only if no hash or run id depends on them)")
    for f, n, src, dst in data_left:
        print(f"  {f}:{n}: {src} -> {dst}")
    print(counts[4])
    print(f"next: `python {cmd} update`, then `python {cmd} check`; review `git status` and commit")


def cmd_worktrees(args):
    """List linked worktrees whose branch is merged; --remove removes the clean ones and deletes their merged branches."""
    found = merged_worktrees()
    if not found:
        print("no merged worktrees")
        return
    for path, br, base, idle in found:
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=path).stdout.strip()
        note = "  (uncommitted changes: kept)" if dirty else ""
        print(f"{path}  [{br}, merged into {base}, idle {idle:.1f} day(s)]{note}")
        if "--remove" not in args or dirty:
            continue
        rm = subprocess.run(["git", "worktree", "remove", path], capture_output=True, text=True, cwd=ROOT)
        if rm.returncode != 0:
            print(f"  not removed: {rm.stderr.strip()}")
            continue
        bd = subprocess.run(["git", "branch", "-d", br], capture_output=True, text=True, cwd=ROOT)
        print(f"  removed; branch {br} " + ("deleted" if bd.returncode == 0 else f"kept: {bd.stderr.strip()}"))
    if "--remove" in args:
        subprocess.run(["git", "worktree", "prune"], cwd=ROOT)


NUM_PREFIX = re.compile(r"^(\d+)[_.-]")
ISO_DATE_PREFIX = re.compile(r"^\d{4}-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?(?:[_.-]|$)")


def numbered_prefix(name: str) -> tuple[int, str] | None:
    """(int_value, raw_digits) for a leading numeric prefix (44_foo.py), skipping ISO dates."""
    if ISO_DATE_PREFIX.match(name):
        return None
    m = NUM_PREFIX.match(name)
    return (int(m.group(1)), m.group(1)) if m else None


def cmd_next(args):
    """Print the next free numeric prefix in DIR, keeping zero-padding and scanning local branches and worktrees."""
    d = (args[0] if args else ".").rstrip("/") or "."
    names: set[str] = set()
    target = ROOT / d
    if target.is_dir():
        names.update(p.name for p in target.iterdir() if p.is_file() and not p.name.startswith("."))
    for br in git_out("for-each-ref", "--format=%(refname:short)", "refs/heads/").splitlines():
        if not br.strip():
            continue
        tree_args = ["ls-tree", "--name-only", br.strip()] + ([] if d == "." else ["--", f"{d}/"])
        for p in git_out(*tree_args).splitlines():
            names.add(Path(p).name)
    for ln in git_out("worktree", "list", "--porcelain").splitlines():
        if ln.startswith("worktree "):
            wt_dir = Path(ln[9:].strip()) / d
            if wt_dir.is_dir():
                names.update(p.name for p in wt_dir.iterdir() if p.is_file() and not p.name.startswith("."))
    nums, padded_widths = [], []
    for name in names:
        if parsed := numbered_prefix(name):
            nums.append(parsed[0])
            if parsed[1].startswith("0") and len(parsed[1]) > 1:
                padded_widths.append(len(parsed[1]))
    nxt = max(nums) + 1 if nums else 1
    width = max(padded_widths) if padded_widths else 0
    print(f"{nxt:0{width}d}" if width else str(nxt))


# ---------------------------------------------------------------- navigation: field, tests-for, why
def parse_flags(args: list[str], usage: str, valued: tuple = (), bools: tuple = ()):
    """(positional words, {flag: value or True}); anything else that starts with -- exits with the usage line."""
    pos, opts, i = [], {}, 0
    while i < len(args):
        a = args[i]
        if a in valued:
            i += 1
            if i >= len(args):
                sys.exit(usage)
            opts[a] = args[i]
        elif a in bools:
            opts[a] = True
        elif a.startswith("--"):
            sys.exit(usage)
        else:
            pos.append(a)
        i += 1
    return pos, opts


def limit_opt(opts: dict, default: int, usage: str) -> int:
    try:
        n = int(opts.get("--limit", default))
    except ValueError:
        sys.exit(usage)
    if n < 1:
        sys.exit(usage)
    return n


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def is_test_file(path: str) -> bool:
    p = Path(path)
    return p.name != "conftest.py" and (p.name.startswith("test_") or p.stem.endswith("_test") or any(x in ("tests", "test") for x in p.parts[:-1]))


def cmd_tests_for(args):
    """The test files that import PATH, directly or through other modules: what to run after editing it."""
    usage = "usage: docmap.py tests-for PATH..."
    if not args or any(a.startswith("--") for a in args):
        sys.exit(usage)
    mods = analyse(tracked_files())
    imp = importers(mods)
    starts = []
    for a in args:
        m = find_module(a, mods)
        if not m:
            sys.exit(f"{a}: not a Python module in the repository")
        starts.append(m.name)
    parent = {n: None for n in starts}   # breadth first, so the shortest import chain wins
    queue = list(starts)
    for cur in queue:
        for src in sorted(imp.get(cur, ())):
            if src not in parent:
                parent[src] = cur
                queue.append(src)
    hits = []
    for n in parent:
        if not is_test_file(mods[n].path):
            continue
        via, c = [], parent[n]
        while c is not None and parent[c] is not None:
            via.append(mods[c].path)
            c = parent[c]
        hits.append((len(via), mods[n].path, via))
    hits.sort()
    print(f"tests for {', '.join(mods[n].path for n in starts)}: {plural(len(hits), 'test file')}")
    for _hops, path, via in hits[:20]:
        print(f"  {path}" + (f"  (via {' -> '.join(via)})" if via else ""))
    if len(hits) > 20:
        print(f"  ... +{len(hits) - 20} more")
    if not hits:
        print("  none imports it, directly or through other modules (tests that reach it by path, subprocess or config are not seen)")


def field_chain(n) -> list:
    """The keys leading to an expression, root name left out: obj.a["b"].get("c") -> ["a", "b", "c"]; None marks a key that is not a literal."""
    if isinstance(n, ast.Attribute):
        return field_chain(n.value) + [n.attr]
    if isinstance(n, ast.Subscript):
        k = n.slice
        return field_chain(n.value) + [str(k.value) if isinstance(k, ast.Constant) and isinstance(k.value, (str, int)) else None]
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("get", "setdefault", "pop") \
            and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
        return field_chain(n.func.value) + [n.args[0].value]
    return []


def field_sites(m: Module, parts: list[str]):
    """Yield (kind, line, owner label, source line) for reads and writes of the attribute or key path `parts` in one module.
    kind: write (store/del, class-body definition, dict literal key, setdefault/pop/setattr), read (load, .get, `in`, getattr/hasattr)
    or call (obj.name(...): a method, not a field)."""
    k = len(parts)
    lines = (ROOT / m.path).read_text(encoding="utf-8", errors="replace").splitlines()

    def hit(chain):
        return len(chain) >= k and None not in chain[-k:] and chain[-k:] == parts

    def site(kind, node, qual, in_class):
        label = "module level" if not qual else (f"class {qual}" if in_class else f"in {qual}")
        return kind, node.lineno, label, (lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "")[:100]

    callee, prefix, out = set(), {}, []
    stack = [(m.tree, "", False)]
    while stack:
        n, qual, in_class = stack.pop()
        t = type(n)
        child_qual, child_class = qual, False
        if t in DEFS:
            child_qual, child_class = f"{qual}.{n.name}" if qual else n.name, t is ast.ClassDef
        elif in_class and t in (ast.AnnAssign, ast.Assign):
            for tg in [n.target] if t is ast.AnnAssign else n.targets:
                if isinstance(tg, ast.Name) and hit([tg.id]):
                    out.append(site("write", n, qual, True))
        if t is ast.Call:
            callee.add(id(n.func))
            f = n.func
            if isinstance(f, ast.Attribute) and f.attr in ("get", "setdefault", "pop") and hit(field_chain(n)):
                out.append(site("read" if f.attr == "get" else "write", n, qual, in_class))
            elif isinstance(f, ast.Name) and f.id in ("getattr", "hasattr", "setattr") and len(n.args) >= 2 \
                    and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str) \
                    and hit(field_chain(n.args[0]) + [n.args[1].value]):
                out.append(site("write" if f.id == "setattr" else "read", n, qual, in_class))
        elif t in (ast.Attribute, ast.Subscript):
            if hit(field_chain(n)):
                if id(n) in callee:
                    out.append(site("call", n, qual, in_class))
                else:
                    out.append(site("write" if isinstance(n.ctx, (ast.Store, ast.Del)) else "read", n, qual, in_class))
        elif t is ast.Compare and isinstance(n.left, ast.Constant) and isinstance(n.left.value, str) \
                and isinstance(n.ops[0], (ast.In, ast.NotIn)) and hit(field_chain(n.comparators[0]) + [n.left.value]):
            out.append(site("read", n, qual, in_class))
        elif t is ast.Dict:
            base = prefix.get(id(n), [])
            for key, val in zip(n.keys, n.values):
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    if hit(base + [key.value]):
                        out.append(site("write", key, qual, in_class))
                    if isinstance(val, ast.Dict):
                        prefix[id(val)] = base + [key.value]
        for c in ast.iter_child_nodes(n):
            stack.append((c, child_qual, child_class))
    return out


def config_hits(files: list[str], parts: list[str], scope: str):
    """(file, dotted path, value) for keys in tracked JSON/TOML files whose path ends with `parts`."""
    import json
    k, found = len(parts), []

    def walk(v, path, f):
        if isinstance(v, dict):
            for key, val in v.items():
                if [*path, str(key)][-k:] == parts:
                    found.append((f, ".".join([*path, str(key)]), json.dumps(val, default=str)[:40]))
                walk(val, [*path, str(key)], f)
        elif isinstance(v, list):
            for item in v[:200]:
                walk(item, path, f)

    for f in files:
        if f.endswith((".json", ".toml")) and (not scope or under(f, scope)) and (ROOT / f).stat().st_size < 300_000:
            data, err = load_structured(f)
            if err is None:
                walk(data, [], f)
    return found


def cmd_field(args):
    """Every read and write of an attribute or dict key NAME (a.b: a dotted path) in the Python code, split into WRITES and READS."""
    usage = "usage: docmap.py field NAME [PATH] [--writes | --reads] [--limit N]  (alias: key; NAME may be dotted: training.lr)"
    pos, opts = parse_flags(args, usage, valued=("--limit",), bools=("--writes", "--reads"))
    if not pos or len(pos) > 2:
        sys.exit(usage)
    parts = [x for x in pos[0].split(".") if x]
    if not parts:
        sys.exit(usage)
    scope = (pos[1] if len(pos) > 1 else "").removeprefix("./").rstrip("/")
    want_w, want_r = opts.get("--writes", False), opts.get("--reads", False)
    both = not (want_w or want_r) or (want_w and want_r)
    files = tracked_files()
    sites = {"write": [], "read": [], "call": []}
    for m in scope_mods(analyse(files), scope).values():
        if m.tree is not None:
            for kind, line, label, text in field_sites(m, parts):
                sites[kind].append((m.path, line, label, text))
    cfgs = config_hits(files, parts, scope) if both else []
    caps = {"write": limit_opt(opts, 30 if both else 100, usage), "read": limit_opt(opts, 50 if both else 100, usage),
            "config": limit_opt(opts, 10, usage)}
    for v in sites.values():
        v[:] = sorted(set(v))
    nw, nr, nc = len(sites["write"]), len(sites["read"]), len(sites["call"])
    head = f"field {pos[0]!r}: {plural(nw, 'write')}, {plural(nr, 'read')}"
    if nc:
        head += f" (+{plural(nc, 'method call')}; see `python {self_cmd()} calls`)"
    print(head + (f", {len(cfgs)} config {'entry' if len(cfgs) == 1 else 'entries'}" if cfgs else ""))

    def bucket(title, rows, cap, fmt):
        print(f"{title}:")
        for r in rows[:cap]:
            print(fmt(r))
        if len(rows) > cap:
            print(f"  ... +{len(rows) - cap} more (narrow with PATH, --writes or --reads, or raise --limit)")

    if sites["write"] and (want_w or both):
        bucket("WRITES", sites["write"], caps["write"], lambda r: f"  {r[0]}:{r[1]}  {r[2]}  {r[3]}")
    if sites["read"] and (want_r or both):
        bucket("READS", sites["read"], caps["read"], lambda r: f"  {r[0]}:{r[1]}  {r[2]}  {r[3]}")
    if cfgs:
        grouped = defaultdict(list)   # an array of rows repeats one key path many times: one line with a count
        for f, path, value in sorted(cfgs):
            grouped[(f, path)].append(value)

        def cfg_line(r):
            (f, path), values = r
            distinct = list(dict.fromkeys(values))
            shown = ", ".join(distinct[:3]) + (f", ... ({len(distinct)} distinct)" if len(distinct) > 3 else "")
            return f"  {f}  {path} = {shown}" + (f"  x{len(values)}" if len(values) > 1 else "")

        bucket("CONFIGS", list(grouped.items()), caps["config"], cfg_line)


def ledger_entries() -> list[tuple[str, str, int, str, str, str | None]]:
    """(label, file, line, title, text, superseded by) for every entry of the configured indexes; results are labelled R<n>."""
    gone = superseded_ids()
    out = []
    for ix in CFG["indexes"]:
        if not (ROOT / ix["file"]).exists():
            continue
        pat = re.compile(ix["pattern"])
        for ln, head, body in doc_entries(ix["file"]):
            m = pat.match(body.splitlines()[0])
            if not m:
                continue
            title = re.sub(r"\s*\([^()]*\)\s*$", "", (m.group(2) if m.lastindex and m.lastindex >= 2 else head).strip())
            label = f"R{m.group(1)}" if "ids" not in ix and "RESULTS" in ix["file"] else m.group(1)
            out.append((label, ix["file"], ln, title, body, gone.get(m.group(1))))
    return out


def cmd_why(args):
    """Why a symbol, file or line range exists: the commits that touched exactly those lines (git log -L), the decisions and
    results those commits cite, and ledger entries that mention it without being cited."""
    usage = "usage: docmap.py why TARGET [--limit N]  (TARGET: a function, Class.method, path.py:name, a file, or path:START-END)"
    pos, opts = parse_flags(args, usage, valued=("--limit",))
    if len(pos) != 1:
        sys.exit(usage)
    limit, target = limit_opt(opts, 8, usage), pos[0].removeprefix("./")
    path, span, label, symbol = None, None, None, None
    if (m := re.fullmatch(r"(.+?):(\d+)(?:-(\d+))?", target)) and (ROOT / m.group(1)).is_file():
        path, a = m.group(1), int(m.group(2))
        span = (a, max(a, int(m.group(3) or a)))
        label = f"{path}:{span[0]}-{span[1]}"
    elif (ROOT / target).is_file():
        path, label = target, f"{target}  (whole file)"
    else:
        g = Graph(analyse(tracked_files()))
        found = find_defs(g, target)
        if not found:
            sys.exit(f"why: {target!r} is not a file, a PATH:START-END range or a Python definition in the repository")
        if len(found) > 1:
            print(f"{len(found)} definitions match {target!r}; qualify it (module.name, Class.method or path.py:name):")
            for d in found[:10]:
                print(f"  {d.key}  {g.mods[d.mod].path}:{d.line}")
            return
        d = found[0]
        path, span, symbol = g.mods[d.mod].path, (d.line, d.end), d.qual.split(".")[-1]
        label = f"{path}:{d.line}-{d.end}  {d.sig}"
    print(label)
    fmt = "--date=short", "--format=%h%x1f%ad%x1f%s%x1f%b%x1e"
    r = git_run("log", "-s", "--no-merges", "-n", str(limit + 1), *fmt, "-L", f"{span[0]},{span[1]}:{path}") if span else None
    if r is None or r.returncode != 0 or not r.stdout.strip():  # a file, an untracked or unreadable span: the file's own history
        r = git_run("log", "-s", "--no-merges", "-n", str(limit + 1), *fmt, "--", path)
    commits = [c.strip("\n").split("\x1f") for c in (r.stdout.split("\x1e") if r is not None and r.returncode == 0 else []) if c.strip()]
    ledger = ledger_entries()
    by_label = {e[0]: e for e in ledger}
    cited = set()
    what = "this span" if span else "this file"
    if commits:
        print(f"Commits touching {what} ({min(len(commits), limit)} shown" + ("; more in git log" if len(commits) > limit else "") + "):")
    else:
        print("No commits found for it (untracked or new?).")
    for short, date, subject, *rest in commits[:limit]:
        print(f"  {date}  {short}  {subject[:100]}")
        for ident in dict.fromkeys(re.findall(r"\b[A-Z]{1,4}-?\d+[a-z]?\b", subject + "\n" + (rest[0] if rest else ""))):
            if ident in by_label:
                cited.add(ident)
                e = by_label[ident]
                print(f"{'':25}{ident}: {e[3][:90]}" + (f" (superseded by {e[5]})" if e[5] else ""))
    needles = [re.compile(re.escape(path))]
    if symbol and len(symbol) >= 5:   # a short name ("run", "step") would match every decision that uses the word
        needles.append(re.compile(rf"(?<![\w.]){re.escape(symbol)}(?!\w)"))
    more = [e for e in ledger if e[0] not in cited and any(n.search(e[4]) for n in needles)][-5:]
    if more:
        print(f"Ledgers mentioning {symbol + ' / ' if symbol else ''}{path} (not cited in commits):")
        for lab, f, ln, title, _t, by in more:
            print(f"  {lab}" + (f" (superseded by {by})" if by else "") + f": {title[:90]}  [{f}:{ln}]")
    sh_ = git_run("rev-parse", "--is-shallow-repository")
    if sh_ is not None and sh_.stdout.strip() == "true":
        print("(shallow clone: history is incomplete; `git fetch --unshallow` for all of it)")


PACK_STOP = {"the", "and", "for", "how", "does", "what", "where", "why", "with", "from", "into", "this", "that", "is", "are", "of", "to", "in", "on", "a"}


def stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3 and not (suf == "s" and w.endswith("ss")):
            w = w[: -len(suf)]
            break
    return w[:-1] if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeioulsz" else w   # clipp -> clip


def words_of(text: str) -> list[str]:
    """Lower-case word stems of prose or code identifiers: `ClipGrad`, `clip_grad` and "clipping grads" share clip and grad."""
    return [stem(w) for w in re.findall(r"[a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text).lower()) if len(w) >= 2]


def term_score(text: str, terms: list[str]) -> tuple[int, int]:
    """(distinct query terms found, total occurrences) in the text."""
    seen = defaultdict(int)
    for w in words_of(text):
        seen[w] += 1
    hit = [t for t in terms if seen[t]]
    return len(hit), sum(seen[t] for t in hit)


def fill(lines: list[str], allowance: int) -> tuple[list[str], int]:
    """The longest prefix of lines within `allowance` tokens (room kept for a "+K more" line) and the unused tokens."""
    out, used = [], 0
    for i, ln in enumerate(lines):
        cost = tokens(ln) + 1
        if used + cost > allowance - (6 if i < len(lines) - 1 else 0):
            out.append(f"  ... +{len(lines) - i} more")
            return out, max(0, allowance - used - 6)
        out.append(ln)
        used += cost
    return out, allowance - used


def cmd_pack(args):
    """One budgeted orientation brief for a topic: the files, signatures, field flow, live decisions/results/facts, tests and recent
    commits that match the query words (identifiers split, word stems compared), composed from the other views; never over budget."""
    usage = "usage: docmap.py pack QUERY... [--files PATH...] [--budget TOKENS]"
    words, seeds, mode, budget, i = [], [], "q", 4000, 0
    while i < len(args):
        a = args[i]
        if a == "--budget":
            i += 1
            try:
                budget = int(args[i])
            except (IndexError, ValueError):
                sys.exit(usage)
            if budget < 1:
                sys.exit(usage)
        elif a == "--files":
            mode = "f"
        elif a.startswith("--"):
            sys.exit(usage)
        else:
            (seeds if mode == "f" else words).append(a.removeprefix("./").rstrip("/") if mode == "f" else a)
        i += 1
    if not words and not seeds:
        sys.exit(usage)
    terms = [t for t in dict.fromkeys(w for q in words for w in words_of(q)) if t not in PACK_STOP]
    files = tracked_files()
    mods = analyse(files)
    g = Graph(mods)
    by_mod = defaultdict(list)
    for d in g.defs.values():
        by_mod[d.mod].append(d)
    path_mod = {m.path: m for m in mods.values()}
    cards = CFG["workflows_dir"]
    cands = [f for f in files if Path(f).suffix in CODE_EXT or (f.endswith(".md") and under(f, cards))]
    ranked = []
    for f in cands:
        m = path_mod.get(f)
        text = f"{f} {file_summary(f, path_mod)} " + (" ".join(d.sig for d in by_mod[m.name]) if m else "")
        ranked.append((*term_score(text, terms), f))
    if seeds:
        chosen_all = sorted(((f, ) for f in files if any(under(f, s_) for s_ in seeds) and Path(f).suffix in CODE_EXT | {".md"}))
        score_of = {r[2]: r[:2] for r in ranked}
        picked = sorted((f for (f,) in chosen_all), key=lambda f: (is_test_file(f), -score_of.get(f, (0, 0))[0], -score_of.get(f, (0, 0))[1], f))
        matched_files = len(picked)
    else:
        hits = sorted((r for r in ranked if r[0]), key=lambda r: (is_test_file(r[2]), -r[0], -r[1], r[2]))   # tests have their own section
        picked, matched_files = [r[2] for r in hits], len(hits)
    cap = 12 if seeds else 6
    chosen = picked[:cap]
    sel_mods = [path_mod[f] for f in chosen if f in path_mod]
    imp = importers(mods)
    cmd = self_cmd()

    ledger = ledger_entries()
    items = []   # (distinct, tf, live, text)
    for lab, f, ln, title, body, by in ledger:
        d, tf = term_score(f"{title} {title} {body}", terms)
        if not d and seeds and any(sd in body for sd in seeds):
            d, tf = 1, 1
        if d:
            best = max((x for x in body.splitlines()[1:] if x.strip()), key=lambda x: term_score(x, terms)[0], default="").strip()
            badge = f" [SUPERSEDED by {by}]" if by else ""
            items.append((d, tf, 0 if by else 1, f"  {lab}{badge}: {title[:80]}  [{f}:{ln}]" + (f"\n      {best[:110]}" if best else "")))
    ledger_files = {e[1] for e in ledger}
    skip = {CFG["worklog"], CFG["map"], CFG["status"], CFG["facts_out"], *ledger_files}
    for f in files:
        if f.endswith(".md") and f not in skip and not under(f, CFG["worklog_dir"]) and (f.startswith("docs/") or "/" not in f):
            tier, _label = find_tier(f)
            if tier:
                continue
            for ln, head, body in doc_entries(f):
                d, tf = term_score(f"{head} {head} {body}", terms)
                if d:
                    items.append((d, tf, 1, f"  {f}:{ln}  {head[:90]}"))
    facts = []
    if (ROOT / CFG["facts_out"]).exists():
        for row in (ROOT / CFG["facts_out"]).read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in row.strip("|").split("|")]
            if row.startswith("|") and len(cells) >= 3 and term_score(" ".join(cells), terms)[0]:
                facts.append(f"  fact {cells[0]} = {cells[1][:60]}  [{cells[2][:60]}]")
    items.sort(key=lambda x: (-x[0], -x[1], -x[2], x[3]))
    n_dec = sum(1 for it in items if it[3].lstrip().split(":")[0].split(" ")[0] in {e[0] for e in ledger})

    sections = []
    flines = []
    for f in chosen:
        m = path_mod.get(f)
        n = len(imp.get(m.name, ())) if m else 0
        summary = file_summary(f, path_mod)
        flines.append(f"  {f}" + (f"  {summary[:80]}" if summary else "") + (f"  [imported by {n}]" if n else ""))
    dirs = list(dict.fromkeys(str(Path(f).parent) for f in chosen if str(Path(f).parent) != "."))
    for d_ in dirs[:3]:
        if desc := readme_description(d_):
            flines.append(f"  {d_}/  {desc[:100]}")
    if len(picked) > len(chosen):
        flines.append(f"  (top {len(chosen)} of {len(picked)} files; narrow with --files PATH)")
    sections.append(("Files", 0.12, flines))

    refs = defaultdict(int)
    for owner, _mod, target, _line, _call in g.refs:
        if owner != target and not owner.startswith(target + "."):
            refs[target] += 1
    syms = []
    for m in sel_mods:
        for d in by_mod[m.name]:
            if d.kind == "method" and (d.qual.count(".") != 1 or (d.qual.split(".")[-1].startswith("_") and not refs[d.key])):
                continue
            if d.kind == "def" and "." in d.qual:
                continue
            syms.append((is_test_file(m.path), -term_score(f"{d.qual} {d.sig}", terms)[0], -refs[d.key], m.path, d))
    syms.sort(key=lambda x: (x[0], x[1], x[2], x[3], x[4].line))
    slines, last = [], None
    for _t, _s, _r, path, d in syms:
        if path != last:
            slines.append(f"  {path}")
            last = path
        slines.append(f"    {d.line:>5}  {d.sig}")
    sections.append(("Signatures (read the lines before editing)", 0.33, slines))

    flds = []
    for w in dict.fromkeys(words):
        parts = [x for x in w.split(".") if x]
        if not parts or not re.fullmatch(r"[\w.]+", w):
            continue
        found = {"write": [], "read": []}
        for m in sel_mods:
            for kind, line, label, text in field_sites(m, parts):
                if kind in found:
                    found[kind].append(f"    {kind[0].upper()} {m.path}:{line}  {label}  {text[:70]}")
        if found["write"] or found["read"]:
            flds.append(f"  {w}: {plural(len(found['write']), 'write')}, {plural(len(found['read']), 'read')}")
            flds += found["write"][:2] + found["read"][:2]
    sections.append(("Fields (attribute / key flow in these files)", 0.15, flds))

    sections.append(("Decisions, results, docs, facts (live first)", 0.30, [it[3] for it in items] + facts))

    tl = []
    tests, seen_t = [], set()
    queue = [m.name for m in sel_mods]
    parent = {n: None for n in queue}
    for cur in queue:
        for src in sorted(imp.get(cur, ())):
            if src not in parent:
                parent[src] = cur
                queue.append(src)
    tests = sorted(mods[n].path for n in parent if is_test_file(mods[n].path))
    if tests:
        tl.append("  tests: " + ", ".join(tests[:8]) + (f" (+{len(tests) - 8})" if len(tests) > 8 else ""))
    if chosen:
        r = git_run("log", "-n", "3", "--date=short", "--format=%ad %h %s", "--", *chosen)
        if r is not None and r.returncode == 0 and r.stdout.strip():
            tl.append("  Recent commits:")
            tl += [f"    {ln[:110]}" for ln in r.stdout.splitlines()]
    if sel_mods or items:
        drill = "get D<n> | calls NAME | why NAME | field NAME | tests-for PATH"
        tl.append(f"  drill down: python {cmd} {drill}")
    sections.append(("Tests and recent changes", 0.10, tl))

    head = [f"# pack: {' '.join(words) or ' '.join(seeds)}  (derived orientation pack; read the target lines before editing)"]
    if not (chosen or items or facts):
        print("\n".join(head + ["nothing matched: try other words (identifiers are split on _ and case), or --files PATH"]))
        return
    head.append(f"matched {plural(matched_files, 'file')}, {plural(n_dec, 'decision/result')}, {plural(len(facts), 'fact')}; sections list what fits, the rest is counted")
    out = list(head)
    left = budget - tokens("\n".join(head)) - 1
    total, carry = max(left, 0), 0
    for title, share, lines in sections:
        if not lines:
            continue
        got, carry = fill(lines, int(total * share) + carry)
        out += [f"## {title}"] + got
    text = "\n".join(out)
    while tokens(text) > budget and len(out) > 1:   # the hard guarantee: drop whole lines from the end first
        out.pop()
        text = "\n".join(out)
    print(text[: budget * 4])


COMMANDS = {"pack": cmd_pack, "field": cmd_field, "why": cmd_why, "key": cmd_field, "tests-for": cmd_tests_for, "update": cmd_update, "check": cmd_check, "where": cmd_where, "show": cmd_show, "uses": cmd_uses, "rotate": cmd_rotate, "runs": cmd_runs,
            "calls": cmd_calls, "deps": cmd_deps, "map": cmd_map,
            "get": cmd_get, "find": cmd_find, "depends": cmd_depends, "stats": cmd_stats, "worklog": cmd_worklog,
            "local": cmd_local, "docs": cmd_docs, "ids": cmd_ids, "worktrees": cmd_worktrees, "archive": cmd_archive,
            "next": cmd_next, "merge-fix": cmd_merge_fix, "merge-driver": cmd_merge_driver}

if __name__ == "__main__":
    import gc
    gc.disable()  # a short run that keeps every parsed tree: the cyclic collector only costs time (about 2x on parsing)
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS or (sys.argv[1] in {"where", "show", "uses", "calls", "get", "find", "worklog", "field", "key", "tests-for", "why", "pack"} and len(sys.argv) < 3):
        sys.exit(__doc__.replace("python tools/docmap.py", f"python {self_cmd()}"))
    COMMANDS[sys.argv[1]](sys.argv[2:])
