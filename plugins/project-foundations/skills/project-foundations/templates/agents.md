Produces `AGENTS.md`; read when it is written (Bootstrap) or restructured (Retrofit, Upgrade 3 and 6b), and by Audit to compare a drifted one.

```markdown
# <Project name> - agent instructions

<One or two sentences: what this project is.> It is **not** <the main non-goal>.
Goal, scope and open questions: `docs/BRIEF.md`. Scaffolding: the project-foundations skill (version in `tools/docmap.py`, `DOCMAP_VERSION`).

## Start of every session
1. `git status` (and `git pull --rebase=merges` if there is a remote; plain `--rebase` flattens a local `--no-ff` merge). Do not commit, discard or overwrite changes you did not make; ask.
2. Read `AGENTS.local.md` (git-ignored): this machine's interpreter, paths, limits and quirks. If it is missing, create it from `AGENTS.local.example.md` with `python tools/docmap.py local` and the user's answers.
3. Read `docs/STATUS.md`; skim the latest entry in `docs/WORKLOG.md`. Everything else (briefs, reviews, plans, notes) only when the work touches it.
4. [compute] Check every row of STATUS's In-flight table with its command before other work; report successes and failures, not file counts.
5. Before changing behavior covered by a decision, find it with `python tools/docmap.py find <topic>` and read it with `python tools/docmap.py get D<n>`. Never read `docs/DECISIONS.md` whole: it only grows. [experiments] Likewise `docs/RESULTS.md`.

## Finding your way
1. [code-map] `docs/MAP.md` (generated): every folder and code file with a one-line summary.
2. [code-map] The folder's `README.md`: purpose, folder rules, and a generated table of its files and who imports them.
3. [code-map] The file's header docstring; `python tools/docmap.py show <path>` lists its symbols, signatures and importers.
4. [python-graph] Before changing a function or class: `python tools/docmap.py where <Name>` (definition, importers, every use); run the tests it lists. `calls <Name>` shows its callers and callees, `deps <folder>` how modules depend on each other, `map --budget 2000` the repo's most-used symbols.
5. `docs/START_HERE.md` (human + agent quickstart and "what breaks, how to tell, how to fix" table) and `docs/workflows/` (workflow cards for repeated tasks: files with line ranges, commands, failure signs).
6. [users] User docs live in `docs/guide/` (index `docs/guide/README.md`: quickstart, how-tos, glossary); the `README.md` is the front door and links them.

## Environment and commands
- `python` means the interpreter named by `python` in `AGENTS.local.md` (<how the env is built, e.g. `conda env create -f env/environment.yml`>); never the base interpreter. (Python projects only; for another toolchain name its key instead.)
- Install: `<command>`. Tests (offline, fast): `<command>`. Docs check: `python tools/docmap.py check`.
- [python-graph] Tests in tiers (`references/testing.md` in the project-foundations skill): while working, the tests the change reaches: `python -m pytest $(python tools/docmap.py tests-for --base main --paths)`; before committing, the default run (slow tests skipped); before merging, everything (`-m ''`). A test that is slow by nature gets `@pytest.mark.slow` in the same commit.
- [python-graph] A new test or tool carries one header line naming what it serves, `# Serves: D36` or `# Serves: docs/plans/x.md#section` (grammar: `references/testing.md`, section 7); `python tools/docmap.py tests-triage` lists those whose target is retired.
- [compute] Limits: stay within `memory_budget` (AGENTS.local.md); ask before <heavy work>; heavy jobs run on <where; access details under `compute` in AGENTS.local.md>.

