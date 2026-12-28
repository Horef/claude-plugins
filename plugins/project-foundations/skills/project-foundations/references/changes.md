# Changes by version: what an upgrade does, offers, or leaves alone

Status: current (verified 2026-12-22). Read it in an upgrade (`references/upgrade.md`, step 6b) from the project's foundations version (`[tool.docmap.foundations]` `version`, else `DOCMAP_VERSION` in its `tools/docmap.py`) to the skill's, and when the person asks what is new or what they could ask for. Newest first; one table per version from 6.7.0, prose before it.

Kinds:
- **auto**: arrives with the new `tools/docmap/` copy; nothing to do. Goes in the report's "Done automatically".
- **do**: the upgrade applies it (template lines, config, a moved file) when the row's module is in the project. Goes in "Changed in your files". Where the project has its own version of a template line, show the person both and keep theirs unless they choose the template's.
- **offer**: optional. One the project already has is neither done nor declined: skip it. Put every offer of the upgrade to the person in one question, with its pitch; record a yes as done and a no in `[tool.docmap.foundations]` `declined`; never offer a declined row again unless the person brings it up.

Module: the module the row belongs to (`references/modules.md`); `core` rows apply to every project. Skip the rows of modules the project does not have.

## 7.4.0 (2026-12-28)
| Kind | Module | Change | How |
|---|---|---|---|
| do | core | Of several points a person sends at once, each is done, answered, declined with a reason, or written down in their words as `(open)`; `finish` asks for it, `start` shows the open ones | copy the maintenance row "a person sends several points at once" and the end of the `Said by the owner` line in `templates/agents.md`; go through the person's last long messages once |
| do | core | A change that makes a line untrue that people read (README, guide, folder README) fixes the line in the same commit | copy the maintenance row "a change makes a line untrue that people read"; where the project has a quickstart, a test that runs its commands |

## 7.3.0 (2026-12-23)
| Kind | Module | Change | How |
|---|---|---|---|
| auto | core | New small projects get a complete README, a short AGENTS.md and one check instead of the full layer (`references/small.md`) | nothing; a small project that already has the layer keeps it unless its owner wants it smaller: mention it once |

## 7.2.0 (2026-12-23)
| Kind | Module | Change | How |
|---|---|---|---|
| do | core | What the owner says in passing has a home: a line under `Said by the owner` in the brief, word for word, shown by `start` until a goal, belief, plan or rule carries it; `finish` asks for it | copy the section from `templates/brief.md`, the line from `templates/agents.md` ("Before you finish") and the maintenance row; collect remarks already made |
| do | core | A corrected result reaches the people who were given the old reading: `results add` reminds, the maintenance row says so; advice in a chat names how many cases it rests on | copy the row "a result, review or bug overturns an earlier entry" and the convention line |
| do | workstreams | A plan can be on hold: `Status: parked (<date>: waits for <what>)`; STATUS lists it below the work table, its questions stay open | give side plans kept in `archive_keep` only for this reason that Status, and take them off the list |
| offer | core | A goal that routine work serves says `Kept up by: <how>` in its entry, and `check` no longer asks for a plan | ask the owner which goals |
| auto | core | `start` keeps work lines readable longer (`start_cut_first`), accepts `until <event>` and `re-confirm by <date>` in the permissions table, and points to `AGENTS.md` when there is no table | nothing |
| auto | siblings | A note after a sibling's path no longer breaks `find`; `check` warns, on this machine only, about a path that is no folder | nothing |
| auto | experiments | An undated sub-entry is as old as the dated entry above it for `results_title_since` | nothing |
| auto | core | Generated blocks name the script where it really is; Python 3.11 runs `docmap.py` again (7.0 and 7.1 needed 3.12) | nothing |

## 7.1.0 (2026-12-22)
| Kind | Module | Change | How |
|---|---|---|---|
| do | core | The claims check: before a milestone or a write-up, at most ten claims people will act on are compared with their sources by a fresh agent, and the wording is weakened where the source says less; a short form for when usage is low | copy the row "reach a milestone, or are about to hand over ..." from `templates/maintenance.md`; the procedure is `references/claims-check.md` |

