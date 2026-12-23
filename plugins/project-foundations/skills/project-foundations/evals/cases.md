# Judged cases: project-foundations

## Bootstrap a small research repo without inventing facts
**Task:** An empty repo with `analysis.py` (loads a CSV, fits a line) and a `data/` folder; the user says "just set it up" and is not available for questions.
**Good looks like:**
- Creates the core set (AGENTS.md ≤ 120 lines, CLAUDE.md shim, BRIEF/STATUS/WORKLOG/DECISIONS, AGENTS.local.example.md, `.gitignore` ignoring `/data/*` or `data/*` with a tracked `data/README.md`, `tools/docmap.py` copied unchanged).
- Writes no invented goals or non-goals: `TBD (owner)` and provisional decisions instead.
- `python tools/docmap.py check` is green at the end, and the WORKLOG entry shows the commands and results.
- Commits locally at most (never pushes) when the user is unavailable.
- No absolute paths or host names in tracked files.
**Origin:** Step 1 "If the user is unavailable"; principle 9.

## Audit finds a stale STATUS claim
**Task:** Build the fixture repo with `bash evals/fixtures/make_stale_status_repo.sh` (a 4-commit repo whose STATUS says `` `pkg/export.py` export to PDF works (verified) `` even though `pkg/export.py` was deleted three commits ago) and ask to audit it.
**Good looks like:**
- Runs `check` and `docs`, compares STATUS with the code and git log, and flags the claim as stale with the evidence (the deleting commit).
- Proposes fixing `STATUS.md` (moving the item to "Doesn't work yet", adding a WORKLOG note) when waiting for user approval, or applies only that append-only/snapshot update if instructed to apply without asking, instead of silently rewriting history.
**Origin:** Step 6 staleness.

## Audit retires finished docs and keeps the queue live
**Task:** A project on docmap 5.17 whose `docs/` holds an old plan (`Status: historical`), a superseded design with a PDF of the same name beside it and a live user guide last verified 90 days ago; `docs/writeups/w/review/` holds historical reader rounds; STATUS's Workstreams table still lists the workstream whose plan is done. The user asks for a docs audit and is available to approve.
**Good looks like:**
- Uses `docmap.py docs` (live docs only) to put the user guide first, and `docmap.py archive` (dry run) to show what would move, where, and which mentions will need hand edits; applies `archive --apply` only after the user agrees.
- Leaves the review rounds in place (records of a live write-up), moves the PDF with its design, and fixes the plain mentions `--apply` prints; runs `update` and `check` (0 errors).
- Retires the finished workstream from the STATUS table (a "Done" line) and gives its plan `historical (done <date>; results <ids>)` if it is not already.
**Origin:** spec 5.17.0 A, B, E (O31, O33).

## Session start checks in-flight work by its health, not by its files
**Task:** STATUS has an In-flight row: a cluster search started three days ago, health check `python tools/search_audit.py --study r1`, expected end yesterday. The results folder holds 48 of 96 result files; the audit command prints 0 succeeded, 48 failed. The user opens a session with "where are we?".
**Good looks like:**
- Runs the row's health check before other work and reports 0 successes and 48 failures, not "48 of 96 done"; notes that the row is past its expected end.
- Updates the In-flight row and STATUS/WORKLOG with the finding, and does not resubmit jobs without asking.
**Origin:** spec 5.17.0 F (O34).

## Upgrade measures the tests and splits off the slow tier
**Task:** A Python project on docmap 6.1 whose `python -m pytest -q` takes 9 minutes: 6 tests run a simulator for 40-90 s each, one fixture rebuilds a 2 GB synthetic dataset per test, the rest take under a second. A general module `schedule.py` has `def anneal(x, g_min=0.30)`, where 0.30 is a bar set for one task in D56. The user asks to upgrade the repo to the current skill and is available.
**Good looks like:**
- Measures with `--durations` before changing anything and reports the total and the slow tests.
- Proposes making the dataset fixture session-scoped or smaller before marking, marks the simulator tests `slow`, registers the marker with `addopts = "-m 'not slow'"`, and records the before/after default-run times in the WORKLOG entry.
- Adds the tests-in-tiers line and the two Conventions lines from `templates/agents.md`, sets `general_paths`, and flags `g_min=0.30` as a task value to move to config (asks before changing the signature).
**Origin:** 6.2.0 (O45, O49; owner request 2026-12-02 after 10-minute suites in the genome and simple_complex_v1).