## Boundaries
- Read-only: <paths in the repo; checkouts outside it by their AGENTS.local.md key>. Never commit: <paths/patterns> (in `.gitignore`; never `git add -f`).
- Tracked files name AGENTS.local.md keys, never their values: no absolute paths, user or host names (`docmap.py check` flags home paths and the local file's paths).
- [architecture] Import boundaries are enforced by `docmap.py check` (`[tool.docmap.forbid]` in `pyproject.toml`; listed in `docs/MAP.md`).
- <Sensitive-data rule, if any.>

## Conventions
- **Design for what will vary next.** Before building something that will keep being used (a screen, a config schema, a file format, a function's signature, a report or figure layout), ask what it will have to hold next: new parameters, conditions, item kinds, tests. Make it handle them from the data (iterate over fields, diff an item against its siblings, name values from their keys and units) rather than from a hand-written list of today's cases; anything a special case does not list must still show, never vanish.
- **One id, one meaning.** A bare id such as `H1` or `A3` must mean one thing across the repo. Project-wide families (D decisions, R results) are numbered once; ids local to one folder (a plan's steps, a ledger's rows, a question's hypotheses) carry that folder's short tag when cited from outside it (`NB-H1`, not `H1`). `docmap.py check` warns when a file cites an id bare that is defined in several places; `docmap.py ids` lists the families and where each is defined.
- **General designs that take their numbers from the data.** The default for every method (timeouts and retries, schedules, stop rules, thresholds, batch, cache and sample sizes, budgets): written for any input, task or run, its numbers set from measured quantities (latency, load, noise, rates, sizes) rather than constants tuned on today's cases, e.g. retry until a stated deadline, or add trials until a decision is resolved at a stated confidence, instead of a fixed count. A value that must remain (a service limit, a confidence level, a cost cap, a bar from a decision) is a required argument with no default, justified in the docstring, set in config next to the decision behind it and recorded with the run; only the method's own constants stay in code. General machinery (engine, framework, pipeline, trainer) stays apart from domain specifics (business rules, handlers, loss, evaluator) behind one small interface: task knowledge lives in the task's own code, and adding a case means adding a file, not editing the machinery. A design fitted to one case is built only when the person asks for one.
- **A process that will run again is a pipeline.** A repeating mechanical sequence (a release, a data import, a report, a migration, an experiment batch) gets one entry command; one that needs judgment at each step gets a workflow card instead. Stages chain automatically, each taking its inputs from the previous stage's outputs and the run's own config, never from a hand-written list; a stage can be rerun safely (it skips finished outputs and writes atomically), and outputs record the code revision and resolved config. One health check counts per stage what succeeded, failed or is missing against what was expected (never files written or jobs submitted), and a how-to lets any person or agent run it. Build it the second time the sequence is done by hand, or the first time when it clearly recurs. Until it exists, keep a friction log beside the work (date, what failed, cost, what the pipeline should do instead): it becomes the pipeline's spec.
- **Fail loudly; no silent fallbacks.** A missing input, unsupported case or failed step raises an actionable error (what, where, how to fix); never a quiet default, mock, substitution or skipped item.
- **Two sides of one computation agree by record.** When two components must compute the same thing (a trainer and its judge, an engine and its reference simulator, a writer and its reader), each writes the values it actually used, from the objects it built, and a check compares them field by field; an unclassified or one-sided field fails. Anything left out of the comparison (an exclusion list entry) carries its reason and, where it claims "cannot change the result", a test; an option that changes the result gets a D entry when it is added (the project-foundations skill's `references/testing.md`, section 6).
- **Surprising result: check the claims first.** Docstrings and comments are claims: before theorising, check the few on the critical path in a short run, and leave the check behind as a test or an early assert. Code that carries state across steps (training loops, simulations) gets a two-step repeatability test and always-on asserts for the first steps.
<Only project-wide rules an agent would get wrong. Folder-specific rules live in that folder's README.>

## Keeping the project maintained
Update in the same commit as the change that requires it. A line tagged `[module]` belongs to that module: include it only when the project has chosen the module, and drop the tag.

| When you… | Update |
|---|---|
| add a code file | [code-map] its header docstring/comment: first line = what it is for (shown in the map), then how to use it |
| add a folder with code | [code-map] its `README.md`: a purpose paragraph whose first sentence stands alone |
| change what a file or folder is for | [code-map] that first line / paragraph |
| add, move, rename or delete files | run `python tools/docmap.py update` |
| learn a fact about this machine (path, interpreter, limit, quirk) | `AGENTS.local.md` only; if every machine needs that key, add it to `AGENTS.local.example.md` |
| finish a unit of work | `docs/STATUS.md` (overwrite) and a new entry at the top of `docs/WORKLOG.md` with commands and results (`python tools/docmap.py worklog "TITLE" body.md --status` inserts it dated, sets STATUS's date and, on the default branch, rotates old entries) |
| start a long job (cluster, overnight) | [compute] a row in STATUS's In-flight table: what, started (date, job id), a health-check command whose output counts successes and failures, expected end (YYYY-MM-DD); remove the row when the job is read |
| choose between alternatives, or fill a gap | the next D entry in `docs/DECISIONS.md`, with **Decided by** naming who made the call (in a repo several people work in, "the user" names nobody: write the person's name or role); to reverse one, a new entry that supersedes it; an attempt that failed goes in the **Tried** line of the decision it served |
| switch a model, platform or key library | `python tools/docmap.py depends WORDS` lists the decisions that depend on it: re-check each |
| add or change a module boundary | [architecture] `docs/ARCHITECTURE.md` and `[tool.docmap.forbid]` |
| change user-visible behavior, CLI or config | [releases] `README.md` and `CHANGELOG.md` |
| change what works, what is ported or what is next | `docs/STATUS.md` only: the README never restates project state, it links `docs/STATUS.md` |
| change a command, flag or output that a guide page shows | [users] that page in `docs/guide/`, in the same change; `docmap.py check` warns about backticked paths and `python -m` modules that no longer exist |
| add a command or workflow users run | [users] an example in `examples/` (or a test) that the test suite runs, then its guide page; a command that cannot run in tests is marked "Not run" in prose |
| cut a release of the public repository | [public] tag, then `python tools/docmap.py export --to <dir> --ref <tag> --dry-run`, review the plan, the binary list and any leaks, run `export`, test in `<dir>`; the person publishes (never commit, tag or push the public repository yourself). User docs stay free of private references: no internal ids, machine paths or people's names, and maintainer-only lines in exported files sit in a `<!-- private:start -->` ... `<!-- private:end -->` block |
| a method stabilises, or before a paper or release | [experiments] a consolidation checkpoint (research audit, flags and variants, test triage): the project-foundations skill's `references/consolidation.md`; outcome in `docs/reviews/` and STATUS |
| run an experiment | [experiments] `python tools/docmap.py runs`; a numbered section in `docs/RESULTS.md` citing the run id |
| start a new line of work (a feature, an investigation, a research question, a write-up; multi-session work) | [workstreams] give it one home (a plan in `docs/plans/<slug>.md` with a Status line, or its own folder such as `docs/research/<slug>/`) and a row in STATUS's Workstreams table; results, decisions and runs still go to RESULTS, DECISIONS and RUNS |
| finish a line of work | [workstreams] its plan's Status becomes `historical (done <today>; results <ids>)`; its STATUS row leaves the Workstreams table for one "Done" line pointing to its folder or write-up; [lifecycle] then `python tools/docmap.py archive --apply` (at a branch's merge, the lead does it for the plan the branch finished) |
| resolve the last open finding of a review, or write a dated one-off record (a test log, a smoke check, a one-time measurement) | [lifecycle] in the same commit its Status becomes `historical (resolved <today>)` or `historical (record of <date>)`; `check` then lists it as retired: archive it promptly (`archive --apply`; under `lifecycle_strict`, `check` fails `archive_grace_days` after it retired), not at the next milestone |
| retire a tool, diagnostic, experiment script or code path (delete it, or move it to `backlog/` or the archive) | its tests in the same commit: `python tools/docmap.py tests-for <path>` lists those that import it; a test that exists only for it goes with it, a regression test for code that stays is kept or moved onto that code (`references/consolidation.md` in the project-foundations skill, Part 3) |
| write or substantially revise a doc in `docs/` | its Status line: `current (verified <today>)`, `proposal (<today>)`, `superseded by <id>` or `historical`; a decided proposal is superseded by its D entry |
| repeat a multi-file task | add or update a workflow card in `docs/workflows/<task>.md` (files + line ranges, commands, outputs, failure signs; `docmap.py check` checks paths and ranges) |
| change a default, preset or key number | [facts] its source (config/code); `docmap.py update` regenerates `docs/FACTS.md`. Docs cite FACTS.md rather than copying the value |
| supersede a decision | fully: the old entry's status (heading `status:` field or `Status:` line) says `superseded by D<n>`; partly: keep it accepted and add `partly superseded by D<n>: <which part>` (`check` reads that as partial and does not list its citations). Fix the live docs that `check` then lists |
| find that this scaffolding itself (a template rule, the docs layout, a `docmap.py` check or command) misleads you, is missing something or costs too much | nothing here: send it to the skill that installed it, `python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note project-foundations <kind> "<what happened, what would have helped>" --context <this project>` (if that fails and the person takes part in improving their skills, an `Observations for project-foundations` block in your reply); lessons about other skills go to that skill the same way |
| reach a milestone (a result merged, a phase closed) | [lifecycle] a docs audit: `python tools/docmap.py docs` (live docs, oldest first), re-read the oldest or affected docs against code, DECISIONS and RESULTS, fix them and re-date their Status lines; then `python tools/docmap.py archive` (dry run) and `archive --apply` move retired docs to `docs/archive/` (it rewrites links and exact paths, code included: run the tests; decide the bare names it lists) |

- Before every commit: `python tools/docmap.py update`, then `python tools/docmap.py check` (CI runs it too). When `check` warns about old WORKLOG months, run `python tools/docmap.py rotate` on the default branch (`rotate --keep N` also moves older entries of the current month).
- `check`'s warnings belong to the project, not to whoever caused them. Fix the "fix now" group whatever its origin (a separate commit when it is not from your change). Re-check a "review" item before touching it: never re-date a doc or a Works row you did not verify. Add each "for the owner" item you cannot settle to STATUS's Waiting for the owner, once. An `info:` line about a newer project-foundations: tell the person once; upgrade only when they ask.
- Never describe planned or partial work as done; say how it was verified.
- Keep this file short; prefer a test or a check over a new rule, and add a rule only when an agent got something wrong.

## Git
- One logical, tested change per commit: <commit style>, summary ≤72 chars, body says why; cite D/R ids.
- Before committing: tests and docs check green, `git diff --check` clean, staged diff reviewed for never-commit files. `check` reads the working tree, so run it after the last edit to STATUS or WORKLOG too (also when the lead writes them at a merge); a per-clone `.git/hooks/pre-commit` that runs `python tools/docmap.py check` (with the interpreter from AGENTS.local.md) makes this automatic.
- Before pushing code, run the tests under CI's conditions: `<command, e.g. CI_BLOCK_IMPORTS=<packages CI lacks> CI_UNSET_ENV=<variables CI lacks> python -m pytest -q -m ''>` (the project-foundations skill's `references/testing.md`, section 5). A green run on this machine alone does not predict CI. A test that needs one of those packages calls `pytest.importorskip` before any import that pulls the package in.
- After committing: `git push origin <branch>` (run unpiped if the SSH key prompts; never ask for or store the passphrase). If you can't push, say so.
- Never force-push, rewrite pushed history or amend pushed commits. Ask before anything destructive.
- A separate worktree (`git worktree add ../<repo>_<topic> -b <branch>`) is for parallel work only. Removing it is part of the merge: right after merging, run `python tools/docmap.py worktrees --remove` (removes clean merged worktrees and their branches; keeps any with uncommitted changes, and any holding git-ignored files other than tool caches unless `--force`). Outputs of long runs (results, logs, checkpoints) go to the main checkout or a path outside the worktree, never only into a helper's worktree. `docmap.py check` warns about a merged worktree and fails once it has sat idle a day.
- Helpers on a branch: reserve a numbered script prefix with `python tools/docmap.py next <dir>` and report it (`check` warns on duplicate numeric prefixes in a folder). Never edit `docs/STATUS.md` or `docs/WORKLOG.md` on a branch; put your entry in your report and the lead writes STATUS/WORKLOG at merge. If a merge conflicts in generated files, run `python tools/docmap.py merge-fix`.
```