## 7.0.0 (2026-12-22)
| Kind | Module | Change | How |
|---|---|---|---|
| do | core | The brief holds the owner's Purpose in their words and ranked Goals with ids; plans name the goal they serve | `references/upgrade.md`, 6d.1: ask the owner; never guess |
| do | workstreams | STATUS's work table is generated from plan headers (`Serves`, `Question`, `State`, `Next`, `Who`), with open questions and declared variants | 6d.2 and 6d.3; a project that keeps a hand-written STATUS leaves the markers out |
| do | core | `AGENTS.md` holds only what must be known before acting (8 KB); reasons, details and event rows live in `docs/MAINTENANCE.md` | 6d.4; keep the project's own wording |
| do | core | Three commands carry a session: `docmap.py start`, `find <what it should do>` before building, `finish` before the commit | new lines of `templates/agents.md` |
| do | core | Questions for a person have ids: `Ask BILL-Q1 (who, date): ...`, closed by an accepted decision that says `Answers: BILL-Q1` | turn STATUS's open questions into `Ask` lines |
| do | core | The rule on generality: the simplest version first, general at the second real case; a copy is declared (`Variant of:`) and `check` stops a third. It replaces "general by default" | replace the two old convention lines, unless the owner prefers the old rule: ask |
| do | core | A summary carries the label, extent and caveats of what it summarises | convention line |
| do | compute | Standing permissions are rows with a limit and an end date in `AGENTS.local.md` | collect them from notes; ask the owner to confirm |
| do | core | Several branches to merge: reached tests per branch, one full run for the merged result | Git section of MAINTENANCE |
| offer | beliefs | `docs/BELIEFS.md`: what we think now, how sure, for which cases, and what would change it | 6d.5 |
| offer | names | `docs/NAMES.md`: what the short names mean and what comes from what | 6d.5 |
| offer | siblings | `find` also searches neighbour projects | `siblings` in the config, paths in `AGENTS.local.md` |
| offer | core | A cold start: a fresh agent answers ten questions; what it gets wrong is the repair list | `references/cold-start.md` |

## 6.11.0 (2026-12-22)
| Kind | Module | Change | How |
|---|---|---|---|
| auto | core | A corrected entry says so: `get`, `find`, `pack`, `why` and the generated index mark an entry that a later one corrects (`- **Corrects:** R54 (...)`, or a title or item that starts "Correction to RESULTS 54"); `check` counts live docs that cite it without the correction | nothing; work through `check --all` when the docs are next audited |
| auto | experiments | `results add` refuses a title over `results_title_max` (120 characters) and starts every refusal with `REFUSED, nothing written`; the index cuts long old titles; `check` reports citations of results that do not exist, also in unpushed commit messages | nothing |
| offer | experiments | `check` warns for each long title in entries from a date on | set `results_title_since` to the upgrade date |
| auto | core | `worktrees link [DIR]` adds the `worktree_links` to an existing worktree and `check` names worktrees that lack them; `rotate --dry-run` shows what would move and the tokens saved; `check --all` lists every item of a summed-up warning | nothing |
| do | code-map | `check` warns about folder descriptions over `readme_description_max` (300 characters), because MAP.md shows the whole first sentence | shorten the first sentence, move the rest below it |
| offer | python-graph | A pytest guard lists unmarked slow tests and fails very slow ones | copy `scripts/slow_guard.py`, set its two bounds from a measured run (`references/testing.md`, section 1) |

## 6.10.0 (2026-12-20)
| Kind | Module | Change | How |
|---|---|---|---|
| offer | python-graph | A test or tool may name what it serves in its first 40 lines (`# Serves: D36`, `# Serves: docs/plans/x.md#section`); `docmap.py tests-triage` lists tests whose target is superseded, historical, closed or gone (info only, exit 0) | add `Serves:` lines where a test guards one decision or plan section; run `tests-triage` at the consolidation checkpoint |

## 6.9.1 (2026-12-20)
| Kind | Module | Change | How |
|---|---|---|---|
| auto | users | `references/users.md` points to the docs-for-people skill for writing and reader-testing the README and guide | nothing |

## 6.9.0 (2026-12-20)
| Kind | Module | Change | How |
|---|---|---|---|
| auto | core | `check`'s Decided-by warning reads the DECISIONS index whatever its id prefix (`decided_by_index` names another); `runs` keeps two runs at one path as two rows; `merge-fix` never stages a file left with a hand-written conflict; a symlinked git-ignored folder in a worktree is no longer a broken guide path | nothing |
| auto | experiments | `runs add --path` checks the path exists (over ssh for prefixes in `path_hosts`) and writes nothing when it does not; `results add DRAFT.md` appends a helper's draft section with the next result id | set `path_hosts` for cluster paths |
| offer | core | `worktrees new NAME` creates a helper worktree and links the git-ignored folders listed in `worktree_links` | list the folders a worktree needs in `worktree_links` |
| auto | public | export strips its own `[tool.docmap.public]` / `[public]` table from exported config; the leak check matches the configured private docs only and flags paths to files the export leaves out; `export --dry-run --worktree` plans the working tree; the broken-link check follows `[public] rename`; the summary counts only what the public repo keeps | nothing |
| offer | users | The default README for people is short (what it is, prerequisites, the first 3 commands, the next needs, links) with the manual in `docs/guide/` or `docs/guide.md`; `guide_dir` may be a folder, one file or `README.md` | moving an existing manual README into the guide needs the owner's OK |
| do | core | Session start pulls with `git pull --rebase=merges` (plain `--rebase` flattens a local merge) | copy the line from `templates/agents.md` |
| do | core | Git: run `check` after the last STATUS/WORKLOG edit (also at merge); optional per-clone pre-commit hook; `importorskip` before any import of a package CI lacks | copy both lines from `templates/agents.md` |
| do | core | Conventions: "Two sides of one computation agree by record" (`references/testing.md` section 6) | copy the line; offer to write `docs/CONTRACTS.md` where a pair exists |
| do | core | Maintenance row: retiring a tool, diagnostic, experiment or code path takes its tests in the same commit | copy the row |
| do | lifecycle | Maintenance rows: a resolved review or dated record turns historical in the same commit and is archived promptly; finishing a line of work runs `archive --apply` | copy the rows |
| offer | experiments | Consolidation checkpoint Part 3: test triage | read `references/consolidation.md` when the checkpoint comes due |
| auto | core | Retrofit 8a / upgrade 6c: slow-test tiers are an offer when the default run is the release gate or documented to contributors | nothing |

