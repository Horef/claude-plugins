"""Scripted evals for project-foundations: docmap.py on a throwaway fixture project (exit 1 on any failure).

Checks the behaviour the skill promises: `update` writes the map and README tables, `check` is green on a
well-formed project and fails on a TODO README stub, a missing file header and a forbidden import, `where`
finds definitions and importers, and the code graph (`calls`, `deps`, `map`) resolves calls, flags import cycles and
keeps the map within its token budget. Run: python evals/run.py (from the skill folder or anywhere).

It is also a conformance suite for ports of docmap (references/port-spec.md):
  python evals/run.py [--cmd "node docmap.mjs"] [--tier core,lifecycle,git,python-graph,python-impl]
                      [--since 5.10] [--only PATTERN] [--list]
--cmd: the command that runs the implementation (default: this docmap.py with the current Python; a port is
started in the fixture project's root, so give an absolute path); python-impl cases are skipped with it.
--tier: only these tiers; --since X: only cases added in release X or later; --only: cases whose name matches
the regular expression (case-insensitive); --list: print the selected cases and exit. Exit 0 = all selected
cases pass, 1 = a check failed, 2 = usage error or no case selected.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
DOCMAP = SKILL_DIR / "scripts" / "docmap.py"
CMD: list[str] = [sys.executable, str(DOCMAP)]   # --cmd replaces this
TIERS = ("core", "lifecycle", "git", "python-graph", "python-impl")
FILES = {
    "pyproject.toml": '[project]\nname = "demo"\nversion = "0.1.0"\n\n[[tool.docmap.forbid]]\nsource = "demo.core"\nimports = ["json"]\nreason = "core stays pure"\n',
    "AGENTS.md": "# Demo - agent instructions\n\nA demo project.\n",
    "docs/STATUS.md": "# Status\nUpdated 2026-10-30.\n",
    "docs/WORKLOG.md": "# Work log\n\n## 2026-10-30 - start\nChanged: start.\n",
    "docs/DECISIONS.md": "# Decision log\nDecisions.\n\n## D1. Use stdlib (2026-10-30; status: accepted)\n- **Decision:** stdlib only.\n\n## D2. Pure core (2026-10-30; status: accepted)\n- **Decision:** no json in core.\n",
    "demo/README.md": "# demo/\n\nThe demo package: one pure core and one adapter.\n",
    "demo/__init__.py": '"""Demo package."""\n',
    "demo/core.py": '"""Pure arithmetic core."""\n\n\ndef add(a: int, b: int) -> int:\n    return a + b\n',
    "demo/adapter.py": '"""Adapter that formats results as JSON."""\nimport json\n\nfrom demo.core import add\n\n\ndef dump(a, b):\n    return json.dumps(add(a, b))\n',
}
GRAPH = {  # a small package for the code-graph commands
    "g/__init__.py": '"""G package."""\nfrom .core import helper\n',
    "g/core.py": ('"""Core."""\n\n\ndef helper(x):\n    return x\n\n\nclass Engine:\n    def run(self):\n'
                  '        self.step()\n        return helper(1)\n\n    def step(self):\n        return 0\n'),
    "g/util.py": '"""Util."""\n\n\ndef fmt(v):\n    return str(v)\n',
    "g/app.py": ('"""App."""\nimport json\n\nimport g.util as u\nfrom g import helper\nfrom g.core import Engine\n\n\n'
                 'def main(thing):\n    e = Engine()\n    e.run()\n    thing.step()\n    u.fmt(helper(2))\n'
                 '    return json.dumps(1)\n\n\ndef outer():\n    def inner():\n        return 1\n    return inner()\n'),
    "g/cyc_a.py": '"""Cycle A."""\nfrom g import cyc_b\nfrom g.core import helper\n\n\ndef a():\n    return helper(cyc_b.b())\n',
    "g/cyc_b.py": '"""Cycle B."""\nfrom g import cyc_a\nfrom g.core import helper\n\n\ndef b():\n    return helper(cyc_a)\n',
    "web/app.js": "// Web.\nfunction jsOnly() { return 1; }\n",
}


def install_docmap(dest: Path) -> None:
    """Copy docmap into a project folder the way the skill installs it: docmap.py and, when the skill has one, the docmap/ package (never __pycache__)."""
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DOCMAP, dest / "docmap.py")
    pkg = DOCMAP.with_name("docmap")
    if pkg.is_dir():
        shutil.copytree(pkg, dest / "docmap", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))


def rules_text() -> str:
    """The rules a project gets: templates/agents.md (always loaded) and, when it exists, templates/maintenance.md (read on demand)."""
    return "\n".join((SKILL_DIR / "templates" / n).read_text(encoding="utf-8") for n in ("agents.md", "maintenance.md")
                     if (SKILL_DIR / "templates" / n).exists())


def rules_section(name: str) -> str:
    """Every `## <name>` section of those templates, one after the other: a rule may stand in either file."""
    return "\n".join(part.split("\n", 1)[-1] for part in re.split(r"(?m)^## ", rules_text()) if part.startswith(name))


def sh(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(list(args), cwd=cwd, capture_output=True, text=True)


def docmap(cwd: Path, *args: str, input: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([*CMD, *args], cwd=cwd, capture_output=True, text=True, input=input)


FAILURES: list[str] = []
SKIPPED: list[str] = []   # checks not run for a missing tool, by reason: the summary names them (O94)
CASES: list[tuple[str, str, str, object]] = []   # (tier, since, name, function), in run order


def case(tier: str, since: str):
    """Register an eval case. tier: core | lifecycle | git | python-graph | python-impl; since: the release that added the behaviour."""
    def register(fn):
        CASES.append((tier, since, fn.__name__, fn))
        return fn
    return register


def expect(cond: bool, what: str, proc: subprocess.CompletedProcess | None = None):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILURES.append(what)
        if proc is not None:
            print((proc.stdout + proc.stderr)[-1500:])


def skip(reason: str) -> None:
    """A check that cannot run on this machine: said where it happens and again in the summary line."""
    print(f"    ({reason}: skipped)")
    SKIPPED.append(reason)


today = datetime.date.today()
stamp = today.strftime("%Y-%m")


def fixture(root: Path, extra: dict[str, str], commit: bool = True, env: dict | None = None):
    for rel, text in {**FILES, **extra}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    for a in (("init", "-q"), ("symbolic-ref", "HEAD", "refs/heads/main"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
        sh(root, "git", *a)
    if commit:
        sh(root, "git", "add", "-A")
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=root, capture_output=True, env={**os.environ, **(env or {})})


@case("core", "5.1.0")
def basic_commands():
    """basic commands"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for a in (("init", "-q"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        p = docmap(root, "update")
        expect(p.returncode == 0 and (root / "docs/MAP.md").exists(), "update writes docs/MAP.md", p)
        expect("docmap:begin" in (root / "demo/README.md").read_text(), "update adds the generated table to demo/README.md")
        expect("| D1 |" in (root / "docs/DECISIONS.md").read_text().split("## D1.")[0], "update puts the DECISIONS index above the first entry")
        p = docmap(root, "check")
        expect(p.returncode == 0, "check is green on a well-formed project", p)
        p = docmap(root, "where", "add")
        expect("demo/core.py" in p.stdout and "demo/adapter.py" in p.stdout, "where finds the definition and its user", p)

        p = docmap(root, "get", "D2")
        expect("## D2. Pure core" in p.stdout and "## D1." not in p.stdout, "get D2 prints only that decision", p)
        p = docmap(root, "find", "json", "core")
        expect("docs/DECISIONS.md" in p.stdout and "D2. Pure core" in p.stdout, "find locates the entry by its words", p)
        p = docmap(root, "stats")
        expect(p.returncode == 0 and "AGENTS.md" in p.stdout and "DECISIONS.md" in p.stdout, "stats reports what agents read", p)

        (root / "demo/core.py").write_text('import json\n\n\ndef add(a, b):\n    return a + b\n', encoding="utf-8")
        p = docmap(root, "check")
        expect(p.returncode == 1 and "docstring" in p.stdout + p.stderr, "check fails on a missing file header", p)
        expect("json" in p.stdout + p.stderr, "check fails on a forbidden import", p)

        (root / "demo/core.py").write_text(FILES["demo/core.py"], encoding="utf-8")
        (root / "tools").mkdir()
        (root / "tools/run.py").write_text('"""Runner."""\n', encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 1 and "TODO(docmap)" in p.stdout + p.stderr, "check fails until a new folder's README stub is written", p)


@case("core", "5.2.0")
def a_large_project_the_map_lists_folders():
    """a large project: the map lists folders, and budgets warn"""
    with tempfile.TemporaryDirectory() as tmp:  # a large project: the map lists folders, and budgets warn
        root = Path(tmp)
        for i in range(160):
            (root / f"pkg{i % 4}").mkdir(exist_ok=True)
            (root / f"pkg{i % 4}" / f"m{i}.py").write_text(f'"""Module {i}."""\n', encoding="utf-8")
        for d in range(4):
            (root / f"pkg{d}" / "README.md").write_text(f"# pkg{d}/\n\nPackage {d}.\n", encoding="utf-8")
        (root / "AGENTS.md").write_text("# Big\n\n" + "word " * 40000, encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        m = (root / "docs/MAP.md").read_text()
        listed = len(re.findall(r"\bm\d+\.py\b", m))
        expect(listed <= 150, f"MAP lists at most map_files_max files above it ({listed} listed)")
        p = docmap(root, "check")
        expect("AGENTS.md: about" in p.stdout and "read_max_tokens" in p.stdout, "check warns when a file read whole is over budget", p)


@case("core", "5.7.0")
def o12_a_total_budget_for_the_files():
    """O12: a total budget for the files read whole, apart from the per-file one"""
    with tempfile.TemporaryDirectory() as tmp:  # O12: a total budget for the files read whole, apart from the per-file one
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "AGENTS.md").write_text("# Demo\n\n" + "word " * 5600, encoding="utf-8")       # about 7000 tokens each: under 8000
        (root / "docs/STATUS.md").write_text("# Status\nUpdated 2026-10-30.\n\n" + "word " * 5600, encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        p = docmap(root, "check")
        expect("read_total_max_tokens" in p.stdout and "read_max_tokens" not in p.stdout.replace("read_total_max_tokens", ""),
               "check warns when the files read whole together exceed read_total_max_tokens though each is under read_max_tokens", p)
        p = docmap(root, "stats")
        expect("per file" in p.stdout and "read_total_max_tokens" in p.stdout and "<- over the total budget" in p.stdout
               and "<- over the per-file budget" not in p.stdout, "stats names the per-file and the total limit and marks the total", p)
        (root / "docmap.toml").write_text("read_total_max_tokens = 20000\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("read_total_max_tokens" not in p.stdout, "read_total_max_tokens can be raised in the configuration", p)


@case("core", "5.7.0")
def o12_rotate_keep_n_moves_older_entries():
    """O12: `rotate --keep N` moves older entries regardless of month"""
    with tempfile.TemporaryDirectory() as tmp:  # O12: `rotate --keep N` moves older entries regardless of month
        import datetime
        today = datetime.date.today()
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        d = today.isoformat()
        (root / "docs/WORKLOG.md").write_text(
            f"# Work log\n\n## {d} - third\n- c\n\n## {d} - second\n- b\n\n## {d} - first\n- a\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        p = docmap(root, "rotate")
        expect(p.returncode == 0 and (root / "docs/WORKLOG.md").read_text().count("\n## ") == 3
               and not (root / "docs/worklog").exists(), "rotate without --keep leaves current-month entries alone", p)
        p = docmap(root, "rotate", "--keep", "1")
        wl = (root / "docs/WORKLOG.md").read_text()
        arch = root / "docs/worklog" / f"{today.year}-{today.month:02d}.md"
        expect(p.returncode == 0 and "- third" in wl and "- second" not in wl and "- first" not in wl,
               "rotate --keep 1 keeps only the newest entry in the WORKLOG", p)
        text = arch.read_text() if arch.exists() else ""
        expect("- second" in text and "- first" in text and text.index("- second") < text.index("- first"),
               "rotate --keep moves the older entries to the month archive, order kept", p)
        p = docmap(root, "rotate", "--keep", "1")
        expect(p.returncode == 0 and (root / "docs/WORKLOG.md").read_text() == wl and arch.read_text() == text,
               "rotate --keep is idempotent", p)
        p = docmap(root, "rotate", "--keep", "x")
        expect(p.returncode != 0, "rotate rejects a bad --keep value", p)


@case("core", "5.24")
def skill_text_names_no_project():
    """the skill must work in any project: no repo name from the LEARNINGS context tails appears in SKILL.md, references/ or templates/"""
    harness = re.compile(r"^(claude|copilot|codex|cursor|owner)\b", re.I)
    names = set()
    for line in (SKILL_DIR / "LEARNINGS.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"- O\d+ .*\(([^()]*)\)(?: \u2192 [\w.]+)?\s*$", line)
        if not m:
            continue
        tail = m.group(1).split(",")[-1].strip()
        if harness.match(tail):
            continue
        for tok in re.findall(r"[\w-]+", tail):
            repo_like = tail == tok or re.search(r"[_-]", tok) or re.search(r"[a-z][A-Z]", tok) or re.fullmatch(r"\d{5,}", tok)
            if repo_like and not re.fullmatch(r"[\d.-]+", tok) or re.fullmatch(r"\d{5,}", tok):
                names.add(tok)
                names.add(re.sub(r"-fork$", "", tok))
    plugins = {d.name for d in SKILL_DIR.parents[2].iterdir()}   # sibling skills are not projects
    names = {n for n in names if len(n) >= 4 and n not in plugins}
    expect(len(names) >= 3, f"found project names in the LEARNINGS context tails ({sorted(names)})")
    files = [SKILL_DIR / "SKILL.md", *sorted((SKILL_DIR / "references").rglob("*.md")), *sorted((SKILL_DIR / "templates").rglob("*"))]
    hits = []
    for f in files:
        if f.is_file():
            text = f.read_text(encoding="utf-8")
            hits += [f"{f.relative_to(SKILL_DIR)}: {n}" for n in sorted(names) if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text, re.I)]
    expect(not hits, "SKILL.md, references/ and templates/ name no project from LEARNINGS (use a generic example)" + (f": {hits}" if hits else ""))


@case("python-impl", "5.3.0")
def an_older_project_copy_warns_when_the():
    """an older project copy warns when the person's skill clone is newer"""
    with tempfile.TemporaryDirectory() as tmp:  # an older project copy warns when the person's skill clone is newer
        root, home = Path(tmp) / "proj", Path(tmp) / "home"
        genome = home / "skills"
        newer = genome / "plugins/project-foundations/skills/project-foundations/scripts"
        newer.mkdir(parents=True)
        (newer / "docmap.py").write_text('DOCMAP_VERSION = "99.0.0"\n', encoding="utf-8")
        (home / ".config/strange-loop").mkdir(parents=True)
        (home / ".config/strange-loop/genome").write_text(str(genome), encoding="utf-8")
        install_docmap(root / "tools")
        (root / "AGENTS.md").write_text("# P\n\nA project.\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        env = dict(os.environ, HOME=str(home)); env.pop("CI", None)
        p = subprocess.run([sys.executable, "tools/docmap.py", "check"], cwd=root, capture_output=True, text=True, env=env)
        expect("info: this project uses project-foundations" in p.stdout and "the project-foundations skill has 99.0.0" in p.stdout
               and not any("99.0.0" in ln for ln in p.stdout.splitlines() if ln.startswith("warning:")),
               "check points an older project at the newer skill, as one info line (not a warning)", p)


@case("git", "5.4.0")
def parallel_branches_conflicts_in_generated_content_heal():
    """parallel branches: conflicts in generated content heal on `update` (O9)"""
    with tempfile.TemporaryDirectory() as tmp:  # parallel branches: conflicts in generated content heal on `update` (O9)
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for a in (("init", "-q", "-b", "main"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        docmap(root, "update")
        sh(root, "git", "add", "-A"); sh(root, "git", "commit", "-qm", "base")
        sh(root, "git", "checkout", "-qb", "side")
        (root / "demo/extra_a.py").write_text('"""Side branch module."""\n', encoding="utf-8")
        (root / "AGENTS.md").write_text("# Demo - agent instructions\n\nSide wording.\n", encoding="utf-8")
        docmap(root, "update")
        sh(root, "git", "add", "-A"); sh(root, "git", "commit", "-qm", "side")
        sh(root, "git", "checkout", "-q", "main")
        (root / "demo/extra_b.py").write_text('"""Main branch module."""\n', encoding="utf-8")
        (root / "AGENTS.md").write_text("# Demo - agent instructions\n\nMain wording.\n", encoding="utf-8")
        docmap(root, "update")
        sh(root, "git", "add", "-A"); sh(root, "git", "commit", "-qm", "main")
        m = sh(root, "git", "merge", "side")
        readme = (root / "demo/README.md").read_text()
        expect(m.returncode != 0 and "<<<<<<<" in readme, "fixture: both branches regenerated, so the merge conflicts", m)
        p = docmap(root, "check")
        expect(p.returncode == 1 and "merge conflict" in p.stdout + p.stderr, "check fails on unresolved merge conflict markers", p)
        p = docmap(root, "update")
        readme = (root / "demo/README.md").read_text()
        expect("<<<<<<<" not in readme and "extra_a.py" in readme and "extra_b.py" in readme
               and "<<<<<<<" not in (root / "docs/MAP.md").read_text(),
               "update resolves conflicts inside generated content and regenerates it", p)
        expect("<<<<<<<" in (root / "AGENTS.md").read_text() and "AGENTS.md" in p.stdout,
               "update leaves a conflict in hand-written text and names the file", p)


@case("core", "5.4.0")
def worklog_adds_a_dated_entry_in_the():
    """`worklog` adds a dated entry in the project's style (O10)"""
    with tempfile.TemporaryDirectory() as tmp:  # `worklog` adds a dated entry in the project's style (O10)
        import datetime
        today = datetime.date.today()
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        sh(root, "git", "init", "-q")
        p = docmap(root, "worklog", "Second step", "-", "--status", input="- Changed: x.\n- Next: y.\n")
        wl = (root / "docs/WORKLOG.md").read_text()
        first = wl.split("\n## ", 1)[1] if "\n## " in wl else ""
        expect(p.returncode == 0 and first.startswith(f"{today.isoformat()} - Second step\n") and "- Next: y." in first,
               "worklog inserts a dated entry at the top (ISO style kept)", p)
        expect("Updated " + today.isoformat() in (root / "docs/STATUS.md").read_text(), "worklog --status bumps STATUS's date", p)
        expect((root / "docs/worklog/2026-10.md").exists() and "## 2026-10-30 - start" not in wl,
               "worklog rotates entries of earlier months", p)
        long = f"{today.day} {today.strftime('%B')} {today.year}"
        (root / "docs/WORKLOG.md").write_text(f"# Work log\n\n## {long} - first\n- a\n", encoding="utf-8")
        body = root / "body.md"
        body.write_text("- b\n", encoding="utf-8")
        p = docmap(root, "worklog", "Second", str(body))
        wl = (root / "docs/WORKLOG.md").read_text()
        expect(f"## {long} - Second" in wl and wl.index(f"## {long} - Second") < wl.index(f"## {long} - first"),
               "worklog keeps a long-date style", p)


@case("python-graph", "5.5.0")
def code_graph_calls_deps_map_python_only():
    """code graph: `calls`, `deps`, `map` (Python only, resolved through imports)"""
    with tempfile.TemporaryDirectory() as tmp:  # code graph: `calls`, `deps`, `map` (Python only, resolved through imports)
        root = Path(tmp)
        for rel, text in GRAPH.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        sh(root, "git", "init", "-q")
        p = docmap(root, "calls", "main")
        out = p.stdout
        callees = out.split("called by")[0]
        expect(p.returncode == 0 and "g.core.helper" in callees and "g.util.fmt" in callees,
               "calls lists resolved callees, through a package re-export and a module alias", p)
        expect("g.core.Engine.run" in callees, "calls resolves a method on a local instance (e = Engine())", p)
        unres = callees.split("by name only")[1] if "by name only" in callees else ""
        expect("step" in unres and "g.core.Engine.step" in unres, "calls lists unresolved calls apart, by name only", p)
        expect("json.dumps" in callees, "calls names external calls separately", p)
        p = docmap(root, "calls", "helper")
        callers = p.stdout.split("called by")[1] if "called by" in p.stdout else ""
        expect("g/app.py:" in callers and "g/core.py:" in callers and "Engine.run" in callers,
               "calls lists callers with file:line and the calling function", p)
        p = docmap(root, "calls", "Engine.run")
        expect("g.core.Engine.step" in p.stdout.split("called by")[0], "calls resolves self.method() in a class", p)
        p = docmap(root, "calls", "main", "--depth", "2")
        expect("g.core.Engine.step  g/core.py:" in p.stdout.split("called by")[0], "calls --depth 2 follows callees of callees", p)
        p = docmap(root, "calls", "outer")
        expect("g.app.outer.inner  g/app.py:" in p.stdout.split("called by")[0], "calls resolves a function defined in the caller", p)
        p = docmap(root, "calls", "jsOnly")
        expect(p.returncode != 0 and "jsOnly" in p.stdout + p.stderr and "Python" in p.stdout + p.stderr,
               "calls says non-Python code is not supported", p)
        p = docmap(root, "deps", "g")
        expect(p.returncode == 0 and "app ->" in p.stdout and "core" in p.stdout.split("app ->")[1].splitlines()[0],
               "deps lists which modules import which", p)
        cyc = [ln for ln in p.stdout.splitlines() if "cycle" in ln.lower()]
        expect(any("cyc_a" in ln and "cyc_b" in ln for ln in cyc), "deps flags an import cycle", p)
        p = docmap(root, "deps", "g", "--mermaid")
        expect(p.stdout.lstrip().startswith(("graph", "flowchart")) and "-->" in p.stdout, "deps --mermaid writes a Mermaid graph", p)
        p = docmap(root, "map", "--budget", "4000")
        out = p.stdout
        expect(p.returncode == 0 and "helper(" in out and "fmt(" in out and out.index("helper(") < out.index("fmt("),
               "map ranks the most-referenced symbol first", p)
        p = docmap(root, "map", "--budget", "60")
        expect(p.returncode == 0 and len(p.stdout) // 4 <= 60 and "helper(" in p.stdout and "fmt(" not in p.stdout,
               "map keeps within the token budget, dropping the least-referenced symbols", p)


@case("core", "5.9.0")
def o13_any_rfc_3986_scheme_is_a():
    """O13: any RFC 3986 scheme is a URI, not a relative link"""
    with tempfile.TemporaryDirectory() as tmp:  # O13: any RFC 3986 scheme is a URI, not a relative link
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "docs/NOTES.md").write_text(
            "Status: current (verified 2999-01-01)\n# Notes\n[paper](x-devonthink-item://ABC-123) [web](https://example.org/a) [dev](git+ssh://h/r)\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        p = docmap(root, "check")
        expect("broken link" not in p.stdout, "check accepts x-devonthink-item:, https: and git+ssh: links", p)
        (root / "docs/NOTES.md").write_text((root / "docs/NOTES.md").read_text() + "[gone](missing.md)\n", encoding="utf-8")
        p = docmap(root, "check")
        expect(p.returncode == 1 and "broken link -> missing.md" in p.stdout and "x-devonthink" not in p.stdout,
               "check still fails on a real missing relative link", p)
        (root / "docs/NOTES.md").write_text("Status: current (verified 2999-01-01)\n# Notes\nExample: ```` ```md\\nSee [old](docs/OLD.md)\\n``` ```` and `` `[x](gone2.md)` ``\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("broken link" not in p.stdout, "check ignores links inside multi-backtick code spans (5.17 review files)", p)


@case("git", "5.11.0")
def worktrees_check_warns_about_a_linked_worktree():
    """worktrees: check warns about a linked worktree whose branch is merged (owner, 2026-11-09)"""
    with tempfile.TemporaryDirectory() as tmp:  # worktrees: check warns about a linked worktree whose branch is merged (owner, 2026-11-09)
        root = Path(tmp) / "proj"
        root.mkdir()
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for a in (("init", "-q", "-b", "main"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "base")
        sh(root, "git", "worktree", "add", "-q", str(Path(tmp) / "proj_done"), "-b", "done")
        (Path(tmp) / "proj_done" / "d.txt").write_text("done", encoding="utf-8")
        sh(Path(tmp) / "proj_done", "git", "add", "d.txt")
        sh(Path(tmp) / "proj_done", "git", "commit", "-qm", "merged work")
        sh(root, "git", "merge", "--no-ff", "-qm", "merge done", "done")
        sh(root, "git", "worktree", "add", "-q", str(Path(tmp) / "proj_fresh"), "-b", "fresh")  # O21: fresh 0-commit branch
        sh(root, "git", "worktree", "add", "-q", str(Path(tmp) / "proj_open"), "-b", "open")
        (Path(tmp) / "proj_open" / "x.txt").write_text("x", encoding="utf-8")
        sh(Path(tmp) / "proj_open", "git", "add", "x.txt")
        sh(Path(tmp) / "proj_open", "git", "commit", "-qm", "unmerged")
        p = docmap(root, "check")
        hits = [ln for ln in p.stdout.splitlines() if "worktree " in ln]
        expect(len(hits) == 1 and "branch done" in hits[0] and "git worktree remove" in hits[0]
               and "branch fresh" not in p.stdout,
               "check warns about the merged worktree only, not unmerged or fresh 0-commit worktrees (O21)", p)
        sh(root, "git", "worktree", "remove", str(Path(tmp) / "proj_done"))
        sh(root, "git", "worktree", "remove", str(Path(tmp) / "proj_fresh"))
        p = docmap(root, "check")
        expect(not [ln for ln in p.stdout.splitlines() if "worktree " in ln], "the warning goes once the worktree is removed", p)


@case("git", "5.15.0")
def o28_merged_worktrees_recurred_21_left_for():
    """O28: merged worktrees recurred (21 left for days); stale ones are errors, one command removes them"""
    with tempfile.TemporaryDirectory() as tmp:  # O28: merged worktrees recurred (21 left for days); stale ones are errors, one command removes them
        root = Path(tmp) / "proj"
        root.mkdir()
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for a in (("init", "-q", "-b", "main"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "base")
        for name in ("done", "dirty", "open"):
            wt = Path(tmp) / f"proj_{name}"
            sh(root, "git", "worktree", "add", "-q", str(wt), "-b", name)
            (wt / f"{name}.txt").write_text(name, encoding="utf-8")
            sh(wt, "git", "add", f"{name}.txt")
            sh(wt, "git", "commit", "-qm", f"{name} work")
            if name != "open":
                sh(root, "git", "merge", "--no-ff", "-qm", f"merge {name}", name)
        (Path(tmp) / "proj_dirty" / "wip.txt").write_text("uncommitted", encoding="utf-8")
        p = docmap(root, "check")
        wt_lines = [ln for ln in p.stdout.splitlines() if "worktree " in ln]
        expect(p.returncode == 0 and len(wt_lines) == 2 and all(ln.startswith("warning:") and "worktrees --remove" in ln for ln in wt_lines),
               "a just-merged worktree is a warning that names `worktrees --remove`", p)
        (root / "docmap.toml").write_text("worktree_stale_days = 0\n", encoding="utf-8")
        p = docmap(root, "check")
        errs = [ln for ln in p.stdout.splitlines() if ln.startswith("error: worktree ")]
        expect(p.returncode == 1 and len(errs) == 2 and "branch open" not in p.stdout,
               "a merged worktree older than worktree_stale_days is an error; unmerged ones are not reported", p)
        p = docmap(root, "worktrees")
        expect(p.returncode == 0 and "proj_done" in p.stdout and "proj_dirty" in p.stdout and "uncommitted" in p.stdout
               and "proj_open" not in p.stdout, "worktrees lists merged worktrees and marks uncommitted changes", p)
        p = docmap(root, "worktrees", "--remove")
        branches = sh(root, "git", "branch", "--format=%(refname:short)").stdout.split()
        expect(not (Path(tmp) / "proj_done").exists() and "done" not in branches
               and (Path(tmp) / "proj_dirty" / "wip.txt").exists() and "dirty" in branches
               and (Path(tmp) / "proj_open").exists() and "open" in branches,
               "worktrees --remove removes clean merged worktrees and their branches, keeps dirty and unmerged ones", p)
        p = docmap(root, "check")
        expect("proj_done" not in p.stdout and "proj_dirty" in p.stdout, "after --remove only the kept dirty worktree is reported", p)


@case("git", "6.8.0")
def o68_decisions_name_who_decided_in_shared_repos():
    """O68: a decision that said 'the user' was read as the wrong person's; where several people commit, check asks for Decided by"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        decisions = ("# Decision log\nIntro.\n\n## D1. Old choice (2026-01-05; status: accepted)\n- **Decision:** x\n\n"
                     "## D2. Named choice (2026-12-10; status: accepted)\n- **Decided by:** Dana (PM)\n- **Decision:** y\n\n"
                     "## D3. Drop the engines tab (2026-12-12; status: accepted)\n- **Decision:** the user wants it gone\n")
        for rel, text in {**FILES, "docs/DECISIONS.md": decisions}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for a in (("init", "-q", "-b", "main"), ("config", "user.email", "a@a"), ("config", "user.name", "Ann")):
            sh(root, "git", *a)
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "base")
        p = docmap(root, "check")
        expect("Decided by" not in p.stdout, "with one person in git log, auto mode asks nothing", p)
        sh(root, "git", "-c", "user.name=Bob", "-c", "user.email=b@b", "commit", "-q", "--allow-empty", "-m", "bob's work")
        sh(root, "git", "-c", "user.name=dependabot[bot]", "-c", "user.email=d@d", "commit", "-q", "--allow-empty", "-m", "bump")
        sh(root, "git", "-c", "user.name=Claude", "-c", "user.email=noreply@anthropic.com", "commit", "-q", "--allow-empty", "-m", "agent")
        p = docmap(root, "check")
        owner = p.stdout.partition("for the owner")[2].partition("\n-- ")[0]
        expect("2 decision entries have no Decided by line and 2 people commit here" in owner and "decided_by_since" in owner,
               "with two people (a bot and an agent's noreply identity not counted) one summary warning, in the owner group, counts the entries without it", p)
        with open(root / "pyproject.toml", "a", encoding="utf-8") as f:
            f.write('\n[tool.docmap]\ndecided_by_since = "2026-12-01"\n')
        p = docmap(root, "check")
        lines = [ln for ln in p.stdout.splitlines() if "Decided by" in ln]
        expect(len(lines) == 1 and "decision D3 has no Decided by line" in lines[0],
               "with decided_by_since set, only entries dated from then on warn, one line each (D3, not D1 or the named D2)", p)
        (root / "pyproject.toml").write_text(FILES["pyproject.toml"] + '\n[tool.docmap]\ndecided_by = "off"\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("Decided by" not in p.stdout, 'decided_by = "off" silences it', p)


@case("git", "6.9.0")
def o69_decided_by_finds_the_log_whatever_its_ids():
    """O69: decided_by read only the index whose ids regex matched 'D1', so decision ids A<n>, M<n>, TS<n> left it silently off"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        decisions = ("# Decision log\nIntro.\n\n## A1. Old choice (2026-01-05; status: accepted)\n- **Decision:** x\n\n"
                     "## A2. Named choice (2026-12-10; status: accepted)\n- **Decided by:** Dana (PM)\n- **Decision:** y\n\n"
                     "## A3. Drop the tab (2026-12-12; status: accepted)\n- **Decision:** the user wants it gone\n")
        toml = ("[[indexes]]\nfile = \"docs/DECISIONS.md\"\npattern = '^## (A\\d+)\\.\\s*(.+)$'\nids = '\\bA[1-9]\\d*\\b'\n")
        fixture(root, {"docs/DECISIONS.md": decisions, "docmap.toml": toml})
        sh(root, "git", "-c", "user.name=Bob", "-c", "user.email=b@b", "commit", "-q", "--allow-empty", "-m", "bob's work")
        docmap(root, "update")
        p = docmap(root, "check")
        expect("2 decision entries have no Decided by line and 2 people commit here" in p.stdout,
               "O69: with decision ids A<n> and two people in git log, the entries without Decided by are counted (A1, A3)", p)
        (root / "docmap.toml").write_text('decided_by_index = "docs/ELSEWHERE.md"\n' + toml, encoding="utf-8")
        p = docmap(root, "check")
        expect("decided_by_index" in p.stdout and "docs/ELSEWHERE.md" in p.stdout and "docs/DECISIONS.md" in p.stdout,
               "O69: a decided_by_index that names no configured index is reported with the files it could be, not ignored", p)


@case("core", "6.9.0")
def o70_two_runs_at_one_path_stay_two_rows():
    """O70: two ledger records with one --path collapsed into one RUNS.md row, and check then said the second run was not in RUNS.md"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docmap.toml": '[runs]\nmanifests = "outputs/**/manifest.json"\ncolumns = {run = "run_id", commit = "commit", note = "note"}\n'
                                      'results_provenance = "off"\n',
                       "docs/RESULTS.md": "# Results\n\n## 1. Second run\n- Run: r2\n"})
        p = docmap(root, "runs", "add", "r1", "--path", "/scratch/shared")
        expect(p.returncode == 0 and "also the path of" not in p.stderr, "O70: the first record at a path adds quietly", p)
        p = docmap(root, "runs", "add", "r2", "--path", "/scratch/shared")
        expect(p.returncode == 0 and "also the path of r1" in p.stderr, "O70: a second record at the same path warns, naming the other run, and still adds", p)
        docmap(root, "runs")
        rows = (root / "docs/RUNS.md").read_text(encoding="utf-8")
        expect("| r1 |" in rows and "| r2 |" in rows, "O70: both records are rows of the run index", p)
        docmap(root, "runs")
        expect((root / "docs/RUNS.md").read_text(encoding="utf-8") == rows, "O70: refreshing again changes nothing (carried-over rows of one path stay two)", p)
        docmap(root, "update")
        p = docmap(root, "check")
        expect("references run 'r2'" not in p.stdout, "O70: check finds r2 in RUNS.md", p)


@case("core", "6.9.0")
def o74_runs_add_checks_that_the_path_exists():
    """O74: `runs add` recorded wrong cluster paths twice without a word; it now looks the path up (here, or over ssh under a path_hosts prefix)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "proj"
        root.mkdir()
        toml = '[runs]\ncolumns = {run = "run_id"}\n'
        fixture(root, {"docmap.toml": toml})
        (root / "outputs/r1").mkdir(parents=True)
        p = docmap(root, "runs", "add", "r1", "--path", "outputs/r1")
        expect(p.returncode == 0 and "warning" not in p.stderr, "O74: an existing path relative to the repository adds quietly", p)
        p = docmap(root, "runs", "add", "r2", "--path", "outputs/r_typo")
        expect(p.returncode == 0 and "outputs/r_typo does not exist in this repository" in p.stderr, "O74: a missing relative path warns, and the record is still written", p)
        p = docmap(root, "runs", "add", "r3", "--path", "/cluster/home/me/r3")
        expect("no [runs] path_hosts prefix covers it" in p.stderr or "path_hosts" in p.stderr, "O74: an absolute path that is not here and has no host says so instead of passing", p)
        bindir = Path(tmp) / "bin"
        bindir.mkdir()
        log = Path(tmp) / "ssh.log"
        (bindir / "ssh").write_text(f'#!/bin/sh\necho "$@" >> "{log}"\ncase "$*" in *missing*) exit 1;; *down*) echo "no route" >&2; exit 255;; esac\nexit 0\n', encoding="utf-8")
        (bindir / "ssh").chmod(0o755)
        env = {**os.environ, "PATH": str(bindir) + os.pathsep + os.environ["PATH"]}
        run = lambda *a: subprocess.run([*CMD, *a], cwd=root, capture_output=True, text=True, env=env)
        (root / "docmap.toml").write_text(toml + 'path_hosts = [{prefix = "/cluster/home/me", host = "cluster", timeout = 7}]\n', encoding="utf-8")
        p = run("runs", "add", "r4", "--path", "/cluster/home/me/r4")
        logged = log.read_text(encoding="utf-8") if log.exists() else ""
        expect(p.returncode == 0 and "warning" not in p.stderr and "ConnectTimeout=7" in logged and "BatchMode=yes" in logged and "cluster" in logged,
               "O74: a path under a path_hosts prefix is looked up with one ssh test -e on that host (batch mode, the configured timeout)", p)
        p = run("runs", "add", "r5", "--path", "/cluster/home/me/missing_r5")
        expect(p.returncode == 0 and "does not exist on cluster" in p.stderr, "O74: a path missing on the host warns, and the record is still written", p)
        p = run("runs", "add", "r6", "--path", "/cluster/home/me/down")
        expect(p.returncode == 0 and "could not be checked on cluster" in p.stderr and "no route" in p.stderr, "O74: an unreachable host is reported as unchecked, not as a missing path", p)
        (root / "docmap.toml").write_text(toml + 'path_hosts = [{prefix = "/cluster/home/me", host = "cluster"}]\n', encoding="utf-8")
        p = run("runs", "add", "r7", "--path", "/cluster/home/me/r7")
        expect(p.returncode != 0 and "timeout" in (p.stdout + p.stderr), "O74: a path_hosts entry without a timeout is an error (no default: it depends on the cluster)", p)


@case("git", "6.9.0")
def o71_merge_fix_never_stages_a_hand_written_conflict():
    """O71: a hand-written conflict in a file with a docmap block was regenerated, then staged with its markers, so `git commit --no-edit` succeeded"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"demo/README.md": "# demo/\n\nThe demo package.\n"})
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "base")
        for branch, prose in (("b1", "Branch line."), ("main", "Main line.")):
            if branch != "main":
                sh(root, "git", "checkout", "-q", "-b", branch)
            else:
                sh(root, "git", "checkout", "-q", "main")
            (root / f"demo/{branch}.py").write_text(f'"""From {branch}."""\n', encoding="utf-8")
            (root / "demo/README.md").write_text(f"# demo/\n\nThe demo package. {prose}\n", encoding="utf-8")
            docmap(root, "update")
            sh(root, "git", "add", "-A")
            sh(root, "git", "commit", "-q", "-m", branch)
        sh(root, "git", "merge", "b1")
        p = docmap(root, "merge-fix")
        unmerged = sh(root, "git", "diff", "--name-only", "--diff-filter=U").stdout.splitlines()
        expect("demo/README.md" in unmerged and "<<<<<<< " in (root / "demo/README.md").read_text(encoding="utf-8") and "demo/README.md" in p.stdout,
               "O71: a hand-written conflict in a file with a docmap block stays unmerged and is named", p)
        c = sh(root, "git", "commit", "--no-edit")
        expect(c.returncode != 0, "O71: so the merge commit is refused until the person resolves it", c)
        sh(root, "git", "add", "-A")   # what a careless `git add -A` would do
        sh(root, "git", "commit", "-q", "--no-edit")
        p = docmap(root, "check")
        expect("demo/README.md: unresolved merge conflict" in p.stdout and p.returncode != 0, "O71: check fails on conflict markers that were committed", p)


@case("core", "6.9.0")
def o75_results_add_numbers_validates_and_appends():
    """O75: RESULTS sections were assembled by line surgery on helper drafts; `results add` numbers a draft, checks its run ids and appends it"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docmap.toml": '[runs]\ncolumns = {run = "run_id"}\n',
                       "docs/RESULTS.md": "# Results\n\nThe log.\n\n## 1. First (2026-11-01)\n- **Run:** `run_a` | **Commit:** `abc1234` | **Config:** `c.json` | **Date:** `2026-11-01`\n"
                                          "- **Command:** `go`\n- **Output:** `out/a`\n\n## 4b. Fourth-b (2026-11-02)\n- Run: run_a\n"})
        docmap(root, "runs", "add", "run_a", "--path", "/scratch/a")
        docmap(root, "runs")
        draft = root / "draft.md"
        full = ("## N. Lower bound on the gap (2026-12-18)\n- **Run:** `run_a` | **Commit:** `abc1234` | **Config:** `c.json` | **Date:** `2026-12-18`\n"
                "- **Command:** `go`\n- **Output:** `out/b`\n\nThe gap is 2 points.\n")
        draft.write_text(full, encoding="utf-8")
        before = (root / "docs/RESULTS.md").read_text(encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        after = (root / "docs/RESULTS.md").read_text(encoding="utf-8")
        expect(p.returncode == 0 and after.startswith(before.rstrip("\n")) and "\n\n## 5. Lower bound on the gap (2026-12-18)\n" in after
               and after.endswith("The gap is 2 points.\n") and "warning" not in p.stderr,
               "O75: the draft's placeholder number becomes the next number (5 after 4b) and the entry is appended at the end", p)
        draft.write_text(full.replace("`run_a` |", "`run_zz` |").replace("## N.", "## 9."), encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode != 0 and "run_zz" in (p.stdout + p.stderr) and (root / "docs/RESULTS.md").read_text(encoding="utf-8") == after,
               "O75: a run id that is not in the run index stops it, naming the id, and nothing is written", p)
        draft.write_text("## Thin entry\nJust prose.\n", encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode == 0 and "## 6. Thin entry" in (root / "docs/RESULTS.md").read_text(encoding="utf-8") and "provenance" in p.stderr,
               "O75: a heading without a number is numbered too, and missing provenance fields are warned about", p)
        draft.write_text("## 1. One\nx\n\n## 2. Two\ny\n", encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode != 0 and "more than one" in (p.stdout + p.stderr), "O75: a draft with two numbered entries is refused", p)


@case("git", "6.9.0")
def o73_worktrees_new_links_the_ignored_folders():
    """O73: every helper worktree needed its git-ignored data folders and AGENTS.local.md linked by hand; `worktrees new` does it from worktree_links"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "proj"
        root.mkdir()
        fixture(root, {".gitignore": "data\nAGENTS.local.md\n", "docmap.toml": 'worktree_links = ["data", "AGENTS.local.md"]\n'})
        (root / "data").mkdir()
        (root / "data/big.bin").write_text("x", encoding="utf-8")
        (root / "AGENTS.local.md").write_text("machine facts\n", encoding="utf-8")
        p = docmap(root, "worktrees", "new", "helper")
        wt = Path(tmp) / "proj-helper"
        branches = sh(root, "git", "branch", "--format=%(refname:short)").stdout.split()
        expect(p.returncode == 0 and wt.is_dir() and "helper" in branches and (wt / "data/big.bin").read_text(encoding="utf-8") == "x"
               and (wt / "AGENTS.local.md").is_symlink() and (wt / "docmap.toml").exists(),
               "O73: worktrees new makes ../<repo>-NAME on branch NAME and links the configured ignored folder and file from the main checkout", p)
        status = sh(wt, "git", "status", "--porcelain").stdout
        expect("data" not in status and "AGENTS.local.md" not in status, "O73: git does not see the links as untracked files in the new worktree", p)
        p = docmap(root, "worktrees", "new", "helper")
        expect(p.returncode != 0 and "already exists" in (p.stdout + p.stderr), "O73: a name that is taken is refused", p)
        (root / "docmap.toml").write_text('worktree_links = ["data", "nothing_here", "docmap.toml"]\n', encoding="utf-8")
        p = docmap(root, "worktrees", "new", "other")
        msg = p.stdout + p.stderr
        expect(p.returncode != 0 and "nothing_here" in msg and "docmap.toml" in msg and "tracked" in msg and not (Path(tmp) / "proj-other").exists()
               and "other" not in sh(root, "git", "branch", "--format=%(refname:short)").stdout.split(),
               "O73: a link that is missing or tracked stops it before anything is created, naming each", p)
        # a merged worktree holding only links is removable: a link holds none of the worktree's own data
        (root / "docmap.toml").write_text('worktree_links = ["data", "AGENTS.local.md"]\n', encoding="utf-8")
        sh(wt, "git", "commit", "-q", "--allow-empty", "-m", "work")
        sh(root, "git", "merge", "-q", "helper")
        p = docmap(root, "worktrees", "--remove")
        expect(not wt.exists() and (root / "data/big.bin").exists(), "O73: worktrees --remove deletes a merged worktree whose only ignored files are links, and leaves the linked data alone", p)
        (root / ".gitignore").write_text("data/\nAGENTS.local.md\n", encoding="utf-8")
        sh(root, "git", "commit", "-q", "-am", "dir-only pattern")
        p = docmap(root, "worktrees", "new", "third")
        expect(p.returncode == 0 and "untracked" in p.stderr and "data" in p.stderr, "O73: a dir-only .gitignore pattern (data/) does not match the link: the command says so", p)


@case("lifecycle", "6.9.0")
def o77_guide_path_check_sees_through_a_symlinked_ignored_folder():
    """O77: in a worktree whose git-ignored data/models is a symlink, `git check-ignore` failed ("beyond a symbolic link") and a guide's data path was reported missing"""
    stamp_today = today.isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "proj"
        root.mkdir()
        page = f"# Models\nStatus: current (verified {stamp_today})\n\nThe neuron model sits in `data/models/smith_2013/NEURON`. Gone: `demo/missing.py`.\n"
        fixture(root, {".gitignore": "data/\n", "docs/guide/README.md": f"# Guide\nStatus: current (verified {stamp_today})\n\n- [Models](models.md)\n",
                       "docs/guide/models.md": page})
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "guide")
        p = docmap(root, "check")
        expect("data/models/smith_2013/NEURON" not in p.stdout, "O77: in the main checkout a git-ignored data path is not reported", p)
        wt = Path(tmp) / "wt"
        sh(root, "git", "worktree", "add", "-q", "-b", "helper", str(wt))
        (wt / "data").mkdir()
        shared = Path(tmp) / "shared_models"
        shared.mkdir()
        os.symlink(shared, wt / "data/models")
        p = docmap(wt, "check")
        expect("data/models/smith_2013/NEURON" not in p.stdout, "O77: in a worktree where data/models is a symlink to a shared folder the path is still not reported", p)
        (wt / "data/models").unlink()
        os.symlink(Path(tmp) / "gone", wt / "data/models")
        p = docmap(wt, "check")
        expect("data/models/smith_2013/NEURON" not in p.stdout, "O77: nor when the link is broken (its target is on another machine)", p)
        expect("demo/missing.py" in p.stdout, "O77: a path that is under no ignored folder is still reported (the fix does not silence the check)", p)


@case("git", "6.8.0")
def o67_worktrees_remove_keeps_ignored_run_outputs():
    """O67: worktrees --remove kept nothing of a merged worktree's git-ignored outputs/; now it keeps the worktree unless --force"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "proj"
        root.mkdir()
        for rel, text in {**FILES, ".gitignore": "outputs/\n__pycache__/\n"}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for a in (("init", "-q", "-b", "main"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "base")
        for name in ("runs", "cache"):
            wt = Path(tmp) / f"proj_{name}"
            sh(root, "git", "worktree", "add", "-q", str(wt), "-b", name)
            (wt / f"{name}.txt").write_text(name, encoding="utf-8")
            sh(wt, "git", "add", f"{name}.txt")
            sh(wt, "git", "commit", "-qm", f"{name} work")
            sh(root, "git", "merge", "--no-ff", "-qm", f"merge {name}", name)
            (wt / "__pycache__").mkdir()
            (wt / "__pycache__" / "x.pyc").write_bytes(b"0" * 100)
        (Path(tmp) / "proj_runs" / "outputs").mkdir()
        (Path(tmp) / "proj_runs" / "outputs" / "run1.npz").write_bytes(b"1" * 4096)
        p = docmap(root, "worktrees")
        expect(p.returncode == 0 and "outputs (4.0 KB)" in p.stdout and "__pycache__" not in p.stdout,
               "worktrees names the ignored outputs a removal would delete, with their size, and not the tool caches", p)
        p = docmap(root, "worktrees", "--remove")
        expect(p.returncode == 0 and (Path(tmp) / "proj_runs" / "outputs" / "run1.npz").exists() and "kept:" in p.stdout
               and not (Path(tmp) / "proj_cache").exists(),
               "--remove keeps a worktree with ignored outputs and removes one that holds only caches", p)
        p = docmap(root, "worktrees", "--force")
        expect(p.returncode != 0 and (Path(tmp) / "proj_runs").exists(), "--force without --remove is refused", p)
        p = docmap(root, "worktrees", "--remove", "--force")
        expect(p.returncode == 0 and not (Path(tmp) / "proj_runs").exists(), "--remove --force deletes the worktree and its outputs", p)


@case("core", "5.9.0")
def o14_status_keeps_one_short_line_per():
    """O14: STATUS keeps one short line per workstream"""
    with tempfile.TemporaryDirectory() as tmp:  # O14: STATUS keeps one short line per workstream
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "docs/STATUS.md").write_text(
            "# Status\nUpdated 2026-10-30.\n\n## Workstreams\n| Workstream | Where | State | Next |\n|---|---|---|---|\n| A | `docs/a/` | "
            + "wordy " * 100 + "| x |\n\n- " + "short " * 60 + "\n- " + "long " * 120 + "\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        p = docmap(root, "check")
        hits = [ln for ln in p.stdout.splitlines() if "status_line_max_words" in ln]
        expect(len(hits) == 2 and "docs/STATUS.md:7:" in hits[0] and "103 words" in hits[0] and "docs/STATUS.md:10:" in hits[1] and "120 words" in hits[1],
               "check warns about a 103-word ## Workstreams row and a 120-word STATUS bullet (with line numbers) but not a 60-word one", p)
        (root / "docmap.toml").write_text("status_line_max_words = 150\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("status_line_max_words" not in p.stdout, "status_line_max_words can be raised in the configuration", p)


@case("python-impl", "5.10.0")  # asserts the literal command name "docmap.py ids L" in a hint
def o15_a_bare_citation_of_an_id():
    """O15: a bare citation of an id that is defined in several folders is ambiguous"""
    with tempfile.TemporaryDirectory() as tmp:  # O15: a bare citation of an id that is defined in several folders is ambiguous
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        ok = "Status: current (verified 2999-01-01)\n"
        ledger = ok + "# Ledger\n\n| id | claim |\n|---|---|\n| L1 | x |\n| L2 | y |\n| L3 | z |\n"
        docs = {
            "docs/literature/gosi/ledger.md": ledger, "docs/literature/nmda/ledger.md": ledger,
            "docs/notes.md": ok + "Compare [L1], [L2] and [L3] across the studies.\n",           # ambiguous: one grouped warning
            "docs/named.md": ok + "In gosi, [L2] is the baseline.\n",                              # names a defining folder
            "docs/literature/gosi/notes.md": ok + "L2 is the one that matters here.\n",             # inside one definer's scope
            "docs/syntax.md": ok + "NB-L1 and L2/3 and L1.2 and `L3` and https://x.org/L1 are no citations.\n",
            "docs/h1.md": ok + "### H5f: wiring\n", "docs/h2.md": ok + "### H5f: other wiring\n", "docs/h3.md": ok + "H5f recruits the low side.\n",
            "docs/k/one/ledger.md": ok + "| ID | claim |\n|---|---|\n| K1 | a |\n| K2 | b |\n",
            "docs/k/two/ledger.md": "Status: superseded by docs/k/one/ledger.md\n| ID | claim |\n|---|---|\n| K1 | c |\n| K2 | d |\n",
            "docs/knotes.md": ok + "K1 is settled.\n",
            "docs/writeups/x/review.md": ok + "- A1. first\n- A2. second\n", "docs/writeups/y/review.md": ok + "## A1: other\n\n## A2: more\n",
            "docs/summary.md": ok + "A1 and A2 need an answer.\n",
            "docs/archive/old.md": "- L1. archived\n- L2. archived\n",
        }
        for rel, text in docs.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        p = docmap(root, "check")
        hits = [ln for ln in p.stdout.splitlines() if " cited bare in " in ln]
        notes = [ln for ln in hits if ln.startswith("warning: L ids ")]
        expect(len(notes) == 1 and "cited bare in 1 file (docs/notes.md)" in notes[0] and "docmap.py ids L" in notes[0],
               "check groups bare citations of ids defined in two ledger tables into one warning per family, naming the citing file", p)
        pl = docmap(root, "ids", "L")
        expect("docs/notes.md:2" in pl.stdout and not any(f in pl.stdout for f in ("docs/named.md", "docs/literature/gosi/notes.md")),
               "no warning when the line names a defining folder or the citer lives inside one definer's folder (ids L lists file:line)", pl)
        expect("docs/syntax.md" not in pl.stdout, "NB-L1, L2/3, L1.2, `L3` and a URL do not match as L1, L2 or L3", pl)
        expect(not any("H5f" in ln or "H ids" in ln for ln in hits), "a lone ### H5f: heading defines nothing", p)
        expect(not any("K ids" in ln for ln in hits), "a superseded doc defines nothing", p)
        expect(any(ln.startswith("warning: A ids cited bare in 1 file (docs/summary.md)") for ln in hits)
               and len(hits) == 2, "bullet (- A1.) and heading definitions count, and the archive is not read", p)
        p = docmap(root, "ids")
        lines = p.stdout.splitlines()
        expect(p.returncode == 0 and lines[0].startswith("L ") and "defined in several places: L1-L3" in p.stdout
               and "cited bare in: docs/named.md" not in p.stdout and "cited bare in: docs/notes.md" in p.stdout
               and p.stdout.index("\nA ") < p.stdout.index("\nD "), "ids lists families with their places and bare citers, ambiguous ones first", p)
        (root / "docmap.toml").write_text('id_cite_exempt = ["L\\\\d", "A1"]\nid_scan_exempt = ["docs/archive/*", "docs/writeups/y/*"]\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("cited bare in" not in p.stdout, "id_cite_exempt (ids or regexes) and id_scan_exempt silence the id warnings", p)


@case("core", "5.10.0")
def o17_only_a_status_that_says_superseded():
    # O17: only a status that says "superseded by" is a full supersession; skip only the id the line marks
    with tempfile.TemporaryDirectory() as tmp:  # O17: only a status that says "superseded by" is a full supersession; skip only the id the line marks
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "docs/DECISIONS.md").write_text(
            "# Decision log\nDecisions.\n\n"
            "## D1. Old (2026-10-30; status: superseded by D3)\n- **Decision:** a.\n\n"
            "## D2. Kept (2026-10-30; status: accepted; partly superseded by D3: the cache)\n- **Decision:** b.\n\n"
            "## D3. New (2026-10-30; status: accepted)\n- **Decision:** c.\n\n"
            "## D4. Older (2026-10-30; status: accepted)\n- Status: superseded by D3\n- **Decision:** d.\n\n"
            "## D5. Mixed (2026-10-30; status: accepted)\n- Status: accepted; its limit superseded by D3\n- **Decision:** e.\n\n"
            "## D6. Parts (2026-10-30)\n- **Decision:** f. Its retry rule is superseded by D3.\n\n"
            "## D7. Legacy (superseded by D3)\n- **Decision:** g.\n\n"
            "## D8. Legacy part (partly superseded by D3: the log)\n- **Decision:** h.\n", encoding="utf-8")
        ok = "Status: current (verified 2999-01-01)\n"
        (root / "docs/live.md").write_text(ok + "Full: D1 holds.\n\nPartial: D2 and D5 hold.\n\nOwn line: D1 (superseded by D3) said x.\n\n"
                                           "Other id: D1 (superseded by D3) and D4 both matter.\n\nAfter: D4, now superseded, and D1 hold.\n\n"
                                           "Legacy: D7 and D8 hold.\n\n"
                                           "Named: D1, whose cache rule is now superseded by D3, and D4 hold.\n\n"
                                           "| Marked superseded: D1 (by D3: cache), D4 (by D3: retry) | D7 still applies |\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        p = docmap(root, "check")
        cites = [ln for ln in p.stdout.splitlines() if "cites D" in ln and "superseded by" in ln]
        expect(any("docs/live.md:2: cites D1, superseded by D3" in ln for ln in cites),
               "a heading status field `superseded by D3` is a full supersession: citing D1 is reported", p)
        expect(any("docs/live.md:8: cites D4, superseded by D3" in ln for ln in cites) and not any("live.md:8: cites D1" in ln for ln in cites),
               "a line saying D1 is superseded is not reported for D1, but another superseded id on it (D4, from a Status line) is", p)
        expect(any("live.md:10: cites D1" in ln for ln in cites) and not any("live.md:10: cites D4" in ln for ln in cites)
               and not any("live.md:6: " in ln for ln in cites), "only the id the line marks superseded is skipped: D4 (\"D4, now superseded\") but not D1 on that line", p)
        expect(not any("cites D2" in ln or "cites D5" in ln or "cites D6" in ln for ln in cites),
               "`partly superseded by D3: ...` and `status: accepted; its X superseded by D3` are partial: no note for D2, D5, D6", p)
        expect(any("live.md:12: cites D7" in ln for ln in cites) and not any("cites D8" in ln for ln in cites),
               "a heading without a status field: `(superseded by D3)` is still full (older form), `(partly superseded by D3: ...)` partial", p)
        expect(any("live.md:14: cites D4" in ln for ln in cites) and not any("live.md:14: cites D1" in ln for ln in cites),
               "an id followed by `by <its replacement>` in the same clause is marked (D1 ... superseded by D3), a later id is not (D4)", p)
        expect(any("live.md:16: cites D7" in ln for ln in cites) and not any("live.md:16: cites D1" in ln or "live.md:16: cites D4" in ln for ln in cites),
               "in a table cell `D1 (by D3: ...)` marks D1; an id in another cell (D7) is still reported", p)


@case("core", "5.10.0")
def o18_get_and_ids_follow_the_configured():
    """O18: `get` and `ids` follow the configured indexes"""
    with tempfile.TemporaryDirectory() as tmp:  # O18: `get` and `ids` follow the configured indexes
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "docmap.toml").write_text(
            "indexes = [{file = 'docs/DECISIONS.md', pattern = '^## (D\\d+)\\.\\s*(.+)$', ids = '\\bD[1-9]\\d*\\b'},\n"
            "           {file = 'docs/ANALYSES.md', pattern = '^## (A\\d+) \u2014 (.+)$', ids = '\\bA[1-9]\\d*\\b'}]\n", encoding="utf-8")
        (root / "docs/ANALYSES.md").write_text("# Analyses\nThe analyses.\n\n## A1 \u2014 First\nbody one\n\n## A2 \u2014 Second\nbody two\n", encoding="utf-8")
        (root / "docs/plain.md").write_text("Status: current (verified 2999-01-01)\n# Plain\n\n## B1 - Dash\nx\n\n## B2: Colon\ny\n\n## C1. Dot\nz\n\n## C2 \u2013 En\nw\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        p = docmap(root, "get", "A2")
        expect("## A2 \u2014 Second" in p.stdout and "body two" in p.stdout and "A1" not in p.stdout, "get A2 prints the entry of a configured custom index", p)
        p = docmap(root, "get", "D2")
        expect("## D2. Pure core" in p.stdout, "get D2 still works with a custom index list", p)
        p = docmap(root, "get", "Z9")
        expect(p.returncode != 0 and "A<n>" in (p.stdout + p.stderr) and "D<n>" in (p.stdout + p.stderr), "get of an unknown family lists the configured families", p)
        p = docmap(root, "ids")
        expect(re.search(r"^A\s+2 id", p.stdout, re.M) and re.search(r"^B\s+2 id", p.stdout, re.M) and re.search(r"^C\s+2 id", p.stdout, re.M),
               "ids lists families defined by `## A1 \u2014 T` (index), `## B1 - T`, `## B2: T`, `## C1. T` and `## C2 \u2013 T` headings", p)


@case("core", "5.9.0")
def o16_tool_docmap_facts_takes_a_glob():
    """O16: [tool.docmap.facts] takes a glob; the single-file forms are unchanged"""
    with tempfile.TemporaryDirectory() as tmp:  # O16: [tool.docmap.facts] takes a glob; the single-file forms are unchanged
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "configs/generators").mkdir(parents=True)
        (root / "configs/generators/v2_weights_1.json").write_text('{"b_h3_native": 0.5, "a_h3_native": 0.25, "z_other": 9}', encoding="utf-8")
        (root / "configs/generators/v1_weights_1.json").write_text('{"a_h3_native": 0.2, "c_h3_nmda": 1.5}', encoding="utf-8")
        (root / "configs/cell.json").write_text('{"id": "cell7"}', encoding="utf-8")
        single = ('[tool.docmap.facts]\n"default cell" = { file = "configs/cell.json", key = "id", note = "D2" }\n'
                  '"pure core" = { file = "demo/core.py", pattern = "^def (\\\\w+)" }\n')
        (root / "pyproject.toml").write_text(FILES["pyproject.toml"] + "\n" + single, encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        before = (root / "docs/FACTS.md").read_text()
        expect("| default cell | cell7 | configs/cell.json `id` | D2 |" in before and "| pure core | add | demo/core.py |" in before,
               "facts: the single-file key and pattern forms give their rows")
        (root / "pyproject.toml").write_text(FILES["pyproject.toml"] + "\n" + single
                                             + '"calibrated weights" = { files = "configs/generators/*_weights_*.json", keys = "^[abc]_h3_" }\n', encoding="utf-8")
        p = docmap(root, "update")
        after = (root / "docs/FACTS.md").read_text()
        rows = [ln for ln in after.splitlines() if ln.startswith("| calibrated weights")]
        expect([r.split(" | ")[0:3] for r in rows] == [
            ["| calibrated weights: a_h3_native (v1_weights_1)", "0.2", "configs/generators/v1_weights_1.json `a_h3_native`"],
            ["| calibrated weights: c_h3_nmda", "1.5", "configs/generators/v1_weights_1.json `c_h3_nmda`"],
            ["| calibrated weights: a_h3_native (v2_weights_1)", "0.25", "configs/generators/v2_weights_1.json `a_h3_native`"],
            ["| calibrated weights: b_h3_native", "0.5", "configs/generators/v2_weights_1.json `b_h3_native`"]],
               "facts glob: one row per (file, key matching `keys`), sorted by file then key; a key in several files carries its file's stem", p)
        expect(all(ln in after for ln in before.splitlines() if ln.startswith("| default cell") or ln.startswith("| pure core")),
               "facts glob: the single-file rows are unchanged when a glob entry is added", p)
        p = docmap(root, "check")
        expect(p.returncode == 0, "check is green with a glob facts table", p)
        (root / "configs/enc").mkdir()
        (root / "configs/enc/a.json").write_text('{"spatial": {"sigma": 1.5}}', encoding="utf-8")
        (root / "configs/enc/b.json").write_text('{"spatial": {"sigma": 2}}', encoding="utf-8")
        (root / "configs/bad.json").write_text("{not json", encoding="utf-8")
        (root / "configs/multi.txt").write_text('ENC = "first\nsecond"\n', encoding="utf-8")
        (root / "pyproject.toml").write_text(FILES["pyproject.toml"] + "\n" + single
                                             + '"morphology" = { files = "configs/enc/*.json", key = "spatial.sigma" }\n'
                                             + '"bad" = { file = "configs/bad.json", key = "x" }\n'
                                             + '"multi" = { file = "configs/multi.txt", pattern = "(?s)ENC = \\"(.*?)\\"" }\n', encoding="utf-8")
        p = docmap(root, "update")
        facts = (root / "docs/FACTS.md").read_text()
        expect(p.returncode == 0 and "| morphology: a | 1.5 | configs/enc/a.json `spatial.sigma` |" in facts
               and "| morphology: b | 2 | configs/enc/b.json `spatial.sigma` |" in facts,
               "facts glob with `key`: one row per file, a dotted key, labelled with the file stem", p)
        expect(p.returncode == 0 and "| bad | UNPARSEABLE FILE |" in facts and "| multi | first second |" in facts,
               "facts: a corrupt source file shows UNPARSEABLE FILE instead of crashing, and values are one line", p)


@case("core", "5.10.0")
def a3_status_line_numbers_are_exact_next():
    """A3: STATUS line numbers are exact next to a generated block; only the Workstreams table is measured"""
    with tempfile.TemporaryDirectory() as tmp:  # A3: STATUS line numbers are exact next to a generated block; only the Workstreams table is measured
        root = Path(tmp)
        (root / "docs").mkdir()
        begin, end = "<!-- docmap:begin (generated by tools/docmap.py; do not edit) -->", "<!-- docmap:end -->"
        (root / "docs/STATUS.md").write_text(
            f"# Status\nUpdated 2026-10-30.\n\n{begin}\na\nb\n{end}\n\n## Works (verified)\n| Capability | How verified |\n|---|---|\n| x | "
            + "cmd " * 100 + "|\n\n## Next actions\n- " + "step " * 100 + "\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        p = docmap(root, "check")
        hits = [ln for ln in p.stdout.splitlines() if "status_line_max_words" in ln]
        expect(len(hits) == 1 and "docs/STATUS.md:15:" in hits[0], "STATUS warnings carry exact line numbers after a generated block, and a long Works table cell is not measured", p)


@case("core", "5.10.0")
def b2_code_folders_are_the_ones_with():
    """B2: code folders are the ones with code (or an existing docmap folder table); O5: block-comment headers"""
    begin, end = "<!-- docmap:begin (generated by tools/docmap.py; do not edit) -->", "<!-- docmap:end -->"
    with tempfile.TemporaryDirectory() as tmp:  # B2: code folders are the ones with code (or an existing docmap folder table); O5: block-comment headers
        root = Path(tmp)
        files = {
            "docs/literature/README.md": "# docs/literature\n\nProse folder.\n",
            "docs/literature/calc/README.md": "# calc\n\nHelper calculations.\n",
            "docs/literature/calc/gosi.py": '"""GOSI helper."""\n',
            "docs/models/README.md": f"# models\n\nModel notes.\n\n{begin}\n| Entry | What it is | Imported by |\n|---|---|---|\n| stale | stale | |\n{end}\n",
            "docs/models/m/README.md": "# m\n\nA model.\n", "docs/models/m/run.py": '"""Run the model."""\n',
            "docs/other/README.md": f"# other\n\nOther notes.\n\n{begin}\nsome other generated block\n{end}\n",
            "docs/other/sub/README.md": "# sub\n\nSub.\n", "docs/other/sub/y.py": '"""Y."""\n',
            "web/README.md": "# web/\n\nThe web part.\n",
            "web/a.ts": "/**\n * Renders the widget.\n */\nexport const a = 1;\n", "web/b.js": "/* One-liner. */\nexport const b = 1;\n",
            "web/c.ts": "export const c = 1;\n",
            "t/README.md": "# t/\n\nStatus: current (verified 2026-11-06).\n\nThe parent-side part (Wilson et al. 2012; e.g. cell 1542). It has more.\n",
            "t/x.py": '"""T."""\n',
            "u/README.md": "# u/\n\nUpdated 26 October 2026.\n\nWe compare A vs. B here. And more.\n", "u/z.py": '"""U."""\n',
        }
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        sh(root, "git", "init", "-q")
        p = docmap(root, "update")
        expect((root / "docs/literature/README.md").read_text() == files["docs/literature/README.md"]
               and "docs/literature/" not in (root / "docs/MAP.md").read_text().replace("docs/literature/calc/", ""),
               "update does not force a table onto a prose parent folder (docs/literature/) of a code folder", p)
        expect("`m/`" in (root / "docs/models/README.md").read_text() and "stale" not in (root / "docs/models/README.md").read_text(),
               "update keeps refreshing a prose folder's README that already carries docmap's folder table", p)
        expect((root / "docs/other/README.md").read_text() == files["docs/other/README.md"],
               "any other generated block does not make a folder a code folder", p)
        m = (root / "docs/MAP.md").read_text()
        expect("Renders the widget." in m and "One-liner." in m, "file_summary reads /** ... */ and /* ... */ headers", p)
        p = docmap(root, "check")
        expect(p.returncode == 1 and "web/c.ts: no header comment" in p.stdout and "/*" in p.stdout and "web/a.ts" not in p.stdout and "web/b.js" not in p.stdout,
               "check accepts block-comment headers and its error names the accepted header forms", p)
        expect("generated content is stale" not in p.stdout, "check finds no stale generated content after update, prose parents included", p)
        expect("**`t/`** — The parent-side part (Wilson et al. 2012; e.g. cell 1542)." in m,
               "a README description skips Status lines and does not split on 'et al.' or 'e.g.'", p)
        expect("**`u/`** — We compare A vs. B here." in m, "a README description skips Updated lines and does not split on 'vs.'", p)
        expect("Look code up with" in m, "MAP.md carries the where/calls/deps/map sentence when the repo has Python modules")


@case("core", "5.10.0")
def update_idempotent_folder_tables():
    """update idempotent folder tables"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "web").mkdir()
        (root / "web/README.md").write_text("# web/\n\nThe web part.\n", encoding="utf-8")
        (root / "web/a.js").write_text("// A.\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        expect("Look code up with" not in (root / "docs/MAP.md").read_text(), "MAP.md leaves out the Python lookups when the repo has no Python modules")


@case("core", "5.10.0")
def d1_the_templates_own_status_lines_pass():
    """D1: the templates' own Status lines pass `check`"""
    with tempfile.TemporaryDirectory() as tmp:  # D1: the templates' own Status lines pass `check`
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for name, dest in (("brief.md", "docs/BRIEF.md"), ("architecture.md", "docs/ARCHITECTURE.md")):
            body = re.search(r"```markdown\n(.*?)```", (SKILL_DIR / "templates" / name).read_text(encoding="utf-8"), re.S).group(1)
            (root / dest).write_text(body.replace("<YYYY-MM-DD>", "2999-01-01"), encoding="utf-8")
        other = (SKILL_DIR / "templates/other-docs.md").read_text(encoding="utf-8")
        forms = re.findall(r"Status: ([a-z]+)", other)
        expect(bool(forms) and set(forms) <= {"current", "proposal", "parked", "superseded", "historical"},
               f"other-docs.md uses only Status words that `check` accepts (found: {sorted(set(forms))})")
        for rel, st in {"docs/plans/p1.md": "proposal (2999-01-01)", "docs/plans/p2.md": "current (verified 2999-01-01; in progress)",
                        "docs/plans/p3.md": "historical (done 2999-01-01)", "docs/plans/p4.md": "historical (abandoned 2999-01-01: why)",
                        "docs/reviews/2999-01-01-x.md": "current (verified 2999-01-01)"}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(f"# Doc\nStatus: {st}\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        docmap(root, "update")
        p = docmap(root, "check")
        expect("no Status line" not in p.stdout and "docs/BRIEF.md" not in p.stdout and "docs/ARCHITECTURE.md" not in p.stdout,
               "docs written from the BRIEF and ARCHITECTURE templates, and plan and review Status lines, pass check", p)


@case("core", "5.12.0")
def o22_legacy_docs_citing_another_ledger_s():
    """O22: legacy docs citing another ledger's D ids can be exempted from the dangling-citation check"""
    with tempfile.TemporaryDirectory() as tmp:  # O22: legacy docs citing another ledger's D ids can be exempted from the dangling-citation check
        root = Path(tmp)
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "docs/reports").mkdir(parents=True, exist_ok=True)
        (root / "docs/reports/old.md").write_text("# Old report\n\nStatus: historical\n\nFollows D57 and D58 of the lab ledger.\n", encoding="utf-8")
        for a in (("init", "-q"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        docmap(root, "update")
        p = docmap(root, "check")
        expect("docs/reports/old.md: cites D57, which is not in docs/DECISIONS.md" in p.stdout,
               "check warns when a doc cites a D id that DECISIONS.md does not define", p)
        (root / "docmap.toml").write_text('id_scan_exempt = ["docs/archive/*"]\nid_cite_exempt = ["D57"]\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("cites D57" in p.stdout, "id_scan_exempt and id_cite_exempt do not silence the not-in-DECISIONS warning (they cover the ambiguity check)", p)
        (root / "docmap.toml").write_text('id_missing_exempt = ["docs/reports/*"]\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("which is not in" not in p.stdout, "id_missing_exempt silences the warning for the matching files", p)
        (root / "AGENTS.md").write_text("# Demo - agent instructions\n\nA demo project. See D99.\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("AGENTS.md: cites D99, which is not in docs/DECISIONS.md" in p.stdout and "docs/reports/old.md" not in p.stdout,
               "files outside the exempt glob are still checked", p)


@case("python-graph", "5.12.0")
def o23_a_forwarding_stub_at_a_moved():
    """O23: a forwarding stub at a moved module's old path: importers follow the move"""
    with tempfile.TemporaryDirectory() as tmp:  # O23: a forwarding stub at a moved module's old path: importers follow the move
        root = Path(tmp)
        stub = ("\"\"\"Forwarding stub: the module moved to pkg.sub.mod.\"\"\"\nimport importlib, sys\n\n"
                "if __name__ == '__main__':\n    import runpy; runpy.run_module('pkg.sub.mod', run_name='__main__', alter_sys=True)\n"
                "else:\n    sys.modules[__name__] = importlib.import_module('pkg.sub.mod')\n")
        files = {
            "AGENTS.md": "# Demo - agent instructions\n\nA demo project.\n",
            "docs/STATUS.md": "# Status\nUpdated 2026-10-30.\n",
            "pkg/README.md": "# pkg/\n\nThe moved package.\n",
            "pkg/__init__.py": '"""Package."""\n',
            "pkg/sub/__init__.py": '"""Sub package."""\n',
            "pkg/sub/README.md": "# pkg/sub/\n\nWhere the module lives now.\n",
            "pkg/sub/mod.py": '"""The moved module."""\n\n\ndef work(x):\n    return helper(x)\n\n\ndef helper(x):\n    return x\n',
            "old.py": stub,
            "short.py": '"""One-line stub."""\nimport importlib, sys\nsys.modules[__name__] = importlib.import_module("pkg.sub.mod")\n',
            "dyn.py": '"""Not a stub: the target is computed."""\nimport importlib, sys\nsys.modules[__name__] = importlib.import_module("pkg." + "sub.mod")\n',
            "user_a.py": '"""Imports through the stub."""\nfrom old import work\n\n\ndef a():\n    return work(1)\n',
            "user_b.py": '"""Imports the stub as a module."""\nimport old\n\n\ndef b():\n    return old.work(2)\n',
            "user_c.py": '"""Imports through the one-line stub, inside a function."""\n\n\ndef c():\n    from short import work\n    return work(3)\n',
            "user_d.py": '"""Imports the real module."""\nfrom pkg.sub.mod import work\n\n\ndef d():\n    return work(4)\n',
        }
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        for a in (("init", "-q"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        sh(root, "git", "add", "-A")
        p = docmap(root, "show", "pkg/sub/mod.py")
        imp = next((ln for ln in p.stdout.splitlines() if ln.startswith("imported by:")), "")
        expect("user_a.py (via stub old.py)" in imp and "user_b.py (via stub old.py)" in imp and "user_c.py (via stub short.py)" in imp
               and "user_d.py" in imp and "user_d.py (via" not in imp,
               "show lists importers of a stub under the real module, naming the stub; a direct importer carries no note", p)
        expect("old.py, " not in imp.replace("(via stub old.py)", ""), "the stub itself is not listed as an importer", p)
        p = docmap(root, "show", "old.py")
        expect("forwarding stub" in p.stdout and "pkg/sub/mod.py" in p.stdout and "imported by: —" in p.stdout,
               "show on the stub says it forwards to the real file and lists no importers of its own", p)
        p = docmap(root, "uses", "user_a.py")
        expect("pkg/sub/mod.py (via stub old.py)" in p.stdout, "uses: a stub import is an import of the target, via the stub", p)
        p = docmap(root, "where", "work")
        expect("imported by: user_a.py (via stub old.py)" in p.stdout and "user_d.py" in p.stdout, "where: importers of a symbol follow the stub", p)
        p = docmap(root, "show", "dyn.py")
        expect("forwarding stub" not in p.stdout, "a computed import_module argument is not treated as a stub", p)
        p = docmap(root, "deps")
        expect("user_a -> pkg.sub.mod" in p.stdout and "user_a -> old" not in p.stdout, "deps: the edge goes to the target module", p)
        p = docmap(root, "calls", "work")
        expect("user_a.py:6  in a" in p.stdout and "user_c.py" in p.stdout and "user_d.py" in p.stdout and "by name only" not in p.stdout,
               "calls: a function called through a stub import is a resolved caller, not 'by name only'", p)
        docmap(root, "update")
        readme = (root / "pkg/sub/README.md").read_text(encoding="utf-8")
        row = next((ln for ln in readme.splitlines() if ln.startswith("| `mod.py`")), "")
        expect("user_a" in row and "user_d" in row, "folder table: the real module's 'Used by' column has the importers of its stubs", p)
        rootmap = (root / "docs/MAP.md").read_text(encoding="utf-8")
        expect("`pkg.sub.mod` — imported by 4" in rootmap and "`old`" not in rootmap.split("Most imported")[-1],
               "MAP: 'most imported' counts the real module, not the stub's old name", p)


@case("python-impl", "5.10.0")
def version_tolerance():
    """version tolerance"""
    docmap_version = re.search(r'^DOCMAP_VERSION = "(\d+)\.(\d+)\.(\d+)"', DOCMAP.read_text(encoding="utf-8"), re.M)
    plugin_version = re.search(r'"version":\s*"(\d+)\.(\d+)\.(\d+)"', (SKILL_DIR.parents[1] / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    d, v = tuple(map(int, docmap_version.groups())), tuple(map(int, plugin_version.groups()))
    state = "equal" if d[:2] == v[:2] else "one minor behind" if d[0] == v[0] and d[1] == v[1] - 1 else "out of step"
    expect(state != "out of step", f"DOCMAP_VERSION {'.'.join(map(str, d))} is {state} with plugin.json's {'.'.join(map(str, v))} (equal is the target; one minor behind is tolerated)")


@case("python-impl", "5.9.0")
def templates_on_demand():
    """templates on demand"""
    # Templates on demand: SKILL.md points at templates/, which holds one file per template.
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8") + (SKILL_DIR / "references/modules.md").read_text(encoding="utf-8")  # the catalogue's Template column lists them
    refs = set(re.findall(r"`templates/([A-Za-z0-9._-]+\.md)`", skill))
    on_disk = {f.name for f in (SKILL_DIR / "templates").glob("*") if f.is_file()}
    missing = sorted(refs - on_disk)
    expect(bool(refs) and not missing, f"every template referenced from SKILL.md exists ({len(refs)} referenced; missing: {missing or 'none'})")
    unref = sorted(on_disk - refs)
    expect(not unref, f"every file in templates/ is referenced from SKILL.md (unreferenced: {unref or 'none'})")
    bad = [n for n in sorted(on_disk) if not (lambda t: t.startswith("Produces ") and len(t) > 40)((SKILL_DIR / "templates" / n).read_text(encoding="utf-8").split("\n", 1)[0])]
    expect(not bad, f"each template opens with its descriptive 'Produces ...' line (without: {bad or 'none'})")
    expect(len(skill.splitlines()) <= 500, f"SKILL.md stays within its ~500-line budget ({len(skill.splitlines())} lines)")


@case("core", "5.13.0")
def o24_root_code_files_appear_in_docs():
    """O24: root code files appear in docs/MAP.md; stale STATUS Works claims warn"""
    with tempfile.TemporaryDirectory() as tmp:  # O24: root code files appear in docs/MAP.md; stale STATUS Works claims warn
        root = Path(tmp) / "rootmap"
        root.mkdir()
        (root / "analysis.py").write_text('"""Load a CSV and fit a line."""\n\n\ndef fit():\n    return 1\n', encoding="utf-8")
        (root / "AGENTS.md").write_text("# Demo\n\nRoot script demo.\n", encoding="utf-8")
        (root / "docs").mkdir()
        (root / "docs/STATUS.md").write_text("# Status\n\n## Works (verified)\n- `analysis.py` (`python analysis.py` passes)\n", encoding="utf-8")
        for a in (("init", "-q", "-b", "main"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        p_upd = docmap(root, "update")
        rootmap = (root / "docs/MAP.md").read_text(encoding="utf-8")
        expect("`analysis.py`" in rootmap and "Load a CSV" in rootmap,
               "MAP lists code files at the repo root with their summary (O24)", p_upd)
        p_ok = docmap(root, "check")
        expect("STATUS.md" not in p_ok.stdout, "STATUS check does not warn on existing root script analysis.py", p_ok)

        stale = Path(tmp) / "stale_repo"
        sh(SKILL_DIR, "bash", str(SKILL_DIR / "evals/fixtures/make_stale_status_repo.sh"), str(stale))
        install_docmap(stale / "tools")
        docmap(stale, "update")
        p_stale = docmap(stale, "check")
        expect("pkg/export.py" in p_stale.stdout and "STATUS.md" in p_stale.stdout,
               "check warns when STATUS Works names a deleted path or module (O24)", p_stale)


@case("python-impl", "5.13.0")
def map_md_and_usage_text_reflect_docmap():
    """MAP.md and usage text reflect docmap.py's actual repo-relative path"""
    with tempfile.TemporaryDirectory() as tmp:  # MAP.md and usage text reflect docmap.py's actual repo-relative path
        root = Path(tmp)
        (root / "AGENTS.md").write_text("# Genome demo\n", encoding="utf-8")
        install_docmap(root / "scripts")
        for a in (("init", "-q", "-b", "main"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
            sh(root, "git", *a)
        p_upd2 = subprocess.run([sys.executable, "scripts/docmap.py", "update"], cwd=root, capture_output=True, text=True)
        m = (root / "docs/MAP.md").read_text(encoding="utf-8")
        expect("python scripts/docmap.py update" in m and "tools/docmap.py" not in m,
               "MAP names docmap.py's own repo-relative path when run inside the repo", p_upd2)
        p_usage = subprocess.run([sys.executable, "scripts/docmap.py"], cwd=root, capture_output=True, text=True)
        usage_out = p_usage.stderr + p_usage.stdout
        expect("python scripts/docmap.py" in usage_out and "tools/docmap.py" not in usage_out,
               "usage text names docmap.py's repo-relative path when run inside the repo", p_usage)


@case("python-impl", "5.15.1")
def o29_on_windows_str_path_uses_backslashes():
    """O29: on Windows str(Path) uses backslashes; folder keys must stay POSIX"""
    with tempfile.TemporaryDirectory() as tmp:  # O29: on Windows str(Path) uses backslashes; folder keys must stay POSIX
        root = Path(tmp)
        for rel, text in {"AGENTS.md": "# Win\n", "src/README.md": "# src/\n\nSrc.\n", "src/s.py": '"""S."""\n',
                          "src/pkg/README.md": "# pkg/\n\nPkg.\n", "src/pkg/a.py": '"""A."""\n',
                          "src/pkg/sub/README.md": "# sub/\n\nSub.\n", "src/pkg/sub/b.py": '"""B."""\n'}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        sh(root, "git", "init", "-q")
        p = sh(root, sys.executable, str(SKILL_DIR / "evals/fixtures/windows_paths.py"), str(DOCMAP))
        expect("dirs src src/pkg src/pkg/sub" in p.stdout and "scope src/pkg/" in p.stdout,
               "folder keys and id scopes use '/' even where str(Path) uses backslashes (O29)", p)
        expect("table src/pkg `sub/` `a.py`" in p.stdout,
               "a folder table lists its subfolders even where str(Path) uses backslashes (O29)", p)


@case("core", "5.16.0")
def o30_failed_attempts_and_setting_dependencies_in():
    """O30: failed attempts and setting dependencies in decisions"""
    with tempfile.TemporaryDirectory() as tmp:  # O30: failed attempts and setting dependencies in decisions
        root = Path(tmp)
        dec = ("# Decision log\nDecisions.\n\n"
               "## D1. Parse paths with pathlib (2026-11-01; status: accepted)\n- **Decision:** pathlib.\n"
               "- **Tried:** os.path string joins - broke on Windows (2026-10-30)\n"
               "- **Depends on:** Python 3.12; POSIX and Windows runners\n\n"
               "## D2. Use model X for summaries (2026-11-02; status: superseded by D3)\n- **Decision:** X.\n"
               "- **Depends on:** Claude Sonnet 5.5\n\n"
               "## D3. Use model Y for summaries (2026-11-03; status: accepted)\n- **Decision:** Y.\n"
               "- **Depends on:** Claude Haiku 5.5 and its pricing\n\n"
               "## D4. Plain Markdown (2026-11-03; status: accepted)\n- **Decision:** md.\n")
        for rel, text in {"AGENTS.md": "# Dep\n", "docs/DECISIONS.md": dec}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        sh(root, "git", "init", "-q")
        p = docmap(root, "depends")
        expect(p.returncode == 0 and "D1." in p.stdout and "D3." in p.stdout and "Python 3.12" in p.stdout,
               "depends lists live decisions with a Depends on line and what they depend on (O30)", p)
        expect("D2." not in p.stdout and "D4." not in p.stdout,
               "depends skips superseded decisions and decisions without dependencies (O30)", p)
        p = docmap(root, "depends", "haiku")
        expect("D3." in p.stdout and "D1." not in p.stdout, "depends WORDS keeps the decisions whose dependencies match (O30)", p)
        p = docmap(root, "find", "windows", "broke")
        expect("D1." in p.stdout, "find reaches a decision's Tried line (O30)", p)
        (root / "docs/decisions").mkdir()
        (root / "docs/decisions/0005-cache.md").write_text("# 0005 Cache layout\nStatus: superseded by D3\n\n- **Depends on:** Redis 7\n", encoding="utf-8")
        (root / "docs/decisions/0006-queue.md").write_text("# 0006 Queue\nStatus: accepted, partly superseded by D3: retries\n\n- **Depends on:** RabbitMQ 4\n", encoding="utf-8")
        p = docmap(root, "depends")
        expect("Redis" not in p.stdout and "RabbitMQ" in p.stdout,
               "depends reads a Status line: superseded is left out, partly superseded stays (O30)", p)
        tpl = (SKILL_DIR / "templates/decisions.md").read_text(encoding="utf-8")
        expect("**Tried:**" in tpl and "**Depends on:**" in tpl, "the decisions template has Tried and Depends on lines (O30)")


@case("core", "5.17.2")
def o37_bare_ids_in_append_only_logs():
    """O37: bare ids in append-only logs are history, not warnings"""
    with tempfile.TemporaryDirectory() as tmp:  # O37: bare ids in append-only logs are history, not warnings
        root = Path(tmp)
        ok = "Status: current (verified 2999-01-01)\n"
        fixture(root, {
            "docs/writeups/x/review.md": ok + "- A1. first\n- A2. second\n",
            "docs/writeups/y/review.md": ok + "## A1: other\n\n## A2: more\n",
            "docs/RESULTS.md": "# Results\n\n## 1. A run (2026-11-01)\nAnswers A1 and A2 of a review.\n",
            "docs/summary.md": ok + "A1 and A2 need an answer.\n",
        })
        docmap(root, "update")
        p = docmap(root, "check")
        hits = [ln for ln in p.stdout.splitlines() if " cited bare in " in ln]
        expect(len(hits) == 1 and "cited bare in 1 file (docs/summary.md)" in hits[0],
               "bare-id citations in the append-only logs (RESULTS) are not warned about; live docs still are", p)


@case("lifecycle", "5.17.1")
def o36_archive_never_rewrites_data_and_config():
    """O36: archive never rewrites data and config files (content hashes)"""
    with tempfile.TemporaryDirectory() as tmp:  # O36: archive never rewrites data and config files (content hashes)
        root = Path(tmp)
        fixture(root, {
            "docs/OLD.md": "# Old\nStatus: historical\n",
            "configs/run.json": '{"notes": "see docs/OLD.md"}\n',
            "configs/run.yaml": "notes: docs/OLD.md\n",
            "tools/README.md": "# tools/\n\nScripts.\n",
            "tools/show.sh": "# Show the old doc.\ncat docs/OLD.md\n",
        })
        docmap(root, "update")
        p = docmap(root, "archive")
        expect("not rewritten in data and config files (they may carry content hashes): 2 in 2 file(s)" in p.stdout
               and "rewritten in code and scripts: would be 1 in 1 file(s)" in p.stdout,
               "archive (dry run) counts path mentions in data and config files apart, as not rewritten", p)
        p = docmap(root, "archive", "--apply")
        expect((root / "configs/run.json").read_text(encoding="utf-8") == '{"notes": "see docs/OLD.md"}\n'
               and (root / "configs/run.yaml").read_text(encoding="utf-8") == "notes: docs/OLD.md\n"
               and "configs/run.json:1: docs/OLD.md -> docs/archive/OLD.md" in p.stdout
               and "cat docs/archive/OLD.md" in (root / "tools/show.sh").read_text(encoding="utf-8"),
               "archive --apply leaves JSON and YAML byte for byte and lists their mentions; scripts are still rewritten", p)


@case("lifecycle", "5.17.2")
def o36_review_every_mention_in_a_data():
    """O36 (review): every mention in a data or config file goes to the data line"""
    with tempfile.TemporaryDirectory() as tmp:  # O36 (review): every mention in a data or config file goes to the data line
        root = Path(tmp)
        fixture(root, {
            "docs/OLD.md": "# Old\nStatus: historical\n",
            "configs/run.json": '{\n  "notes": "see docs/OLD.md",\n  "doc": "OLD.md"\n}\n',
            "tools/README.md": "# tools/\n\nScripts.\n",
            "tools/show.sh": "# Show the old doc.\ncat docs/OLD.md\n",
        })
        docmap(root, "update")
        p = docmap(root, "archive")
        expect("not rewritten in data and config files (they may carry content hashes): 2 in 1 file(s)" in p.stdout
               and "left to decide by hand (not rewritten: bare names, code examples, ref:path): 0 in 0 file(s)" in p.stdout,
               "archive: a bare name in a JSON file goes to the data and config line, not the leftover list", p)
        p = docmap(root, "archive", "--no-rewrite-paths")
        expect("not rewritten in data and config files (they may carry content hashes): 2 in 1 file(s)" in p.stdout,
               "archive --no-rewrite-paths still reports data and config mentions apart", p)


@case("lifecycle", "5.17.0")
def o31_o33_archive_moves_retired_docs_docs():
    """O31, O33: archive moves retired docs; docs lists the live ones"""
    with tempfile.TemporaryDirectory() as tmp:  # O31, O33: archive moves retired docs; docs lists the live ones
        root = Path(tmp)
        live = "Status: current (verified 2999-01-01)\n"
        fixture(root, {
            "docs/OLD_PLAN.md": "# Old plan\nStatus: historical (done 2026-11-01; results R1)\n\nSee [the guide](GUIDE.md) and ![fig](figures/a.png).\n",
            "docs/OLD_PLAN.pdf": "pdf\n",
            "tools/README.md": "# tools/\n\nScripts that read the plans.\n",
            "tools/run_old.sh": "# Print the old plan.\ncat docs/OLD_PLAN.md\ncat ../docs/OLD_PLAN.md\n",
            "tools/plan.py": '"""Reads OLD_PLAN.md; never docs/OLD_PLAN.md.bak or olddocs/OLD_PLAN.md."""\nPLAN = "docs/OLD_PLAN.md"\n',
            "docs/DECISIONS.md": FILES["docs/DECISIONS.md"] + "- **Evidence:** `docs/OLD_PLAN.md` (append-only: stays as written).\n",
            "docs/figures/a.png": "png\n",
            "docs/GUIDE.md": "# Guide\n" + live + "\nThe [old plan](OLD_PLAN.md#top) and the [design](plans/design.md); also `docs/OLD_PLAN.md` in prose.\n",
            "docs/plans/design.md": "# Design\nStatus: superseded by D2\n\nBack to [the guide](../GUIDE.md).\n",
            "docs/archive/plans/design.md": "# Earlier design\nStatus: historical\n",
            "docs/writeups/w/review/round1.md": "# Round 1\nStatus: historical\n",
            "docs/research/q/audit.md": "# Audit\nStatus: current (verified 2000-01-01)\n",
            "docs/briefs/old_brief.md": "# A brief without a Status line\n",
            "docs/LIVE.md": "# Live\nStatus: current (verified 2000-01-01)\n",
            "docs/calc/README.md": "# calc\n" + live + "\nHelper calculations.\n",
            "docs/calc/helper.py": '"""Helper."""\n',
            "docs/calc/notes.md": "# Notes\n" + live,
        })
        docmap(root, "update")
        p = docmap(root, "check")
        retired = [ln for ln in p.stdout.splitlines() if "retired docs in live folders" in ln]
        expect(len(retired) == 1 and retired[0].startswith("warning: 2 retired docs in live folders") and "archive" in retired[0],
               "check: one aggregated warning for retired docs in live folders, not one per file", p)
        expect("docs/LIVE.md: last verified" in p.stdout and "docs/research/q/audit.md" not in p.stdout,
               "archive_keep records never fall due (verify_max_days), live docs still do", p)
        table = (root / "docs/calc/README.md").read_text(encoding="utf-8")
        expect("| Entry | What it is | Imported by | Status |" in table and re.search(r"^\| `notes\.md` \|.*\| current \|$", table, re.M),
               "a generated folder table gets a Status column when the folder holds lifecycle docs")
        p = docmap(root, "docs")
        expect("docs/LIVE.md" in p.stdout and "docs/GUIDE.md" in p.stdout and "docs/OLD_PLAN.md" not in p.stdout
               and "round1.md" not in p.stdout and "audit.md" not in p.stdout and "2 retired (historical/superseded)" in p.stdout
               and "2 kept records (archive_keep)" in p.stdout, "docs lists live docs only, then counts of retired docs and kept records", p)
        p = docmap(root, "docs", "--all")
        expect("round1.md" in p.stdout and "docs/OLD_PLAN.md" in p.stdout, "docs --all lists every lifecycle doc", p)
        p = docmap(root, "archive")
        expect("docs/OLD_PLAN.md -> docs/archive/OLD_PLAN.md" in p.stdout and "+ docs/OLD_PLAN.pdf -> docs/archive/OLD_PLAN.pdf" in p.stdout
               and f"docs/plans/design.md -> docs/archive/plans/design-{stamp}.md" in p.stdout and (root / "docs/OLD_PLAN.md").exists(),
               "archive (dry run) lists docs, companions and a collision suffix, and moves nothing", p)
        expect("rewritten in code and scripts: would be 3 in 2 file(s)" in p.stdout and "left to decide by hand (not rewritten: bare names, code examples, ref:path): 1 in 1 file(s)" in p.stdout,
               "archive (dry run) reports the path rewrites in code and the bare names left", p)
        p = docmap(root, "archive", "--apply")
        guide = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
        sh_text, py_text = (root / "tools/run_old.sh").read_text(encoding="utf-8"), (root / "tools/plan.py").read_text(encoding="utf-8")
        expect("cat docs/archive/OLD_PLAN.md\ncat ../docs/archive/OLD_PLAN.md\n" in sh_text and 'PLAN = "docs/archive/OLD_PLAN.md"' in py_text
               and "tools/run_old.sh:3: ../docs/OLD_PLAN.md -> ../docs/archive/OLD_PLAN.md" in p.stdout and "run the tests" in p.stdout,
               "archive --apply rewrites repo-path and relative-path mentions in scripts and code, listing them file:line", p)
        expect("Reads OLD_PLAN.md; never docs/OLD_PLAN.md.bak or olddocs/OLD_PLAN.md." in py_text and "tools/plan.py:1: docs/OLD_PLAN.md" in p.stdout,
               "a bare file name is listed, not rewritten; boundary near-misses (.bak, olddocs/) are untouched", p)
        moved = (root / "docs/archive/OLD_PLAN.md").read_text(encoding="utf-8") if (root / "docs/archive/OLD_PLAN.md").exists() else ""
        expect(not (root / "docs/OLD_PLAN.md").exists() and (root / "docs/archive/OLD_PLAN.pdf").exists()
               and (root / f"docs/archive/plans/design-{stamp}.md").exists()
               and "Earlier design" in (root / "docs/archive/plans/design.md").read_text(encoding="utf-8"),
               "archive --apply moves docs with their companions and never overwrites (-YYYY-MM on a collision)", p)
        expect("(archive/OLD_PLAN.md#top)" in guide and f"(archive/plans/design-{stamp}.md)" in guide
               and "(../GUIDE.md)" in moved and "(../figures/a.png)" in moved
               and "(../../GUIDE.md)" in (root / f"docs/archive/plans/design-{stamp}.md").read_text(encoding="utf-8"),
               "archive --apply rewrites relative links to moved docs, and the moved docs' own links", p)
        expect("`docs/archive/OLD_PLAN.md` in prose" in guide and "docs/GUIDE.md:4:" not in p.stdout,
               "archive --apply rewrites a repo-path mention in a live Markdown doc instead of listing it", p)
        expect("docs/DECISIONS.md:" not in p.stdout and "1 mention(s) in append-only logs left as history" in p.stdout
               and "`docs/OLD_PLAN.md` (append-only" in (root / "docs/DECISIONS.md").read_text(encoding="utf-8"),
               "archive --apply leaves mentions in append-only logs (DECISIONS) as written and only counts them", p)
        expect((root / "docs/writeups/w/review/round1.md").exists(), "archive_keep records stay in place", p)
        arch = (root / "docs/archive/README.md").read_text(encoding="utf-8") if (root / "docs/archive/README.md").exists() else ""
        expect(f"| `OLD_PLAN.md` | `docs/OLD_PLAN.md` | {today.isoformat()} | historical (done 2026-11-01; results R1) |" in arch,
               "the archive README gets a row: file, original path, date moved, Status line", p)
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "retired docs" not in p.stdout, "after archive --apply and update, check is green", p)
        p = docmap(root, "archive", "--legacy", "docs/briefs/*")
        expect("docs/briefs/old_brief.md -> docs/archive/briefs/old_brief.md" in p.stdout and "no Status line" in p.stdout,
               "archive --legacy GLOB takes files without a Status line (dry run)", p)
        p = docmap(root, "archive", "--dir", "docs/research/q")
        expect("docs/research/q/audit.md -> docs/archive/research/q/audit.md" in p.stdout, "archive --dir PATH retires a whole folder (dry run)", p)


@case("lifecycle", "5.17.1")
def archive_no_rewrite_paths_links_only_path():
    """archive --no-rewrite-paths: links only, path mentions listed"""
    with tempfile.TemporaryDirectory() as tmp:  # archive --no-rewrite-paths: links only, path mentions listed
        root = Path(tmp)
        fixture(root, {"docs/OLD.md": "# Old\nStatus: historical\n", "tools/README.md": "# tools/\n\nScripts.\n",
                       "tools/show.sh": "# Show the old doc.\ncat docs/OLD.md\n"})
        p = docmap(root, "archive", "--apply", "--no-rewrite-paths")
        expect((root / "tools/show.sh").read_text(encoding="utf-8").endswith("cat docs/OLD.md\n") and "tools/show.sh:2: docs/OLD.md" in p.stdout,
               "archive --apply --no-rewrite-paths leaves path mentions as they are and lists them", p)


@case("lifecycle", "5.17.0")
def o31_lifecycle_strict_fails_on_retired_docs():
    """O31: lifecycle_strict fails on retired docs only after archive_grace_days"""
    with tempfile.TemporaryDirectory() as tmp:  # O31: lifecycle_strict fails on retired docs only after archive_grace_days
        root = Path(tmp)
        old = {"GIT_AUTHOR_DATE": "2026-01-01T12:00:00", "GIT_COMMITTER_DATE": "2026-01-01T12:00:00"}
        fixture(root, {"docmap.toml": "lifecycle_strict = true\n", "docs/OLD.md": "# Old\nStatus: historical\n"}, env=old)
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 1 and "error: 1 retired docs in live folders" in p.stdout and "archive_grace_days" in p.stdout,
               "lifecycle_strict: a doc retired longer than archive_grace_days ago is an error", p)
        (root / "docmap.toml").write_text("lifecycle_strict = true\narchive_grace_days = 100000\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("warning: 1 retired docs in live folders" in p.stdout, "within archive_grace_days it stays a warning", p)


@case("lifecycle", "5.17.0")
def o32_slug_in_backticks_o34_status_tables():
    """O32: slug in backticks; O34 STATUS tables, In flight, Works dates; warning order"""
    with tempfile.TemporaryDirectory() as tmp:  # O32: slug in backticks; O34 STATUS tables, In flight, Works dates; warning order
        root = Path(tmp)
        live = "Status: current (verified 2999-01-01)\n"
        status = ("# Status\nUpdated 2026-10-30.\n\n## Workstreams\n| Workstream | Where | State | Next |\n|---|---|---|---|\n"
                  "| A | `a/` | ok | none |\n| B | `b/` | a | b | extra |\n\n"
                  "## In flight\n| What | Started | Health check | Expected end |\n|---|---|---|---|\n"
                  "| search r1 | 2026-11-01, job 1 | `python check.py` (ok/failed counts) | 2000-01-02 |\n"
                  "| search r2 | 2026-11-01, job 2 | `python check.py` | 2999-01-01 |\n| search r3 | today | `x` | about a day |\n\n"
                  "## Works (verified)\n| Capability | How verified |\n|---|---|\n| old | `pytest` passed, 2000-01-01 |\n"
                  "| new | `pytest` passed, 2999-01-01 |\n")
        line = lambda prefix: next(i for i, ln in enumerate(status.splitlines(), 1) if ln.startswith(prefix))
        fixture(root, {
            "AGENTS.md": "# Demo\n\n" + "word " * 9000,
            "docs/STATUS.md": status,
            "docs/writeups/x/ledger.md": live + "- Q1. one\n- Q2. two\n", "docs/writeups/y/ledger.md": live + "- Q1. other\n- Q2. more\n",
            "docs/notes.md": live + "See `docs/writeups/x/` for Q1.\nQ2 matters.\n",
        }, commit=False)
        docmap(root, "update")
        p = docmap(root, "check")
        out = p.stdout
        expect(f"docs/STATUS.md:{line('| Workstream')}: table under 'workstreams' has rows whose cell count differs from its header's 4 (lines {line('| B ')})" in out,
               "check warns once per STATUS table whose rows have a different cell count than the header, with line numbers", p)
        expect(f"docs/STATUS.md:{line('| search r1')}: In-flight 'search r1' was expected to end 2000-01-02" in out
               and "search r2" not in out and "search r3" not in out,
               "check warns on an In-flight row whose ISO expected end has passed; future and prose dates are ignored", p)
        expect(f"1 Works row(s) last verified more than verify_max_days = 60 days ago (lines {line('| old ')})" in out,
               "check warns about a Works row whose verification date is older than verify_max_days", p)
        pq = docmap(root, "ids", "Q")
        expect("docs/notes.md:3" in pq.stdout and "docs/notes.md:2" not in pq.stdout,
               "a line naming the defining folder in backticks (`docs/writeups/x/`) is not a bare citation; ids FAMILY gives file:line", pq)
        warns = [ln for ln in out.splitlines() if ln.startswith("warning: ")]
        idx = lambda s: next((i for i, ln in enumerate(warns) if s in ln), -1)
        expect(-1 < idx("AGENTS.md: about") < idx("was expected to end") < idx("table under 'workstreams'") < idx("Q ids cited bare"),
               "check prints the owner group (reading budgets), then review (In-flight past its end), then fix (STATUS, then ids)", p)
        (root / "docs/STATUS.md").write_text("# Status\nUpdated 2026-10-30.\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("In-flight" not in p.stdout and "table under" not in p.stdout, "no In-flight section, no In-flight warning", p)


@case("lifecycle", "5.17.0")
def o31_f_g_find_splits_words_inside():
    """O31 (F-g): find splits words inside arguments and ranks live docs first"""
    with tempfile.TemporaryDirectory() as tmp:  # O31 (F-g): find splits words inside arguments and ranks live docs first
        root = Path(tmp)
        fixture(root, {
            "docs/live.md": "# Live\nStatus: current (verified 2999-01-01)\n\n## Twin families\nThe twin families of the cell.\n",
            "docs/old.md": "# Old\nStatus: historical\n\n## Twin families twin families\ntwin families twin families twin families\n",
            "docs/archive/older.md": "# Older\nStatus: historical\n\n## Twin families\ntwin families twin families twin families twin families\n",
        }, commit=False)
        p1, p2 = docmap(root, "find", "twin families"), docmap(root, "find", "twin", "families")
        lines = [ln for ln in p1.stdout.splitlines() if ln.startswith("docs/")]
        expect(p1.stdout == p2.stdout and "3 entries" in p1.stdout, "find splits whitespace inside one argument", p1)
        expect(len(lines) == 3 and lines[0].startswith("docs/live.md") and "[historical]" in lines[1] and "[archive]" in lines[2],
               "find ranks live docs first, then retired docs, then the archive (labelled)", p1)


@case("git", "5.17.0")
def g1_worklog_rotates_above_worklog_max_tokens():
    """G1: worklog rotates above worklog_max_tokens, only on the default branch"""
    with tempfile.TemporaryDirectory() as tmp:  # G1: worklog rotates above worklog_max_tokens, only on the default branch
        root = Path(tmp)
        entries = "".join(f"## {today.isoformat()} - step {i}\n\n" + "word " * 100 + "\n\n" for i in range(5))
        fixture(root, {"docmap.toml": "worklog_max_tokens = 300\n", "docs/WORKLOG.md": "# Work log\n\n" + entries})
        body = root.parent / f"{root.name}-body.md"
        body.write_text("Changed: x.\n", encoding="utf-8")
        month = root / "docs/worklog" / f"{stamp}.md"
        sh(root, "git", "checkout", "-q", "-b", "feature")
        p = docmap(root, "worklog", "On a branch", str(body))
        expect("not rotated (branch feature" in p.stdout and "rotate --keep" in p.stdout and not month.exists(),
               "worklog on a feature branch prints the rotate command instead of rotating", p)
        sh(root, "git", "checkout", "-q", "-f", "main")
        p = docmap(root, "worklog", "No rotate", str(body), "--no-rotate")
        expect("not rotated (--no-rotate)" in p.stdout and not month.exists(), "worklog --no-rotate never rotates", p)
        p = docmap(root, "worklog", "On main", str(body))
        wl = (root / "docs/WORKLOG.md").read_text(encoding="utf-8")
        expect(month.exists() and "On main" in wl and len(wl) // 4 <= 400 and "worklog_max_tokens" in p.stdout,
               "worklog on the default branch rotates the oldest entries above worklog_max_tokens", p)
        body.unlink()


# Neon's review of 5.17.0 (evals/reviews/2026-11-22-lifecycle/neon-diff.md), findings 1-11
@case("lifecycle", "5.17.1")
def n1_companions_only_for_a_retired_md():
    """N1: companions only for a retired .md, only rendered artifacts"""
    with tempfile.TemporaryDirectory() as tmp:  # N1: companions only for a retired .md, only rendered artifacts
        root = Path(tmp)
        fixture(root, {"docs/calc/model.md": "# Model\nStatus: historical\n", "docs/calc/model.py": '"""Model."""\n',
                       "docs/calc/model.json": "{}\n", "docs/calc/model.pdf": "pdf\n", "docs/calc/model.svg": "<svg/>\n",
                       "docs/live_doc.md": "# Live\nStatus: current (verified 2999-01-01)\n", "docs/live_doc.txt": "notes\n"})
        p = docmap(root, "archive", "--legacy", "docs/*.txt")
        expect("+ docs/calc/model.pdf" in p.stdout and "+ docs/calc/model.svg" in p.stdout and "model.py" not in p.stdout
               and "model.json" not in p.stdout and "docs/live_doc.md" not in p.stdout and "docs/live_doc.txt ->" in p.stdout,
               "N1: companions are rendered artifacts of a retired .md only: never code, data or a live doc", p)


@case("lifecycle", "5.17.1")
def n2_the_archive_dir_configured_is_outside():
    """N2: the archive_dir (configured) is outside the map, header and link checks"""
    with tempfile.TemporaryDirectory() as tmp:  # N2: the archive_dir (configured) is outside the map, header and link checks
        root = Path(tmp)
        fixture(root, {"docmap.toml": 'archive_dir = "docs/retired"\n', "docs/retired/old_work/helper.py": "x = 1\n",
                       "docs/retired/old_work/run.sh": "echo hi\n", "docs/retired/old_work/notes.md": "# Old\n[gone](missing.md)\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect(not any("docs/retired" in ln for ln in p.stdout.splitlines() if ln.startswith("error:"))
               and "docs/retired" not in (root / "docs/MAP.md").read_text(encoding="utf-8"),
               "N2: code, READMEs, headers and links inside a configured archive_dir are not checked or mapped", p)


@case("lifecycle", "5.17.1")
def n3_dir_legacy_path_normalisation_and_guards():
    """N3: --dir/--legacy path normalisation and guards"""
    with tempfile.TemporaryDirectory() as tmp:  # N3: --dir/--legacy path normalisation and guards
        root = Path(tmp)
        fixture(root, {"docs/old_work/a.md": "# A\n", "docs/old_work/b/c.md": "# C\n", "docs/archive/existing.md": "# E\n",
                       "docs/briefs/x.md": "# X\n"})
        p1, p2 = docmap(root, "archive", "--dir", "./docs/old_work"), docmap(root, "archive", "--dir", "docs\\old_work")
        expect(p1.returncode == 0 and p2.returncode == 0 and "docs/old_work/a.md -> docs/archive/old_work/a.md" in p1.stdout + p2.stdout,
               "N3: --dir accepts ./ and backslash paths", p2)
        p3, p4 = docmap(root, "archive", "--dir", "docs"), docmap(root, "archive", "--dir", "docs/archive")
        expect(p3.returncode != 0 and p4.returncode != 0 and "archive/archive" not in p3.stdout + p4.stdout,
               "N3: --dir rejects the archive_dir and its ancestors", p3)
        p = docmap(root, "archive", "--dir", "docs/old_work", "--dir", "docs/old_work/b")
        expect(p.returncode == 0 and p.stdout.count("docs/old_work/b/c.md ->") == 1, "N3: overlapping --dir options move each file once", p)
        p = docmap(root, "archive", "--legacy", "docs\\briefs\\*")
        expect("docs/briefs/x.md -> docs/archive/briefs/x.md" in p.stdout, "N3: --legacy accepts a backslash glob", p)


@case("lifecycle", "5.17.1")
def n4_n6_masked_code_archive_untouched_dry():
    """N4, N6: masked code, archive untouched, dry run == apply, generated blocks skipped"""
    with tempfile.TemporaryDirectory() as tmp:  # N4, N6: masked code, archive untouched, dry run == apply, generated blocks skipped
        root = Path(tmp)
        fixture(root, {
            "docs/OLD.md": "# Old\nStatus: historical\n",
            "docs/BIN.md": "# Bin\nStatus: historical\nno links\n",
            "docs/plans/design.md": "# Design\nStatus: superseded by D2\n",
            "docs/archive/plans/design.md": "# Earlier\nStatus: historical\n",
            "docs/archive/prior.md": "# Prior\n[old](../OLD.md)\n",
            "docs/live.md": ("# Live\nStatus: current (verified 2999-01-01)\n\nInline `[old](OLD.md)` stays.\n\n```\n[old](OLD.md)\n```\n\n"
                             "Real [old](OLD.md) moves. Bare design.md is ambiguous.\n\n"
                             "<!-- docmap:begin (generated by tools/docmap.py; do not edit) -->\n| docs/OLD.md | OLD.md |\n<!-- docmap:end -->\n"),
        })
        (root / "docs/BIN.md").write_bytes(b"# Bin\nStatus: historical\n\xff\n")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "bytes")
        dry = docmap(root, "archive")
        p = docmap(root, "archive", "--apply")
        live = (root / "docs/live.md").read_text(encoding="utf-8")
        expect("Inline `[old](OLD.md)` stays." in live and "```\n[old](OLD.md)\n```" in live and "Real [old](archive/OLD.md) moves." in live,
               "N4: Markdown link rewriting skips inline code and fenced blocks", p)
        expect((root / "docs/archive/prior.md").read_text(encoding="utf-8") == "# Prior\n[old](../OLD.md)\n"
               and (root / "docs/archive/BIN.md").read_bytes() == b"# Bin\nStatus: historical\n\xff\n",
               "N4: already archived files and moved docs without link changes are not rewritten", p)
        expect("| docs/OLD.md | OLD.md |" in live and "docs/live.md:12" not in p.stdout,
               "N6: generated blocks are neither rewritten nor listed", p)
        counts = lambda out: [ln.replace("would be ", "") for ln in out.splitlines() if ln.startswith(("rewritten in", "left to decide"))]
        expect(counts(dry.stdout) == counts(p.stdout) and len(counts(p.stdout)) == 3,
               "N6: the dry run and --apply report the same counts (with a collision suffix)", p)


@case("lifecycle", "5.17.1")
def n5_works_dates_from_the_verification_cells():
    """N5: Works dates from the verification cells only"""
    with tempfile.TemporaryDirectory() as tmp:  # N5: Works dates from the verification cells only
        root = Path(tmp)
        status = ("# Status\nUpdated 2026-10-30.\n\n## Works (verified)\n| Capability | How verified |\n|---|---|\n"
                  "| Modal may | up to 5 may fail on GPU, 2999-01-01 |\n"
                  "| schema | `load schema_2000-01-01.sql` passes, 2999-01-01 |\n"
                  "| feature 2000-01-01 | passed 2999-01-01 |\n"
                  "| month first | passed Oct 1, 2020 |\n"
                  "| leap | passed 29 Feb |\n")
        line = lambda prefix: next(i for i, ln in enumerate(status.splitlines(), 1) if ln.startswith(prefix))
        fixture(root, {"docs/STATUS.md": status}, commit=False)
        p = docmap(root, "check")
        expect(f"2 Works row(s) last verified more than verify_max_days = 60 days ago (lines {line('| month first')}, {line('| leap')})" in p.stdout,
               "N5: Works dates come from the verification cell without code spans; no lowercase 'may'; 'Mon DD, YYYY'; 29 Feb is safe", p)


@case("lifecycle", "5.17.1")
def n7_grace_dating_only_a_changed_status():
    """N7: grace dating: only a changed Status line resets the age"""
    with tempfile.TemporaryDirectory() as tmp:  # N7: grace dating: only a changed Status line resets the age
        root = Path(tmp)
        old = {"GIT_AUTHOR_DATE": "2026-01-01T12:00:00", "GIT_COMMITTER_DATE": "2026-01-01T12:00:00"}
        fixture(root, {"docmap.toml": "lifecycle_strict = true\n", "docs/OLD.md": "# Old\nStatus: historical\n"}, env=old)
        docmap(root, "update")
        (root / "docs/OLD.md").write_text("# Old\nStatus: historical\n\nA body edit.\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("error: 1 retired docs in live folders" in p.stdout, "N7: an uncommitted body edit does not reset a retired doc's age", p)
        (root / "docs/OLD.md").write_text("# Old\nStatus: historical (done 2026-11-22)\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("warning: 1 retired docs in live folders" in p.stdout, "N7: an uncommitted Status-line change counts as retired today", p)
        cfg = (SKILL_DIR / "references/docmap-config.md").read_text(encoding="utf-8")
        expect("fetch-depth: 0" in cfg, "N7: docmap-config.md says grace dating needs full history (fetch-depth: 0)")


@case("lifecycle", "5.17.1")
def n8_n9_n10():
    """N8, N9, N10"""
    with tempfile.TemporaryDirectory() as tmp:  # N8, N9, N10
        root = Path(tmp)
        live = "Status: current (verified 2999-01-01)\n"
        fixture(root, {
            "docs/STATUS.md": "# Status\nUpdated 2026-10-30.\n\n## Workstreams\n| A | B | C |\n|---|---|---|\n| x | ends \\\\| y |\n",
            "docs/writeups/x/ledger.md": live + "- Q1. one\n- Q2. two\n", "docs/writeups/y/ledger.md": live + "- Q1. other\n- Q2. more\n",
            "docs/notes.md": live + "``Q1`` is code.\n",
        }, commit=False)
        (root / "docs/archive").mkdir(parents=True)
        docmap(root, "update")
        p = docmap(root, "check")
        expect(not (root / "docs/archive/README.md").exists() and "docs/archive/README.md" not in p.stdout,
               "N8: an empty archive_dir gets no README and check stays quiet", p)
        expect("table under" not in p.stdout, "N9: an escaped backslash before | ends the cell (cell count right)", p)
        expect("Q ids cited bare" not in p.stdout, "N10: a double-backtick code span is not a bare id citation", p)


@case("git", "5.17.1")
def n11_one_not_rotated_line_linked_worktree():
    """N11: one 'not rotated' line; linked worktree guard; template Status"""
    with tempfile.TemporaryDirectory() as tmp:  # N11: one 'not rotated' line; linked worktree guard; template Status
        root = Path(tmp) / "repo"
        root.mkdir()
        entries = "".join(f"## {today.isoformat()} - step {i}\n\n" + "word " * 100 + "\n\n" for i in range(5))
        fixture(root, {"docmap.toml": "worklog_max_tokens = 300\n", "docs/WORKLOG.md": "# Work log\n\n" + entries + "## 2000-01-01 - old\n\nold.\n"})
        body = Path(tmp) / "body.md"
        body.write_text("Changed: x.\n", encoding="utf-8")
        sh(root, "git", "worktree", "add", "-q", str(Path(tmp) / "wt"), "-b", "wt")
        p = docmap(Path(tmp) / "wt", "worklog", "In a worktree", str(body))
        expect(p.stdout.count("not rotated") == 1 and "a linked worktree" in p.stdout and not (Path(tmp) / "wt/docs/worklog").exists(),
               "N11: worklog in a linked worktree does not rotate and prints one 'not rotated' line", p)


@case("python-impl", "5.17.1")
def other_docs_template_retires_plans():
    """other docs template retires plans"""
    other = (SKILL_DIR / "templates/other-docs.md").read_text(encoding="utf-8")
    expect("historical (done <date>; results <ids>)" in other, "N11: the other-docs template retires a plan as historical (done <date>; results <ids>)")


# Neon's follow-up (neon-diff.md, "Follow-up (fixes)"): P1-P4 of the exact-path rewriting
@case("lifecycle", "5.17.1")
def archive_exact_path_rewriting():
    """archive exact path rewriting"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        live = "Status: current (verified 2999-01-01)\n"
        files = {
            "docs/OLD.md": "# Old\nStatus: historical\n",
            "scripts/run.sh": "# Run.\ncat docs/OLD.md\ncat ./docs/OLD.md\n",
            "docs/plans/p.md": "# P\n" + live + "See ../OLD.md.\n\n```\n[old](../OLD.md)\n```\n",
            "docs/x.md": "# X\n" + live + "See ./OLD.md.\n",
            "docs/live.md": ("# Live\n" + live + "\n```md\nSee [old](docs/OLD.md) and docs/OLD.md\n```\n\n~~~\ndocs/OLD.md\n~~~\n\n"
                             "Example `[old](docs/OLD.md)` stays; the path `docs/OLD.md` moves.\n"),
            "tools/git.sh": "# Old revisions.\ngit show HEAD:docs/OLD.md\nscp host:docs/OLD.md .\n",
            "tools/job.sbatch": "#!/bin/bash\n# reads OLD.md\n",
            "Makefile": "old:\n\tcat OLD.md\n",
        }
        line = lambda f, s: next(i for i, ln in enumerate(files[f].splitlines(), 1) if s in ln)
        fixture(root, files)
        dry = docmap(root, "archive")
        p = docmap(root, "archive", "--apply")
        read = lambda f: (root / f).read_text(encoding="utf-8")
        expect("cat docs/archive/OLD.md\ncat ./docs/archive/OLD.md\n" in read("scripts/run.sh") and "See ../archive/OLD.md." in read("docs/plans/p.md")
               and "See ./archive/OLD.md." in read("docs/x.md"),
               "P1: ./ and ../ relative paths (and ./docs/X.md from a subfolder) are rewritten, keeping their prefix style", p)
        lv = read("docs/live.md")
        expect("```md\nSee [old](docs/OLD.md) and docs/OLD.md\n```" in lv and "~~~\ndocs/OLD.md\n~~~" in lv
               and "Example `[old](docs/OLD.md)` stays; the path `docs/archive/OLD.md` moves." in lv and "[old](../OLD.md)" in read("docs/plans/p.md"),
               "P2: Markdown fenced blocks and link syntax in inline code are not rewritten; a plain inline-code path is", p)
        expect(all(f"docs/live.md:{line('docs/live.md', s)}:" in p.stdout for s in ("See [old]", "Example"))
               and f"docs/live.md:{line('docs/live.md', '~~~') + 1}:" in p.stdout and f"docs/plans/p.md:{line('docs/plans/p.md', '[old]')}:" in p.stdout,
               "P2: mentions skipped in code are listed to decide by hand (file:line)", p)
        expect(read("tools/git.sh") == files["tools/git.sh"] and "tools/git.sh:2:" in p.stdout and "tools/git.sh:3:" in p.stdout,
               "P3: HEAD:docs/X.md and host:docs/X.md are not rewritten, and are listed", p)
        expect("tools/job.sbatch:2:" in p.stdout and "Makefile:2:" in p.stdout,
               "P4: bare names in any text file (.sbatch, Makefile) are listed: one text-file test, no extension list", p)
        counts = lambda out: [ln.replace("would be ", "") for ln in out.splitlines() if ln.startswith(("rewritten in", "left to decide"))]
        expect(counts(dry.stdout) == counts(p.stdout), "P1-P4: the dry run and --apply report the same counts", p)


@case("lifecycle", "5.17.1")
def no_rewrite_paths_lists_relative_mentions_too():
    """--no-rewrite-paths lists relative mentions too"""
    with tempfile.TemporaryDirectory() as tmp:  # --no-rewrite-paths lists relative mentions too
        root = Path(tmp)
        fixture(root, {"docs/OLD.md": "# Old\nStatus: historical\n", "docs/plans/p.md": "# P\nStatus: current (verified 2999-01-01)\nSee ../OLD.md.\n"})
        p = docmap(root, "archive", "--apply", "--no-rewrite-paths")
        expect("See ../OLD.md." in (root / "docs/plans/p.md").read_text(encoding="utf-8") and "docs/plans/p.md:3:" in p.stdout,
               "P1: with --no-rewrite-paths a relative path mention is listed, not rewritten", p)


@case("git", "5.18.0")
def o42_numbered_scripts_duplicate_prefixes_warn_next():
    """O42: numbered scripts: duplicate prefixes warn, `next` reserves a number"""
    with tempfile.TemporaryDirectory() as tmp:  # O42: numbered scripts: duplicate prefixes warn, `next` reserves a number
        root = Path(tmp)
        hdr = lambda s: f'"""{s}."""\n'
        fixture(root, {
            "cluster/README.md": "# cluster/\n\nCluster jobs.\n",
            "cluster/44_foo.py": hdr("Foo"), "cluster/44_bar.sh": "# Bar.\n", "cluster/45_baz.py": hdr("Baz"),
            "cluster/46_same.py": hdr("Same"), "cluster/46_same.sh": "# Same job, batch wrapper.\n",
            "cluster/2026-11-01_a.py": hdr("A"), "cluster/2026-11-02_b.py": hdr("B"),
            "other/README.md": "# other/\n\nOther.\n", "other/044_x.py": hdr("X"), "other/7_y.py": hdr("Y"),
        })
        docmap(root, "update")
        p = docmap(root, "check")
        expect("cluster: 44_foo.py and 44_bar.sh share the number 44" in p.stdout or ("cluster" in p.stdout and "share the number 44" in p.stdout),
               "O42: check warns when two files of a folder share a numeric prefix", p)
        expect("number 45" not in p.stdout and "number 46" not in p.stdout and "number 2026" not in p.stdout,
               "O42: distinct numbers, a script with its wrapper (same stem) and ISO dates are not collisions", p)
        p = docmap(root, "next", "cluster")
        expect(p.returncode == 0 and p.stdout.strip() == "47", "O42: next prints the next free number of a folder", p)
        p = docmap(root, "next", "other/")
        expect(p.returncode == 0 and p.stdout.strip() == "045", "O42: next keeps the folder's zero-padding (044 -> 045)", p)
        (root / "docmap.toml").write_text("number_prefix_exempt = [\"cluster\"]\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("share the number" not in p.stdout, "O42: number_prefix_exempt silences a folder", p)
        (root / "docmap.toml").write_text("number_prefix_check = false\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("share the number" not in p.stdout, "O42: number_prefix_check = false switches the warning off", p)
        (root / "docmap.toml").unlink()
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "numbered")
        sh(root, "git", "branch", "helper")
        sh(root, "git", "checkout", "-q", "helper")
        (root / "cluster/47_helper.py").write_text(hdr("Helper"), encoding="utf-8")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "helper job")
        sh(root, "git", "checkout", "-q", "main")
        p = docmap(root, "next", "cluster")
        expect(p.returncode == 0 and p.stdout.strip() == "48", "O42: next also counts files on other local branches (parallel helpers)", p)
        sh(root, "git", "worktree", "add", "-q", str(root.parent / (root.name + "_wt")), "-b", "wtbranch")
        (root.parent / (root.name + "_wt") / "cluster/48_wt.py").write_text(hdr("Wt"), encoding="utf-8")
        p = docmap(root, "next", "cluster")
        expect(p.returncode == 0 and p.stdout.strip() == "49", "O42: next also counts uncommitted files in other worktrees", p)
        sh(root, "git", "worktree", "remove", "--force", str(root.parent / (root.name + "_wt")))


@case("git", "5.19.0")
def o41_merge_fix_and_merge_driver_install():
    """O41: merge-fix and merge-driver --install"""
    with tempfile.TemporaryDirectory() as tmp:  # O41: merge-fix and merge-driver --install
        root = Path(tmp)
        fixture(root, {})
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "base")
        sh(root, "git", "checkout", "-q", "-b", "b1")
        (root / "demo/b1.py").write_text('"""From b1."""\n', encoding="utf-8")
        (root / "AGENTS.md").write_text("# Demo\n\nBranch b1 line.\n", encoding="utf-8")
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "b1")
        sh(root, "git", "checkout", "-q", "main")
        (root / "demo/m1.py").write_text('"""From main."""\n', encoding="utf-8")
        (root / "AGENTS.md").write_text("# Demo\n\nMain line.\n", encoding="utf-8")
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "main")
        sh(root, "git", "merge", "b1")  # conflicts on AGENTS.md, docs/MAP.md, demo/README.md
        p = docmap(root, "merge-fix")
        unmerged = sh(root, "git", "diff", "--name-only", "--diff-filter=U").stdout.splitlines()
        map_text = (root / "docs/MAP.md").read_text(encoding="utf-8")
        expect(p.returncode == 0 and "docs/MAP.md" not in unmerged and "demo/README.md" not in unmerged
               and "b1.py" in map_text and "m1.py" in map_text,
               "O41: merge-fix resolves, regenerates and stages generated files", p)
        expect("AGENTS.md" in unmerged and "AGENTS.md" in p.stdout and "<<<<<<< " in (root / "AGENTS.md").read_text(encoding="utf-8"),
               "O41: merge-fix leaves hand-written conflicts untouched and names them", p)
        sh(root, "git", "merge", "--abort")
        p = docmap(root, "merge-driver", "--install")
        attrs = (root / ".gitattributes").read_text(encoding="utf-8") if (root / ".gitattributes").exists() else ""
        drv = sh(root, "git", "config", "--get", "merge.docmap.driver").stdout.strip()
        expect(p.returncode == 0 and "docs/MAP.md merge=docmap" in attrs and "docs/FACTS.md merge=docmap" in attrs and drv == "true",
               "O41: merge-driver --install configures .gitattributes and git config", p)
        sh(root, "git", "add", ".gitattributes")
        sh(root, "git", "commit", "-q", "-m", "driver")
        (root / "AGENTS.md").write_text("# Demo\n\nA demo project.\n", encoding="utf-8")
        sh(root, "git", "add", "AGENTS.md")
        sh(root, "git", "commit", "-q", "-m", "clean agents")
        sh(root, "git", "checkout", "-q", "b1")
        sh(root, "git", "checkout", "main", "--", "AGENTS.md")
        sh(root, "git", "commit", "-q", "-m", "align agents")
        sh(root, "git", "checkout", "-q", "main")
        m = sh(root, "git", "merge", "--no-edit", "b1")
        expect(m.returncode == 0, "O41: merge-driver prevents conflict on docs/MAP.md", m)


@case("core", "5.20.0")
def o39_map_depth_collapses_deeper_folders_into():
    """O39: map_depth collapses deeper folders into parent counts and check suggests it"""
    with tempfile.TemporaryDirectory() as tmp:  # O39: map_depth collapses deeper folders into parent counts and check suggests it
        root = Path(tmp)
        hdr = lambda s: f'"""{s}."""\n'
        fixture(root, {
            "analysis/README.md": "# analysis/\n\nAnalyses.\n",
            "analysis/top.py": hdr("Top"),
            "analysis/sub1/README.md": "# sub1/\n\nSub 1.\n",
            "analysis/sub1/a.py": hdr("A"),
            "analysis/sub1/deep/README.md": "# deep/\n\nDeep.\n",
            "analysis/sub1/deep/b.py": hdr("B"),
            "analysis/sub2/README.md": "# sub2/\n\nSub 2.\n",
            "analysis/sub2/c.py": hdr("C"),
            "docmap.toml": "map_depth = 1\n",
        })
        docmap(root, "update")
        m1 = (root / "docs/MAP.md").read_text(encoding="utf-8")
        expect("analysis/`** (3 folders, 4 files)" in m1 and "analysis/sub1" not in m1 and "analysis/sub1/deep" not in m1,
               "O39: map_depth = 1 collapses deeper folders into their parent's count")
        (root / "docmap.toml").write_text("map_depth = 2\n", encoding="utf-8")
        docmap(root, "update")
        m2 = (root / "docs/MAP.md").read_text(encoding="utf-8")
        expect("analysis/sub1/`** (1 folder, 2 files)" in m2 and "analysis/sub2/" in m2 and "analysis/sub1/deep" not in m2,
               "O39: map_depth = 2 lists two levels and collapses deeper folders")
        (root / "docmap.toml").write_text("read_max_tokens = 10\n", encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect("docs/MAP.md: about" in p.stdout and "map_depth" in p.stdout,
               "O39: token-budget warning on MAP.md suggests map_depth", p)


@case("core", "5.21.0")
def o25_result_provenance_warnings_and_config_gates():
    """O25: result provenance warnings and config gates"""
    with tempfile.TemporaryDirectory() as tmp:  # O25: result provenance warnings and config gates
        root = Path(tmp)
        results_md = (
            "# Results\n\n"
            "## 1. Complete run (2026-11-16)\n"
            "- **Run:** `r01` | **Commit:** `abc1234` | **Config:** `configs/base.yaml` | **Date:** 2026-11-16\n"
            "- **Command:** `python run.py --cfg configs/base.yaml`\n"
            "- **Output:** `outputs/r01/metrics.json`\n\n"
            "Accuracy: 92.1%.\n\n"
            "## 2. Incomplete new run (2026-11-16)\n"
            "- **Commit:** `def5678`\n\n"
            "Accuracy: 93.0%.\n\n"
            "## 3. Legacy run (2026-11-01)\n"
            "Old result before provenance was tracked.\n"
        )
        fixture(root, {"docs/RESULTS.md": results_md})
        docmap(root, "update")
        p = docmap(root, "check")
        prov_lines = [ln for ln in p.stdout.splitlines() if "provenance" in ln]
        expect(p.returncode == 0 and len(prov_lines) == 1 and "2 result entries lack provenance" in prov_lines[0]
               and "results_provenance_since =" in prov_lines[0] and 'results_provenance = "off"' in prov_lines[0],
               "O25: when results_provenance_since is unset, check prints one summary warning (no per-entry flood)", p)
        (root / "docmap.toml").write_text('results_provenance_since = "2026-11-15"\n', encoding="utf-8")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "result entry 1" not in p.stdout,
               "O25: complete provenance block produces no warning (and check stays exit 0)", p)
        expect("result entry 2 missing provenance" in p.stdout and "config" in p.stdout and "command" in p.stdout and "output" in p.stdout,
               "O25: incomplete entry on/after results_provenance_since warns per entry and names missing fields", p)
        expect("result entry 3" not in p.stdout,
               "O25: results_provenance_since skips older entries", p)
        (root / "docmap.toml").write_text('results_provenance = "off"\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("provenance" not in p.stdout,
               "O25: results_provenance = 'off' disables provenance warnings", p)
        tpl = (SKILL_DIR / "templates/other-docs.md").read_text(encoding="utf-8")
        expect(all(k in tpl for k in ("**Run:**", "**Commit:**", "**Config:**", "**Command:**", "**Output:**")),
               "O25: templates/other-docs.md includes the provenance block fields")


@case("core", "5.22.0")
def o26_typed_ids_resolve_result_run_references():
    """O26: typed ids resolve + result run references exist"""
    with tempfile.TemporaryDirectory() as tmp:  # O26: typed ids resolve + result run references exist
        root = Path(tmp)
        fixture(root, {
            "docmap.toml": 'id_resolve = ["D", "O", "R", "RULE"]\nresults_provenance = "off"\n',
            "docs/LEARNINGS.md": "# Learnings\nStatus: current (verified 2999-01-01)\n\n- O1 2026-11-15 [wish] First observation.\n",
            "docs/rules.md": "# Rules\nStatus: current (verified 2999-01-01)\n\n## RULE-1: Keep units\nAlways state units.\n",
            "docs/RUNS.md": "# Run index\n\n| run | created | path |\n|---|---|---|\n| r01 | 2026-11-15 | outputs/r01 |\n",
            "docs/RESULTS.md": (
                "# Results\n\n"
                "## 1. Good run (2026-11-15)\n- **Run:** `r01`\n\n"
                "## 2. Bad run (2026-11-15)\n- **Run:** `r_missing`\n"
            ),
            "docs/notes.md": (
                "# Notes\nStatus: current (verified 2999-01-01)\n\n"
                "Valid: D1, O1, R1, RULE-1.\n"
                "Missing: D99, O99, R99, RULE-9.\n"
            ),
        })
        docmap(root, "update")
        p = docmap(root, "check")
        d99_lines = [ln for ln in p.stdout.splitlines() if "docs/notes.md" in ln and "D99" in ln]
        expect(len(d99_lines) == 1, "O26: D99 is reported once, not double-reported when D is in id_resolve", p)
        expect(all(f"cites {x}" not in p.stdout for x in ("O1", "R1", "RULE-1")),
               "O26: defined O1, R1 (from RESULTS.md) and RULE-1 resolve without warnings", p)
        expect(all(f"docs/notes.md: cites {x}, which has no definition" in p.stdout for x in ("O99", "R99", "RULE-9")),
               "O26: undefined O99, R99 and RULE-9 warn", p)
        expect("result entry 2 references run 'r_missing', which is not in docs/RUNS.md" in p.stdout
               and "r01" not in p.stdout,
               "O26: result entry referencing a missing run in docs/RUNS.md warns; existing r01 does not", p)
        (root / "docmap.toml").write_text('id_resolve = ["O", "R", "RULE"]\nid_cite_exempt = ["R99"]\nresults_provenance = "off"\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("cites R99" not in p.stdout and "cites O99" in p.stdout,
               "O26: id_cite_exempt silences an exempted typed id without hiding others", p)


@case("core", "5.23.0")
def o40_workflow_cards_checked_by_docmap_start():
    """O40: workflow cards checked by docmap + START_HERE template"""
    with tempfile.TemporaryDirectory() as tmp:  # O40: workflow cards checked by docmap + START_HERE template
        root = Path(tmp)
        card = (
            "# Workflow: update core\n"
            "Status: current (verified 2026-11-01)\n\n"
            "## Files to read\n"
            "- `demo/core.py:1-4` — add helper\n"
            "- `demo/core.py:L1-L999` — past EOF\n"
            "- `demo/gone.py:1-10` — deleted file\n"
        )
        fixture(root, {
            "docmap.toml": "workflow_churn_lines = 5\n",
            "docs/workflows/update-core.md": card,
        }, env={"GIT_AUTHOR_DATE": "2026-10-15T12:00:00Z", "GIT_COMMITTER_DATE": "2026-10-15T12:00:00Z"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "missing file `demo/gone.py`" in p.stdout,
               "O40: workflow card warns on missing file path (warning, not error)", p)
        expect("1-999" in p.stdout and "past EOF" in p.stdout,
               "O40: workflow card warns when a line range points past EOF", p)
        expect("1-4" not in p.stdout,
               "O40: valid in-range line reference produces no warning", p)
        # Now commit a large change to demo/core.py after the card's verified date (2026-11-01)
        (root / "demo/core.py").write_text('"""Core."""\n' + "\n".join(f"X{i} = {i}" for i in range(20)) + "\n", encoding="utf-8")
        sh(root, "git", "add", "demo/core.py")
        subprocess.run(["git", "commit", "-q", "-m", "grow core"], cwd=root, capture_output=True,
                       env={**os.environ, "GIT_AUTHOR_DATE": "2026-11-20T12:00:00Z", "GIT_COMMITTER_DATE": "2026-11-20T12:00:00Z"})
        p = docmap(root, "check")
        expect("`demo/core.py` changed by" in p.stdout and "since 2026-11-01" in p.stdout,
               "O40: workflow card warns when a referenced file changed significantly since the card's date", p)
        wf_tpl = SKILL_DIR / "templates/workflow-card.md"
        sh_tpl = SKILL_DIR / "templates/start-here.md"
        ag_tpl = rules_text()
        expect(wf_tpl.exists() and all(s in wf_tpl.read_text(encoding="utf-8") for s in ("Files to read", "Commands", "Expected outputs", "Rough cost", "Failure signs")),
               "O40: templates/workflow-card.md exists with all required sections")
        expect(sh_tpl.exists() and "What breaks" in sh_tpl.read_text(encoding="utf-8") and "How to tell" in sh_tpl.read_text(encoding="utf-8")
               and "How to fix" in sh_tpl.read_text(encoding="utf-8") and "START_HERE.md" in ag_tpl and "docs/workflows/" in ag_tpl,
               "O40: templates/start-here.md has the troubleshooting table and templates/agents.md links START_HERE and docs/workflows/")


@case("core", "5.23.1")
def o43_results_provenance_since_reads_d_month():
    """O43: results_provenance_since reads 'D Month YYYY' dates and entry ids"""
    with tempfile.TemporaryDirectory() as tmp:  # O43: results_provenance_since reads 'D Month YYYY' dates and entry ids
        root = Path(tmp)
        entry = lambda n, title: f"## {n}. {title}\n- **Commit:** `abc1234`\n\n"
        fixture(root, {"docs/RESULTS.md": (
            "# Results\n\n" + entry(1, "Old, long month (28 October 2026; Claude)") + entry(2, "New, short month (20 Nov 2026)")
            + entry(3, "Old, short month (3 Nov 2026)") + entry(4, "Old range (1-2 Nov 2026)")
            + entry(5, "New, long month (1 December 2026)"))})
        (root / "docmap.toml").write_text('results_provenance_since = "2026-11-15"\n', encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        warned = sorted(int(n) for n in re.findall(r"result entry (\d+) missing provenance", p.stdout))
        expect(warned == [2, 5], f"O43: results_provenance_since skips entries dated 'D Month YYYY' / 'D Mon YYYY' before it (warned {warned})", p)
        (root / "docmap.toml").write_text("results_provenance_since_id = 3\n", encoding="utf-8")
        p = docmap(root, "check")
        warned = sorted(int(n) for n in re.findall(r"result entry (\d+) missing provenance", p.stdout))
        expect(warned == [3, 4, 5], f"O43: results_provenance_since_id skips entries with a lower numeric id (warned {warned})", p)


@case("core", "5.23.1")
def o44_only_a_real_run_id_of():
    """O44: only a real run id of a `Run:` field is checked against RUNS.md"""
    with tempfile.TemporaryDirectory() as tmp:  # O44: only a real run id of a `Run:` field is checked against RUNS.md
        root = Path(tmp)
        run = lambda n, value: f"## {n}. Entry\n- Run: {value}\n\n"
        fixture(root, {
            "docs/RUNS.md": "# Run index\n\n| run | created | path |\n|---|---|---|\n| run_v1 | 2026-11-15 | outputs/run_v1 |\n",
            "docs/RESULTS.md": (
                "# Results\n\n" + run(1, "`configs/demo.json`, test split") + run(2, "`tools/rescore.py` on the cluster")
                + run(3, "`scv1 run configs/a.json --run-id run_v1`") + run(4, "ELSC GPU job 66912703")
                + run(5, "run_v9") + run(6, "ab12") + run(7, "run_v1"))})
        (root / "docmap.toml").write_text('results_provenance = "off"\n', encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        bad = sorted(int(n) for n in re.findall(r"result entry (\d+) references run", p.stdout))
        expect(bad == [5, 6], f"O44: a path, a command, a host name and a known id are not reported as missing runs (reported {bad})", p)
        (root / "docmap.toml").write_text('results_provenance = "off"\nruns_id_pattern = "run_v\\\\d+"\n', encoding="utf-8")
        p = docmap(root, "check")
        bad = sorted(int(n) for n in re.findall(r"result entry (\d+) references run", p.stdout))
        expect(bad == [5], f"O44: runs_id_pattern limits the check to values matching it (reported {bad})", p)


@case("core", "5.23.1")
def o44_number_prefix_exempt_takes_file_globs():
    """O44: number_prefix_exempt takes file globs too"""
    with tempfile.TemporaryDirectory() as tmp:  # O44: number_prefix_exempt takes file globs too
        root = Path(tmp)
        hdr = lambda s: f'"""{s}."""\n'
        fixture(root, {
            "cluster/README.md": "# cluster/\n\nCluster jobs.\n",
            "cluster/52_a.py": hdr("A"), "cluster/52_post.sh": "# Post.\n",
            "cluster/53_x.py": hdr("X"), "cluster/53_y.sh": "# Y.\n",
        })
        (root / "docmap.toml").write_text('number_prefix_exempt = ["cluster/52_*"]\n', encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect("share the number 53" in p.stdout and "share the number 52" not in p.stdout,
               "O44: number_prefix_exempt with a file glob exempts one number, not the folder", p)


@case("core", "5.23.1")
def one_newline_preserving_masker_line_numbers_stay():
    """one newline-preserving masker: line numbers stay true below a generated index"""
    with tempfile.TemporaryDirectory() as tmp:  # one newline-preserving masker: line numbers stay true below a generated index
        root = Path(tmp)
        fixture(root, {})
        docmap(root, "update")  # adds the generated index above the entries
        lines = (root / "docs/DECISIONS.md").read_text(encoding="utf-8").splitlines()
        d2 = next(i for i, ln in enumerate(lines, 1) if ln.startswith("## D2."))
        p = docmap(root, "get", "D2")
        expect(f"--- docs/DECISIONS.md:{d2}\n" in p.stdout, f"get D2 reports the true line {d2} below the generated index", p)
        p = docmap(root, "find", "pure", "core")
        expect(f"docs/DECISIONS.md:{d2}  " in p.stdout, f"find reports the true line {d2} below the generated index", p)


@case("core", "5.23.1")
def a_multi_line_fence_or_before_a():
    """a multi-line fence (``` or ~~~) before a lifecycle finding keeps its line number"""
    with tempfile.TemporaryDirectory() as tmp:  # a multi-line fence (``` or ~~~) before a lifecycle finding keeps its line number
        root = Path(tmp)
        fixture(root, {
            "docs/DECISIONS.md": "# Decision log\nDecisions.\n\n## D1. Old (2026-10-30; status: superseded by D2)\n- **Decision:** a.\n\n"
                                 "## D2. New (2026-10-30; status: accepted)\n- **Decision:** b.\n",
            "docs/live.md": "Status: current (verified 2999-01-01)\n\n```\nD1 inside a fence\nsecond line\n```\n\n~~~text\nD1 inside a tilde fence\n~~~\n\n"
                            "Cites D1 here.\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect("docs/live.md:12: cites D1, superseded by D2" in p.stdout and "live.md:4:" not in p.stdout and "live.md:9:" not in p.stdout,
               "lifecycle: line numbers survive multi-line ``` and ~~~ fences, and fenced ids are not reported", p)


@case("core", "5.23.1")
def rotate_leaves_link_examples_inside_code_fences():
    """rotate leaves link examples inside code fences alone"""
    with tempfile.TemporaryDirectory() as tmp:  # rotate leaves link examples inside code fences alone
        root = Path(tmp)
        fixture(root, {"docs/WORKLOG.md": "# Work log\n\n## 2026-09-30 - old\nSee [a](../AGENTS.md).\n\n```\n[example](../AGENTS.md)\n```\n\n## 2026-10-30 - new\nNew.\n"})
        docmap(root, "rotate")
        rotated = root / "docs/worklog/2026-09.md"
        text = rotated.read_text(encoding="utf-8") if rotated.exists() else ""
        expect("[example](../AGENTS.md)" in text and "[a](../AGENTS.md)" not in text,
               "rotate rewrites a moved entry's relative links but not the examples in its code fences", None)


@case("core", "5.23.1")
def a_misspelled_tool_docmap_key_warns_never():
    """a misspelled [tool.docmap] key warns (never errors)"""
    with tempfile.TemporaryDirectory() as tmp:  # a misspelled [tool.docmap] key warns (never errors)
        root = Path(tmp)
        fixture(root, {"docmap.toml": 'workflow_dir = "docs/wf"\nlifecycle_strict = false\n'})
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "unknown config key" in p.stdout and "workflow_dir" in p.stdout and "lifecycle_strict" not in p.stdout,
               "check warns about an unknown config key (a typo) and still passes", p)


FIELD_FILES = {
    "f/__init__.py": '"""F."""\n',
    "f/state.py": ('"""State."""\nfrom dataclasses import dataclass\n\n\n@dataclass\nclass Trial:\n    valid: bool = True\n    score: float = 0.0\n\n'
                   '    def reset(self):\n        self.valid = True\n'),
    "f/filt.py": ('"""Filter."""\n\n\ndef mark(rec):\n    rec["valid"] = False\n    return rec\n\n\ndef keep(rec):\n'
                  '    if not rec.get("valid", True):\n        return None\n    if "valid" in rec:\n        pass\n    return getattr(rec, "valid")\n\n\n'
                  'def check(obj):\n    return obj.valid()\n\n\ndef settle(rec):\n    rec.setdefault("valid", True)\n'),
    "f/conf.py": ('"""Config readers."""\n\n\ndef lr(cfg, obj):\n    a = cfg["training"]["lr"]\n    b = cfg.get("training", {}).get("lr")\n'
                  '    c = obj.training.lr\n    d = cfg.get("training", {}).get("mu")\n    return a, b, c, d\n'),
    "configs/base.json": '{"filter": {"valid": true}, "training": {"lr": 0.1}}\n',
}


def line_of(text: str, needle: str) -> int:
    return text[: text.index(needle)].count("\n") + 1


@case("python-graph", "5.24")
def o46_field_lists_writes_and_reads_of_a_name():
    """field NAME: attribute and dict-key writes and reads, dotted paths, PATH scope, caps (O46)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, FIELD_FILES)
        filt = FIELD_FILES["f/filt.py"]
        p = docmap(root, "field", "valid")
        out = p.stdout
        w, r = out.partition("READS:")[0], out.partition("READS:")[2]
        expect(p.returncode == 0 and "WRITES:" in out and "READS:" in out, "field prints a WRITES and a READS bucket", p)
        expect(f"f/filt.py:{line_of(filt, 'rec[\"valid\"] = False')}" in w and "in mark" in w, "field: a dict-key store is a write, with its enclosing function", p)
        expect(f"f/filt.py:{line_of(filt, 'setdefault')}" in w, "field: setdefault(\"name\", ...) is a write", p)
        expect("f/state.py:7" in w and "class Trial" in w and "f/state.py:11" in w, "field: a class-body annotation and self.x = ... are writes", p)
        for needle in ('rec.get("valid"', '"valid" in rec', 'getattr(rec, "valid")'):
            expect(f"f/filt.py:{line_of(filt, needle)}" in r, f"field: {needle} is a read", p)
        expect(f"f/filt.py:{line_of(filt, 'obj.valid()')}" not in out and "1 method call" in out and "docmap.py calls" in out,
               "field: obj.valid() is a method call, not a field read; the header points to calls", p)
        p = docmap(root, "key", "valid", "--writes")
        expect(p.returncode == 0 and "WRITES:" in p.stdout and "READS:" not in p.stdout, "key is an alias of field; --writes drops the READS bucket", p)
        p = docmap(root, "field", "valid", "f/state.py")
        expect("f/state.py" in p.stdout and "f/filt.py" not in p.stdout, "field NAME PATH only looks under PATH", p)
        conf = FIELD_FILES["f/conf.py"]
        p = docmap(root, "field", "training.lr")
        expect(all(f"f/conf.py:{line_of(conf, n)}" in p.stdout for n in ('cfg["training"]["lr"]', 'cfg.get("training", {}).get("lr")', "obj.training.lr"))
               and f"f/conf.py:{line_of(conf, '.get(\"mu\")')}" not in p.stdout,
               "field takes a dotted path: subscripts, .get chains and attributes all match, a sibling key does not", p)
        expect("configs/base.json" in p.stdout and "training.lr" in p.stdout, "field lists where the key is defined in a JSON config", p)
        p = docmap(root, "field", "valid", "--limit", "1")
        expect("more" in p.stdout and "--writes" in p.stdout, "field caps each bucket at --limit and says how to narrow", p)
        p = docmap(root, "field", "no_such_name")
        expect(p.returncode == 0 and "0 writes, 0 reads" in p.stdout, "field on an unknown name says there is none", p)


@case("python-graph", "5.24")
def field_groups_identical_config_hits():
    """field: one array-of-rows JSON gives one CONFIGS line with a count, not one per row"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rows = json.dumps({"rows": [{"valid": True, "n": i} for i in range(12)] + [{"valid": False}]})
        fixture(root, {**FIELD_FILES, "metrics.json": rows + "\n"})
        p = docmap(root, "field", "valid")
        cfg = p.stdout.partition("CONFIGS:")[2]
        expect(cfg.count("metrics.json") == 1 and "rows.valid" in cfg and "x13" in cfg and "true" in cfg and "false" in cfg,
               "field puts the 13 equal (file, key path) hits of one JSON on one CONFIGS line with its count and values", p)
        expect("  configs/base.json  filter.valid = true\n" in p.stdout, "field shows a single config hit without a count", p)


WHY_FILES = {
    "docs/DECISIONS.md": ("# Decision log\nDecisions.\n\n## D1. Fixed clip (2026-10-30; status: superseded by D2)\n- **Decision:** clip_step clips at 1.0.\n\n"
                          "## D2. Adaptive clip (2026-10-31; status: accepted)\n- **Decision:** scale the threshold.\n\n"
                          "## D3. Plain words (2026-10-31; status: accepted)\n- **Decision:** we run the nightly job.\n"),
    "docs/RESULTS.md": "# Results\n\n## 1. Grad bug (2026-10-31)\nFinding.\n",
    "w/__init__.py": '"""W."""\n',
    "w/mod.py": '"""Mod."""\n\n\ndef clip_step(x):\n    return x\n\n\ndef other_fn(x):\n    return x + 1\n\n\ndef run(x):\n    return x\n',
    "w/tool.sh": "#!/bin/sh\n# tool\necho one\necho two\n",
}


@case("git", "5.24")
def o47_why_shows_the_commits_and_decisions_behind_a_symbol():
    """why TARGET: git log -L commits, the D/R titles they cite, ledger entries that mention it (O47)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, WHY_FILES)

        def commit(rel: str, old: str, new: str, msg: str):
            f = root / rel
            f.write_text(f.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
            sh(root, "git", "commit", "-q", "-am", msg)

        commit("w/mod.py", "def clip_step(x):\n    return x\n", "def clip_step(x):\n    return x * 2\n", "Zero grad first (R1)")
        commit("w/mod.py", "return x + 1", "return x + 2", "tweak other_fn")
        commit("w/mod.py", "return x * 2", "return min(x, 9)", "Adaptive clip per D2")
        commit("w/tool.sh", "echo two", "echo three", "tool: say three")
        p = docmap(root, "why", "clip_step")
        out = p.stdout
        expect(p.returncode == 0 and "w/mod.py:4-5" in out and "Adaptive clip per D2" in out and "Zero grad first" in out, "why SYMBOL lists the commits that touched its lines", p)
        expect("tweak other_fn" not in out, "why SYMBOL leaves out commits that touched only another function", p)
        expect("D2: Adaptive clip" in out and "R1: Grad bug" in out, "why resolves the D/R ids the commits cite to their titles", p)
        expect("D1" in out and "superseded by D2" in out and "Fixed clip" in out, "why lists a ledger entry that names the symbol, with its supersession", p)
        p = docmap(root, "why", "run")
        expect(p.returncode == 0 and "D3" not in p.stdout, "why does not match short symbol names against ledger prose", p)
        p = docmap(root, "why", "w/tool.sh:3-4")
        expect(p.returncode == 0 and "tool: say three" in p.stdout, "why PATH:A-B works for a file of any language", p)
        p = docmap(root, "why", "w/mod.py", "--limit", "2")
        expect(p.returncode == 0 and p.stdout.count("\n  20") <= 2, "why --limit caps the commits shown", p)
        p = docmap(root, "why", "no_such_symbol")
        expect(p.returncode != 0, "why on an unknown target fails", p)
        clone = Path(tmp) / "clone"
        sh(Path(tmp), "git", "clone", "-q", "--depth", "1", f"file://{root}", str(clone))
        p = docmap(clone, "why", "w/mod.py")
        expect(p.returncode == 0 and "shallow" in p.stdout, "why says when the clone is shallow", p)


@case("python-graph", "5.24")
def tests_for_lists_the_tests_that_reach_a_module():
    """tests-for PATH...: transitive importers that are test files"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "p/__init__.py": '"""P."""\n', "p/core.py": '"""Core."""\n\n\ndef core():\n    return 1\n',
            "p/pipe.py": '"""Pipe."""\nfrom p.core import core\n\n\ndef pipe():\n    return core()\n',
            "p/other.py": '"""Other."""\n\n\ndef other():\n    return 2\n',
            "tests/test_core.py": "from p.core import core\n\n\ndef test_core():\n    assert core()\n",
            "tests/test_pipe.py": "from p.pipe import pipe\n\n\ndef test_pipe():\n    assert pipe()\n",
            "tests/test_other.py": "from p.other import other\n\n\ndef test_other():\n    assert other()\n",
        })
        p = docmap(root, "tests-for", "p/core.py")
        expect(p.returncode == 0 and "tests/test_core.py" in p.stdout and "tests/test_pipe.py" in p.stdout and "p/pipe.py" in p.stdout
               and "tests/test_other.py" not in p.stdout, "tests-for follows importers transitively and keeps only test files (test_pipe via p/pipe.py)", p)
        p = docmap(root, "tests-for", "p/core.py", "p/other.py")
        expect("tests/test_other.py" in p.stdout and "tests/test_core.py" in p.stdout, "tests-for takes several paths", p)
        p = docmap(root, "tests-for", "AGENTS.md")
        expect(p.returncode != 0, "tests-for on a non-Python file fails like uses", p)


@case("python-graph", "5.24")
def pack_ranks_source_files_before_test_files():
    """pack: a test file that matches more words than the source still comes after the source files in Files and Signatures"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "src/__init__.py": '"""Src."""\n', "src/widget.py": '"""Widget parts."""\n\n\ndef widget():\n    return 1\n',
            "src/gizmo.py": '"""Gizmo parts."""\n\n\ndef gizmo():\n    return 2\n',
            "tests/test_widget_gizmo.py": "from src.widget import widget\n\n\ndef test_widget_gizmo_widget():\n    assert widget()\n",
        })
        p = docmap(root, "pack", "widget", "gizmo", "--budget", "1500")
        out = p.stdout
        files, sigs = out.partition("## Files")[2].partition("## Signatures")[0], out.partition("## Signatures")[2]
        expect(p.returncode == 0 and "tests/test_widget_gizmo.py" in files and "tests/test_widget_gizmo.py" in sigs
               and files.index("src/widget.py") < files.index("tests/test_widget_gizmo.py")
               and files.index("src/gizmo.py") < files.index("tests/test_widget_gizmo.py")
               and sigs.index("src/widget.py") < sigs.index("tests/test_widget_gizmo.py"),
               "pack lists source files before test files, in Files and in Signatures", p)


@case("python-graph", "6.2.0")
def tests_for_base_selects_tests_of_changed_files():
    """tests-for --base REF [--paths]: tests reaching the files changed since the merge base (committed, uncommitted, untracked)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        mod = lambda name: f'"""{name}."""\n\n\ndef {name}():\n    return 1\n'
        test = lambda name: f"from p.{name} import {name}\n\n\ndef test_{name}():\n    assert {name}()\n"
        fixture(root, {
            "p/__init__.py": '"""P."""\n', **{f"p/{n}.py": mod(n) for n in ("core", "other", "gone", "main_only", "idle")},
            "p/pipe.py": '"""Pipe."""\nfrom p.core import core\n\n\ndef pipe():\n    return core()\n',
            **{f"tests/test_{n}.py": test(n) for n in ("core", "other", "gone", "main_only", "idle")},
            "tests/test_pipe.py": "from p.pipe import pipe\n\n\ndef test_pipe():\n    assert pipe()\n",
        })
        sh(root, "git", "checkout", "-q", "-b", "feat")
        (root / "p/other.py").write_text(mod("other") + "\n\ndef more():\n    return 2\n", encoding="utf-8")
        sh(root, "git", "commit", "-qam", "committed change")
        sh(root, "git", "checkout", "-q", "main")
        (root / "p/main_only.py").write_text(mod("main_only") + "\n\ndef more():\n    return 2\n", encoding="utf-8")
        sh(root, "git", "commit", "-qam", "main moved on")
        sh(root, "git", "checkout", "-q", "feat")
        (root / "p/core.py").write_text(mod("core") + "\n\ndef more():\n    return 2\n", encoding="utf-8")   # uncommitted
        (root / "p/fresh.py").write_text(mod("fresh"), encoding="utf-8")                                    # untracked
        (root / "tests/test_fresh.py").write_text(test("fresh"), encoding="utf-8")                          # an untracked test file
        (root / "p/gone.py").unlink()                                                                         # deleted: skipped
        p = docmap(root, "tests-for", "--base", "main", "--paths")
        expect(p.returncode == 0 and p.stdout == "tests/test_core.py tests/test_fresh.py tests/test_other.py tests/test_pipe.py\n",
               "tests-for --base main --paths prints one line of the tests reaching changed files (merge base, uncommitted, untracked; not main's own change, not a deleted file)", p)
        p = docmap(root, "tests-for", "--base", "main")
        expect(p.returncode == 0 and "tests/test_pipe.py  (via p/pipe.py)" in p.stdout and "tests/test_idle.py" not in p.stdout
               and "tests/test_main_only.py" not in p.stdout, "tests-for --base keeps the human output with import chains", p)
        sh(root, "git", "checkout", "-q", "--", "p/core.py")
        sh(root, "git", "clean", "-fdq")
        p = docmap(root, "tests-for", "--base", "feat", "--paths")
        expect(p.returncode == 0 and p.stdout == "", "tests-for --paths prints nothing and exits 0 when no test is reached", p)
        p = docmap(root, "tests-for", "--base", "no-such-ref", "--paths")
        expect(p.returncode != 0, "tests-for --base on an unknown revision fails", p)


@case("python-graph", "6.8.0")
def o66_tests_for_paths_lists_only_collected_test_files():
    """O66: tests-for --paths lists only files pytest collects; helpers under tests/ are named apart, never passed to pytest"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "p/__init__.py": '"""P."""\n', "p/core.py": '"""Core."""\n\n\ndef core():\n    return 1\n',
            "tests/__init__.py": "", "tests/golden_harness.py": '"""Harness."""\nfrom p.core import core\n\n\ndef run():\n    return core()\n',
            "tests/sim_worker.py": '"""Worker."""\nfrom p.core import core\n',
            "tests/test_core.py": "from tests.golden_harness import run\n\n\ndef test_core():\n    assert run()\n",
            "tests/core_test.py": "from p.core import core\n\n\ndef test_core2():\n    assert core()\n",
        })
        p = docmap(root, "tests-for", "p/core.py", "--paths")
        expect(p.returncode == 0 and p.stdout == "tests/core_test.py tests/test_core.py\n",
               "--paths keeps test_*.py and *_test.py and drops the helpers it reaches (golden_harness.py, sim_worker.py)", p)
        p = docmap(root, "tests-for", "p/core.py")
        helper_line = next((ln for ln in p.stdout.splitlines() if ln.startswith("test helpers")), "")
        expect(p.returncode == 0 and "tests/test_core.py  (via tests/golden_harness.py)" in p.stdout
               and "tests/golden_harness.py" in helper_line and "tests/sim_worker.py" in helper_line and "pytest default" in helper_line,
               "the human output lists collected tests with their chains and names the helpers on a line of their own", p)
        (root / "pyproject.toml").write_text('[tool.pytest.ini_options]\npython_files = ["*_worker.py"]\n', encoding="utf-8")
        p = docmap(root, "tests-for", "p/core.py", "--paths")
        expect(p.returncode == 0 and p.stdout == "tests/sim_worker.py\n", "the project's own python_files (pyproject.toml) decides what is collected", p)
        (root / "pytest.ini").write_text("[pytest]\npython_files = test_*.py\n", encoding="utf-8")
        p = docmap(root, "tests-for", "p/core.py", "--paths")
        expect(p.returncode == 0 and p.stdout == "tests/test_core.py\n", "pytest.ini takes precedence over pyproject.toml, as in pytest", p)


@case("python-graph", "6.2.0")
def pack_shows_which_tests_reach_modules_and_functions():
    """pack: tested-by per module (importers, transitive) and per function (name used in those tests); [untested] otherwise"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "src/__init__.py": '"""Src."""\n',
            "src/widget.py": '"""Widget parts."""\n\n\ndef covered_widget():\n    return 1\n\n\ndef bare_widget():\n    return 2\n',
            "src/widget_api.py": '"""Widget api."""\nfrom src.widget import covered_widget\n\n\ndef api():\n    return covered_widget()\n',
            "src/widget_lonely.py": '"""Widget with no tests."""\n\n\ndef lonely_widget():\n    return 3\n',
            "tests/test_widget.py": "from src.widget import covered_widget\n\n\ndef test_it():\n    assert covered_widget()\n",
            "tests/test_api.py": "from src.widget_api import api\n\n\ndef test_api():\n    assert api()\n",
        })
        p = docmap(root, "pack", "widget", "--budget", "3000")
        sigs = p.stdout.partition("## Signatures")[2].partition("\n## ")[0]
        expect("src/widget.py  [tested by tests/test_api.py, tests/test_widget.py]" in sigs and "src/widget_lonely.py  [untested]" in sigs,
               "pack marks a module with the tests importing it directly or transitively, and [untested] when none does", p)
        expect(re.search(r"def covered_widget\(\).*\[tests: tests/test_widget.py\]", sigs) and re.search(r"def bare_widget\(\).*\[untested\]", sigs)
               and re.search(r"def lonely_widget\(\)(?!.*untested)", sigs),
               "pack marks a function with the tests that use its name, [untested] if its module has tests and none uses it", p)
        p = docmap(root, "pack", "widget", "--budget", "400")
        expect(p.returncode == 0 and len(p.stdout) // 4 <= 400, "pack with tested-by stays within a small budget", p)


@case("python-graph", "6.2.0")
def check_base_hints_docstring_drift():
    """check --base REF: info line for a documented function whose parameters or calls changed but docstring did not; exit code and counts unchanged"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        body = ('"""Pure arithmetic core."""\n\n\ndef add(a, b):\n    """Add two numbers."""\n    return a + b\n\n\n'
                'def sub(a, b):\n    """Subtract."""\n    return a - b\n\n\ndef mul(a, b):\n    """Multiply."""\n    return a * b\n\n\n'
                'def neg(a):\n    return -a\n')
        fixture(root, {"demo/core.py": body}, commit=False)
        docmap(root, "update")
        sh(root, "git", "add", "-A"); sh(root, "git", "commit", "-qm", "base")
        new = (body.replace("def add(a, b):", "def add(a, b, c=0):").replace("return a + b", "return int(a + b + c)")
               .replace('"""Subtract."""', '"""Subtract b from a."""').replace("return a - b", "return abs(a - b)")
               .replace("def neg(a):", "def neg(a, k):").replace("return -a", "return -a * k"))
        (root / "demo/core.py").write_text(new, encoding="utf-8")
        docmap(root, "update")
        plain = docmap(root, "check")
        p = docmap(root, "check", "--base", "HEAD")
        info = [ln for ln in p.stdout.splitlines() if ln.startswith("info:")]
        expect(len(info) == 1 and "demo/core.py:" in info[0] and " add: " in info[0] and "docstring unchanged" in info[0],
               "check --base prints one info line: add changed parameters and calls under an unchanged docstring (not sub, whose docstring changed; not neg, which has none)", p)
        expect(p.returncode == 0 and plain.returncode == 0 and p.stdout.splitlines()[-1] == plain.stdout.splitlines()[-1]
               and "0 error(s)" in p.stdout, "the info line counts as neither an error nor a warning and leaves the exit code alone", p)
        p = docmap(root, "check", "--base", "no-such-ref")
        expect(p.returncode == plain.returncode and "info:" not in p.stdout, "check --base on an unknown revision skips the hints and still checks", p)
        p = docmap(root, "check")
        expect("info:" not in p.stdout, "check without --base prints no info lines", p)


@case("python-graph", "6.2.0")
def check_base_hints_new_constants_in_general_code():
    """check --base REF with general_paths: new numeric parameter defaults and module-level constants (not 0/1/-1/2, not in bodies)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cfg = FILES["pyproject.toml"].replace("[[tool.docmap.forbid]]", '[tool.docmap]\ngeneral_paths = ["lib/*.py"]\n\n[[tool.docmap.forbid]]')
        base_lib = '"""Library."""\nG_MIN = 0.3\n\n\ndef fit(x, tol=1e-3):\n    return x\n'
        fixture(root, {"pyproject.toml": cfg, "lib/__init__.py": '"""Lib."""\n', "lib/README.md": "# lib/\n\nGeneral library code.\n", "lib/model.py": base_lib,
                       "demo/other.py": '"""Task code."""\n\n\ndef run(x, k=7):\n    return x\n'}, commit=False)
        docmap(root, "update")
        sh(root, "git", "add", "-A"); sh(root, "git", "commit", "-qm", "base")
        (root / "lib/model.py").write_text(
            '"""Library."""\nG_MIN = 0.3\nG_MAX = 0.9\nSPAN = (-0.5, 3)\nPAIR = 2\nWORDS = ("a", 5.5 * 2)\n\n\n'
            'def fit(x, tol=1e-3, g_min=0.25, n=1, k=2, cap=None):\n    y = 0.77\n    return x * y\n', encoding="utf-8")
        (root / "demo/other.py").write_text('"""Task code."""\n\n\ndef run(x, k=7, q=0.4):\n    return x\n', encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check", "--base", "HEAD")
        info = [ln for ln in p.stdout.splitlines() if ln.startswith("info:")]
        text = "\n".join(info)
        expect(all(s in text for s in ("default g_min=0.25", "constant G_MAX=0.9", "constant SPAN=(-0.5, 3)")) and "lib/model.py:" in text,
               "check --base lists new numeric defaults and module-level constants (negative numbers and tuples included) in general_paths files", p)
        expect(not any(s in text for s in ("G_MIN", "tol=", "n=1", "k=2", "PAIR", "WORDS", "0.77", "q=0.4")),
               "check --base leaves out unchanged constants, 0/1/-1/2, expressions, literals in bodies and files outside general_paths", p)
        plain = docmap(root, "check")
        expect(p.returncode == 0 and "0 error(s)" in p.stdout and p.stdout.splitlines()[-1] == plain.stdout.splitlines()[-1], "the constant hints are info only: counts and exit code unchanged", p)
        (root / "pyproject.toml").write_text(FILES["pyproject.toml"], encoding="utf-8")
        p = docmap(root, "check", "--base", "HEAD")
        expect("info:" not in p.stdout, "without general_paths the constant hint is off", p)


@case("python-graph", "5.24")
def self_attr_calls_resolve_through_init():
    """self.x = Repo(...) in __init__ makes self.x.method() resolve in calls"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "s/__init__.py": '"""S."""\n', "s/repo.py": '"""Repo."""\n\n\nclass Repo:\n    def fetch(self):\n        return 1\n',
            "s/svc.py": ('"""Svc."""\nfrom s.repo import Repo\n\n\nclass Svc:\n    def __init__(self):\n        self.repo = Repo()\n\n'
                         '    def go(self):\n        return self.repo.fetch()\n'),
        })
        p = docmap(root, "calls", "Svc.go")
        expect(p.returncode == 0 and "s.repo.Repo.fetch  s/repo.py:5" in p.stdout, "calls resolves self.repo.fetch() to Repo.fetch when __init__ sets self.repo = Repo()", p)
        p = docmap(root, "calls", "Repo.fetch")
        expect("s/svc.py:10  in Svc.go\n" in p.stdout, "calls lists Svc.go as a caller of Repo.fetch", p)


PACK_FILES = {
    "docmap.toml": '[facts.clip_norm]\nfile = "clipping/settings.json"\nkey = "max_norm"\nnote = "gradient clipping norm"\n',
    "clipping/settings.json": '{"max_norm": 1.0}\n',
    "clipping/__init__.py": '"""Clipping package."""\n',
    "clipping/clip.py": ('"""Gradient clipping: scales gradients down to a maximum norm."""\n\n\ndef clip_grad(grads, max_norm):\n    return [g * max_norm for g in grads]\n\n\n'
                         'class Clipper:\n    def __init__(self, max_norm):\n        self.max_norm = max_norm\n\n    def step(self, grads):\n        return clip_grad(grads, self.max_norm)\n'),
    "plotting/__init__.py": '"""Plotting package."""\n',
    "plotting/plot.py": '"""Plotting helpers for training curves."""\n\n\ndef plot_curve(xs, ys):\n    return list(zip(xs, ys))\n',
    "tests/test_clip.py": "from clipping.clip import clip_grad\n\n\ndef test_clip():\n    assert clip_grad([1], 1)\n",
    "docs/DECISIONS.md": ("# Decision log\nDecisions.\n\n## D1. Fixed clipping threshold (2026-10-30; status: superseded by D2)\n- **Decision:** clip at 1.0.\n\n"
                          "## D2. Adaptive gradient clipping (2026-10-31; status: accepted)\n- **Decision:** scale the threshold with the data.\n\n"
                          "## D3. Plot style (2026-10-31; status: accepted)\n- **Decision:** a colourblind palette for plots.\n"),
    "docs/RESULTS.md": "# Results\n\n## 1. Clipping stabilises training (2026-10-31)\nLoss spikes vanish once the norm is clipped.\n",
}


@case("python-graph", "5.24")
def o48_pack_composes_a_budgeted_orientation_brief():
    """pack QUERY: files, signatures, fields, live-first decisions/results/facts, tests, recent commits, never over budget (O48)"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, PACK_FILES)
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "update generated files")
        p = docmap(root, "pack", "clipping", "--budget", "900")
        out = p.stdout
        expect(p.returncode == 0 and len(out) // 4 <= 900, "pack stays within --budget", p)
        expect("clipping/clip.py" in out and "clip_grad" in out and "class Clipper" in out, "pack lists the matching files and their signatures", p)
        expect("Clipping stabilises training" in out and "D2" in out and "Adaptive gradient clipping" in out, "pack lists matching decisions and results", p)
        expect("D1" in out and "SUPERSEDED by D2" in out, "pack flags a superseded decision", p)
        expect("clip_norm" in out, "pack lists matching rows of the facts table", p)
        expect("tests/test_clip.py" in out and "Recent commits" in out, "pack names the tests that import the files and the recent commits", p)
        expect("plotting" not in out and "plot_curve" not in out and "D3" not in out, "pack leaves out the unrelated subsystem", p)
        p = docmap(root, "pack", "clipping", "--budget", "120")
        expect(p.returncode == 0 and 0 < len(p.stdout) // 4 <= 120, "pack never exceeds a small budget", p)
        p = docmap(root, "pack", "clip", "--budget", "900")
        expect("clip_grad" in p.stdout and "Adaptive gradient clipping" in p.stdout, "pack matches word stems and identifier parts (clip: clip_grad, clipping)", p)
        p = docmap(root, "pack", "max_norm", "--budget", "1200")
        expect("max_norm" in p.stdout and "W clipping/clip.py:10" in p.stdout and "R clipping/clip.py:13" in p.stdout, "pack shows reads and writes of a query word that is a field", p)
        p = docmap(root, "pack", "--files", "clipping/clip.py", "--budget", "900")
        expect(p.returncode == 0 and "clip_grad" in p.stdout and "tests/test_clip.py" in p.stdout and "plotting" not in p.stdout,
               "pack --files seeds the pack with those paths and needs no query", p)
        p = docmap(root, "pack", "zzzzqq")
        expect(p.returncode == 0 and "nothing matched" in p.stdout, "pack says so when nothing matches", p)
        p = docmap(root, "pack")
        expect(p.returncode != 0, "pack without a query or --files fails with the usage", p)


@case("python-impl", "5.17.0")
def docmap_version_equals_plugin_version():
    """docmap version equals plugin version"""
    dv = re.search(r'^DOCMAP_VERSION = "([\d.]+)"', DOCMAP.read_text(encoding="utf-8"), re.M).group(1)
    pv = json.loads((SKILL_DIR.parents[1] / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    expect(dv == pv, f"DOCMAP_VERSION {dv} equals plugin.json's version {pv} (O35: bump both in every release)")


@case("python-impl", "6.0.0")
def package_layout_and_launcher():
    """docmap is a launcher plus a package of modules under 700 lines; both carry the same DOCMAP_VERSION"""
    launcher = DOCMAP.read_text(encoding="utf-8")
    pkg = DOCMAP.with_name("docmap")
    expect(pkg.is_dir() and (pkg / "__init__.py").exists(), "scripts/docmap/ is a package next to the launcher scripts/docmap.py")
    expect(len(launcher.splitlines()) < 40, f"the launcher stays short ({len(launcher.splitlines())} lines, under 40)")
    long = {f.name: n for f in sorted(pkg.glob("*.py")) if (n := len(f.read_text(encoding="utf-8").splitlines())) > 700}
    expect(not long, "no docmap module is over 700 lines" + (f": {long}" if long else ""))
    lv = re.search(r'^DOCMAP_VERSION = "([\d.]+)"', launcher, re.M)
    pv = re.search(r'^DOCMAP_VERSION = "([\d.]+)"', (pkg / "ctx.py").read_text(encoding="utf-8"), re.M)
    expect(bool(lv and pv and lv.group(1) == pv.group(1)),
           f"the launcher's DOCMAP_VERSION ({lv and lv.group(1)}) equals the package's ({pv and pv.group(1)})")


@case("python-impl", "6.0.0")
def installed_package_runs_from_any_cwd():
    """a project's tools/docmap.py + tools/docmap/ run from the project root, by absolute path from elsewhere and by path as a module"""
    with tempfile.TemporaryDirectory() as tmp:
        root, elsewhere = Path(tmp) / "proj", Path(tmp) / "elsewhere"
        root.mkdir(); elsewhere.mkdir()
        fixture(root, {})
        install_docmap(root / "tools")
        expect(not list((root / "tools").rglob("__pycache__")), "the helper copies no __pycache__ into the project")
        p = subprocess.run([sys.executable, "tools/docmap.py", "update"], cwd=root, capture_output=True, text=True)
        expect(p.returncode == 0 and (root / "docs/MAP.md").exists(), "tools/docmap.py update works inside the project", p)
        p = subprocess.run([sys.executable, str(root / "tools/docmap.py"), "where", "add"], cwd=root, capture_output=True, text=True)
        expect(p.returncode == 0 and "demo/core.py" in p.stdout, "tools/docmap.py by absolute path finds a definition", p)
        # run from a folder that holds no docmap files: the project is the cwd, the script is far away
        p = subprocess.run([sys.executable, str(root / "tools/docmap.py"), "stats"], cwd=elsewhere, capture_output=True, text=True)
        expect(p.returncode == 0, "the launcher finds its package whatever the cwd is", p)
        (root / "tools/docmap/ctx.py").unlink()
        p = subprocess.run([sys.executable, "tools/docmap.py", "check"], cwd=root, capture_output=True, text=True)
        expect(p.returncode != 0, "a project that copied only the launcher fails instead of running half a docmap", p)
        probe = ("import importlib.util, sys; s = importlib.util.spec_from_file_location('docmap', sys.argv[1]); m = importlib.util.module_from_spec(s); "
                 "s.loader.exec_module(m); print(all(callable(getattr(m, n, None)) for n in ('main', 'tracked_files', 'code_dirs', 'folder_table', 'id_scope')), m.DOCMAP_VERSION)")
        p = subprocess.run([sys.executable, "-c", probe, str(DOCMAP)], cwd=root, capture_output=True, text=True)
        expect(p.stdout.startswith("True ") and p.returncode == 0, "importing the launcher by path exposes the package's public names", p)



@case("python-impl", "6.0.0")
def skill_lists_every_package_module():
    """SKILL.md's download list (for harnesses that see only SKILL.md) names every module of scripts/docmap/, and no other"""
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"for `(__init__[^`]*)`", skill)
    listed = set(m.group(1).split()) if m else set()
    present = {f.stem for f in (DOCMAP.parent / "docmap").glob("*.py")}
    expect(listed == present, f"SKILL.md lists the package modules: missing {sorted(present - listed)}, extra {sorted(listed - present)}")


@case("python-impl", "6.1.0")
def experiments_template_suggests_a_variant_registry():
    """O50: the experiments module suggests one table of variants that every script reads, before the second variant exists"""
    text = (SKILL_DIR / "templates/other-docs.md").read_text(encoding="utf-8")
    expect("Variant registry" in text and "one row per variant" in text, "templates/other-docs.md describes the variant registry")
    expect("variant registry" in (SKILL_DIR / "references/modules.md").read_text(encoding="utf-8"), "the experiments row of modules.md points to it")

@case("python-impl", "6.2.1")
def package_passes_pyflakes_rules():
    """Projects lint their tools/ folder (ruff, pyflakes rules): the copied docmap package must pass `ruff check --select F` (skipped when ruff is missing)"""
    probe = subprocess.run([sys.executable, "-m", "ruff", "--version"], capture_output=True, text=True)
    if probe.returncode != 0:
        skip("ruff not installed")
        return
    p = subprocess.run([sys.executable, "-m", "ruff", "check", "--no-cache", "--select", "F", str(DOCMAP.parent / "docmap"), str(DOCMAP)], capture_output=True, text=True)
    expect(p.returncode == 0, "the docmap package passes ruff's pyflakes rules", p)


@case("lifecycle", "6.3.0")
def o56_readme_needs_a_status_line_and_a_status_link():
    """O56: the top-level README is in the staleness net (a Status line, plain or as an HTML comment) and links STATUS instead of restating it"""
    stamp_today = today.isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"README.md": "# Demo\n\nA demo project. It works and the port is done.\n"})
        docmap(root, "update")
        out = docmap(root, "check").stdout
        expect("README.md: no Status line" in out, "O56: a README without a Status line warns", docmap(root, "check"))
        expect("README.md: does not link docs/STATUS.md" in out, "O56: a README that does not link STATUS warns (it says why: the README points to STATUS)")
        (root / "README.md").write_text(f"<!-- Status: current (verified {stamp_today}) -->\n# Demo\n\nProject state: [STATUS](docs/STATUS.md).\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("README.md" not in p.stdout, "O56: an HTML-comment Status line and a STATUS link silence both warnings", p)
        (root / "README.md").write_text("<!-- Status: current (verified 2020-01-01) -->\n# Demo\n\nProject state: [STATUS](docs/STATUS.md).\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("README.md: last verified" in p.stdout, "O56: the date in an HTML-comment Status line is read (an old one warns)", p)
        (root / "README.md").write_text(f"# Demo\nStatus: current (verified {stamp_today})\n\nSee `docs/STATUS.md` (not a link).\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("README.md: no Status line" not in p.stdout and "README.md: does not link" in p.stdout,
               "O56: the plain Status line is accepted; a backticked mention of STATUS is not a link", p)
        (root / "docmap.toml").write_text("readme_status_link = false\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("README.md" not in p.stdout, "O56: readme_status_link = false silences the link check", p)


@case("core", "6.3.0")
def o55_runs_add_import_and_the_ledger():
    """O55: `runs add` and `runs import` keep one ledger of cluster runs; `runs` merges it with local manifests into RUNS.md"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docmap.toml": '[runs]\nmanifests = "outputs/**/manifest.json"\ncolumns = {run = "run_id", commit = "commit", note = "note"}\n'})
        sha = sh(root, "git", "rev-parse", "HEAD").stdout.strip()
        ledger = root / "docs/runs/remote.jsonl"
        recs = lambda: [json.loads(ln) for ln in ledger.read_text(encoding="utf-8").splitlines()] if ledger.exists() else []
        p = docmap(root, "runs", "add", "r2", "--path", "/scratch/r2", "--config", "nope.yaml", "--note", "keep")
        expect(p.returncode == 0 and "nope.yaml" in p.stderr, "O55: runs add warns about a --config that does not exist, and still adds", p)
        p = docmap(root, "runs", "add", "r1", "--path", "/scratch/r1", "--commit", sha, "--note", "first", "--set", "metrics.acc=0.9", "--set", "seed=3")
        r1 = next((r for r in recs() if r.get("run_id") == "r1"), {})
        expect(p.returncode == 0 and r1.get("path") == "/scratch/r1" and r1.get("commit") == sha and r1.get("metrics") == {"acc": "0.9"} and r1.get("seed") == "3",
               f"O55: runs add stores the id under the first column's key, the flags, and dotted --set keys as nested dicts ({r1})", p)
        expect([r["run_id"] for r in recs()] == ["r1", "r2"], "O55: the ledger is sorted by id")
        text = ledger.read_text(encoding="utf-8")
        p = docmap(root, "runs", "add", "r1", "--note", "second")
        r1 = next((r for r in recs() if r.get("run_id") == "r1"), {})
        expect(p.returncode == 0 and r1.get("note") == "second" and r1.get("path") == "/scratch/r1" and r1.get("commit") == sha and len(recs()) == 2,
               f"O55: re-adding an id merges fields and the given flag wins ({r1})", p)
        before = ledger.read_text(encoding="utf-8")
        expect(before != text and before.count("\n") == 2, "O55: re-adding does not duplicate the line")
        p = docmap(root, "runs", "add", "r3", "--path", "p3", "--commit", "deadbeefdeadbeef")
        expect(p.returncode != 0 and "r3" not in ledger.read_text(encoding="utf-8"), "O55: a --commit that is not in git is an error and nothing is written", p)
        p = docmap(root, "runs", "add", "r4")
        expect(p.returncode != 0, "O55: a new id needs --path", p)
        (root / "copied/a").mkdir(parents=True)
        (root / "copied/b").mkdir(parents=True)
        (root / "copied/a/manifest.json").write_text(json.dumps({"run_id": "r1", "commit": sha, "note": "from the manifest"}), encoding="utf-8")
        (root / "copied/b/manifest.json").write_text(json.dumps({"run_id": "r9", "commit": sha, "note": "nine"}), encoding="utf-8")
        p = docmap(root, "runs", "import", "copied", "--path-prefix", "cluster:/out")
        by_id = {r["run_id"]: r for r in recs()}
        expect(p.returncode == 0 and sorted(by_id) == ["r1", "r2", "r9"] and by_id["r1"]["note"] == "second" and by_id["r9"]["note"] == "nine",
               f"O55: runs import adds new runs and never overwrites a note already in the ledger ({by_id})", p)
        expect(by_id["r9"]["path"] == "cluster:/out/b", f"O55: runs import records --path-prefix + the manifest's folder ({by_id['r9'].get('path')})")
        (root / "outputs/x").mkdir(parents=True)
        (root / "outputs/x/manifest.json").write_text(json.dumps({"run_id": "r2", "commit": "abc"}), encoding="utf-8")
        p = docmap(root, "runs")
        table = (root / "docs/RUNS.md").read_text(encoding="utf-8") if (root / "docs/RUNS.md").exists() else ""
        rows = [ln for ln in table.splitlines() if re.match(r"\| r\d ", ln)]
        r2 = [ln for ln in rows if ln.startswith("| r2 ")]
        expect(p.returncode == 0 and len(rows) == 3 and len(r2) == 1, f"O55: runs merges the ledger into RUNS.md, one row per id ({rows})", p)
        expect(bool(r2) and "abc" in r2[0] and "keep" in r2[0] and "outputs/x" in r2[0],
               f"O55: a local manifest wins for its columns, the ledger's note is kept ({r2})")


@case("lifecycle", "6.3.0")
def o57_guide_paths_modules_and_index_are_checked():
    """O57: with a docs/guide folder, `check` warns about backticked paths and `python -m` modules that do not exist, and pages the guide index does not link"""
    stamp_today = today.isoformat()
    page = [
        "# Quickstart", f"Status: current (verified {stamp_today})", "",
        "Core: `demo/core.py` and `demo/`.",                       # 4: exists
        "Gone: `demo/missing.py`.",                                # 5: missing
        "Output: `outputs/run/log.jsonl`.",                        # 6: git-ignored
        "Placeholder: `<run>/log.jsonl`, `docs/guide/*.md`, `docs/{a,b}.md`.",   # 7
        "Link: `https://example.org/a/b.html`, command `python examples/q.py --out x`.",   # 8
        "Cluster: `cluster/run.sh`.",                              # 9: exempt
        "```bash", "python -m demo.core", "python -m demo.nothing", "python -m json.tool", "python -m demo", "```",   # 10-15: 12 is bad
        "Inline: `python -m demo.gone`.",                          # 16
    ]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"README.md": f"# Demo\nStatus: current (verified {stamp_today})\n\nState: [STATUS](docs/STATUS.md). Not there: `demo/gone.py`.\n",
                       ".gitignore": "outputs/\n", "docmap.toml": 'guide_path_exempt = ["cluster/*"]\n'})
        docmap(root, "update")
        p = docmap(root, "check")
        expect("does not exist in the repo" not in p.stdout and "python -m" not in p.stdout, "O57: without a docs/guide folder the paths and modules are not checked", p)
        (root / "docs/guide").mkdir(parents=True)
        (root / "docs/guide/quickstart.md").write_text("\n".join(page) + "\n", encoding="utf-8")
        (root / "docs/guide/extra.md").write_text(f"# Extra\nStatus: current (verified {stamp_today})\n", encoding="utf-8")
        (root / "docs/guide/README.md").write_text(f"# Guide\nStatus: current (verified {stamp_today})\n\n- [Quickstart](quickstart.md)\n", encoding="utf-8")
        sh(root, "git", "add", "-A")
        docmap(root, "update")
        p = docmap(root, "check")
        ws = [ln for ln in p.stdout.splitlines() if ln.startswith("warning:")]
        missing = sorted(re.findall(r"^warning: (\S+:\d+): names", "\n".join(ws), re.M))
        expect(missing == ["README.md:4", "docs/guide/quickstart.md:5"],
               f"O57: only the missing backticked paths warn (not existing, git-ignored, placeholder, glob, URL, command, exempt ones) ({missing})", p)
        modules = sorted(re.findall(r"^warning: (\S+:\d+): `python -m (\S+)`", "\n".join(ws), re.M))
        expect(modules == [("docs/guide/quickstart.md:12", "demo.nothing"), ("docs/guide/quickstart.md:16", "demo.gone")],
               f"O57: a missing `python -m` module of the repo warns, a repo module and stdlib json.tool do not ({modules})", p)
        expect(any("docs/guide/README.md: does not link docs/guide/extra.md" in w for w in ws) and not any("quickstart.md" in w and "does not link" in w for w in ws),
               "O57: a page the guide's README does not link warns", p)
        (root / "docs/guide/README.md").write_text(f"# Guide\nStatus: current (verified {stamp_today})\n\n- [Quickstart](quickstart.md)\n- [Extra](extra.md#top)\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("does not link docs/guide" not in p.stdout, "O57: every page linked from the guide README: no index warning", p)



@case("lifecycle", "6.3.0")
def o57_guide_checks_stay_quiet_on_a_real_guide():
    """O57 trial on the DendroGrad guide (90 warnings at first): package-relative paths, bare output names, paths under a
    folder the repo does not have, and an index that names its pages in inline code raise nothing"""
    stamp_today = today.isoformat()
    page = [
        "# Glossary", f"Status: current (verified {stamp_today})", "",
        "Engine: `core.py` in `g/`, written `g/core.py` or package-relative `core.py`.",     # 4: exist
        "Package-relative: `sub/deep.py` and `sub/`.",                    # 5: under src/pkg/: exist by suffix
        "Run output: `summary.json`, `run/train_stdout.txt`, ratio `F1/F0`.",   # 6: bare name, unknown first folders
        "Gone: `sub/gone.py`.",                                           # 7: known folder, missing file: warns
    ]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"README.md": f"# Demo\nStatus: current (verified {stamp_today})\n\nState: [STATUS](docs/STATUS.md).\n",
                       "src/pkg/__init__.py": '"""Pkg."""\n', "src/pkg/sub/__init__.py": '"""Sub."""\n',
                       "src/pkg/sub/deep.py": '"""Deep."""\n'})
        (root / "docs/guide/howto").mkdir(parents=True)
        (root / "docs/guide/glossary.md").write_text("\n".join(page) + "\n", encoding="utf-8")
        (root / "docs/guide/howto/run.md").write_text(f"# Run\nStatus: current (verified {stamp_today})\n", encoding="utf-8")
        (root / "docs/guide/README.md").write_text(f"# Guide\nStatus: current (verified {stamp_today})\n\n| Page | Goal |\n|---|---|\n"
                                                   "| `glossary.md` | terms |\n| `howto/run.md` | run it |\n", encoding="utf-8")
        sh(root, "git", "add", "-A")
        docmap(root, "update")
        p = docmap(root, "check")
        ws = [ln for ln in p.stdout.splitlines() if ln.startswith("warning:")]
        missing = sorted(re.findall(r"^warning: (\S+:\d+): names", "\n".join(ws), re.M))
        expect(missing == ["docs/guide/glossary.md:7"],
               f"O57: only the missing file under a known folder warns; package-relative paths, bare names and unknown first folders do not ({missing})", p)
        expect(not any("does not link" in w for w in ws), "O57: an index naming its pages in inline code counts as linking them", p)


def map_fixture(root: Path, folders: dict[str, int], config: str, extra: dict[str, str] | None = None) -> str:
    """Write `folders` ({folder: number of code files}), a README for each, and docmap.toml; return docs/MAP.md after `update`."""
    files = {"docmap.toml": config, **(extra or {})}
    for d, n in folders.items():
        name = d.replace("/", "_")
        files[f"{d}/README.md"] = f"# {d}/\n\nFolder {d}.\n"
        files.update({f"{d}/{name}_{i}.py": f'"""File {i}."""\n' for i in range(n)})
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    sh(root, "git", "init", "-q")
    sh(root, "git", "add", "-A")
    docmap(root, "update")
    return (root / "docs/MAP.md").read_text(encoding="utf-8")


@case("core", "6.4.0")
def map_collapses_the_largest_folder_above_the_cap():
    """MAP.md above map_files_max collapses only the largest folders until the listed files fit, not the whole map"""
    with tempfile.TemporaryDirectory() as tmp:
        m = map_fixture(Path(tmp), {"big": 100, "mid": 40, "small": 20}, "map_files_max = 150\n")
        expect("60 of 160 code files listed; 1 folder collapsed" in m, "map note says 60 of 160 listed and 1 folder collapsed")
        expect("big_0.py" not in m and "(100 code files: see `big/README.md`)" in m, "the 100-file folder is one line with its count and README")
        expect(len(re.findall(r"`mid_\d+\.py`", m)) == 40 and len(re.findall(r"`small_\d+\.py`", m)) == 20,
               "the files of the folders that fit are still listed")


@case("core", "6.4.0")
def map_collapse_order_is_deterministic():
    """ties collapse the deeper folder first, then by path; regenerating gives the same MAP.md"""
    folders = {"b": 50, "a": 50, "x/deep": 50}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        m1 = map_fixture(root, folders, "map_files_max = 100\n")
        expect("(50 code files: see `x/deep/README.md`)" in m1 and "`a_0.py`" in m1 and "`b_0.py`" in m1,
               "a tie between three equal folders collapses the deepest one first")
        (root / "docs/MAP.md").unlink()
        docmap(root, "update")
        expect((root / "docs/MAP.md").read_text(encoding="utf-8") == m1, "a second run writes an identical MAP.md")
        (root / "docmap.toml").write_text("map_files_max = 50\n", encoding="utf-8")
        docmap(root, "update")
        m2 = (root / "docs/MAP.md").read_text(encoding="utf-8")
        expect("`b_0.py`" in m2 and "`a_0.py`" not in m2 and "see `a/README.md`" in m2 and "see `x/deep/README.md`" in m2,
               "equal folders at the same depth collapse in path order (a before b)")


@case("core", "6.4.0")
def map_collapses_every_folder_when_the_cap_demands_it():
    """a cap no folder set can meet gives the folders-only shape: no file lines, every folder one line"""
    with tempfile.TemporaryDirectory() as tmp:
        m = map_fixture(Path(tmp), {"a": 5, "b": 4, "c/d": 3}, "map_files_max = 0\n",
                        {"top.py": '"""Top-level script."""\n'})
        expect("0 of 13 code files listed; 4 folders collapsed" in m, "map note says 0 of 13 listed and 4 folders collapsed")
        expect(not re.findall(r"^\s*- `[^`]+\.py`", m, re.M), "no code file is listed")
        expect(all(f"see `{d}/README.md`" in m for d in ("a", "b", "c/d")) and "- **`.`** (1 files) — repo root" in m,
               "every folder and the repo root keep one line")


@case("core", "6.4.0")
def map_depth_applies_before_the_size_rule():
    """map_depth collapses deeper folders into counts first; the size rule then counts only the files still listed"""
    with tempfile.TemporaryDirectory() as tmp:
        m = map_fixture(Path(tmp), {"a": 30, "a/sub": 30, "b": 40, "c": 40}, "map_files_max = 100\nmap_depth = 1\n")
        expect("70 of 140 code files listed; 1 folder collapsed" in m, "map note counts the depth-hidden files as not listed")
        expect("a/`** (1 folder, 60 files)" in m and "a_sub" not in m, "a's subfolder is a count, as with map_depth alone")
        expect("(40 code files: see `b/README.md`)" in m and "`c_0.py`" in m and "`a_0.py`" in m,
               "b (first of the tied 40-file folders) collapses; a and c stay expanded")


# ---------------------------------------------------------------- the public module (export a public tree from a private repo)
def public_fixture(tmp: str, toml: str, extra: dict[str, str] | None = None) -> tuple[Path, Path]:
    """(private repo, folder for the public repo) under a temp dir; the public folder is not created."""
    root, pub = Path(tmp) / "priv", Path(tmp) / "pub"
    root.mkdir()
    fixture(root, {"README.md": "# Demo\n\nA demo.\n", ".gitignore": "AGENTS.local.md\n", "docmap.toml": toml, **(extra or {})})
    return root, pub


def public_repo(pub: Path, files: dict[str, bytes]) -> None:
    """A public repository with one commit holding `files`."""
    pub.mkdir()
    for a in (("init", "-q"), ("config", "user.email", "t@t"), ("config", "user.name", "t")):
        sh(pub, "git", *a)
    for rel, data in files.items():
        (pub / rel).parent.mkdir(parents=True, exist_ok=True)
        (pub / rel).write_bytes(data)
    sh(pub, "git", "add", "-A")
    sh(pub, "git", "commit", "-qm", "first")


def pub_tree(pub: Path) -> dict[str, bytes]:
    return {p.relative_to(pub).as_posix(): p.read_bytes() for p in pub.rglob("*") if p.is_file() and ".git" not in p.relative_to(pub).parts}


PUBLIC_TOML = '[public]\ninclude = ["demo/**", "README.md"]\n'


@case("git", "6.5.0")
def public_module_is_off_without_config():
    """public: without [tool.docmap.public] nothing changes in `check`, and `export` says how to configure the module"""
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, "")
        p = docmap(root, "check")
        expect("public" not in p.stdout.lower(), "public: check says nothing about the module when it is not configured", p)
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect(p.returncode != 0 and "tool.docmap.public" in p.stdout + p.stderr and "include" in p.stdout + p.stderr,
               "public: export without the table fails and shows the configuration to add", p)
        expect(not pub.exists(), "public: nothing is created without the table")


@case("git", "6.5.0")
def public_dry_run_prints_the_plan_and_writes_nothing():
    """public: --dry-run lists added, changed and removed files and the binary files nothing could check, for a folder that may not be a repo; writes nothing"""
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, PUBLIC_TOML, {"demo/blob.bin": "x"})
        (root / "demo/blob.bin").write_bytes(b"\x00\x01\x02 secret?")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "blob")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        out = p.stdout
        expect(p.returncode == 0 and "  + demo/adapter.py" in out and "  + README.md" in out and "AGENTS.md" not in out and "docs/" not in out,
               "public: a dry run into a folder that does not exist lists every included file as added and nothing outside the allowlist", p)
        expect(not pub.exists(), "public: a dry run does not create the folder")
        old_core = b'"""Pure arithmetic core."""\n\n\ndef add(a: int, b: int) -> int:\n    return a + b\n'
        public_repo(pub, {"demo/core.py": b"changed\n", "demo/adapter.py": (root / "demo/adapter.py").read_bytes(), "stale.txt": b"old\n", "demo/core_old.py": old_core})
        before = pub_tree(pub)
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        out = p.stdout
        expect(p.returncode == 0 and "  ~ demo/core.py" in out and "  - stale.txt" in out and "  - demo/core_old.py" in out and "  + demo/__init__.py" in out
               and "  + demo/adapter.py" not in out and "  ~ demo/adapter.py" not in out,
               "public: the plan marks changed (~), removed (-) and added (+) files compared with the folder, unchanged ones not at all", p)
        expect("binary files, not checked" in out and "demo/blob.bin" in out, "public: binary files are listed as not checked", p)
        expect(pub_tree(pub) == before, "public: a dry run leaves the public folder as it was")


@case("git", "6.5.0")
def public_leak_check_finds_each_kind_and_leak_allow_silences():
    """public: the leak check finds private doc names, broken outside links, ids of families the repo defines, machine paths, people and extra patterns"""
    readme = ("# Demo\n\nSee docs/STATUS.md for the state.\nRead [missing](docs/guide/missing.md) and [core](demo/core.py).\n"
              "Decision D2 chose this.\nData lives in /srv/secretdata/proj and /Users/alice/work.\nThanks to Zoltan Quux.\nMarker TODO-private here.\n")
    toml = PUBLIC_TOML + 'people = ["Zoltan Quux"]\nleak_patterns = ["TODO-private"]\n'
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, toml, {"README.md": readme})
        (root / "AGENTS.local.md").write_text("# Local\n- data: /srv/secretdata/proj\n", encoding="utf-8")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        out = p.stdout
        for line in ("README.md:3: private doc: docs/STATUS.md", "README.md:4: broken link: docs/guide/missing.md", "README.md:5: internal id: D2",
                     "README.md:6: machine path: /srv/secretdata/proj", "README.md:6: machine path: /Users/alice", "README.md:7: person: Zoltan Quux",
                     "README.md:8: leak pattern: TODO-private"):
            expect(line in out, f"public: finds `{line}`", p)
        expect(p.returncode == 1 and "demo/core.py:" not in out and "README.md:4: broken link: demo/core.py" not in out,
               "public: a dry run with leaks exits 1; a link to an exported file is fine", p)
        p = docmap(root, "check")
        expect("warning: public export would leak: README.md:3: private doc: docs/STATUS.md" in p.stdout, "public: check shows the same findings as warnings", p)
        (root / "docmap.toml").write_text(toml + 'leak_allow = ["README.md:D2", "(?:docs/STATUS.md)", "/Users/.*"]\n', encoding="utf-8")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        out = p.stdout
        expect("internal id: D2" not in out and "private doc: docs/STATUS.md" not in out and "/Users/alice" not in out and "person: Zoltan Quux" in out,
               "public: leak_allow (glob:regex and plain regex) silences only the findings it matches", p)


@case("git", "6.5.0")
def public_internal_ids_count_only_for_families_the_repo_defines():
    """public: a repo without a decisions file never flags 'D3'; the private docs themselves are findings when the allowlist includes them"""
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, PUBLIC_TOML, {"README.md": "# Demo\n\nCompare D3 and R4.\n"})
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect("internal id: D3" in p.stdout, "public: a repo with a decisions file flags D ids", p)
        sh(root, "git", "rm", "-q", "docs/DECISIONS.md")
        sh(root, "git", "commit", "-qm", "no decisions")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect(p.returncode == 0 and "internal id" not in p.stdout, "public: without a decisions file no D id is flagged", p)
        (root / "docmap.toml").write_text('[public]\ninclude = ["docs/**", "README.md"]\n', encoding="utf-8")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect(p.returncode == 1 and "docs/STATUS.md:1: private doc" in p.stdout and "docs/WORKLOG.md:1: private doc" in p.stdout,
               "public: exporting STATUS or WORKLOG itself is a finding", p)


@case("git", "6.5.0")
def public_private_blocks_are_dropped_and_unclosed_ones_are_errors():
    """public: lines between private:start and private:end are dropped from the export; an unclosed marker is a check error and stops export"""
    good = "# Demo\n\nPublic line.\n<!-- private:start -->\nState: [STATUS](docs/STATUS.md)\n<!-- private:end -->\nLast line.\n"
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, PUBLIC_TOML, {"README.md": good})
        public_repo(pub, {"keep.txt": b"k\n"})
        p = docmap(root, "export", "--to", str(pub))
        expect(p.returncode == 0, "public: a README whose private block holds the STATUS link exports without a leak", p)
        text = (pub / "README.md").read_text(encoding="utf-8") if (pub / "README.md").exists() else ""
        expect(text == "# Demo\n\nPublic line.\nLast line.\n", f"public: the block and its markers are dropped ({text!r})")
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, PUBLIC_TOML, {"README.md": "# Demo\n<!-- private:start -->\nx\n"})
        p = docmap(root, "check")
        expect(p.returncode == 1 and "error: README.md:2: private:start is never closed" in p.stdout, "public: check reports an unclosed marker as an error", p)
        public_repo(pub, {"keep.txt": b"k\n"})
        p = docmap(root, "export", "--to", str(pub))
        expect(p.returncode == 1 and "never closed" in p.stdout + p.stderr and pub_tree(pub) == {"keep.txt": b"k\n"},
               "public: export stops on an unclosed marker and writes nothing", p)


@case("git", "6.5.0")
def public_export_refuses_a_dirty_tree_and_leaks():
    """public: a real export needs a clean working tree and no leak findings, and writes nothing otherwise"""
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, PUBLIC_TOML)
        public_repo(pub, {"keep.txt": b"k\n"})
        (root / "demo/core.py").write_text('"""Changed."""\n', encoding="utf-8")
        p = docmap(root, "export", "--to", str(pub))
        expect(p.returncode == 1 and "uncommitted" in p.stdout + p.stderr and pub_tree(pub) == {"keep.txt": b"k\n"}, "public: a dirty working tree stops the export", p)
        sh(root, "git", "checkout", "--", "demo/core.py")
        (root / "README.md").write_text("# Demo\n\nSee docs/WORKLOG.md.\n", encoding="utf-8")
        sh(root, "git", "commit", "-qam", "leak")
        p = docmap(root, "export", "--to", str(pub))
        expect(p.returncode == 1 and "README.md:3: private doc: docs/WORKLOG.md" in p.stdout and "refused" in p.stdout and pub_tree(pub) == {"keep.txt": b"k\n"},
               "public: leak findings stop the export and write nothing", p)
        p = docmap(root, "export", "--to", str(Path(tmp) / "nogit"))
        expect(p.returncode == 1 and "git init" in p.stdout + p.stderr, "public: a folder that is not a git repository gets a git init hint", p)


@case("git", "6.5.0")
def public_export_replaces_the_tree_from_the_ref_and_never_publishes():
    """public: a real export writes the REF's files (not the working tree), applies renames, removes stale files, keeps .git, and only prints the git commands"""
    toml = '[public]\ninclude = ["demo/**", "README.md", "AGENTS.md"]\nexclude = ["demo/adapter.py"]\nrename = {"docs/public/AGENTS.md" = "AGENTS.md"}\n'
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, toml, {"docs/public/AGENTS.md": "# Demo\n\nSee CONTRIBUTING.md.\n"})
        sh(root, "git", "tag", "v1")
        (root / "demo/core.py").write_text('"""Pure arithmetic core, version two."""\n', encoding="utf-8")
        sh(root, "git", "commit", "-qam", "v2")
        public_repo(pub, {"stale.txt": b"old\n", "demo/adapter.py": b"old adapter\n"})
        commits = sh(pub, "git", "rev-list", "--count", "HEAD").stdout
        p = docmap(root, "export", "--to", str(pub), "--ref", "v1")
        tree = pub_tree(pub)
        expect(p.returncode == 0 and set(tree) == {"README.md", "AGENTS.md", "demo/__init__.py", "demo/README.md", "demo/core.py"},
               f"public: the folder holds exactly the export (stale and excluded files removed): {sorted(tree)}", p)
        expect(tree.get("AGENTS.md") == b"# Demo\n\nSee CONTRIBUTING.md.\n", "public: the rename wins over the included file of the same name")
        expect(b"version two" not in tree.get("demo/core.py", b""), "public: the content is the REF's, not the working tree's or HEAD's")
        expect((pub / ".git").is_dir(), "public: the public repository's .git is kept")
        out = p.stdout
        expect("git -C" in out and " add -A" in out and "commit -m" in out and "Release v1" in out and " tag v1" in out and " push " in out and "tests" in out,
               "public: the commands to publish are printed (add, commit, tag for a tag, push) with a reminder to run the tests", p)
        expect(sh(pub, "git", "status", "--porcelain").stdout.strip() != "", "public: the changes wait uncommitted in the public folder for the person")
        expect(sh(pub, "git", "rev-list", "--count", "HEAD").stdout == commits and sh(pub, "git", "tag").stdout.strip() == "",
               "public: the public repository has no new commit and no tag after the export")



@case("git", "6.9.0")
def o79_export_removes_the_public_table_from_an_exported_pyproject():
    """O79: pyproject.toml is exported, and [tool.docmap.public] (people, leak_patterns) lived in it: the export dropped the table
    and its leak check no longer flagged the configuration; a table it cannot drop cleanly stops the export"""
    pyproject = ('[project]\nname = "demo"\nversion = "0.1.0"\n\n[tool.docmap.public]\ninclude = ["demo/**", "pyproject.toml"]\n'
                 'people = ["Zoltan Quux"]\nleak_patterns = ["TODO-private"]\n\n[[tool.docmap.forbid]]\nsource = "demo.core"\nimports = ["json"]\nreason = "core stays pure"\n')
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, "", {"pyproject.toml": pyproject})
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect(p.returncode == 0 and "leaks: none found" in p.stdout and "tool.docmap.public" in p.stdout,
               "O79: a dry run is clean (the config is not a leak) and says the table is removed from the export", p)
        p = docmap(root, "check")
        expect("would leak" not in p.stdout, "O79: check does not warn about the configuration in pyproject.toml", p)
        public_repo(pub, {"keep.txt": b"k\n"})
        p = docmap(root, "export", "--to", str(pub))
        text = (pub / "pyproject.toml").read_text(encoding="utf-8") if (pub / "pyproject.toml").exists() else ""
        expect(p.returncode == 0 and "Zoltan" not in text and "TODO-private" not in text and "tool.docmap.public" not in text,
               f"O79: the exported pyproject.toml has no public table ({text!r})", p)
        expect('name = "demo"' in text and "[[tool.docmap.forbid]]" in text and 'reason = "core stays pure"' in text,
               "O79: the rest of pyproject.toml, tables after the public one included, is exported unchanged", p)
        (root / "pyproject.toml").write_text(pyproject.replace("[tool.docmap.public]\n", "[tool.docmap]\npublic.include = [\"demo/**\", \"pyproject.toml\"]\n"), encoding="utf-8")
        sh(root, "git", "commit", "-qam", "dotted")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect(p.returncode == 1 and "pyproject.toml" in p.stdout + p.stderr and "docmap.toml" in p.stdout + p.stderr,
               "O79: a public table that cannot be removed cleanly is an error that points to docmap.toml", p)


@case("git", "6.9.0")
def o80_private_doc_names_match_paths_and_links_not_bare_names():
    """O80: a tool's own cache file named STATUS.md gave 6 findings; now the status file's configured path (docs/STATUS.md) and links that
    resolve to it are findings, a bare name in code or prose is not"""
    files = {"demo/cache.py": '"""Cache."""\nCACHE = "~/.cache/tool/STATUS.md"   # not the project status\nOTHER = "/var/tool/docs/STATUS.md"\n',
             "docs/guide.md": "# Guide\n\nSee [the status](STATUS.md) and [the log](../docs/WORKLOG.md). The file STATUS.md in prose is fine.\n"}
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, '[public]\ninclude = ["demo/**", "docs/guide.md", "README.md"]\n', {**files, "README.md": "# Demo\n\nSee docs/STATUS.md and ./docs/DECISIONS.md.\n"})
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        out = p.stdout
        expect("demo/cache.py:" not in out, "O80: a STATUS.md name in code strings (a cache path, an absolute path) is not a private doc", p)
        expect("docs/guide.md:3: private doc: STATUS.md" in out and "docs/guide.md:3: private doc: ../docs/WORKLOG.md" in out,
               "O80: a Markdown link that resolves to the status or worklog file is a finding, in the form the link was written", p)
        expect("docs/guide.md:3: private doc: STATUS.md" in out and out.count("docs/guide.md:3: private doc") == 2,
               "O80: the bare name in prose adds no finding", p)
        expect("README.md:3: private doc: docs/STATUS.md" in out and "README.md:3: private doc: ./docs/DECISIONS.md" in out,
               "O80: the configured path itself (also behind ./) is still a finding", p)


@case("git", "6.9.0")
def o81_dry_run_worktree_plans_the_working_tree():
    """O81: every fix during the first dry runs needed a commit and a re-tag; --dry-run --worktree plans the working tree (tracked and
    untracked files), and a real export still takes exactly one commit"""
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, PUBLIC_TOML)
        (root / "demo/core.py").write_text('"""Core, edited."""\n\nTODO = "see docs/STATUS.md"\n', encoding="utf-8")
        (root / "demo/new.py").write_text('"""New, untracked."""\n', encoding="utf-8")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect(p.returncode == 0 and "demo/new.py" not in p.stdout, "O81: a plain dry run plans the committed tree: no leak, no untracked file", p)
        p = docmap(root, "export", "--to", str(pub), "--dry-run", "--worktree")
        expect(p.returncode == 1 and "demo/core.py:3: private doc: docs/STATUS.md" in p.stdout and "  + demo/new.py" in p.stdout and "working tree" in p.stdout,
               "O81: --worktree plans the working tree: the edited file's leak and the untracked file show", p)
        (root / "demo/core.py").write_text('"""Core, fixed."""\n', encoding="utf-8")
        p = docmap(root, "export", "--to", str(pub), "--dry-run", "--worktree")
        expect(p.returncode == 0 and "leaks: none found" in p.stdout and "nothing was written" in p.stdout and not pub.exists(),
               "O81: after the fix in the working tree the plan is clean, with nothing committed and nothing written", p)
        p = docmap(root, "export", "--to", str(pub), "--worktree")
        expect(p.returncode == 1 and "--dry-run" in p.stdout + p.stderr and not pub.exists(), "O81: --worktree without --dry-run is refused (a release is one commit)", p)
        p = docmap(root, "export", "--to", str(pub), "--dry-run", "--worktree", "--ref", "HEAD")
        expect(p.returncode == 1 and "--ref" in p.stdout + p.stderr, "O81: --worktree and --ref together are refused", p)


@case("lifecycle", "6.9.0")
def o82_check_resolves_links_to_a_public_rename():
    """O82: a doc written for the public layout links the rename target (docs/design_0.1.md); check failed it in the private repo,
    while linking the private path fails the export"""
    toml = ('[public]\ninclude = ["demo/**", "README.md"]\n'
            'rename = {"docs/public/design.md" = "docs/design_0.1.md", "docs/public/index.md" = "docs/index.md"}\n')
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, toml, {
            "README.md": f"# Demo\nStatus: current (verified {today.isoformat()})\n\nState: [STATUS](docs/STATUS.md). Design: [design](docs/design_0.1.md), [folder](docs/).\nGone: [x](docs/gone.md).\n",
            "docs/public/design.md": "# Design\n\nThe design.\n",
            "docs/public/index.md": "# Index\n\nSee [guide](guide.md) and [design](design_0.1.md); not [there](nothing.md).\n",
            "docs/guide.md": "# Guide\n\nThe guide.\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        broken = sorted(re.findall(r"^error: (\S+): broken link -> (\S+)", p.stdout, re.M))
        expect(broken == [("README.md", "docs/gone.md"), ("docs/public/index.md", "nothing.md")],
               f"O82: only the links that exist in neither layout are broken: a rename target resolves as its source, and a renamed page's links read from its public folder ({broken})", p)


@case("git", "6.9.0")
def o85_leak_check_flags_mentions_of_files_the_export_lacks():
    """O85: a folder README under an exported folder pointed at docs/ARCHITECTURE.md and tools/docmap.py, which the public repo lacks,
    and the leak check passed; it now flags a mention of a tracked file that is not in the export"""
    files = {"demo/README.md": "# demo/\n\nThe demo package; design in docs/ARCHITECTURE.md and docs/notes/design.md, code in demo/core.py.\nNot a file: docs/nothing.md. Bare ARCHITECTURE.md.\n",
             "docs/ARCHITECTURE.md": "# Architecture\n\nThe packages.\n", "docs/notes/design.md": "# Design\n\nNotes.\n"}
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, '[public]\ninclude = ["demo/**", "README.md", "docs/notes/**"]\n', files)
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        out = p.stdout
        expect("demo/README.md:3: private path: docs/ARCHITECTURE.md" in out, "O85: a mention of a tracked file the export lacks is a finding", p)
        expect(out.count("private path: ") == 1 and "leaks: 1 finding" in out,
               "O85: exported files, files the repo does not have and bare names are not", p)
        (root / "docmap.toml").write_text('[public]\ninclude = ["demo/**", "README.md", "docs/notes/**"]\nleak_allow = ["demo/README.md:docs/ARCHITECTURE.md"]\n', encoding="utf-8")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect(p.returncode == 0 and "private path" not in p.stdout, "O85: leak_allow accepts it", p)


@case("git", "6.9.0")
def o89_export_counts_and_removes_only_files_the_public_repo_keeps():
    """O89: '20 removed' when one file was removed in git: 19 were git-ignored __pycache__ files left by the release's test run;
    the summary and the removal skip what the public repository ignores"""
    with tempfile.TemporaryDirectory() as tmp:
        root, pub = public_fixture(tmp, '[public]\ninclude = ["demo/**", "README.md"]\nrename = {"docs/public/gitignore.txt" = ".gitignore"}\n', {"docs/public/gitignore.txt": "__pycache__/\n"})
        public_repo(pub, {"keep.txt": b"k\n"})
        p = docmap(root, "export", "--to", str(pub))
        expect(p.returncode == 0, "O89: the first export succeeds", p)
        sh(pub, "git", "add", "-A")
        sh(pub, "git", "commit", "-qm", "release")
        (pub / "demo/__pycache__").mkdir()
        (pub / "demo/__pycache__/core.cpython-312.pyc").write_bytes(b"\0pyc")
        (pub / "stale.txt").write_text("old\n", encoding="utf-8")
        p = docmap(root, "export", "--to", str(pub), "--dry-run")
        expect("1 removed" in p.stdout and "__pycache__" not in p.stdout and "  - stale.txt" in p.stdout,
               "O89: the plan counts only the file the public repo would lose, not its ignored files", p)
        p = docmap(root, "export", "--to", str(pub))
        expect(p.returncode == 0 and "1 removed" in p.stdout and not (pub / "stale.txt").exists() and (pub / "demo/__pycache__/core.cpython-312.pyc").exists(),
               "O89: a real export removes the stale file and leaves the ignored one alone", p)


@case("lifecycle", "6.9.0")
def o86_o88_guide_may_be_one_markdown_file_and_the_readme_can_be_the_guide():
    """O86, O88: guide_dir took only a folder with its README, so a project whose manual is one file (docs/guide.md), or is its README,
    could not switch the users checks on; guide_dir now names a folder or one Markdown file, and a configured one that is missing says so"""
    stamp_today = today.isoformat()
    guide = [f"# Manual", f"Status: current (verified {stamp_today})", "", "Real: `demo/core.py`. Gone: `demo/missing.py`.", "```bash", "python -m demo.nothing", "```"]
    readme = f"# Demo\nStatus: current (verified {stamp_today})\n\nState: [STATUS](docs/STATUS.md).\n\nGone: `demo/gone.py`.\n"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"README.md": readme, "docs/guide.md": "\n".join(guide) + "\n", "docmap.toml": 'guide_dir = "docs/guide.md"\n'})
        docmap(root, "update")
        p = docmap(root, "check")
        ws = "\n".join(ln for ln in p.stdout.splitlines() if ln.startswith("warning:"))
        expect("docs/guide.md:4: names `demo/missing.py`" in ws and "docs/guide.md:6: `python -m demo.nothing`" in ws and "README.md:6: names `demo/gone.py`" in ws,
               "O88: a one-file guide and the README are checked for backticked paths and python -m modules", p)
        expect("no README.md index" not in p.stdout and "does not link" not in ws, "O88: a one-file guide needs no index", p)
        (root / "docmap.toml").write_text('guide_dir = "README.md"\n', encoding="utf-8")
        p = docmap(root, "check")
        ws = "\n".join(ln for ln in p.stdout.splitlines() if ln.startswith("warning:"))
        expect("README.md:6: names `demo/gone.py`" in ws and "docs/guide.md" not in ws and "no README.md index" not in p.stdout,
               "O86: guide_dir = README.md turns the checks on for a README that is the guide, with no docs/guide folder", p)
        (root / "docmap.toml").write_text('guide_dir = "docs/manual"\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("guide_dir" in p.stdout and "docs/manual" in p.stdout and "does not exist" in p.stdout,
               "O86: a configured guide_dir that does not exist warns instead of switching the checks off silently", p)


@case("core", "6.6.0")
def o59_an_upgraded_package_keeps_its_readme():
    """O59: replacing tools/docmap/ on an upgrade (rm -rf, cp -r) left no purpose paragraph, so update wrote a TODO stub
    and check failed; the package now ships its README"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"tools/README.md": "# tools/\n\nProject tools.\n"}, commit=False)
        install_docmap(root / "tools")
        sh(root, "git", "add", "-A")
        r = subprocess.run([sys.executable, "tools/docmap.py", "update"], cwd=root, capture_output=True, text=True)
        readme = root / "tools/docmap/README.md"
        expect(readme.is_file() and "TODO(docmap)" not in readme.read_text(encoding="utf-8"),
               "O59: a fresh copy of the package carries its README (no TODO stub after update)", r)
        p = subprocess.run([sys.executable, "tools/docmap.py", "check"], cwd=root, capture_output=True, text=True)
        expect("tools/docmap/README.md" not in p.stdout, "O59: check has nothing to say about tools/docmap/README.md", p)


@case("core", "6.6.0")
def o60_the_read_budget_is_a_tripwire_once_accepted():
    """O60: a growing project met read_total_max_tokens only by collapsing its map to 53 of 649 files; `stats --accept`
    records the accepted size, and check warns only on growth past it (read_growth_max), never advising a tiny map"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docmap.toml": "read_max_tokens = 40\nread_total_max_tokens = 60\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect("session start total" in p.stdout and "stats --accept" in p.stdout and "trim AGENTS.md" in p.stdout,
               "O60: over the total budget, the warning says trim the other files first, then accept the size", p)
        expect("lower `map_files_max`" not in p.stdout, "O60: no advice to lower map_files_max", p)
        a = docmap(root, "stats", "--accept")
        expect(a.returncode == 0 and "accepted" in a.stdout, "O60: stats --accept records the size", a)
        sh(root, "git", "add", "-A")
        p = docmap(root, "check")
        expect("session start total" not in p.stdout and "docs/MAP.md: about" not in p.stdout,
               "O60: after accepting, neither the total nor the map's own size warns", p)
        docmap(root, "update")
        expect("docmap:accepted-read-total" in (root / "docs/MAP.md").read_text(encoding="utf-8"),
               "O60: update keeps the accepted size in MAP.md")
        p = docmap(root, "check")
        expect("stale" not in p.stdout.lower() or "MAP.md" not in p.stdout, "O60: the marker does not make MAP.md stale", p)
        (root / "AGENTS.md").write_text((root / "AGENTS.md").read_text(encoding="utf-8") + "word " * 400, encoding="utf-8")
        p = docmap(root, "check")
        expect("grew more than read_growth_max" in p.stdout, "O60: growth past the accepted size warns again", p)

@case("core", "6.7.0")
def o63_o64_general_designs_and_pipelines_in_the_template():
    """O63, O64: the owner asked that every project's AGENTS.md carry the general-designs default and the pipeline rule"""
    tpl = rules_text()
    conv = rules_section("Conventions")
    expect("**Simplest first, general at the second case.**" in conv and "General designs that take their numbers from the data" not in conv,
           "O98 (owner, 2026-12-22): the simplest version first, general when the second real case arrives; it replaces O64's general by default")
    expect("measured quantities" in conv and "Variant of:" in conv and "own code" in conv,
           "O64, O98: numbers from measured quantities from the start, what is specific to a case in its own code, a second version declared")
    line = next((l for l in conv.splitlines() if "is a pipeline.**" in l), "")
    expect(all(k in line for k in ("one entry command", "previous stage's outputs", "health check", "friction log", "second time")),
           "O63: the pipeline rule names entry command, chained stages, per-stage health check, trigger and friction log")
    expect("[" not in line.split("**")[0], "O63: the pipeline rule is core (no [module] tag)")
    up = (SKILL_DIR / "references/upgrade.md").read_text(encoding="utf-8")
    expect("Since 6.7" in up and "is a pipeline" in up, "O63, O64: upgrade.md tells an upgrade to add both lines")


@case("core", "6.7.0")
def o62_the_ci_import_blocker_works():
    """O62: the conftest snippet in testing.md section 5 makes a package look uninstalled (import and find_spec) and unsets variables,
    without a None entry in sys.modules; the template carries the pre-push line"""
    text = (SKILL_DIR / "references/testing.md").read_text(encoding="utf-8")
    sec = text.split("## 5.", 1)[1]
    code = re.search(r"```python\n(.*?)```", sec, re.S).group(1)
    code = "\n".join(l[3:] if l.startswith("   ") else l for l in code.splitlines())
    probe = code + """
import importlib.util, sys
try:
    import sqlite3
    print("imported")
except ModuleNotFoundError as e:
    print("blocked", "CI_BLOCK_IMPORTS" in str(e))
print("spec", importlib.util.find_spec("sqlite3"), importlib.util.find_spec("json") is not None)
print("none-entry", any(v is None for k, v in sys.modules.items() if k.split(".")[0] == "sqlite3"))
print("env", os.environ.get("PF_EVAL_VAR"))
"""
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "probe.py"
        f.write_text(probe, encoding="utf-8")
        env = {**os.environ, "CI_BLOCK_IMPORTS": "sqlite3", "CI_UNSET_ENV": "PF_EVAL_VAR", "PF_EVAL_VAR": "set"}
        r = subprocess.run([sys.executable, str(f)], capture_output=True, text=True, env=env)
        expect("blocked True" in r.stdout and "spec None True" in r.stdout and "none-entry False" in r.stdout and "env None" in r.stdout,
               "O62: the blocker refuses the import, hides it from find_spec, leaves other packages and sys.modules alone, unsets the variable", r)
        env.pop("CI_BLOCK_IMPORTS"); env.pop("CI_UNSET_ENV")
        r = subprocess.run([sys.executable, str(f)], capture_output=True, text=True, env=env)
        expect("imported" in r.stdout and "env set" in r.stdout, "O62: without the variables, the snippet changes nothing", r)
    tpl = rules_text()
    expect("Before pushing code, run the tests under CI's conditions" in tpl and "section 5" in tpl, "O62: the template's Git section has the pre-push line")


@case("core", "6.7.0")
def warnings_are_grouped_by_who_acts_and_fix_can_fail():
    """6.7.0 (owner, Neon review): check groups warnings for the owner, to review, to fix; fix_as_errors fails only the fix group,
    never clock-driven or decision warnings, nor the local-file ones"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        status = ("# Status\nUpdated 2026-10-30.\n\n## Workstreams\n| Workstream | Where | State | Next |\n|---|---|---|---|\n"
                  "| B | `b/` | a | b | extra |\n")
        fixture(root, {"AGENTS.md": "# Demo\n\n" + "word " * 9000, "docs/STATUS.md": status,
                       "docs/notes.md": "# Notes\nStatus: current\n\nA note.\n", "AGENTS.local.example.md": "# Local\n- python: <path>\n"}, commit=False)
        docmap(root, "update")
        env = dict(os.environ); env.pop("CI", None)
        p = subprocess.run([*CMD, "check"], cwd=root, capture_output=True, text=True, env=env)
        out = p.stdout.splitlines()
        pos = lambda s: next((i for i, ln in enumerate(out) if s in ln), -1)
        expect(-1 < pos("-- for the owner") < pos("agents read it whole") < pos("-- review") < pos("Status current without a verified date")
               < pos("-- fix now") < pos("table under 'workstreams'"),
               "owner, review and fix groups each follow their header, in that order", p)
        expect(p.returncode == 0 and "to review" in p.stdout and "to fix" in p.stdout and "for the owner" in p.stdout.splitlines()[-1],
               "without fix_as_errors check passes, and the summary splits the warnings by group", p)
        (root / "docmap.toml").write_text("fix_as_errors = true\n", encoding="utf-8")
        p = subprocess.run([*CMD, "check"], cwd=root, capture_output=True, text=True, env=env)
        errs = [ln for ln in p.stdout.splitlines() if ln.startswith("error: ")]
        expect(p.returncode == 1 and any("table under 'workstreams'" in e and "(fix_as_errors)" in e for e in errs),
               "fix_as_errors turns a fix-group warning into an error", p)
        expect(not any("verified date" in e or "read it whole" in e or "AGENTS.local.md is missing" in e for e in errs)
               and "AGENTS.local.md is missing" in p.stdout,
               "review, owner and local-file warnings stay warnings under fix_as_errors", p)


@case("core", "6.7.0")
def history_does_not_cite_missing_decisions():
    """6.7.0 (Neon review): id_missing_exempt skips append-only history by default, as id_scan_exempt does"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/DECISIONS.md": "# Decisions\n\n## D1: one\nText.\n",
                       "docs/worklog/2026-01.md": "# 2026-01\n\nOld entry citing D99.\n",
                       "docs/notes.md": "# Notes\nStatus: current (verified 2999-01-01)\n\nSee D98.\n"}, commit=False)
        docmap(root, "update")
        p = docmap(root, "check")
        expect("cites D99" not in p.stdout and "cites D98" in p.stdout, "a worklog month is not checked for missing decisions; a live doc is", p)


@case("python-impl", "6.7.0")
def the_update_notice_finds_claude_code_installs():
    """6.7.0 (owner: his father never saw updates): the notice finds project-foundations installed through Claude Code and compares it
    with the project's foundations record; the record is a known key"""
    with tempfile.TemporaryDirectory() as tmp:
        root, home = Path(tmp) / "proj", Path(tmp) / "home"
        inst = Path(tmp) / "cache/project-foundations/99.1.0"
        (inst / "skills/project-foundations/scripts").mkdir(parents=True)
        (inst / "skills/project-foundations/scripts/docmap.py").write_text('DOCMAP_VERSION = "99.1.0"\n', encoding="utf-8")
        (home / ".claude-x/plugins").mkdir(parents=True)
        (home / ".claude-x/plugins/installed_plugins.json").write_text(json.dumps(
            {"version": 2, "plugins": {"project-foundations@some-marketplace": [{"scope": "user", "installPath": str(inst), "version": "99.1.0"}]}}),
            encoding="utf-8")
        install_docmap(root / "tools")
        (root / "AGENTS.md").write_text("# P\n\nA project.\n", encoding="utf-8")
        sh(root, "git", "init", "-q")
        env = dict(os.environ, HOME=str(home)); env.pop("CI", None); env.pop("CLAUDE_CONFIG_DIR", None); env.pop("PROJECT_FOUNDATIONS_DIR", None)
        run = lambda: subprocess.run([sys.executable, "tools/docmap.py", "check"], cwd=root, capture_output=True, text=True, env=env)
        p = run()
        expect("info: this project uses project-foundations" in p.stdout and "99.1.0" in p.stdout and "Claude Code (.claude-x)" in p.stdout,
               "the notice finds a Claude Code install through installed_plugins.json", p)
        (root / "docmap.toml").write_text('[foundations]\nversion = "99.2.0"\nmodules = ["core"]\n', encoding="utf-8")
        p = run()
        expect("99.1.0" not in p.stdout and "unknown config key" not in p.stdout,
               "a recorded foundations version at or past the install silences the notice; foundations is a known key", p)
        env["CI"] = "true"
        (root / "docmap.toml").write_text('[foundations]\nversion = "1.0.0"\n', encoding="utf-8")
        p = run()
        expect("info: this project uses" not in p.stdout, "no notice in CI", p)


@case("core", "6.7.0")
def changes_catalogue_covers_every_release():
    """6.7.0 (owner: upgrades were opaque): references/changes.md has a table for every release since 6.7.0, rows tagged auto/do/offer
    with a module; the upgrade report, ask points and record are in upgrade.md; STATUS has Waiting for the owner"""
    changes = (SKILL_DIR / "references/changes.md").read_text(encoding="utf-8")
    log = (SKILL_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
    versions = [v for v in re.findall(r"^## (\d+\.\d+\.\d+)", log, re.M) if version_key(v) >= version_key("6.7.0")]
    bad = []
    for v in versions:
        sec = changes.split(f"## {v}", 1)
        if len(sec) < 2 or "| Kind | Module | Change | How |" not in sec[1].split("\n## ", 1)[0]:
            bad.append(f"{v}: no table")
            continue
        rows = [r for r in sec[1].split("\n## ", 1)[0].splitlines() if r.startswith("| ") and not r.startswith(("| Kind", "|---"))]
        bad += [f"{v}: {r[:40]}" for r in rows if r.split("|")[1].strip() not in ("auto", "do", "offer") or not r.split("|")[2].strip()]
    expect(versions and not bad, f"changes.md: a Kind/Module table per release since 6.7.0, kinds auto/do/offer ({bad or 'all ' + str(len(versions))})")
    up = (SKILL_DIR / "references/upgrade.md").read_text(encoding="utf-8")
    expect(all(k in up for k in ("## The foundations record", "## When to act and when to ask", "**Done automatically**",
                                 "**Changed in your files**", "**You could ask for**", "**Declined earlier**", "references/changes.md")),
           "upgrade.md: foundations record, ask points and the four-part report")
    st = (SKILL_DIR / "templates/status.md").read_text(encoding="utf-8")
    tpl = rules_text()
    expect("## Waiting for the owner" in st and "carried forward" in st, "the STATUS template has Waiting for the owner, carried forward")
    expect("**Fail loudly; no silent fallbacks.**" in tpl and "belong to the project, not to whoever caused them" in tpl
           and "never re-date a doc or a Works row you did not verify" in tpl, "the AGENTS template has fail-loudly and warning ownership")


@case("core", "6.9.0")
def o76_template_git_and_ci_rules_learned_the_hard_way():
    """O76: pull with --rebase=merges (plain --rebase flattens a local --no-ff merge); run check after the last STATUS/WORKLOG
    edit (a per-clone pre-commit hook); pytest.importorskip before any import that pulls the blocked package in"""
    tpl = rules_text()
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    start = tpl.split("## Start of every session", 1)[1].split("\n## ", 1)[0]
    expect("git pull --rebase=merges" in start and "git pull --rebase=merges" in skill and "`git pull --rebase`" not in start + skill,
           "O76(1): the session start and SKILL.md's Defaults pull with --rebase=merges")
    git = rules_section("Git")
    expect("pre-commit" in git and "working tree" in git and "STATUS" in git, "O76(2): the Git section runs check after the last STATUS edit, hook optional")
    expect("importorskip` before any import" in git, "O76(3): the pre-push line puts importorskip before the imports")
    testing = (SKILL_DIR / "references/testing.md").read_text(encoding="utf-8").split("## 5.", 1)[1]
    expect("before any import that pulls the package in" in testing, "O76(3): testing.md section 5 says where importorskip goes")


@case("core", "6.9.0")
def o72_paired_components_agree_by_record():
    """O72: two components that must compute the same object drifted for days through a flag on one side and an exclusion list;
    the template carries the rule and testing.md section 6 the safeguards (contract record, justified exclusions, D entry
    for an option with an effect, paired agreement with a direction test, legacy key values)"""
    tpl = rules_text()
    conv = rules_section("Conventions")
    expect("**Two sides of one computation agree by record.**" in conv and "section 6" in conv, "O72: the Conventions rule, pointing at testing.md")
    text = (SKILL_DIR / "references/testing.md").read_text(encoding="utf-8")
    sec = text.split("## 6.", 1)[1] if "## 6." in text else ""
    expect(all(k in sec for k in ("field by field", "not classified", "Exclusion lists are claims", "D entry", "sign test", "legacy value")),
           "O72: testing.md section 6 holds the contract, exclusion, decision, paired-agreement and legacy-value safeguards")
    cons = (SKILL_DIR / "references/consolidation.md").read_text(encoding="utf-8")
    expect("**Exclusion lists.**" in cons, "O72: the consolidation checkpoint re-reads the exclusion lists")


@case("lifecycle", "6.9.0")
def o78_resolved_reviews_and_dated_records_retire_at_once():
    """O78: resolved reviews, dated one-off records and done plans stayed in docs/ for weeks because archive ran only at
    milestones; the template retires them in the commit that finishes them, and the plan of a merged branch is archived at merge"""
    tpl = rules_text()
    row = next((l for l in tpl.splitlines() if l.startswith("| resolve the last open finding of a review")), "")
    expect("historical (resolved" in row and "historical (record of" in row and "not at the next milestone" in row,
           "O78: a maintenance row retires a resolved review or a dated record in the same commit and archives it that session")
    done = next((l for l in tpl.splitlines() if l.startswith("| finish a line of work")), "")
    expect("archive --apply" in done and "merge" in done, "O78: finishing a line of work archives its plan (the lead, at a branch's merge)")
    other = (SKILL_DIR / "templates/other-docs.md").read_text(encoding="utf-8")
    expect("historical (record of <date>)" in other and "in the commit that resolves the last one" in other,
           "O78: other-docs.md gives reviews and dated records their retiring Status lines")
    # the Status forms the template asks for are read as retired by docmap
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/reviews/2026-12-01-audit.md": "# Audit\n\nStatus: historical (resolved 2026-12-19)\n",
                       "docs/smoke_2026-12-02.md": "# Smoke\n\nStatus: historical (record of 2026-12-02)\n"})
        p = docmap(root, "archive")
        expect("2026-12-01-audit.md" in p.stdout and "smoke_2026-12-02.md" in p.stdout, "O78: archive lists both as retired", p)


@case("core", "6.9.0")
def o83_test_tiers_are_an_offer_when_the_suite_is_a_gate():
    """O83: retrofit 8a made the slow tier a do; on a project whose default run is the release gate and documented to outside
    contributors the owner declined. Retrofit 8a, upgrade 6c and testing.md section 1 make it an offer there"""
    retro = (SKILL_DIR / "references/retrofit.md").read_text(encoding="utf-8")
    up = (SKILL_DIR / "references/upgrade.md").read_text(encoding="utf-8")
    testing = (SKILL_DIR / "references/testing.md").read_text(encoding="utf-8").split("## 2.", 1)[0]
    step = next((l for l in retro.splitlines() if l.startswith("8a.")), "")
    expect("release gate" in step and "offer, not a do" in step, "O83: retrofit 8a is an offer when the default run is the release gate")
    expect("an offer instead when the default run is the release gate" in up, "O83: upgrade 6c says the same")
    expect("Offer, do not impose" in testing and "outside contributors" in testing, "O83: testing.md section 1 explains when and why")


@case("core", "6.9.0")
def o90_tests_retire_with_their_subject_and_get_triaged():
    """O90 (owner, 2026-12-20): tests accumulate and many outlive the tool, diagnostic or experiment they guarded; retiring a
    subject retires its tests, and the consolidation checkpoint triages the backlog into contract/regression/scaffolding/duplicate"""
    tpl = rules_text()
    row = next((l for l in tpl.splitlines() if l.startswith("| retire a tool, diagnostic")), "")
    expect("tests-for" in row and "regression test" in row and "Part 3" in row, "O90: a maintenance row takes the tests with their subject")
    cons = (SKILL_DIR / "references/consolidation.md").read_text(encoding="utf-8")
    part = cons.split("## Part 3", 1)[1].split("\n## ", 1)[0] if "## Part 3" in cons else ""
    expect(all(k in part for k in ("*contract*", "*regression*", "*scaffolding*", "*duplicate*", "coverage", "never drop a regression test")),
           "O90: consolidation Part 3 has the four classes, the coverage evidence and the deletion rule")
    other = (SKILL_DIR / "templates/other-docs.md").read_text(encoding="utf-8")
    expect("## Tests" in other.split("Consolidation review", 1)[1], "O90: the consolidation review template has a Tests table")


TRIAGE_FILES = {
    "docs/DECISIONS.md": ("# Decision log\nDecisions.\n\n## D1. Use stdlib (2026-10-30; status: accepted)\n- **Decision:** stdlib only.\n\n"
                          "## D2. Old format (2026-10-30; status: superseded by D5)\n- **Decision:** csv.\n\n"
                          "## D3. Diagnostic X (2026-10-30; status: historical)\n- **Decision:** a one-off diagnostic.\n\n"
                          "## D5. New format (2026-11-02; status: accepted)\n- **Decision:** jsonl.\n"),
    "docs/plans/p.md": ("Status: current (verified 2026-12-01)\n\n# Plan\n\n## Open section\nStatus: current\nWork in progress.\n\n"
                        "## Closed section\nStatus: closed (2026-11-20)\nDone.\n"),
    "docs/plans/old.md": "Status: historical\n\n# Old plan\n\n## Part\nGone.\n",
    "demo/tool_x.py": '"""A tool."""\n',
    "tests/test_live.py": "# Serves: D1\n\n\ndef test_live():\n    assert 1\n",
    "tests/test_superseded.py": "# Serves: D2\n\n\ndef test_old_format():\n    assert 1\n",
    "tests/test_historical.py": "# Serves: D3\n\n\ndef test_diag():\n    assert 1\n",
    "tests/test_closed_section.py": "# Serves: docs/plans/p.md#closed-section\n\n\ndef test_closed():\n    assert 1\n",
    "tests/test_open_section.py": "# Serves: docs/plans/p.md#open-section\n\n\ndef test_open():\n    assert 1\n",
    "tests/test_old_doc.py": "# Serves: docs/plans/old.md\n\n\ndef test_old_doc():\n    assert 1\n",
    "tests/test_missing_id.py": "# Serves: D99\n\n\ndef test_gone():\n    assert 1\n",
    "tests/test_missing_file.py": "# Serves: docs/plans/nothing.md#x\n\n\ndef test_gone_file():\n    assert 1\n",
    "tests/test_missing_section.py": "# Serves: docs/plans/p.md#no-such-section\n\n\ndef test_gone_section():\n    assert 1\n",
    "tests/test_free_text.py": "# Serves: the old thing\n\n\ndef test_text():\n    assert 1\n",
    "tests/test_bare_one.py": "def test_bare_one():\n    assert 1\n",
    "tests/test_bare_two.py": "def test_bare_two():\n    assert 1\n",
}


def triage_lines(p: subprocess.CompletedProcess, kind: str) -> str:
    """The lines of one group of the `tests-triage` output (the block under the line that says `kind`), joined"""
    out, grab = [], False
    for ln in p.stdout.splitlines():
        if ln and not ln.startswith(" "):
            grab = kind in ln
        elif grab:
            out.append(ln)
    return "\n".join(out)


@case("python-graph", "6.10.0")
def o92_tests_triage_lists_tests_whose_serves_target_is_retired():
    """O92 (owner, 2026-12-20): a `Serves:` line in a test names what it guards; `tests-triage` lists the tests whose target is a
    superseded or historical decision, a closed plan section, a historical doc, or is missing; tests with no line are only counted"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, TRIAGE_FILES)
        p = docmap(root, "tests-triage")
        retired, missing, unread = (triage_lines(p, k) for k in ("subject retired", "does not exist", "not understood"))
        expect(p.returncode == 0, "tests-triage is info only: exit 0 with findings", p)
        expect("test_superseded.py" in retired and "superseded by D5" in retired, "a test serving a superseded decision is listed, with its replacement", p)
        expect("test_historical.py" in retired and "historical" in retired, "a test serving a historical decision is listed", p)
        expect("test_closed_section.py" in retired and "#closed-section" in retired, "a test serving a closed plan section is listed", p)
        expect("test_old_doc.py" in retired, "a test serving a doc whose Status is historical is listed", p)
        expect("test_live.py" not in p.stdout and "test_open_section.py" not in p.stdout, "tests serving an accepted decision or an open section are not listed", p)
        expect(all(k in missing for k in ("test_missing_id.py", "test_missing_file.py", "test_missing_section.py")),
               "a target that no longer exists (id, file, section) is listed as missing", p)
        expect("test_free_text.py" in unread, "a Serves line that is neither an id nor a path is listed, not ignored", p)
        expect("2 without" in p.stdout and "test_bare_one.py" not in p.stdout and "test_bare_two.py" not in p.stdout,
               "tests with no Serves line are counted (2), never listed as findings", p)


@case("python-graph", "6.10.0")
def o92_tests_triage_reads_the_grammar_and_stays_quiet_when_all_is_live():
    """O92: one grammar (`Serves: target[, target]` after a comment marker in the first lines of a test or tool); a tool counts too;
    a project whose targets are all live gets a plain all-clear and exit 0"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {k: v for k, v in TRIAGE_FILES.items() if not k.startswith("tests/test_") or k in ("tests/test_live.py", "tests/test_open_section.py")}
                | {"demo/tool_y.py": '"""A tool."""\n# Serves: D1, docs/plans/p.md#open-section\n',
                   "tests/test_two.py": "def test_two():\n    assert 1\n"})
        p = docmap(root, "tests-triage")
        expect(p.returncode == 0 and "no file names a retired or missing subject" in p.stdout, "all targets live: the all-clear line", p)
        expect("3 test file(s): 2 with a Serves line, 1 without" in p.stdout and "1 other file(s)" in p.stdout, "counts: tests with, tests without, tools with a line", p)
        (root / "demo/tool_y.py").write_text('"""A tool."""\n# Serves: D2, D1\n', encoding="utf-8")
        p = docmap(root, "tests-triage")
        expect("tool_y.py" in p.stdout and "superseded by D5" in p.stdout and "Serves: D1" not in p.stdout,
               "a tool is read like a test, and each of several targets is judged on its own", p)
        p = docmap(root, "tests-triage", "extra")
        expect(p.returncode != 0 and "usage" in (p.stdout + p.stderr), "arguments are refused loudly, not ignored", p)


@case("python-impl", "6.11")
def o94_the_summary_names_checks_skipped_for_a_missing_tool():
    """O94: "(ruff not installed: skipped)" scrolled past under "0 failure(s)" and an unused import reached CI"""
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "ruff").mkdir()
        (Path(tmp) / "ruff/__init__.py").write_text("", encoding="utf-8")   # a regular package, so it shadows an installed ruff
        (Path(tmp) / "ruff/__main__.py").write_text("raise SystemExit(1)\n", encoding="utf-8")   # a ruff that cannot run
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--only", "package_passes_pyflakes_rules"],
                           capture_output=True, text=True, env={**os.environ, "PYTHONPATH": tmp})
        expect(p.returncode == 0 and "0 failure(s), 1 skipped: ruff not installed" in p.stdout,
               "O94: the summary line counts and names the skipped check, and an optional skip still exits 0", p)


@case("python-impl", "6.11")
def o91_slow_guard_lists_and_fails_unmarked_slow_tests():
    """O91: 117 tests broke "over ~2 s gets @pytest.mark.slow" because nothing checked it; the shipped guard does (needs pytest)"""
    if subprocess.run([sys.executable, "-m", "pytest", "--version"], capture_output=True).returncode != 0:
        skip("pytest not installed")
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "tests").mkdir()
        shutil.copyfile(SKILL_DIR / "scripts/slow_guard.py", root / "tests/slow_guard.py")
        (root / "tests/conftest.py").write_text("from slow_guard import (pytest_addoption, pytest_configure, pytest_runtest_logreport,  # noqa: F401\n"
                                                "                        pytest_runtest_makereport, pytest_terminal_summary)\n", encoding="utf-8")
        (root / "tests/test_t.py").write_text("import time\n\nimport pytest\n\n\ndef test_quick():\n    pass\n\n\ndef test_listed():\n    time.sleep(0.4)\n\n\n"
                                              "def test_fails():\n    time.sleep(1.6)\n\n\n@pytest.mark.slow\ndef test_marked():\n    time.sleep(1.6)\n", encoding="utf-8")
        ini = '[tool.pytest.ini_options]\nmarkers = ["slow: s"]\ntestpaths = ["tests"]\n'
        run = lambda: subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root, capture_output=True, text=True)
        (root / "pyproject.toml").write_text(ini, encoding="utf-8")
        p = run()
        expect(p.returncode == 4 and "slow_soft_s" in p.stdout + p.stderr, "O91: without the two bounds the run stops and names the key (no default)", p)
        (root / "pyproject.toml").write_text(ini + 'slow_soft_s = "0.2"\nslow_hard_s = "1"\n', encoding="utf-8")
        p = run()
        tail = p.stdout.split("unmarked slow tests")[-1]
        expect(p.returncode == 1 and "1 failed, 3 passed" in p.stdout, "O91: only the unmarked test over the hard bound fails", p)
        expect("test_listed" in tail and "test_fails" in tail and "test_marked" not in tail and "test_quick" not in tail,
               "O91: unmarked tests over the soft bound are listed, marked and quick ones are not", p)


@case("core", "6.11")
def long_descriptions_never_turn_an_upgrade_red():
    """A project with fix_as_errors upgrades to 6.11 with old long folder descriptions: a warning, not a failed CI run"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"demo/README.md": "# demo/\n\nThe demo package " + "and more of it " * 30 + ".\n",
                       "pyproject.toml": FILES["pyproject.toml"] + "\n[tool.docmap]\nfix_as_errors = true\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "warning: 1 folder description(s) over readme_description_max" in p.stdout,
               "a long description stays a warning under fix_as_errors", p)


@case("git", "6.11")
def o95_worktrees_link_adds_the_links_an_existing_worktree_lacks():
    """O95: a worktree made with plain `git worktree add` had no data/ link, so the suite passed with twice the skips"""
    with tempfile.TemporaryDirectory() as tmp:
        root, wt = Path(tmp) / "proj", Path(tmp) / "proj_plain"
        root.mkdir()
        fixture(root, {".gitignore": "data\nAGENTS.local.md\ncache\n", "docmap.toml": 'worktree_links = ["data", "AGENTS.local.md", "cache"]\n'})
        (root / "data").mkdir()
        (root / "data/big.bin").write_text("x", encoding="utf-8")
        (root / "AGENTS.local.md").write_text("machine facts\n", encoding="utf-8")
        sh(root, "git", "worktree", "add", "-q", str(wt), "-b", "plain")
        for where, name in ((root, "the main checkout"), (wt, "the worktree itself")):
            p = docmap(where, "check")
            line = next((ln for ln in p.stdout.splitlines() if "worktree_links" in ln), "")
            expect("worktrees link" in line and "data" in line and "AGENTS.local.md" in line and "cache" not in line,
                   f"O95: check run in {name} warns about the links the worktree lacks (not one the main checkout lacks too), naming the command", p)
        (wt / "AGENTS.local.md").write_text("its own\n", encoding="utf-8")
        p = docmap(wt, "worktrees", "link")
        expect((wt / "data").is_symlink() and (wt / "data/big.bin").exists() and (wt / "AGENTS.local.md").read_text(encoding="utf-8") == "its own\n"
               and "linked from" in p.stdout and "already there: AGENTS.local.md" in p.stdout,
               "O95: worktrees link adds the missing link to the current worktree and never overwrites a file", p)
        expect(p.returncode == 1 and "cache" in p.stderr and "does not exist in the main checkout" in p.stderr,
               "O95: a configured link missing in the main checkout is named and the command fails", p)
        (root / "cache").mkdir()
        p = docmap(root, "worktrees", "link", str(wt))
        expect(p.returncode == 0 and (wt / "cache").is_symlink() and "already there: data" in p.stdout,
               "O95: from the main checkout, worktrees link DIR adds what is still missing and reports the rest as there", p)
        p = docmap(root, "check")
        expect("worktree_links" not in p.stdout, "O95: a linked worktree is quiet", p)
        p = docmap(root, "worktrees", "link")
        expect(p.returncode != 0 and "not a linked worktree" in p.stderr, "O95: the main checkout is refused", p)


@case("core", "6.11")
def o96_long_folder_descriptions_and_a_map_hint_that_can_be_followed():
    """O96: a 1,900-character first sentence went into the map unflagged, and the budget hint said not to collapse below half a map that listed 18%"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        long = "# demo/\n\n" + "It holds one thing and another, " * 12 + "and that is all.\n"
        fixture(root, {"demo/README.md": long, "docmap.toml": "read_max_tokens = 20\nread_total_max_tokens = 40\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        line = next((ln for ln in p.stdout.splitlines() if "readme_description_max" in ln), "")
        expect("= 300" in line and "demo/README.md" in line, "O96: check warns about a folder description over 300 characters, naming it", p)
        expect("most files stay listed" in p.stdout and "below about half" in p.stdout,
               "O96: while the map lists most files, the budget hints still say when not to collapse it", p)
        (root / "docmap.toml").write_text("read_max_tokens = 20\nread_total_max_tokens = 40\nmap_files_max = 0\nreadme_description_max = 1000\n", encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect("readme_description_max" not in p.stdout, "O96: the limit is configurable", p)
        expect("most files stay listed" not in p.stdout and "below about half" not in p.stdout,
               "O96: a map that already lists fewer than half of the code files is never told not to go below half", p)
        expect("collapsing more is no option" in p.stdout and "`demo/` " in p.stdout and "stats --accept" in p.stdout,
               "O96: it says what still helps: shorten the longest folder descriptions, named, or accept the size", p)


@case("core", "6.11")
def o97_rotate_dry_run_says_what_would_move_and_writes_nothing():
    """O97: the saving of `rotate --keep N` had to be computed by hand"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        d = today.isoformat()
        old = f"# Work log\n\n## {d} - third\n- c\n\n## {d} - second\n- b\n\n## 2020-01-05 - first\n- a\n"
        fixture(root, {"docs/WORKLOG.md": old})
        p = docmap(root, "rotate", "--keep", "1", "--dry-run")
        expect(p.returncode == 0 and "would move 1 entry to docs/worklog/2020-01.md" in p.stdout and f"## {d} - second" in p.stdout
               and f"docs/worklog/{stamp}.md" in p.stdout and re.search(r"about \d+ tokens now, \d+ after \(saves \d+\)", p.stdout) is not None,
               "O97: --keep N --dry-run lists the entries, their month files and the tokens before and after", p)
        expect((root / "docs/WORKLOG.md").read_text(encoding="utf-8") == old and not (root / "docs/worklog").exists(), "O97: a dry run writes nothing", p)
        p = docmap(root, "rotate", "--dry-run")
        expect(p.returncode == 0 and "2020-01-05 - first" in p.stdout and "second" not in p.stdout
               and (root / "docs/WORKLOG.md").read_text(encoding="utf-8") == old, "O97: rotate --dry-run lists only earlier months", p)


CORRECTED_FILES = {
    "docs/RESULTS.md": "# Results\n\nThe log; see R1.\n"
        "\n## 1. The plateau is a local optimum (2026-11-01)\ntext\n"
        "\n## 2. Gradient is small (2026-11-02)\ntext\n"
        "\n## 3. Sign is positive (2026-11-03)\ntext\n"
        "\n## 4. Ten seeds pass (2026-11-04)\ntext\n"
        "\n## 5. Corrections to RESULTS 1 and 2 (review; 2026-11-05)\n\n- *Correction of RESULTS 1:* its \"local optimum\" is plausible,\n  not established.\n"
        "- RESULTS 2: the norm is 39x smaller, not 1500x.\n"
        "\n## 6. Follow-up (2026-11-06)\n- **Corrects:** R3 (the sign was flipped), RESULTS 4 (n was 8, not 10)\n"
        "\n## 7. Correction to RESULTS 5: the plateau claim holds after all (2026-11-07)\ntext\n"
        "\n## 8. Correction to the script used since RESULTS 4; we correct for drift in RESULTS 3 (2026-11-08)\n"
        "The corrected read of RESULTS 4 is prose, not a correction. Correction to RESULTS 6 in mid-paragraph is prose too.\n"
        "\n## 9. Correction to RESULTS 9 and to RESULTS 10 (2026-11-09)\nSelf and later.\n"
        "\n## 10. Corrections from a reviewer's reading of RESULTS 6-8: the labels (2026-11-10)\ntext\n",
    "docs/DECISIONS.md": "# Decision log\nDecisions.\n\n## D1. Use stdlib (2026-10-30; status: accepted)\n- **Decision:** stdlib only.\n\n"
        "## D2. Pure core (2026-10-31; status: accepted)\n- **Supersedes:** D1 (json is allowed in adapters)\n",
    "docs/note.md": "# Note\nStatus: current (verified " + today.isoformat() + ")\n\nThe plateau is a local optimum (R1).\n\n"
        "- R1 said so, weakened by RESULTS 5.\n- RESULTS 3 is positive.\n\n| claim | source |\n|---|---|\n| small | R2 |\n| small | R2, R5 |\n",
    "docs/old.md": "# Old\nStatus: historical\n\nR1 stands.\n",
}


@case("core", "6.11")
def o103_a_correction_shows_on_the_corrected_entry():
    """O103: `get R54` showed "a local optimum" without a word that R59 had weakened it to plausible"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, CORRECTED_FILES)
        docmap(root, "update")
        p = docmap(root, "get", "R1")
        lines = p.stdout.splitlines()
        expect(len(lines) > 2 and lines[0].startswith("--- docs/RESULTS.md:") and lines[1].startswith("CORRECTED by R5: ")
               and "is plausible, not established" in lines[1] and lines[2].startswith("## 1."),
               "O103: get prints the later entry's own words about this one between the --- line and the entry", p)
        expect("R5 is itself corrected by R7" in lines[1], "O103: a correction that was corrected in turn says so", p)
        p = docmap(root, "get", "R2", "R3", "R4")
        expect("CORRECTED by R5: the norm is 39x smaller" in p.stdout and "CORRECTED by R6: the sign was flipped" in p.stdout
               and "CORRECTED by R6: n was 8, not 10" in p.stdout,
               "O103: a list item naming the entry and a `Corrects:` field (R ids or RESULTS n) are read", p)
        p = docmap(root, "get", "R6", "R7", "R8", "R9", "R10")
        expect(p.stdout.count("CORRECTED by R10") == 3 and "CORRECTED by R9" not in p.stdout and "R8\n" not in p.stdout,
               "O103: a range corrects each entry in it; an entry never corrects itself or a later one", p)
        p = docmap(root, "get", "R3", "R4")
        expect("CORRECTED by R8" not in p.stdout and "CORRECTED by R10" not in p.stdout,
               "O103: \"correct\" in prose or after \"since\" corrects nothing", p)
        p = docmap(root, "get", "D1")
        expect("CORRECTED by D2: json is allowed in adapters" in p.stdout, "O103: the decision log is a ledger too", p)
        idx = (root / "docs/RESULTS.md").read_text(encoding="utf-8")
        expect("| 1 | The plateau is a local optimum (2026-11-01) [corrected by R5] |" in idx and "| 10 |" in idx
               and "| 2 | Gradient is small (2026-11-02) [corrected by R5] |" in idx and idx.count("[corrected by") == 8,
               "O103: the generated index marks the corrected rows", p)
        p = docmap(root, "find", "local", "optimum")
        expect("[corrected by R5]" in p.stdout, "O103: find marks a corrected hit", p)
        p = docmap(root, "pack", "plateau", "optimum")
        expect("[corrected by R5]" in p.stdout, "O103: pack marks a corrected hit", p)
        p = docmap(root, "check", "--all")
        line = next((ln for ln in p.stdout.splitlines() if "without naming the correction" in ln), "")
        expect("docs/note.md:4 R1 without R5" in line and "docs/note.md:7 R3 without R6" in line and "docs/note.md:11 R2 without R5" in line,
               "O103: check warns about a live doc citing a corrected entry without its correction (paragraph, item, table row)", p)
        expect("note.md:6 R5 without R7" in line, "O103: a correction cited as such is itself held to its own correction", p)
        expect("note.md:6 R1 " not in line and "note.md:12 R2 " not in line and "old.md" not in line and "RESULTS.md" not in line,
               "O103: naming the correction in the same block is enough; retired docs and the logs are left alone", p)
        expect(bool(line) and "-- review" in p.stdout.split(line)[0] and p.returncode == 0, "O103: it is a review warning", p)


@case("core", "6.11")
def o106_result_titles_are_short_enough_to_scan():
    """O106: RESULTS titles ran past 400 characters with every number in them, so the index could not be scanned"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        long = "The wiring keeps its lead " * 10      # 260 characters
        fits = "x" * 118                              # under 120 once the date is left out
        fixture(root, {"docs/RESULTS.md": f"# Results\n\nThe log.\n\n## 1. {long.strip()} (L5; 2026-11-01)\ntext\n\n"
                                          "## 2. Correction to RESULTS 1: the lead is smaller (2026-11-02)\ntext\n"})
        docmap(root, "update")
        idx = (root / "docs/RESULTS.md").read_text(encoding="utf-8")
        row = next(ln for ln in idx.splitlines() if ln.startswith("| 1 |"))
        expect(len(row) < 260 and "... (2026-11-01) [corrected by R2] |" in row,
               "O106: the index cuts a long title, keeping its date and the correction mark", None)
        p = docmap(root, "check")
        expect("1 result title longer than results_title_max = 120" in p.stdout and "results_title_since" in p.stdout,
               "O106: without results_title_since one summary, not one warning per old entry", p)
        (root / "docmap.toml").write_text('results_title_since = "2026-12-01"\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("results_title_max" not in p.stdout, "O106: entries older than results_title_since are left alone", p)
        (root / "docmap.toml").write_text('results_title_since = "2026-10-01"\n', encoding="utf-8")
        p = docmap(root, "check")
        expect("line " in p.stdout and "entry 1, " in p.stdout, "O106: a newer long title is named", p)
        before = (root / "docs/RESULTS.md").read_text(encoding="utf-8")
        draft = root / "draft.md"
        draft.write_text(f"## {fits}xxx (2026-12-18)\ntext\n", encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode != 0 and p.stderr.startswith("REFUSED, nothing written:") and "121 characters" in p.stderr
               and "**Finding:**" in p.stderr and (root / "docs/RESULTS.md").read_text(encoding="utf-8") == before,
               "O106, O108: results add refuses a long title, starting with REFUSED, and writes nothing", p)
        draft.write_text("## 1. One\nx\n\n## 2. Two\ny\n", encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode != 0 and p.stderr.startswith("REFUSED, nothing written:"), "O108: every refusal starts the same way", p)
        draft.write_text(f"## {fits} (2026-12-18)\ntext\n", encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode == 0, "O106: the date in parentheses does not count towards the limit", p)


@case("git", "6.11")
def o108_citations_of_results_that_do_not_exist():
    """O108: twice "RESULTS n: ..." was committed after `results add` had refused the entry"""
    with tempfile.TemporaryDirectory() as tmp:
        root, remote = Path(tmp) / "proj", Path(tmp) / "remote.git"
        root.mkdir()
        live = "Status: current (verified " + today.isoformat() + ")\n\n"
        fixture(root, {"docs/RESULTS.md": "# Results\n\nThe log.\n\n## 1. One (2026-11-01)\ntext\n\n## 2. Two (2026-11-02)\nAs R1 found.\n",
                       "docs/note.md": "# Note\n" + live + "See RESULTS 140 (and R141), but R1, R2 and RESULTS 2a exist.\n\n"
                                       "Frozen as in `other_v1` RESULTS 222.\n\nStarts follow RESULTS 223 of other_v1.\n\n"
                                       "| f1 | v9 (R222) |\n\nPorted from other_v1: see RESULTS 224.\n\nThe example `get R150` is code.\n",
                       "docs/review.md": "# Review\n" + live + "### R1 - first\n\n### R5 - a finding\n\nR5 is this review's own.\n\n"
                                         "- R160: a bullet citing a result, not a new numbering.\n"})
        sh(root, "git", "commit", "-q", "--allow-empty", "-m", "RESULTS 77: already pushed")
        sh(root, "git", "init", "-q", "--bare", str(remote))
        sh(root, "git", "remote", "add", "origin", str(remote))
        sh(root, "git", "push", "-q", "-u", "origin", "main")
        sh(root, "git", "commit", "-q", "--allow-empty", "-m", "RESULTS 135: the learner\n\nAs RESULTS 2 said.")
        docmap(root, "update")
        p = docmap(root, "check", "--all")
        line = next((ln for ln in p.stdout.splitlines() if "not in the RESULTS log" in ln), "")
        expect("docs/note.md:4 RESULTS 140" in line and "docs/note.md:4 R141" in line, "O108: a live doc citing an entry that does not exist is named", p)
        expect("R150" not in line, "O108: inline code is an example, not a citation", p)
        expect("commit " in line and "RESULTS 135" in line and "RESULTS 77" not in line,
               "O108: so is a commit not yet on the upstream branch, and not a pushed one", p)
        expect(all(x not in line for x in ("222", "223", "224", "R5", "2a")),
               "O108: another repository's numbers, a doc's own R numbering and part letters are not reported", p)
        (root / "docs/RESULTS.md").write_text("# Results\n\nThe log.\n\n## 1. One (2026-11-01)\ntext\n", encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check", "--all")
        line = next((ln for ln in p.stdout.splitlines() if "not in the RESULTS log" in ln), "")
        expect("R141" not in line and "RESULTS 140" in line, "O108: R<n> counts only when the log itself cites entries that way", p)


def warning_with(out: str, phrase: str) -> str:
    """The `check` warning line that holds `phrase`, or ""."""
    return next((ln for ln in out.splitlines() if ln.startswith("warning:") and phrase in ln), "")


BELIEF_FILES = {
    "docs/RESULTS.md": "# Results\n\nThe log.\n\n## 1. Gradient is small (2026-11-02)\ntext\n\n"
                       "## 2. A second start trains (2026-11-03)\n- **Bears on:** B1 (weakens), B2\n\n"
                       "## 3. Correction to RESULTS 1: the norm was wrong (2026-11-04)\n- Bears on: none\n\n"
                       "## 4. Other (2026-11-05)\nBears on: B9\n",
    "docs/BELIEFS.md": "# Beliefs\nStatus: current (verified 2999-01-01)\n\n## B1. Gradients are too small to train\n"
                       "- **Label:** established\n- **Holds for:** the two-compartment cell\n"
                       "- **For:** R1 (8 runs, one start)\n- **Against:** none\n"
                       "- **Would change it:** more data\n- **Checked:** 2026-01-01\n\n"
                       "## B2. The plateau matters\nlabel: plausible\nHOLDS FOR: the basal tree\n"
                       "For: R7, demo/gone.py (every commit), demo/core.py (every commit)\n"
                       "Would change it: a lesion run without it\nChecked: 2999-01-01\n",
}


@case("lifecycle", "7.0")
def beliefs_are_checked_for_structure_and_shown_with_their_evidence():
    """beliefs: check reports dangling, unweighed, corrected and hollow entries; get shows the evidence; results add wants Bears on"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, BELIEF_FILES)
        docmap(root, "update")
        p = docmap(root, "check", "--all")
        out = p.stdout
        gone = warning_with(out, "that do not exist (name a ledger id")
        expect("B2 For: R7" in gone and "demo/gone.py" in gone and "demo/core.py" not in gone, "beliefs: a dangling reference is named", p)
        expect("B2 For: R7" in warning_with(out, "without their extent"), "beliefs: evidence without its extent is named", p)
        expect("B1 R1 corrected by R3" in warning_with(out, "citing evidence that a later entry corrects"),
               "beliefs: corrected evidence the belief does not name", p)
        line = warning_with(out, "are not in its For/Against")
        expect("B1 R2" in line and "B2 R2" in line, "beliefs: an entry that bears on a belief and is not weighed", p)
        expect("B1" in warning_with(out, "no uncorrected For evidence"), "beliefs: established with no uncorrected support", p)
        expect("B1 Would change it" in warning_with(out, "missing or stock value"), "beliefs: a stock phrase says nothing", p)
        expect("B1 (" in warning_with(out, "not checked for more than"), "beliefs: an overdue check", p)
        expect("B9" in warning_with(out, "naming a belief that does not exist"), "beliefs: Bears on an unknown belief", p)
        expect("RESULTS.md" in warning_with(out, "neither a belief nor"), "beliefs: `none` needs a reason", p)
        expect(not warning_with(out, "without naming the correction in the same") and p.returncode == 0,
               "beliefs: the beliefs file is held to its own rule, and nothing fails CI", p)
        (root / "docmap.toml").write_text("beliefs_max = 1\n", encoding="utf-8")
        p = docmap(root, "check")
        expect("2 live beliefs, over beliefs_max = 1" in p.stdout.split("-- review")[0], "beliefs: too many is for the owner", p)
        p = docmap(root, "get", "B1")
        expect("## B1. Gradients" in p.stdout and "R1 (8 runs, one start): Gradient is small [corrected by R3]" in p.stdout
               and "not yet weighed: R2: A second start trains" in p.stdout, "get B1 shows each piece of evidence with its mark", p)
        before = (root / "docs/RESULTS.md").read_text(encoding="utf-8")
        draft = root / "draft.md"
        draft.write_text("## Five (2026-12-18)\ntext\n", encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode != 0 and p.stderr.startswith("REFUSED, nothing written:") and "Bears on" in p.stderr
               and (root / "docs/RESULTS.md").read_text(encoding="utf-8") == before, "results add refuses a draft without Bears on", p)
        draft.write_text("## Five (2026-12-18)\n- **Bears on:** none (a timing run)\n", encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode == 0, "results add takes a draft that says what it bears on", p)
        (root / "docs/BELIEFS.md").unlink()
        p = docmap(root, "check", "--all")
        expect("belief" not in p.stdout.lower() and "Bears on" not in p.stdout, "no beliefs file: nothing about beliefs", p)


@case("lifecycle", "7.0")
def names_have_one_meaning_and_a_known_origin():
    """names: duplicates, unknown parents, cycles and missing records are reported; get shows ancestors and children"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        table = ("# Names\nStatus: current (verified 2999-01-01)\n\n| Name | What it is | From | Recorded in |\n|---|---|---|---|\n"
                 '| base twin | the first twin | "the paper cell" | D1 |\n| floor twin | a twin with a floor | base twin | D2, demo/core.py |\n'
                 "| floor twin 2 | its successor | floor twin | |\n")
        fixture(root, {"docs/NAMES.md": table})
        docmap(root, "update")
        p = docmap(root, "check")
        expect("NAMES.md" not in p.stdout, "names: a sound table is silent", p)
        p = docmap(root, "get", "floor twin")
        expect('floor twin <- base twin <- "the paper cell"' in p.stdout and "children: floor twin 2" in p.stdout,
               "get NAME prints the chain of ancestors and the children", p)
        p = docmap(root, "find", "floor", "twin")
        expect("docs/NAMES.md:7 floor twin" in p.stdout.split("floor twin 2")[0], "find puts the matching name first", p)
        (root / "docs/NAMES.md").write_text(table + "| Base Twin | again | ghost | docs/nope.md, D9 |\n| a | x | b | |\n| b | y | a | |\n",
                                            encoding="utf-8")
        p = docmap(root, "check", "--all")
        expect("Base Twin" in warning_with(p.stdout, "used twice"), "names: one name, one thing, whatever its case", p)
        expect("from ghost" in warning_with(p.stdout, "no row names"), "names: an unknown parent", p)
        expect("a <- b <- a" in warning_with(p.stdout, "cycle(s) in From"), "names: a cycle", p)
        line = warning_with(p.stdout, "`Recorded in`")
        expect("docs/nope.md" in line and "D9" in line, "names: a record that does not exist", p)


FIND_FILES = {
    "AGENTS.md": "# Demo\n\n## Commands\n- Replay the recorded plateau: `python -m sim.replay`\n",
    "sim/__init__.py": '"""Simulation."""\n',
    "sim/README.md": "# sim/\n\nSimulation.\n",
    "sim/replay.py": '"""Replay recordings."""\n\n\ndef replay_plateau(trace):\n    """Play a recorded plateau potential back on the cell."""\n'
                     '    return trace\n\n\ndef plateau(x):\n    """A step."""\n    return x\n',
    "web/view.js": "// Draw the voltage trace of a cell.\nexport function drawTrace(el) {}\n",
    "tools/docmap/ctx.py": '"""Installed docmap: plateau replay words that are not the project\'s code."""\n',
    "docs/workflows/replay.md": "# Replaying a plateau\nStatus: current (verified 2999-01-01)\n\nRun the replay.\n",
    "docs/note.md": "# Note\nStatus: current (verified 2999-01-01)\n\n## Cells\nThe plateau needs calcium.\n",
}


@case("core", "7.0")
def find_looks_for_code_first_and_in_sibling_repositories():
    """find: code ranked by purpose with exact names first, then workflows and docs; partial matches said; siblings read-only"""
    with tempfile.TemporaryDirectory() as tmp:
        root, other = Path(tmp) / "main", Path(tmp) / "other"
        (other / "lib").mkdir(parents=True)
        (other / "lib/shd.py").write_text('"""Convert spike recordings into event files."""\n', encoding="utf-8")
        sh(other, "git", "init", "-q")
        root.mkdir()
        fixture(root, FIND_FILES)
        p = docmap(root, "find", "plateau")
        out = p.stdout
        expect(out.index("sim/replay.py:9 plateau") < out.index("sim/replay.py:4 replay_plateau"), "find: the exact name first", p)
        expect(out.index("-- Code") < out.index("-- Workflows") < out.index("docs/note.md:4"), "find: code, then workflows, then docs", p)
        expect("Replaying a plateau" in out and "python -m sim.replay" in out, "find: workflow cards and commands", p)
        expect("tools/docmap/ctx.py" not in out, "find: the installed docmap is not offered for reuse", p)
        p = docmap(root, "find", "voltage", "trace")
        expect("web/view.js:1 view" in p.stdout or "web/view.js:2 drawTrace" in p.stdout, "find: other languages by header and exported names", p)
        p = docmap(root, "find", "calcium", "zebra")
        expect("no doc entry has all of: calcium, zebra; showing the closest" in p.stdout and "docs/note.md:4" in p.stdout,
               "find: without a doc holding every word, the closest, said so", p)
        p1, p2 = docmap(root, "find", "plateau", "--code"), docmap(root, "find", "plateau", "--docs")
        expect("docs/note.md" not in p1.stdout and "sim/replay.py:4" not in p2.stdout and "docs/note.md" in p2.stdout,
               "find --code and --docs each show their part", p1)
        (root / "docmap.toml").write_text('siblings = [{name = "other", purpose = "data tools"}]\n', encoding="utf-8")
        p = docmap(root, "find", "spike", "recordings")
        expect("sibling other (data tools): no path in AGENTS.local.md" in p.stdout, "find: a sibling without a path says so", p)
        (root / "AGENTS.local.md").write_text(f"# Local\n\n- sibling_other: `{other}`\n", encoding="utf-8")
        p = docmap(root, "find", "spike", "recordings")
        expect("other:lib/shd.py:1 shd — Convert spike recordings" in p.stdout, "find: a sibling's code, prefixed with its name", p)
        expect(sh(other, "git", "status", "--porcelain").stdout == "?? lib/\n", "find: the sibling is only read")


@case("git", "7.0")
def finish_lists_what_the_change_still_owes():
    """finish: renamed and new files, citations of a superseded decision, the worklog, nearest code; exit 1 until paid"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "sim/README.md": "# sim/\n\nSimulation.\n",
            "sim/clip.py": '"""Gradient clipping."""\n\n\ndef clip_grad_norm(grads, limit):\n'
                           '    """Scale gradients so their norm is at most the limit."""\n    return grads\n',
            "docs/clipping.md": "# Clipping\nStatus: current (verified 2999-01-01)\n\nSee `sim/clip.py`.\n",
            "docs/note.md": "# Note\nStatus: current (verified 2999-01-01)\n\nWe use the stdlib (D1).\n",
        })
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "generated")
        p = docmap(root, "finish")
        expect(p.returncode == 0 and p.stdout.startswith("finish: nothing changed since") and "Three questions" not in p.stdout,
               "finish: a clean tree with nothing new says so in one line", p)
        sh(root, "git", "checkout", "-q", "-b", "feature")
        sh(root, "git", "mv", "sim/clip.py", "sim/clipping.py")
        sh(root, "git", "commit", "-q", "-m", "rename")
        (root / "net").mkdir()
        (root / "net/clip2.py").write_text('def clip_gradients(grads, limit):\n    """Scale gradients so that their norm is at most the limit."""\n'
                                           "    return grads\n", encoding="utf-8")
        log = root / "docs/DECISIONS.md"
        log.write_text(log.read_text(encoding="utf-8") + "\n## D3. Allow numpy (2026-10-30; status: accepted)\n- **Supersedes:** D1\n",
                       encoding="utf-8")
        p = docmap(root, "finish")
        out = p.stdout
        expect(p.returncode == 1 and "merge base with main" in out.splitlines()[0], "finish: states its base; something owed exits 1", p)
        expect("sim/clip.py renamed to sim/clipping.py but still named in docs/clipping.md:4" in out, "finish: a renamed file still named", p)
        expect("net/clip2.py: new code file without a header" in out and "net/README.md: the folder of new code" in out,
               "finish: an untracked file without a header, in a folder without a description", p)
        expect("docs/note.md:4 D1 without D3" in out, "finish: a live doc citing what the change supersedes", p)
        expect("no entry for today" in out, "finish: code changed, no WORKLOG entry", p)
        expect("update wrote" in out and (root / "net/README.md").exists(), "finish: runs update", p)
        expect("new net/clip2.py:1 clip_gradients is close to" in out and "sim/clipping.py:4 clip_grad_norm" in out,
               "finish: shows the nearest existing code to a new function", p)
        expect("Three questions" in out, "finish: asks what a diff cannot answer", p)
        (root / "net/clip2.py").write_text('"""Value clipping for the net."""\n', encoding="utf-8")
        (root / "net/README.md").write_text((root / "net/README.md").read_text(encoding="utf-8").replace(
            "TODO(docmap): one paragraph on what this folder is for and when to look here.", "The network."), encoding="utf-8")
        (root / "docs/clipping.md").write_text("# Clipping\nStatus: current (verified 2999-01-01)\n\nSee `sim/clipping.py`.\n", encoding="utf-8")
        (root / "docs/note.md").write_text("# Note\nStatus: current (verified 2999-01-01)\n\nWe use the stdlib (D1; D3 allows numpy).\n",
                                           encoding="utf-8")
        docmap(root, "worklog", "rename", "-", "--no-rotate", input="done")
        p = docmap(root, "finish")
        expect(p.returncode == 0 and "Still owed: nothing" in p.stdout, "finish: nothing owed once each item is done", p)


@case("git", "7.0")
def finish_staged_judges_the_index_alone():
    """finish --staged: what is fixed but not staged is still owed; deleted files and workflow cards count"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "demo/old.py": '"""An old helper."""\n',
            "docs/workflows/run.md": "# Run\nStatus: current (verified 2999-01-01)\n\nRead `demo/core.py`.\n",
            "docs/how.md": "# How\nStatus: current (verified 2999-01-01)\n\nUse `demo/old.py`.\n",
        })
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-q", "-m", "generated")
        (root / "demo/core.py").write_text('"""Pure arithmetic core."""\n\n\ndef add(a: int, b: int) -> int:\n    return b + a\n', encoding="utf-8")
        sh(root, "git", "rm", "-q", "demo/old.py")
        (root / "demo/new.py").write_text("x = 1\n", encoding="utf-8")
        sh(root, "git", "add", "demo/core.py", "demo/new.py")
        (root / "demo/new.py").write_text('"""Fixed, not staged."""\nx = 1\n', encoding="utf-8")
        status = sh(root, "git", "status", "--porcelain").stdout
        p = docmap(root, "finish", "--staged")
        out = p.stdout
        expect(p.returncode == 1 and "the index (staged)" in out and "demo/new.py: new code file without a header" in out,
               "finish --staged: an unstaged fix does not clear what the index owes", p)
        expect("demo/old.py deleted but still named in docs/how.md:4" in out, "finish: a deleted file still named", p)
        expect("docs/workflows/run.md: names changed demo/core.py" in out, "finish: a workflow card that names changed code", p)
        expect(sh(root, "git", "status", "--porcelain").stdout == status and len(sh(root, "git", "worktree", "list").stdout.splitlines()) == 1,
               "finish --staged: writes nothing in the repository", p)


@case("core", "7.0")
def a_big_agents_file_is_for_the_owner():
    """AGENTS.md over agents_max_bytes: a warning for the owner, never an error"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"AGENTS.md": "# Demo\n\n" + "A long rule that every prompt carries. " * 250, "docmap.toml": "fix_as_errors = true\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "agents_max_bytes" in p.stdout.split("-- review")[0] and "for the owner" in p.stdout,
               "a big AGENTS.md is the owner's call and never fails CI", p)


@case("git", "7.0")
def nothing_owed_is_lost_when_two_branches_merge():
    """The handoff test of the 7.0 design, on a service, not a research project: one branch corrects a decision, starts a job and
    asks a question; the other adds a plan that cites the old decision, asks its own question and declares a variant. After the
    merge every obligation is still listed, and the plan that finishes cannot take its question with it"""
    plan = lambda title, goal, state, more="": (f"# {title}\nStatus: current (verified {today})\n- **Serves:** {goal}\n- **Question:** q\n"
                                                f"- **State:** {state}\n- **Next:** n\n{more}")
    mailer = '"""Send order mails, retrying when the mail server is down."""\n\n\ndef send_with_retry(message):\n    """Send one mail, retrying."""\n'
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "docs/BRIEF.md": f"# Brief\nStatus: current (verified {today})\n\n## Purpose\n> No order lost. (Dana)\n\n## Goals\n- **G1. No order lost.**\n- **G2. Fast start.**\n",
            "docs/STATUS.md": (f"# Status\nUpdated {today}.\n\n<!-- docmap:begin (generated by tools/docmap.py; do not edit) -->\n<!-- docmap:end -->\n\n"
                               "## In flight\n| What | Started | Health check | Expected end |\n|---|---|---|---|\n"),
            "docs/plans/move.md": plan("Move payments", "G1", "schema merged"), "demo/mailer.py": mailer})
        git = lambda *a: sh(root, "git", "-c", "user.name=T", "-c", "user.email=t@example.com", *a)
        git("init", "-qb", "main"), docmap(root, "update"), git("add", "-A"), git("commit", "-qm", "start")
        write = lambda f, text: (root / f).write_text(text, encoding="utf-8")
        read = lambda f: (root / f).read_text(encoding="utf-8")
        git("checkout", "-qb", "one")
        write("docs/plans/move.md", plan("Move payments", "G1", "backfill running", f"\nAsk PAY-Q1 (Dana, {today}): delete the old table?\n"))
        write("docs/STATUS.md", read("docs/STATUS.md").rstrip() + f"\n| payments backfill | {today}, job 77 | `make status` | 2999-01-02 |\n")
        write("docs/DECISIONS.md", read("docs/DECISIONS.md").rstrip() + f"\n\n## D3. Json too ({today}; status: accepted)\n- **Corrects:** D1 (json is needed)\n")
        docmap(root, "update"), git("add", "-A"), git("commit", "-qm", "one")
        git("checkout", "-q", "main"), git("checkout", "-qb", "two")
        write("docs/plans/sign.md", plan("Sign up", "G2", "built as D1 says", f"\nAsk SIGN-Q1 (Dana, {today}): which country?\n"))
        write("demo/sms.py", mailer.replace("mails", "texts").replace('down."""', 'down.\n\nVariant of: demo/mailer.py (SMS; until the provider is chosen)\n"""', 1))
        p = docmap(root, "finish")
        expect("demo/mailer.py" not in p.stdout.split("Did you know", 1)[-1] or "Did you know" not in p.stdout,
               "finish: a variant that is declared is not suggested again", p)
        git("add", "-A"), git("commit", "-qm", "two")
        git("checkout", "-q", "main"), git("merge", "-q", "--no-edit", "one")
        git("merge", "--no-edit", "two")
        docmap(root, "merge-fix"), git("add", "-A"), git("commit", "-qm", "merge")
        p, status = docmap(root, "start"), read("docs/STATUS.md")
        expect("<<<<<<<" not in status and all(k in p.stdout for k in ("PAY-Q1", "SIGN-Q1", "job 77", "backfill running", "Sign up")),
               "after the merge, both questions, the job and both plans are still there", p)
        expect("Variant" in status and "demo/sms.py" in status, "and the declared variant is listed as owed")
        p = docmap(root, "check")
        expect("docs/plans/sign.md" in p.stdout and "D1 without D3" in p.stdout, "a plan resting on a decision the other branch corrected is named", p)
        write("docs/plans/move.md", read("docs/plans/move.md").replace(f"current (verified {today})", f"historical (done {today})"))
        p = docmap(root, "archive", "--apply")
        expect((root / "docs/plans/move.md").exists() and "PAY-Q1" in p.stdout, "a finished plan cannot take its open question into the archive", p)


def version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v))[:3] + (0,) * (3 - len(re.findall(r"\d+", v)))


# ---------------------------------------------------------------- 7.0: direction, plans, questions, variants, start
BLOCK_BEGIN, BLOCK_END = "<!-- docmap:begin (generated by tools/docmap.py; do not edit) -->", "<!-- docmap:end -->"
LIVE = "Status: current (verified " + today.isoformat() + ")\n"
BLOCK_STATUS = f"# Status\nUpdated {today}.\n\n{BLOCK_BEGIN}\n{BLOCK_END}\n\n## Next actions\n1. Ship it.\n"
BRIEF = ("# Brief\n" + LIVE + "\n## Purpose\nIn the owner's words (2026-12-01):\n\n> Bills that nobody has to check twice.\n\n"
         "## Goals\n- **G1. Correct bills.** How we will know: no dispute in a month.\n"
         "- **G2. Fast runs.** How we will know: under a minute.\n")


def plan(title: str, serves: str, status: str = "current", extra: str = "", state: str = "half done", nxt: str = "the other half") -> str:
    line = LIVE if status == "current" else f"Status: proposal ({today})\n"
    return (f"# {title}\n{line}\n- **Serves:** {serves}\n- **Question:** does {title.lower()} work?\n- **State:** {state}\n"
            f"- **Next:** {nxt}\n\n## Details\n{extra}\n")


def status_block(root: Path) -> str:
    return (root / "docs/STATUS.md").read_text().split(BLOCK_BEGIN)[1].split(BLOCK_END)[0]


def warnings_of(p: subprocess.CompletedProcess, phrase: str) -> str:
    return next((ln for ln in p.stdout.splitlines() if phrase in ln), "")


@case("core", "7.0")
def plan_headers_fill_the_status_block_in_goal_order():
    """goals and plan headers"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS,
                       "docs/plans/speed.md": plan("Speed", "G2", state="a | b"),
                       "docs/plans/zeta.md": plan("Zeta", "G1", status="proposal", extra="See [notes](zeta/notes.txt)."),
                       "docs/plans/zeta/notes.txt": "n\n", "docs/plans/old.md": "# Old\n" + LIVE + "\nProse only.\n",
                       "docs/plans/gone.md": "# Gone\nStatus: historical\n\n- **Serves:** G1\n"})
        docmap(root, "update")
        block = status_block(root)
        expect("## Goals\n- G1. Correct bills\n- G2. Fast runs" in block, "block: goals in rank order")
        expect(block.find("[Zeta](plans/zeta.md) (proposal)") < block.find("[Speed](plans/speed.md)") and "Zeta" in block,
               "block: work ordered by goal rank, a proposal marked")
        expect("a \\| b" in block and "Old" not in block and "Gone" not in block, "block: pipes escaped, no old-style or retired plan")
        expect("| Who |" not in block and "## Questions" not in block and "## Variants" not in block, "block: empty parts are left out")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "plans/old.md" in warnings_of(p, "have no header"), "check: green, the old-style plan is named", p)
        expect("no live plan serves" not in p.stdout, "check: every goal is served", p)
        (root / "docs/plans/speed.md").write_text(plan("Speed", "G7", state="x" * 201, nxt=""), encoding="utf-8")
        p = docmap(root, "check")
        expect(p.returncode == 1 and "STATUS.md: generated content is stale" in p.stdout, "check: a changed header makes the block stale", p)
        expect("speed.md (G7)" in warnings_of(p, "unknown goal") and "G2 Fast runs" in warnings_of(p, "no live plan serves"),
               "check: unknown goal and unserved goal", p)
        line = warnings_of(p, "over plan_field_max")
        expect("State 201 characters" in line and "Next missing" in line, "check: State and Next missing or too long", p)
        (root / "docs/plans/speed.md").write_text(plan("Speed", "G2").replace("- **Serves:** G2\n", "- **Who:** Dana\n"), encoding="utf-8")
        docmap(root, "update")
        first = (root / "docs/STATUS.md").read_text()
        p = docmap(root, "update")
        expect("0 file(s) updated" in p.stdout and (root / "docs/STATUS.md").read_text() == first, "update is idempotent", p)
        p = docmap(root, "check")
        expect("speed.md" in warnings_of(p, "without a Serves line") and "| Who |" in status_block(root), "check: no Serves; Who column", p)
        (root / "docs/STATUS.md").write_text("# Status\nUpdated 2026-10-30.\n", encoding="utf-8")
        docmap(root, "update")
        expect((root / "docs/STATUS.md").read_text() == "# Status\nUpdated 2026-10-30.\n", "no markers: STATUS is left alone")


@case("core", "7.0")
def a_project_without_goals_or_plans_sees_nothing_new():
    """upgrade: old content stays green"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"pyproject.toml": FILES["pyproject.toml"] + "\n[tool.docmap]\nfix_as_errors = true\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and not any(x in p.stdout for x in ("goal", "plan", "Ask", "question", "Variant")),
               "no brief, plans or variants: nothing is said", p)
        (root / "docs/plans").mkdir()
        (root / "docs/plans/a.md").write_text("# A\n" + LIVE + "\nNext: write it.\nAsk Q3 of the finance team: numbers.\n", encoding="utf-8")
        (root / "demo/old.py").write_text('"""Old copy.\n\nVariant of: the legacy loader\n"""\n', encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "over plan_field_max" in p.stdout and "Variant of line" in p.stdout,
               "text that was there before the upgrade only warns, even under fix_as_errors", p)


@case("core", "7.0")
def questions_are_closed_only_by_an_accepted_decision():
    """questions with ids"""
    decisions = "# Decision log\nDecisions.\n\n"
    entry = lambda n, status, body="": f"## D{n}. Choice {n} (2026-12-02; status: {status})\n- **Decision:** yes.\n{body}\n"
    asks = ("- Ask BILL-Q1 (Dana, 2026-12-01): which rounding? See [the file](../x.txt).\n"
            "- **Ask BILL-Q2** (Sam (ops), 2026-12-02): which day\n  do we bill?\n")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS, "docs/x.txt": "x\n",
                       "docs/plans/bill.md": plan("Billing", "G1, G2", extra=asks), "docs/DECISIONS.md": decisions + entry(1, "accepted")})
        docmap(root, "update")
        block = status_block(root)
        expect("**BILL-Q1** (Dana, since 2026-12-01): which rounding? See [the file](x.txt)." in block,
               "block: an open question, its link re-aimed", None)
        expect("**BILL-Q2** (Sam (ops), since 2026-12-02): which day do we bill?" in block, "a wrapped question is read whole")
        log = root / "docs/DECISIONS.md"
        log.write_text(decisions + entry(1, "accepted") + entry(2, "provisional - confirm with owner", "- **Answers:** BILL-Q1"), encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "D2 answers it provisionally: Dana must confirm" in p.stdout, "a provisional answer does not close", p)
        expect("D2 answers it provisionally" in status_block(root), "and the block says so")
        log.write_text(decisions + entry(3, "accepted", "Answers: BILL-Q1, BILL-Q2"), encoding="utf-8")
        docmap(root, "update")
        expect("## Questions" not in status_block(root), "an accepted decision closes both")
        log.write_text(decisions + entry(3, "superseded by D4", "Answers: BILL-Q1, BILL-Q2") + entry(4, "accepted", "Answers: BILL-Q2"), encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect("D3 answered it, and D4, which supersedes it, does not" in p.stdout and "BILL-Q2" not in status_block(root)
               and "open again" in status_block(root), "a superseding decision without Answers reopens the question", p)
        (root / "docs/BRIEF.md").write_text(BRIEF + "\nAsk BILL-Q1 (Dana, 2026-12-01): again?\nAsk Q7 (Dana, 2026-12-01): no family?\n"
                                            "Ask the owner first: not a question line.\n", encoding="utf-8")
        log.write_text(decisions + entry(5, "accepted", "Answers: NOPE-Q9"), encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 1 and "BILL-Q1 is asked in two places" in p.stdout, "one id asked twice is an error", p)
        expect("D5 answers NOPE-Q9" in warnings_of(p, "nobody asked"), "an answer to an unknown id warns", p)
        line = warnings_of(p, "Ask line(s) without")
        expect("1 Ask line(s)" in line and "docs/BRIEF.md:" in line, "an unreadable Ask line warns; prose does not", p)


@case("lifecycle", "7.0")
def a_doc_with_an_open_question_is_not_archived():
    """archive keeps open questions"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        retired = "# Old\nStatus: historical\n\n"
        fixture(root, {"docs/asks.md": retired + "Ask OLD-Q1 (Dana, 2026-12-01): still open?\n", "docs/done.md": retired + "text\n",
                       "docs/dir/plan.md": "# P\n" + LIVE + "\nAsk DIR-Q1 (Dana, 2026-12-01): open?\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect("asks.md (OLD-Q1)" in warnings_of(p, "holding an open question") and "1 retired docs" in p.stdout,
               "check names the retired doc that still asks", p)
        p = docmap(root, "archive", "--apply")
        expect("not moved: docs/asks.md" in p.stdout and (root / "docs/asks.md").exists() and not (root / "docs/done.md").exists(),
               "archive moves the rest and says what to do about this one", p)
        p = docmap(root, "archive", "--dir", "docs/dir")
        expect(p.returncode != 0 and "DIR-Q1" in p.stderr, "--dir refuses a folder that asks", p)


@case("core", "7.0")
def a_second_variant_of_one_file_fails():
    """declared variants"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        v = lambda of, more="": f'"""A copy.\n\nVariant of: {of} (adds a prior; until{more} the review ends)\n"""\n'
        fixture(root, {"docs/STATUS.md": BLOCK_STATUS, "demo/v1.py": v("demo/core.py:add", "\n")})
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "Variant of" not in p.stdout and "`demo/v1.py`: variant of `demo/core.py:add`: adds a prior "
               "(until the review ends)" in status_block(root), "one variant is listed, nothing fails", p)
        (root / "demo/v2.py").write_text(v("demo/v1.py"), encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 1 and "demo/core.py:add has 2 variants (demo/v1.py, demo/v2.py)" in p.stdout,
               "a variant of a variant counts against the chain's root: a second one is an error", p)
        (root / "demo/v3.sh").write_text("#!/bin/sh\n# A runner.\n# Variant of: demo/core.py:add (shell; until 2020-01-01)\n", encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 1 and "demo/core.py:add has 3 variants" in p.stdout, "two or more variants of one root, any depth: error", p)
        expect("demo/v3.sh (until 2020-01-01)" in warnings_of(p, "past their until date"), "a past until date warns", p)
        log = root / "docs/DECISIONS.md"
        log.write_text(FILES["docs/DECISIONS.md"] + "\n## D3. Keep them (2026-12-02; status: accepted)\n- **Accepts variants of:** "
                       "`demo/core.py:add`\n", encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        expect(p.returncode == 0 and "accepted by D3" in status_block(root), "an accepted decision lifts the error", p)
        for name, of in (("v4", "demo/v5.py"), ("v5", "demo/v4.py"), ("v6", "demo/none.py"), ("v7", "demo/core.py:nope")):
            (root / f"demo/{name}.py").write_text(v(of), encoding="utf-8")
        (root / "demo/v8.py").write_text('"""A copy.\n\nVariant of: demo/__init__.py\n"""\n', encoding="utf-8")
        docmap(root, "update")
        line = warnings_of(docmap(root, "check", "--all"), "Variant of line")
        expect(all(x in line for x in ("cycle", "demo/none.py does not exist", "demo/core.py defines no nope", "no difference, no until")),
               "cycle, missing target, missing difference and until", None)


@case("git", "7.0")
def update_says_which_typed_lines_it_replaced_and_merge_fix_heals_the_block():
    """hand edits and merges of the STATUS block"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS, "docs/plans/a.md": plan("Alpha", "G1")})
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "block")
        status = root / "docs/STATUS.md"
        (root / "docs/plans/a.md").write_text(plan("Alpha", "G1", state="moved on"), encoding="utf-8")
        p = docmap(root, "update")
        expect("replaced" not in p.stdout, "a regeneration from changed sources says nothing", p)
        status.write_text(status.read_text().replace(BLOCK_END, "Remember the invoices.\n" + BLOCK_END), encoding="utf-8")
        p = docmap(root, "update")
        expect("-Remember the invoices." in p.stdout and "moved on" in status.read_text() and "invoices" not in status.read_text(),
               "update replaces a typed line and prints it", p)
        sh(root, "git", "commit", "-qam", "state")
        for branch, state in (("one", "from one"), ("two", "from two")):
            sh(root, "git", "checkout", "-q", "-b", branch, "main")
            (root / "docs/plans/a.md").write_text(plan("Alpha", "G1", state=state), encoding="utf-8")
            docmap(root, "update")
            sh(root, "git", "commit", "-qam", branch)
        sh(root, "git", "merge", "-q", "one")
        (root / "docs/plans/a.md").write_text(plan("Alpha", "G1", state="from both"), encoding="utf-8")
        p = docmap(root, "merge-fix")
        expect("staged: docs/STATUS.md" in p.stdout and "<<<<<<<" not in status.read_text() and "from both" in status.read_text(),
               "merge-fix resolves a conflict inside the block", p)
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "merged")
        for branch, word in (("three", "Sell it."), ("four", "Keep it.")):
            sh(root, "git", "checkout", "-q", "-b", branch, "two")
            status.write_text(status.read_text().replace("Ship it.", word), encoding="utf-8")
            sh(root, "git", "commit", "-qam", branch)
        sh(root, "git", "merge", "-q", "three")
        p = docmap(root, "merge-fix")
        expect("left untouched" in p.stdout and "docs/STATUS.md" in p.stdout.split("left untouched")[1] and "<<<<<<<" in status.read_text(),
               "a conflict outside the block is left and listed", p)


@case("git", "7.0")
def start_prints_the_session_start_within_its_budget():
    """start"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        root.mkdir()
        local = ("# Machine\n\n## Standing permissions\n| What | Limit | Until | Given by |\n|---|---|---|---|\n"
                 "| submit jobs | 10 a day | 2020-01-01 | Dana |\n| merge fixes | - | until withdrawn | Dana |\n| deploy | - | soon | Sam |\n")
        flight = "\n## In flight\n| What | Health check |\n|---|---|\n| sweep 7 | `count sweep7` |\n\n## Blockers\n- Waiting for data.\n"
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS + flight, ".gitignore": "*.local.md\n",
                       "docs/plans/a.md": plan("Alpha", "G1", extra="Ask A-Q1 (Dana, 2026-12-01): ready?")})
        (root / "AGENTS.local.md").write_text(local, encoding="utf-8")
        sh(root, "git", "worktree", "add", "-q", "-b", "side", "../side")
        (root.parent / "side/docs/plans/a.md").write_text(plan("Alpha", "G1", state="on the side"), encoding="utf-8")
        sh(root.parent / "side", "git", "commit", "-qam", "side")
        p = docmap(root, "start")
        order = ["Bills that nobody has to check twice", "G1. Correct bills", "| sweep 7 | `count sweep7` |", "- Waiting for data.", "submit jobs",
                 "A-Q1 for Dana", "Alpha (docs/plans/a.md): half done", "1. Ship it.", "- side (worktree", "## Last work log",
                 "D2. Pure core", "find WORDS"]
        at = [p.stdout.find(x) for x in order]
        expect(p.returncode == 0 and -1 not in at and at == sorted(at), "start: every part, in order", p)
        expect("plans: docs/plans/a.md" in p.stdout, "start: the plan a branch touches", p)
        expect("EXPIRED 2020-01-01: ask again (submit jobs" in p.stdout and "merge fixes" in p.stdout and "NO READABLE END" in p.stdout,
               "start: permissions, expired and unreadable ones marked", p)
        expect("Cut to fit" not in p.stdout and "Missing:" not in p.stdout, "start: nothing cut or missing here", p)
        p = docmap(root, "start", "--budget", "290")
        expect("Cut to fit --budget 290: " in p.stdout and "Bills that nobody" in p.stdout and "count sweep7" in p.stdout
               and "Newest decisions" in p.stdout.split("Cut to fit")[1], "start: cut from the end, naming what was cut", p)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {})
        p = docmap(root, "start")
        expect(p.returncode == 0 and "no Purpose in docs/BRIEF.md: ask the owner" in p.stdout and "none recorded: ask before" in p.stdout
               and "## Goals" not in p.stdout and "D2. Pure core" in p.stdout, "start: a project with none of it", p)


@case("git", "7.0")
def start_never_drops_what_is_urgent():
    """start over budget: shortens work, then questions, then drops from the end; grants nothing that was not confirmed"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        local = ("# Machine\n\n## Standing permissions\n| What | Limit | Until | Given by |\n|---|---|---|---|\n"
                 "| read files | - | until withdrawn | Dana (list not confirmed) |\n| push | - | to confirm | Dana |\n"
                 "| test | - | until withdrawn | inferred from notes |\n| merge | - | until withdrawn | Dana, confirmed 2026-12-01 |\n")
        flight = ("\n## In flight\n| What | Health check |\n|---|---|\n| sweep 7 | `count sweep7` |\n\nScore them when all are done.\n\n"
                  "## Blockers\n- Waiting for data.\n")
        long = "a long sentence about where this stands " * 5
        plans = {f"docs/plans/p{i}.md": plan(f"Plan {i}", "G1", state=long, nxt=long, extra=f"Ask P-Q{i} (Dana, 2026-12-01): {long}?")
                 for i in range(1, 4)}
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS + flight, ".gitignore": "*.local.md\n", **plans})
        (root / "AGENTS.local.md").write_text(local, encoding="utf-8")
        p = docmap(root, "start", "--budget", "100000")
        order = ["## Purpose", "## Goals", "## In flight", "Score them when all are done.", "## Blockers", "## Standing permissions",
                 "## Open questions", "## Work", "## Next actions", "## Last work log", "## Newest decisions"]
        at = [p.stdout.find(x) for x in order]
        expect(-1 not in at and at == sorted(at) and "Cut to fit" not in p.stdout, "start: the order, In flight's paragraph too", p)
        expect(p.stdout.count("UNCONFIRMED: ask first (") == 3 and "- merge; limit: -; given by Dana, confirmed 2026-12-01; until withdrawn" in p.stdout,
               "start: an inferred or unconfirmed permission is never printed as granted", p)
        full = len(p.stdout) // 4
        p = docmap(root, "start", "--budget", str(full - 60))
        expect("work State shortened to" in p.stdout and "left out" not in p.stdout and "question texts" not in p.stdout
               and len(p.stdout) // 4 <= full - 60, "start: the State of the work lines is shortened before anything else", p)
        p = docmap(root, "start", "--budget", "60")
        kept = ["Bills that nobody", "G1. Correct bills", "| sweep 7 |", "Waiting for data.", "UNCONFIRMED", "P-Q1", "P-Q2", "P-Q3"]
        expect(all(x in p.stdout for x in kept) and "## Work" not in p.stdout and "questions as ids only" in p.stdout
               and "Still about" in p.stdout, "start: the urgent parts and the question ids survive any budget, and it says so", p)


@case("core", "7.0")
def goal_ids_and_work_order_can_be_set():
    """goal_prefix, Order, a title ending in a bracket, and a goal id another doc defines too"""
    brief = BRIEF.replace("**G1. Correct bills.**", "**M1. Correct bills (all of them)**").replace("**G2. Fast runs.**", "**M2. Fast runs.**")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        numbered = lambda title, n: plan(title, "M1").replace("- **State:**", f"- **Order:** {n}\n- **State:**")
        fixture(root, {"docs/BRIEF.md": brief, "docs/STATUS.md": BLOCK_STATUS, "docmap.toml": 'goal_prefix = "M"\nfix_as_errors = true\n',
                       "docs/plans/a.md": plan("Aaa", "M1"), "docs/plans/b.md": numbered("Bbb", 2), "docs/plans/c.md": numbered("Ccc", 1),
                       "docs/plans/d.md": plan("Ddd", "M1", status="proposal"), "docs/plans/e.md": plan("Eee", "M2")})
        docmap(root, "update")
        block = status_block(root)
        at = [block.find(f"[{x}]") for x in ("Ccc", "Bbb", "Aaa", "Ddd", "Eee")]
        expect(-1 not in at and at == sorted(at), "work: goal rank, current before proposal, Order, then title")
        expect("- M1. Correct bills (all of them)" in block, "a title keeps its closing bracket")
        p = docmap(root, "start")
        expect("M1. Correct bills (all of them)" in p.stdout, "start: so does the printed goal", p)
        p = docmap(root, "check")
        expect(p.returncode == 0 and "also defined outside" not in p.stdout and "Order that is no number" not in p.stdout,
               "nothing to say while ids are unique", p)
        (root / "docs/note.md").write_text("# Note\n" + LIVE + "\n- **M2.** The second refactor.\n- M9 is a part number.\n", encoding="utf-8")
        (root / "docs/plans/a.md").write_text(plan("Aaa", "M1").replace("- **State:**", "- **Order:** soon\n- **State:**"), encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check")
        line = warnings_of(p, "also defined outside")
        expect("docs/note.md:4 M2" in line and "M9" not in line and "goal_prefix" in line, "a goal id another doc defines is named", p)
        expect(p.returncode == 0 and "docs/plans/a.md" in warnings_of(p, "Order that is no number"),
               "an unreadable Order warns; neither fails CI", p)


@case("git", "7.0")
def update_reports_only_lines_a_person_typed():
    """a row left by an earlier uncommitted header is not typed text"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        ask = "Ask A-Q1 (Dana, 2026-12-01): first wording?"
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS, "docs/plans/a.md": plan("Alpha", "G1")})
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "block")
        (root / "docs/plans/a.md").write_text(plan("Alpha", "G1", state="draft", extra=ask), encoding="utf-8")
        docmap(root, "update")
        (root / "docs/BRIEF.md").write_text(BRIEF.replace("Fast runs", "Quick runs"), encoding="utf-8")
        (root / "docs/plans/a.md").write_text(plan("Alpha", "G1", state="final", extra=ask.replace("first", "second")), encoding="utf-8")
        p = docmap(root, "update")
        expect("replaced" not in p.stdout, "rows and bullets of an earlier uncommitted update are not reported", p)
        status = root / "docs/STATUS.md"
        status.write_text(status.read_text().replace(BLOCK_END, "- call the bank\n" + BLOCK_END), encoding="utf-8")
        p = docmap(root, "update")
        expect("-- call the bank" in p.stdout, "a typed bullet still is", p)


@case("git", "7.0")
def finish_does_not_ask_to_re_date_a_doc():
    """a changed verified doc is a note, not owed; a change of paths alone says nothing"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        old = "Status: current (verified 2020-01-01)\n\n"
        fixture(root, {"docs/said.md": "# Said\n" + old + "It takes a minute.\n",
                       "docs/moved.md": "# Moved\n" + old + "See [the code](../demo/core.py) and demo/core.py:4.\n"})
        docmap(root, "update")
        sh(root, "git", "add", "-A")
        sh(root, "git", "commit", "-qm", "docs")
        (root / "docs/said.md").write_text("# Said\n" + old + "It takes an hour.\n", encoding="utf-8")
        (root / "docs/moved.md").write_text("# Moved\n" + old + "See [the code](../demo/adapter.py) and demo/adapter.py:9.\n", encoding="utf-8")
        p = docmap(root, "finish")
        expect(p.returncode == 0 and "Still owed: nothing" in p.stdout, "a date is never owed", p)
        expect("info: docs/said.md: verified 2020-01-01, changed since: re-date it only if you checked the whole doc" in p.stdout,
               "the changed doc is noted", p)
        expect("docs/moved.md: verified" not in p.stdout, "a change of link targets and paths alone is not", p)


@case("core", "7.0")
def records_of_a_day_and_ignored_pairs_are_not_nagged():
    """corrections: dated records, corrections_ignore; beliefs: overturned without Holds for, a correction named anywhere"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {
            "docs/RESULTS.md": "# Results\n\nThe log.\n\n## 1. One (2026-11-01)\ntext\n\n## 2. Two (2026-11-02)\ntext\n\n"
                               "## 3. Correction to RESULTS 1-2: a unit (2026-11-03)\ntext\n",
            "docs/note.md": "# Note\n" + LIVE + "\nAs R1 and R2 found.\n",
            "docs/review_2026-11-02.md": "# Review\n" + LIVE + "\nAs R1 found.\n",
            "docs/BELIEFS.md": "# Beliefs\n" + LIVE + "\n## B1. It was so\n- **Label:** overturned\n- **Overturned by:** R2 (one run)\n"
                               "- **Checked:** 2999-01-01\n\nSee `R3` for the unit.\n"})
        docmap(root, "update")
        p = docmap(root, "check", "--all")
        line = warnings_of(p, "without naming the correction")
        expect("docs/note.md:4 R1" in line and "review_2026" not in line, "a doc with a date in its name is a record", p)
        expect("B1 Holds for" not in p.stdout and "B1 R2 corrected" not in p.stdout,
               "an overturned belief needs no Holds for, and a correction named anywhere in the entry counts", p)
        (root / "docmap.toml").write_text('corrections_ignore = ["R2 by R3", "R9 by R3"]\n', encoding="utf-8")
        docmap(root, "update")
        p = docmap(root, "check", "--all")
        line = warnings_of(p, "without naming the correction")
        expect("R1 without R3" in line and "R2 without" not in line, "an ignored pair is left out", p)
        expect("R9 by R3" in warnings_of(p, "corrections_ignore item(s)") and p.returncode == 0, "an unknown pair is reported", p)
        p = docmap(root, "get", "R2")
        expect("CORRECTED by" not in p.stdout, "and get says nothing about it either", p)


@case("core", "7.0")
def a_names_cell_holds_several_names():
    """names: comma-separated names, part of a name"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/NAMES.md": "# Names\n" + LIVE + "\n| Name | What it is | From | Recorded in |\n|---|---|---|---|\n"
                                        "| Ada, RTX PRO | two GPUs | \"the lab\" | |\n| floor twin | a cell | Ada | |\n"
                                        "| uniform twin | another | rtx pro | |\n"})
        docmap(root, "update")
        p = docmap(root, "check")
        expect("NAMES.md" not in p.stdout, "a From may name any of the names", p)
        p = docmap(root, "get", "rtx pro")
        expect("Ada, RTX PRO \u2014 two GPUs" in p.stdout and "children: floor twin, uniform twin" in p.stdout,
               "each name finds the row, in any case", p)
        p = docmap(root, "get", "twin")
        expect(p.returncode == 0 and "floor twin" in p.stdout and "uniform twin" in p.stdout and "no name is exactly" in p.stdout,
               "part of a name lists the rows that hold it", p)
        p = docmap(root, "find", "Ada")
        expect("NAMES.md:6 Ada, RTX PRO" in p.stdout, "find ranks one of the names", p)


@case("core", "7.0")
def the_reading_cost_is_that_of_start_when_sessions_run_it():
    """stats: AGENTS.md says `docmap.py start`, so STATUS and the WORKLOG are not read whole"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/STATUS.md": "# Status\nUpdated 2026-10-30.\n\n" + "word " * 9000})
        docmap(root, "update")
        p = docmap(root, "stats")
        expect("docs/STATUS.md" in p.stdout and "docmap.py start (output)" not in p.stdout, "without the line, the files whole", p)
        (root / "AGENTS.md").write_text("# Demo\n\nRun `python tools/docmap.py start` first.\n", encoding="utf-8")
        p = docmap(root, "stats")
        before = p.stdout.split("Read by entry")[0]
        expect("docmap.py start (output)" in before and "docs/STATUS.md" not in before and "docs/WORKLOG.md" not in before,
               "with it, what start prints", p)
        p = docmap(root, "check")
        expect("docs/STATUS.md: about" not in p.stdout and "session start total" not in p.stdout, "and check counts the same", p)


@case("core", "7.1")
def the_claims_check_has_a_home_a_short_form_and_a_trace():
    """7.1: summaries that say more than their source are caught by a fresh reader; the rule names when, the page how, and a skipped check is visible"""
    page = SKILL_DIR / "references/claims-check.md"
    text = page.read_text(encoding="utf-8") if page.exists() else ""
    flat = " ".join(text.split())
    for what, words in {"at most ten, strongest first": "at most ten claims", "only the list goes to the reader": "only that list",
                        "certainty": "How sure", "cases": "For which cases", "direction": '"not shown" is not "shown not"', "caveats": "Caveats",
                        "low usage": "top three yourself", "what was left out": "not checked against the source",
                        "no silent skip": "Never skip the check silently"}.items():
        expect(words in flat, f"claims-check.md: {what} ({words})")
    rows = [line for line in rules_section("What to do when").splitlines() if "references/claims-check.md" in line]
    expect(len(rows) == 1 and "milestone" in rows[0] and "not checked against the source" in rows[0],
           "one maintenance row says when to run it and what the short form leaves behind")
    for doc in ("SKILL.md", "references/consolidation.md", "references/changes.md"):
        expect("references/claims-check.md" in (SKILL_DIR / doc).read_text(encoding="utf-8"), f"{doc} points to it")


@case("core", "7.2")
def o109_generated_blocks_name_the_script_where_it_is():
    """O109: a project that runs the skill's copy from its own folder was told of a tools/docmap.py that does not exist"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS})
        install_docmap(root / "scaffold")
        run = lambda *a: sh(root, sys.executable, "scaffold/docmap.py", *a)
        run("update")
        text = (root / "docs/STATUS.md").read_text(encoding="utf-8")
        expect("generated by scaffold/docmap.py;" in text and "generated by tools/docmap.py" not in text and text.count("docmap:begin") == 1
               and "G1. Correct bills" in text, "O109: an old marker is recognised and renamed, its block filled once")
        p = run("update")
        expect("0 file(s) updated" in p.stdout, "O109: and stays so", p)


@case("core", "7.2")
def o110_a_goal_kept_up_by_routine_work_needs_no_plan():
    """O110: check asked for a plan for ever; O116: a goal whose plan is on hold is not forgotten either"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS})
        docmap(root, "update")
        line = warnings_of(docmap(root, "check"), "no live plan serves")
        expect("G1 Correct bills" in line and "G2 Fast runs" in line and "Kept up by" in line, "O110: both are named, with the way to say it")
        (root / "docs/BRIEF.md").write_text(BRIEF.replace("under a minute.", "under a minute.\n  Kept up by: the release checks."), encoding="utf-8")
        line = warnings_of(docmap(root, "check"), "no live plan serves")
        expect("G1 Correct bills" in line and "G2" not in line, "O110: a goal that says how it is kept up is left out")


@case("core", "7.2")
def o116_a_plan_on_hold_is_neither_work_nor_retired():
    """O116: a parked plan had to be live or historical, so eleven of them sat in archive_keep"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        parked = lambda when, why: f"Status: parked ({when}: {why})\n"
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS, "docs/plans/a.md": plan("Alpha", "G1"),
                       "docs/plans/side.md": plan("Side line", "G2", extra="Ask S-Q1 (Dana, 2026-12-01): go on?").replace(LIVE, parked(today, "waits for the new scanner"))})
        docmap(root, "update")
        block = status_block(root)
        work, rest = block.split("## Parked")[0], block.partition("## Parked")[2]
        expect("Alpha" in work and "Side line" not in work and "[Side line](plans/side.md)" in rest and "waits for the new scanner" in rest,
               "O116: out of the work table, listed below it with its reason")
        expect("S-Q1" in rest, "O116: its question is still waiting")
        p = docmap(root, "check")
        expect(p.returncode == 0 and not any(x in p.stdout for x in ("side.md", "no live plan serves")), "O116: check is content", p)
        expect("side.md" not in docmap(root, "archive").stdout, "O116: nothing to archive")
        p = docmap(root, "start")
        expect("## Parked plans" in p.stdout and "- [G2] Side line" not in p.stdout and "S-Q1 for Dana" in p.stdout, "O116: one line in start", p)
        old = (root / "docs/plans/side.md").read_text(encoding="utf-8").replace(today.isoformat(), "2020-01-01")
        (root / "docs/plans/side.md").write_text(old, encoding="utf-8")
        docmap(root, "update")
        expect("still wanted?" in warnings_of(docmap(root, "check"), "parked for"), "O116: after a while check asks whether it is still wanted")


@case("core", "7.2")
def permissions_say_what_holds():
    """O111: without a table AGENTS.md's grants still hold; O116: an event ends a permission; O119: `re-confirm by` is a date, not a doubt"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"AGENTS.md": FILES["AGENTS.md"] + "\n## What you may do\n- Freely: edit.\n", ".gitignore": "*.local.md\n"})
        expect("what AGENTS.md grants" in docmap(root, "start").stdout, "O111: points to AGENTS.md")
        soon = (today + datetime.timedelta(days=9)).isoformat()
        (root / "AGENTS.local.md").write_text(
            "# Machine\n\n## Standing permissions\n| What | Limit | Until | Given by |\n|---|---|---|---|\n"
            f"| run the sweep | once | until it has run | Dana |\n| push | - | re-confirm by {soon} | Dana |\n| deploy | - | soon | Dana |\n"
            "| delete | - | to confirm | Dana |\n", encoding="utf-8")
        p = docmap(root, "start")
        expect("- run the sweep; limit: once; given by Dana; until it has run (an event" in p.stdout, "O116: until an event", p)
        expect(f"- push; limit: -; given by Dana; until {soon}" in p.stdout, "O119: re-confirm by a date", p)
        expect("NO READABLE END" in p.stdout and "UNCONFIRMED: ask first (delete" in p.stdout, "a vague end or a doubt still grants nothing", p)


@case("core", "7.2")
def o112_o120_finish_asks_for_what_no_file_shows():
    """O112: BELIEFS only where the project keeps them; O120: what the owner said in passing was lost, and he had to say it again"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        brief = BRIEF + "\n## Said by the owner\n- <YYYY-MM-DD> (<who>): placeholder\n- 2026-12-01 (Dana): \"Late bills are worse than wrong ones.\"\n"
        fixture(root, {"docs/BRIEF.md": BRIEF})
        (root / "docs/BRIEF.md").write_text(brief.replace("- <YYYY-MM-DD> (<who>): placeholder\n", "- <their words>\n"), encoding="utf-8")
        out = docmap(root, "finish").stdout.split("a diff cannot answer")[1]
        expect("Said by the owner" in out and "BELIEFS" not in out and "what counts as success" in out, "finish: asks, and names only pages that exist")
        p = docmap(root, "start", "--budget", "60")
        expect("Late bills are worse than wrong ones" in p.stdout and "<their words>" not in p.stdout,
               "O120: start shows the remark at any budget until it has a place", p)
        (root / "docs/BELIEFS.md").write_text("# Beliefs\n" + LIVE, encoding="utf-8")
        expect("BELIEFS" in docmap(root, "finish").stdout.split("a diff cannot answer")[1], "with a beliefs page it is named")


@case("core", "7.4")
def o131_o132_no_point_of_a_message_and_no_untrue_line_is_left():
    """O131: requests in a message of many points were lost between sessions; O132: nothing asked for a README made untrue"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/BRIEF.md": BRIEF})
        (root / "docs/BRIEF.md").write_text(BRIEF + "\n## Said by the owner\n- 2026-12-27 (Dana): \"Can it also print the tax?\" (open)\n", encoding="utf-8")
        out = docmap(root, "finish").stdout.split("a diff cannot answer")[1]
        expect("several points in one message" in out and "`(open)`" in out, "O131: finish asks for every point")
        expect("print the tax?" in docmap(root, "start", "--budget", "60").stdout, "O131: start shows an open request at any budget")
    rows = (SKILL_DIR / "templates" / "maintenance.md").read_text(encoding="utf-8")
    expect("| a person sends several points at once" in rows and "| a change makes a line untrue that people read" in rows, "O131, O132: both have a row")


@case("core", "7.2")
def o114_the_package_parses_on_the_oldest_promised_python():
    """O114: a backslash inside an f-string's braces is a syntax error before Python 3.12, and the skill promises 3.11"""
    if sys.version_info < (3, 12):
        return expect(True, "this Python is the old one: the other cases ran on it")
    import io
    import tokenize
    bad = []
    for f in [SKILL_DIR / "scripts/docmap.py", SKILL_DIR / "scripts/slow_guard.py", *sorted((SKILL_DIR / "scripts/docmap").glob("*.py"))]:
        quotes = []   # the opening quotes of the f-strings we are inside
        for t in tokenize.generate_tokens(io.StringIO(f.read_text(encoding="utf-8")).readline):
            name = tokenize.tok_name[t.type]
            if name == "FSTRING_START":
                if quotes and quotes[-1] == t.string.lstrip("rRbBfF"):
                    bad.append(f"{f.name}:{t.start[0]}")
                quotes.append(t.string.lstrip("rRbBfF"))
            elif name == "FSTRING_END":
                quotes.pop()
            elif quotes and (name == "COMMENT" or name == "STRING" and ("\\" in t.string or quotes[-1] in t.string)):
                bad.append(f"{f.name}:{t.start[0]}")
    expect(not bad, f"O114: no f-string that needs Python 3.12 ({', '.join(bad) or 'none'})")


@case("core", "7.2")
def o119_a_note_after_a_sibling_path_does_not_hide_the_sibling():
    """O119: `sibling_x: /path (read-only; `docmap.py find` searches it)` searched nothing, and check was silent"""
    with tempfile.TemporaryDirectory() as tmp:
        root, other = Path(tmp) / "repo", Path(tmp) / "engine (old)"
        root.mkdir()
        other.mkdir()
        fixture(other, {"demo/solver.py": '"""Solves the cable equation on a tree."""\n'})
        fixture(root, {".gitignore": "*.local.md\n", "docmap.toml": 'fix_as_errors = true\nsiblings = [{name = "engine", purpose = "the simulator"}]\n'})
        docmap(root, "update")
        say = lambda value: (root / "AGENTS.local.md").write_text(f"# Machine\n- sibling_engine: {value}\n", encoding="utf-8")
        expect("sibling engine" not in docmap(root, "check").stdout, "no local file (CI): nothing is said")
        for value in (f"{other}", f"{other} (read-only; `docmap.py find` searches it too)", f"`{other}` (a note)"):
            say(value)
            p = docmap(root, "find", "cable equation")
            expect("engine:demo/solver.py" in p.stdout, f"O119: found with the path written as {value.replace(tmp, '')}", p)
        say(f"{tmp}/nowhere (moved)")
        p = docmap(root, "check")
        expect("sibling engine: the path sibling_engine" in p.stdout and p.returncode == 0,
               "O119: check says that it is no folder, and never fails on one machine's path", p)


@case("core", "7.2")
def o119_start_leaves_out_the_closing_parts_before_it_cuts_work_to_stumps():
    """O119: a State cut to 60 characters sent the reader to STATUS as well"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        long = "a long sentence about where this stands " * 5
        fixture(root, {"docs/BRIEF.md": BRIEF, "docs/STATUS.md": BLOCK_STATUS,
                       **{f"docs/plans/p{i}.md": plan(f"Plan {i}", "G1", state=long, nxt=long) for i in range(1, 7)}})
        full, seen = len(docmap(root, "start", "--budget", "100000").stdout) // 4, []
        for budget in range(full, full // 2, -15):
            out = docmap(root, "start", "--budget", str(budget)).stdout
            size = re.search(r"State shortened to (\d+)", out)
            seen.append((int(size.group(1)) if size else 200, "Newest decisions" in out.partition("left out: ")[2], "## Work" in out, budget))
        work = [s for s in seen if s[2]]
        expect(any(120 <= size < 200 and not gone for size, gone, _w, _b in work), f"O119: first the texts get shorter, down to 120 characters {seen}")
        expect(all(gone for size, gone, _w, _b in work if size < 120) and any(size < 120 for size, *_ in work),
               f"O119: below that only when the closing parts are gone {seen}")
        expect(all(size >= 60 for size, *_ in seen), "never below start_cut_min")


@case("core", "7.2")
def o121_a_correction_reminds_of_the_people():
    """O121: the records were corrected, the person who had been advised on the old reading was not told"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixture(root, {"docs/RESULTS.md": "# Results\n\n## 1. Blocks change little (2026-11-01)\ntext\n"})
        draft = root / "draft.md"
        draft.write_text("## Blocks change much (2026-12-01)\n- **Corrects:** R1 (two checks were too few)\n", encoding="utf-8")
        p = docmap(root, "results", "add", str(draft))
        expect(p.returncode == 0 and "tell the person" in p.stdout and "how many cases" in p.stdout, "O121: results add says so", p)
        draft.write_text("## Something else (2026-12-02)\ntext\n", encoding="utf-8")
        expect("tell the person" not in docmap(root, "results", "add", str(draft)).stdout, "O121: only for a correction")
        rules = rules_text()
        expect("whoever was given the old reading" in rules and "how many cases it rests on" in rules, "O121: and the rules say so")


@case("core", "7.2")
def o116_an_undated_sub_entry_is_as_old_as_its_entry():
    """O116: 8c without a date warned for ever under results_title_since"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        long = "The wiring keeps its lead " * 6
        fixture(root, {"docmap.toml": 'results_title_since = "2026-12-01"\n',
                       "docs/RESULTS.md": f"# Results\n\n## 8. Old (2026-11-01)\ntext\n\n### 8c. {long}\ntext\n\n## 9. New (2026-12-05)\ntext\n\n### 9b. {long}\ntext\n"})
        out = docmap(root, "check").stdout
        expect("entry 9b, " in out and "entry 8c, " not in out, "O116: the sub-entry of an old entry is left alone, that of a new one is not")


@case("core", "7.3")
def o122_a_small_project_gets_a_small_answer():
    """O122: on small repositories the full layer lost to no skill at all; size is decided before anything is installed"""
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    step0 = skill.split("## Step 0")[1].split("\n## ")[0]
    expect("references/small.md" in step0 and step0.index("Size first") < step0.index("Bootstrap"), "Step 0 asks for the size before the mode")
    page = SKILL_DIR / "references/small.md"
    text = " ".join(page.read_text(encoding="utf-8").split()) if page.exists() else ""
    for what, words in {"when": "Is it small?", "the README stands alone": "complete in itself", "dangers first": "before how to use it",
                        "a check of behaviour": "compares **behaviour**", "no tooling": "**Not:** `docmap.py`", "no talk about itself": "Nothing in the project speaks of this skill",
                        "review only": "review only", "when to grow": "When it outgrows this"}.items():
        expect(words in text, f"small.md: {what} ({words})")


def select(tiers: set[str] | None, since: str | None, only: str | None, external: bool):
    """Yield (case, skip reason or None) for every registered case that passes the filters."""
    for c in CASES:
        tier, ver, name, _fn = c
        if tiers is not None and tier not in tiers:
            continue
        if since and version_key(ver) < version_key(since):
            continue
        if only and not re.search(only, name, re.I):
            continue
        yield c, ("python-impl: tied to docmap.py itself" if external and tier == "python-impl" else None)


def main(argv: list[str] | None = None) -> int:
    global CMD
    ap = argparse.ArgumentParser(description="docmap conformance evals (see the module docstring)")
    ap.add_argument("--cmd", help="command that runs the implementation under test (default: this docmap.py)")
    ap.add_argument("--tier", help="comma-separated tiers: " + ", ".join(TIERS))
    ap.add_argument("--since", metavar="X.Y", help="only cases added in release X.Y or later")
    ap.add_argument("--only", metavar="PATTERN", help="only cases whose name matches this regular expression")
    ap.add_argument("--list", action="store_true", help="list the selected cases and exit")
    a = ap.parse_args(argv)
    tiers = set(t.strip() for t in a.tier.split(",") if t.strip()) if a.tier else None
    if tiers and tiers - set(TIERS):
        ap.error(f"unknown tier(s) {', '.join(sorted(tiers - set(TIERS)))}; tiers: {', '.join(TIERS)}")
    if a.since and not re.fullmatch(r"\d+(\.\d+){0,2}", a.since):
        ap.error("--since takes a version like 5.10 or 5.17.1")
    if a.only:
        try:
            re.compile(a.only)
        except re.error as e:
            ap.error(f"--only: {e}")
    if a.cmd:
        CMD = shlex.split(a.cmd, posix=os.name != "nt")
        if not CMD:
            ap.error("--cmd is empty")
    chosen = list(select(tiers, a.since, a.only, bool(a.cmd)))
    if a.list:
        for (tier, ver, name, _fn), skip in chosen:
            print(f"{tier:13} {ver:7} {name}" + (f"   (skipped: {skip})" if skip else ""))
        return 0
    ran = 0
    for (tier, ver, name, fn), skip in chosen:
        if skip:
            print(f"SKIP {name} ({skip})")
            continue
        fn()
        ran += 1
    if not ran:
        print("project-foundations evals: no case selected")
        return 2
    missed = f", {len(SKIPPED)} skipped: {'; '.join(dict.fromkeys(SKIPPED))}" if SKIPPED else ""
    print(f"project-foundations evals: {len(FAILURES)} failure(s){missed}" + (f" ({ran} case(s) run)" if len(chosen) != len(CASES) else ""))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