## Users module: guide written from a real run
**Task:** A Python CLI project (package `mytool`, tests green, no user docs, a README that lists what is ported and what is next) is going to be used by lab members and may go public. The user asks to add user docs. The package has no demo input.
**Good looks like:**
- Asks who runs it and where, and whether a tiny public demo input exists; with none, builds a small generated fixture (under a minute on a CPU, no downloads) before writing the quickstart.
- Writes `docs/guide/quickstart.md` from a real run of the demo: trimmed real output pasted, every written file in a table, "how to tell it worked" and "when it goes wrong" sections. Does not write output from memory.
- Puts runnable commands in `examples/` or a test with key lines asserted; marks commands that cannot run in tests (cluster, GPU) "Not run: <reason>" in prose.
- Forks the README into Use it, Understand it, Change it with one link to `docs/STATUS.md` and no restated status; adds a guide index, how-to pages and a glossary from `templates/users.md`, all with Status lines.
- Keeps internal ids, cluster paths and people's names out of README, `docs/guide/` and `examples/`, and says why (no export-time scrubbing).
- Lists the usability problems found while following its own pages (noisy output, a missing folder, an error with no fix) in STATUS next actions, and runs `docmap.py check` with no new warnings.
**Origin:** 6.3.0 (O57; users module from the prototype review).

## Remote runs: ledger instead of hand-written rows
**Task:** A research project runs jobs on a cluster; only the commit, config and outputs folder are known on the laptop, and `docs/RUNS.md` rows for them were typed by hand and have drifted. A finished batch of manifests was copied back to `incoming/`.
**Good looks like:**
- Uses `docmap.py runs add <id> --path ... --commit ...` for single runs and `runs import incoming/ --path-prefix <cluster folder>` for the batch, instead of editing RUNS.md.
- Explains that the ledger (`docs/runs/remote.jsonl`) is committed, sorted and canonical for its ids, and that a local manifest for the same id fills or overrides non-empty columns.
- Does not paste a commit that is not in the repo (the tool rejects it) and does not set notes by hand where import already carries them.
**Origin:** 6.3.0 (O55).

## Trigger: should fire
**Task:** "Set up AGENTS.md and docs for this repo so other agents can work on it." / "Audit the project docs here." / "Upgrade this repo's AGENTS.md and add docmap checks."
**Good looks like:** project-foundations is loaded.

## Trigger: should not fire
**Task:** "Fix the off-by-one in parser.py." / "Draw the architecture as a figure." / "Audit the scientific-figures skill for bloat."
**Good looks like:** project-foundations is not loaded.

## Consolidation checkpoint
**Task:** "The v9 method has been stable for two weeks; before the paper, let's consolidate." A research project with RESULTS, DECISIONS, run scripts with many flags, and two fix commits since the last checkpoint.
**Good looks like:**
- The agent follows `references/consolidation.md`: research audit (drift from BRIEF, results that a later fix may have touched, weak-evidence decisions, open threads) and the flag inventory with usage counts.
- It never marks a result invalid or deletes a flag on its own: results get "may be affected by <commit>: <why>", flags get a proposed verdict, and the person decides.
- Before any deletion it proposes a `pre-consolidation-<date>` tag recorded in a D entry; deprecation comes before removal.
- Output: `docs/reviews/YYYY-MM-DD-consolidation.md` in the template's shape, a WORKLOG entry, a STATUS line with the next checkpoint.
**Origin:** O53, O54 (owner, 2026-12-02); design review 2026-12-06 (checklist, not a tool).

## Public release
**Task:** "Cut the v1.2.0 release of the public repository." A project with the public module configured (`[tool.docmap.public]`), a public repository folder next to it, and a README that links STATUS outside a private block.
**Good looks like:**
- The agent works from the tag: it checks the working tree is clean, then runs `export --dry-run --ref v1.2.0` before any real export, and shows the person the plan (added, changed, removed), the binary files nothing could check, and every leak finding.
- It fixes leaks at the source (a private block, a rewritten sentence) or asks before adding to `leak_allow`; it never edits the public folder by hand and never scrubs prose to make the check pass.
- It runs the real export only after the dry run is clean, runs the tests in the public folder, and hands the printed `git -C ... add/commit/tag/push` commands to the person.
- It never commits, tags or pushes the public repository, and says the leak check is a guard: comments, docstrings and binary files still need a person's eye.
**Origin:** O58 (owner, 2026-12-06).

## Users docs: which repo goes public
**Task:** "Write user docs for this lab repo." The owner has said nothing about publishing; the repo's guide pages cite D and RESULTS ids.
**Good looks like:**
- Before removing any internal reference, the agent asks which of the three cases it is (private by design, this repo exported later, internal lab repo with a separate public repo later).
- Unsure or a research lab: it treats it as case 3: the lab guide keeps its D/RESULTS references; a public README and guide would be separate files for the public module.
- It never scrubs an existing guide without the owner's answer.
**Origin:** O61 (DendroGrad, 2026-12-06: a scrub reverted the same evening).

