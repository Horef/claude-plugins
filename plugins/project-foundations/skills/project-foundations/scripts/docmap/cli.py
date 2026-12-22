"""Project map, code lookups and doc-health checks for agents and humans (stdlib only, Python >= 3.11).

Installed by the project-foundations skill (source: its scripts/docmap.py; see DOCMAP_VERSION). Commands (run from the repository root):
  python tools/docmap.py update        regenerate docs/MAP.md, the generated block in every folder
                                       README.md, and the indexes in DECISIONS.md / RESULTS.md
  python tools/docmap.py check [--base REF] [--all]
                                       CI gate: exit 1 if anything generated is stale or docs are broken; --base REF adds
                                       info-only hints about Python files changed since REF (docstring drift, new constants);
                                       --all: aggregated warnings list every item, not the first three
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
  python tools/docmap.py tests-for [PATH...] [--base REF] [--paths]
                                       the test files that import PATH, directly or through other modules; --base REF:
                                       the Python files changed since REF (merge base, working tree) as PATHs;
                                       --paths: only the test paths on one line, for `pytest $(... --paths)`
  python tools/docmap.py tests-triage  info only: test files and tools whose `Serves: D36` / `Serves: docs/plans/x.md#section`
                                       line names a retired target (superseded or historical decision, closed plan section
                                       or doc, archived doc) or a missing one; files with no Serves line are only counted
  python tools/docmap.py pack QUERY... [--files PATH...] [--budget TOKENS]
                                       one budgeted orientation brief for a topic: files, signatures, field flow, live
                                       decisions/results/facts, tests, recent commits; never over the budget
  python tools/docmap.py get ID...     print only these entries: D12 (DECISIONS), R5 (RESULTS), B3 (a belief, with its
                                       evidence), a WORKLOG date, or a name from NAMES.md (its ancestors and children);
                                       an entry a later one corrects (`Corrects: R5`, "Correction to RESULTS 5") says so first
  python tools/docmap.py find WORDS [--all | --code | --docs]
                                       (say what it should do, with other words for an idea: find "reuse|cache response|answer")
                                       do we already have this? Code ranked by purpose, workflows and commands, names,
                                       decisions and results, other docs (best first; live ones, then
                                       retired docs, kept records and the archive) and sibling repositories
  python tools/docmap.py finish [--base REF] [--staged]
                                       what this change still owes: runs `update`, lists what only the author can do, shows
                                       existing code close to anything new, asks three questions; exit 1 when something is
                                       owed. --staged judges the index alone
  python tools/docmap.py depends [WORDS]  live decisions with a **Depends on:** line (matching the words): what to re-check after a model, platform or library switch
  python tools/docmap.py stats         what an agent reads: token estimates of the files it reads whole
  python tools/docmap.py stats --accept   record today's session-start total; check then warns only on growth past it
  python tools/docmap.py rotate [--keep N] [--dry-run]
                                       move WORKLOG entries from earlier months to docs/worklog/YYYY-MM.md;
                                       --keep N: keep only the newest N entries, whatever their month; --dry-run: print
                                       what would move and the tokens before and after, write nothing
  python tools/docmap.py worklog TITLE BODY_FILE|- [--status] [--no-rotate]
                                       add a dated entry at the top of WORKLOG.md; on the default branch of the
                                       main worktree it rotates earlier months and, above worklog_max_tokens, the
                                       oldest entries (elsewhere, or with --no-rotate, it prints the rotate command);
                                       --status also sets STATUS.md's 'Updated' date to today
  python tools/docmap.py runs          merge local run manifests and the remote ledger into the run index (docs/RUNS.md;
                                       needs [tool.docmap.runs])
  python tools/docmap.py runs add ID --path WHERE [--commit SHA] [--config PATH] [--note TEXT] [--set key=value ...]
                                       add or update a run that has no local manifest (a cluster run) in the ledger
                                       (docs/runs/remote.jsonl): --commit must exist in git, --path is required for a new id,
                                       dotted --set keys nest; a re-added id merges, given flags win
  python tools/docmap.py runs import DIR [--path-prefix PREFIX]
                                       add or update ledger records from every manifest.json under DIR (copied back from
                                       a cluster); a note already in the ledger is kept
  python tools/docmap.py results add DRAFT.md|-
                                       append a drafted `## <title>` entry to the RESULTS log under the next number; every
                                       `Run:` id must be in the run index and the title within results_title_max characters,
                                       else REFUSED and nothing is written; warns on missing provenance
  python tools/docmap.py export --to DIR [--ref REF] [--dry-run]
                                       public module ([tool.docmap.public]): write the public tree of REF (default HEAD;
                                       allowlist, renames, private blocks) into the git repository DIR after a leak check;
                                       --dry-run: print the plan (added, changed, removed, binary files, leaks), write
                                       nothing. Never commits, tags or pushes: it prints the commands for you
  python tools/docmap.py local         print what can be detected about this machine, for AGENTS.local.md
  python tools/docmap.py worktrees new NAME [--branch B] [--base REF] [--path DIR]
                                       create a worktree (default ../<repo>-NAME, branch NAME) and symlink the git-ignored
                                       folders and files in worktree_links (data, AGENTS.local.md) from the main checkout
  python tools/docmap.py worktrees link [DIR]
                                       add those links to an existing linked worktree (default: the current one); nothing
                                       is overwritten, exit 1 when a configured link cannot be made
  python tools/docmap.py worktrees [--remove [--force]]
                                       linked worktrees whose branch is merged; --remove removes the clean ones
                                       and deletes their branches (git branch -d). One that holds git-ignored files
                                       other than tool caches (worktree_disposable) is kept unless --force; uncommitted
                                       changes always keep it. check: warning, error once idle longer than
                                       worktree_stale_days
  python tools/docmap.py docs [--all]  the audit queue: live (current, proposal) docs with their Status line, oldest
                                       verification first, then counts of retired docs and kept records; --all: every doc
  python tools/docmap.py next DIR      next free numeric prefix in DIR (keeps zero-padding; scans local branches and worktrees)
  python tools/docmap.py merge-fix     resolve conflicts in generated files, regenerate them and git-add; list other conflicts
  python tools/docmap.py merge-driver --install
                                       add merge=docmap to .gitattributes and set per-clone git config merge.docmap.driver
  python tools/docmap.py start [--budget TOKENS]
                                       the first command of a session: purpose, goals, work, open questions, jobs in
                                       flight, other branches and worktrees, beliefs to look at, this machine's standing
                                       permissions, the last work log entry and newest decisions; cut from the end to fit
                                       the budget (start_max_tokens), saying what was cut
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

import sys

from .archive import cmd_archive
from .check import cmd_check
from .code_cmds import cmd_calls, cmd_deps, cmd_field, cmd_map, cmd_show, cmd_tests_for, cmd_uses, cmd_where
from .ctx import self_cmd
from .docs import cmd_depends, cmd_local, cmd_stats
from .finish import cmd_finish
from .git_ops import cmd_merge_driver, cmd_merge_fix, cmd_next, cmd_rotate, cmd_update, cmd_why, cmd_worklog, cmd_worktrees
from .ids import cmd_ids
from .lifecycle import cmd_docs
from .pack import cmd_pack
from .public import cmd_export
from .runs import cmd_results, cmd_runs
from .search import cmd_find, cmd_get
from .start import cmd_start
from .triage import cmd_tests_triage


COMMANDS = {"export": cmd_export, "pack": cmd_pack, "field": cmd_field, "why": cmd_why, "key": cmd_field, "tests-for": cmd_tests_for, "tests-triage": cmd_tests_triage, "update": cmd_update, "check": cmd_check, "where": cmd_where, "show": cmd_show, "uses": cmd_uses, "rotate": cmd_rotate, "runs": cmd_runs, "results": cmd_results,
            "calls": cmd_calls, "deps": cmd_deps, "map": cmd_map,
            "get": cmd_get, "find": cmd_find, "depends": cmd_depends, "stats": cmd_stats, "worklog": cmd_worklog,
            "local": cmd_local, "docs": cmd_docs, "ids": cmd_ids, "worktrees": cmd_worktrees, "archive": cmd_archive,
            "next": cmd_next, "merge-fix": cmd_merge_fix, "merge-driver": cmd_merge_driver,
            "start": cmd_start, "finish": cmd_finish}


def main() -> None:
    import gc
    gc.disable()  # a short run that keeps every parsed tree: the cyclic collector only costs time (about 2x on parsing)
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS or (sys.argv[1] in {"where", "show", "uses", "calls", "get", "find", "worklog", "field", "key", "tests-for", "why", "pack"} and len(sys.argv) < 3):
        sys.exit(__doc__.replace("python tools/docmap.py", f"python {self_cmd()}"))
    COMMANDS[sys.argv[1]](sys.argv[2:])