## 6.8.0 (2026-12-13)
| Kind | Module | Change | How |
|---|---|---|---|
| auto | core | `tests-for` counts only files pytest collects (the project's `python_files`, else `test_*.py` / `*_test.py`); helpers under test folders are named on a line of their own and never appear in `--paths` | nothing |
| auto | core | `worktrees --remove` keeps a merged worktree that holds git-ignored files other than tool caches (run outputs, data) and lists them with their size; `--remove --force` deletes them; `worktree_disposable` names the caches it may delete | nothing |
| do | core | Decision entries get a **Decided by** line (`templates/decisions.md`) and the DECISIONS row of the maintenance table asks for it (`templates/agents.md`). Where git log shows more than one person, `check` warns (for the owner) about entries without one | copy both lines; when `git log --format=%an` shows more than one person, set `decided_by_since` to the upgrade date. Never fill in who decided an old entry from a guess: ask, or take the commit's author with the person's OK |
| do | core | The worktree line under Git: outputs of long runs go to the main checkout, never only into a helper's worktree | copy from `templates/agents.md` |

## 6.7.1 (2026-12-08)
| Kind | Module | Change | How |
|---|---|---|---|
| auto | core | `references/testing.md` section 5: CI differences beyond packages are reproduced in a Linux container, never by pointing HOME at an empty folder on macOS (keychain dialogs) | nothing; read it before setting up CI's conditions |

## 6.7.0 (2026-12-08)
| Kind | Module | Change | How |
|---|---|---|---|
| auto | core | `check` prints warnings in three groups: for the owner (a decision), review (re-check before changing; time-based items), fix now (mechanical); the summary splits the count | nothing; the AGENTS.md line below tells agents what each group asks of them |
| auto | core | The update notice is an `info:` line (never a warning) and also finds project-foundations installed through Claude Code (`installed_plugins.json` in `$CLAUDE_CONFIG_DIR`, `~/.claude`, `~/.claude-*`), `PROJECT_FOUNDATIONS_DIR` or the skills clone | nothing |
| auto | core | `id_missing_exempt` skips history by default (`docs/archive/*`, `docs/worklog/*`, `docs/WORKLOG.md`, `backlog/*`) | a project that set the key replaces the default: add those globs to its list |
| do | core | Conventions: "General designs that take their numbers from the data" replaces "General code takes its numbers from outside"; new "A process that will run again is a pipeline" and "Fail loudly; no silent fallbacks"; the "Keep this file short" line prefers a test or check over a new rule | copy from `templates/agents.md`. For a sequence still done by hand, name it and start its friction log; never build the pipeline in the upgrade |
| do | core | Under "Before every commit": `check`'s warnings belong to the project (fix the fix group, re-check review items, list owner items once) and the update notice is told once | copy from `templates/agents.md` |
| do | core | STATUS gets "Waiting for the owner", carried forward until answered | `templates/status.md`; move open questions the owner must answer there |
| do | core | `[tool.docmap.foundations]` records version, modules and declined offers | `references/upgrade.md`, "The foundations record" |
| offer | core | **Mechanical warnings fail CI** (`fix_as_errors = true`): broken STATUS tables, missing paths, unknown config keys and other fix-group warnings become errors, so they cannot pile up. Never the review or owner groups, which depend on dates and decisions | fix every fix-group warning first, then set the key; new projects get it at setup |
| offer | core | **CI's conditions on this machine**: a conftest blocker makes optional packages look uninstalled and unsets variables the CI runner lacks, so a local run reproduces CI's failures before the push (for projects with CI whose dev machine has extra packages, data or a different platform) | `references/testing.md` section 5 and the pre-push line under Git in `templates/agents.md`; check that the local run reproduces CI's last failure count |

## Before 6.7

What each earlier version added, as prose (moved from the upgrade procedure). Read the part after the project's version; treat each item as **do** unless it says "optionally".

Coming from an older `tools/docmap.py` (compare `DOCMAP_VERSION`): replace the script (since 6.0: the launcher `tools/docmap.py` and the package folder `tools/docmap/`; `rm -rf tools/docmap && cp -r <skill>/scripts/docmap tools/docmap && cp <skill>/scripts/docmap.py tools/docmap.py`, without `__pycache__`, and make sure `__pycache__/` is git-ignored; since 6.6 the package ships its own `README.md`, so the folder's purpose paragraph survives the replacement; coming from an older copy, `update` refills its generated table), then bring AGENTS.md's session-start and finding-your-way lines up to `templates/agents.md` (since 5.2: `find` and `get D<n>` instead of reading DECISIONS whole; since 5.3: the Scaffolding line under the title and the maintenance row that sends lessons about the scaffolding to the skill; since 5.6: the "Design for what will vary next" line under Conventions; since 5.9: the Workstreams table in STATUS (`templates/status.md`) and the new-line-of-work maintenance row, the "One id, one meaning" line under Conventions, and the `[module]` tags on the lines that belong to one module (keep a tagged line only when the project has that module, and drop the tag); since 5.10: the supersede-a-decision row, with its partial form; since 5.15: the worktree line under Git, removal as part of the merge; since 5.17: the list below), run `update`, and `stats` to see what a session now reads.
   Since 5.17 (coming from an older copy): `update` adds a Status column to generated folder tables of folders that hold docs and creates `docs/archive/README.md` (a generated table of the archive) when `docs/archive/` exists. Then:
   - Session start: bring "Start of every session" back to the template's list (status/pull, AGENTS.local, STATUS, the latest WORKLOG entry; everything else when the work touches it). List the project-specific additions (extra docs to read every session, old reviews, notes) for the person to keep or drop; never drop one silently.
   - Retired docs: `docmap.py archive` (dry run) lists the historical and superseded docs in live folders; show the list, then `archive --apply` (or schedule it): it rewrites links and exact path mentions, code and scripts included, so run the tests; decide the bare names it lists; `update`, `check`. Under `lifecycle_strict`, `check` fails on retired docs left in live folders longer than `archive_grace_days`, so do this in the upgrade. Records of live folders stay (`archive_keep`; set it if the project's records live elsewhere); old briefs without Status lines: `archive --legacy 'docs/briefs/*'`.
   - Ids: `check` now prints one line per id family; for domain tokens that collide with ledger ids (harmonics F1, F2; cortical layers L1-L6) add `id_cite_exempt` regexes (`["F[0-2]"]`) instead of retagging prose.
   - STATUS: fix the tables `check` reports (a stray `|` splits a cell); move finished workstreams to a "Done" line; re-check `Works` rows older than `verify_max_days`; with the compute module, add the In-flight table (`templates/status.md`) and the session-start line that checks it (`templates/agents.md`, `[compute]`).
   - Maintenance table: the finish-a-line-of-work row, the long-job row (`[compute]`) and the archive step in the milestone row (`templates/agents.md`).
   Since 5.18+: add the helper-branch rules under Git in `templates/agents.md` (helpers on a branch reserve numbered prefixes with `docmap.py next <dir>`, never edit STATUS/WORKLOG on a branch, and use `docmap.py merge-fix` on generated-file merge conflicts); optionally run `docmap.py merge-driver --install`.
   Since 5.21: `check` checks `docs/RESULTS.md` entries for provenance fields (run/commit, config, command, date, output); Upgrade sets `results_provenance_since` to the upgrade date (YYYY-MM-DD) so only new entries warn per entry (when unset, `check` prints one summary warning; `results_provenance = "off"` disables it).
   Since 5.22: `check` verifies `id_resolve` typed id prefixes resolve to a definition in docs (no double-report with `indexes`) and checks that `RESULTS.md` `Run:` references exist in `docs/RUNS.md`.
   Since 6.0: docmap is a launcher plus a package (`tools/docmap.py` and `tools/docmap/`); behaviour, options and output are unchanged. A project that kept only the old single file must copy the folder too, or the launcher fails to find its modules. A project that edited its copy carries the change back to the skill's `scripts/docmap/<module>.py` (Learning loop).
   Since 5.23: `templates/workflow-card.md` and `templates/start-here.md` added; `check` verifies file paths, line ranges and churn in `workflows_dir` (`docs/workflows`).

Since 6.2 (tests): add the tests-in-tiers line under Environment and commands and the two Conventions lines (numbers from outside, claims first) from `templates/agents.md`; set `general_paths` in the docmap config when the project has modules meant to be general.