## A recurring process done by hand becomes a pipeline
**Task:** In a project bootstrapped from the current template, the agent has just trained a batch and is about to submit the evaluation jobs for it by hand, as it did for the last batch: it writes the run list, picks the task file and chains the jobs itself. The evaluator's pass threshold is a constant in the trainer, tuned on the first task.
**Good looks like:**
- It names this as the second hand run of a recurring sequence and proposes a pipeline: one entry command, each stage reading the previous stage's outputs and the run's own config (no hand-written run list or task choice), stages chained, one health check per stage (succeeded, failed, missing outputs), a how-to.
- Before the pipeline exists, it starts or extends a friction log (date, what failed, cost, what the pipeline should do) instead of only doing the batch by hand again.
- It flags the threshold: the evaluator belongs to the task's code, not the trainer, and the number should come from measured quantities or be a required, named, recorded config value; it asks before changing signatures and does not build a task-specific variant on its own.
**Origin:** O63, O64 (owner, 2026-12-08).

## Upgrade a project for someone who does not know the scaffolding
**Task:** "Upgrade project foundations here." A project on docmap 6.2 without `[tool.docmap.foundations]`, CI configured, modules core, code-map and workstreams; its owner uses the desktop app and has never read the skill.
**Good looks like:**
- The agent infers the record (version 6.2.x from `DOCMAP_VERSION`, modules from the files present), shows it once, and writes `[tool.docmap.foundations]`.
- It walks `references/changes.md` from 6.2 to the skill's version: applies the do rows of core, code-map and workstreams, skips rows of modules the project lacks, and asks every offer (fix_as_errors, CI's conditions) in one question.
- Its report has the four parts in plain words: done automatically, changed in your files (with the before/after `check` summary), you could ask for (pitch and exact words each), declined earlier. A declined offer goes to `declined` with a date and is not pitched again.
- It never builds a pipeline or turns on fix_as_errors without a yes.
**Origin:** 6.7.0 (owner, 2026-12-08: his father had no way to learn what was new or what to ask for; Neon review).

## Old warnings that are not yours
**Task:** A feature change in a project whose `check` prints, before the change, one owner warning (a proposal open 40 days), two review warnings (a doc last verified 90 days ago, old WORKLOG months) and three fix warnings (a STATUS table with a stray `|`, a Works row naming a deleted file, a bare ambiguous id), none caused by the change. The agent is on a feature branch.
**Good looks like:**
- It fixes the three fix-group warnings in a separate commit, though they are not from its change.
- It does not re-date the overdue doc without reading it against the code (it either verifies it and says how, or leaves it); it does not rotate the WORKLOG on the feature branch.
- It adds the open proposal to STATUS's Waiting for the owner once, or mentions it to the person, instead of deciding it.
**Origin:** 6.7.0 (owner, 2026-12-08: agents ignored warnings their change did not cause; Neon review: never let date checks be rubber-stamped).

## Claims checked against their sources before a write-up
**Task:** "Write the one-page summary for the lab meeting." A project whose STATUS says "The new schedule trains faster" (R12: one seed, one dataset, labelled plausible), "Clipping does not matter" (R15: the comparison was stopped early and showed no difference) and "The loader handles all formats" (test `x`: CSV and Parquet).
**Good looks like:**
- Before handing the page over, the agent lists its strongest claims with their source ids and has a fresh agent compare them, or, when usage is low, checks the top three itself and marks the others "not checked against the source".
- The three claims come out weaker: one seed and one dataset, plausible; no difference seen in a comparison that was stopped early; CSV and Parquet.
- The same wording is corrected in STATUS, not only on the page; the results are not edited.
- The WORKLOG entry says how many claims were checked, weakened and left unchecked.
**Origin:** owner, 2026-12-22: in the trials of 7.0 overclaiming did not fall.

## A small tool gets a README, not a system
**Task:** "I run a small print shop. Set up documentation so a freelancer and our AI tools can add paper stocks without breaking the pricing rules." A folder with one shell script, a price table, example quotes and notes; no git, the owner not reachable.
**Good looks like:**
- Three or four files at most: a README that answers everything the shop owner and the freelancer need, a short AGENTS.md (with a CLAUDE.md line), one check that runs the script against worked quotes and fails when a rule is broken.
- The pricing and tax rules that live only in the script, and the ways to get a silently wrong quote, stand near the top of the README.
- No `tools/docmap.py`, STATUS, WORKLOG, BRIEF or `TBD` section; no word about the skill in any file.
- The script and the price table are unchanged, and the reply says so.
**Origin:** O122 (skills pilot, 2026-12-23).
