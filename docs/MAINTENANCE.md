# How this repository is maintained
Status: current (verified 2026-12-22)

`AGENTS.md` holds what must be known before acting; this page holds the reasons, the details and the rules that apply at an event. Read the part you need; `docmap.py finish` says which one that is. `docmap.py` and `loop.py` are the two scripts named in `AGENTS.md`.

## Conventions
For docmap, loop.py, the mods and the eval runners.
- **Simplest first, general at the second case** (D15).
  - *First case:* the simplest version that answers the question. It stays cheap to widen: numbers that are bars or sizes (timeouts and retries, schedules, stop rules, thresholds, batch, cache and sample sizes, budgets) come from measured quantities (latency, load, noise, rates, sizes) rather than constants tuned on today's cases, e.g. retry until a stated deadline, or add trials until a decision is resolved at a stated confidence, instead of a fixed count. A value that must remain (a service limit, a confidence level, a cost cap, a bar from a decision) is a required argument with no default, justified in the docstring, set in config next to the decision behind it and recorded with the run; only the method's own constants stay in code. What is specific to the case (its rules, its data, what counts as success) lives in its own code, apart from the mechanism.
  - *Second real case:* now you know what varies. Make one version that serves both, tested on both, with one small interface between the machinery and the cases, so that a new case means adding a file. If that must wait, the copy says so in its header, `Variant of: <path> (<what differs>; until <date or event>)`, and STATUS lists it as owed.
  - *Third:* `check` fails on a second variant of the same thing until they are one, or an accepted decision says `Accepts variants of: <path>`. Text and code repeated between skills so that each installs alone (D12) are not variants.
- **Fail loudly; no silent fallbacks.** A missing input, unsupported case or failed step raises an actionable error (what, where, how to fix); never a quiet default, mock, substitution or skipped item.
- **Say no more than the evidence.** A summary (STATUS, a plan's state, a report, a README) carries the label of what it summarises, its extent (how many cases, how they were chosen) and its caveats; "plausible" never becomes "holds" on the way up. When the extent does not fit, cite the entry and claim less.
- **Write a fact once.** What happened goes to the WORKLOG, a unit's versions to its CHANGELOG, a lesson to its `LEARNINGS.md`, a choice about the genome to DECISIONS, the state of a line of work to its plan's header. Everything else cites the id. STATUS's work table is generated from the plan headers.
- **A process that will run again is a pipeline.** A repeating mechanical sequence (a release, a data import, a report, a migration, an experiment batch) gets one entry command; one that needs judgment at each step gets a workflow card instead. Stages chain automatically, each taking its inputs from the previous stage's outputs and the run's own config, never from a hand-written list; a stage can be rerun safely (it skips finished outputs and writes atomically), and outputs record the code revision and resolved config. One health check counts per stage what succeeded, failed or is missing against what was expected (never files written or jobs submitted), and a how-to lets any person or agent run it. Build it the second time the sequence is done by hand, or the first time when it clearly recurs. Until it exists, keep a friction log beside the work (date, what failed, cost, what the pipeline should do instead): it becomes the pipeline's spec.
- **Two sides of one computation agree by record.** When two components must compute or read the same thing (a writer and its reader), a check compares what each actually used; the formats the router plugins share are in D11, with the owner of each.
- **Surprising result: check the claims first.** Docstrings and docs are claims: before theorising, check the few on the critical path in a short run, and leave the check behind as a test.
- **One id, one meaning.** D ids are this repository's; O ids belong to one unit, so name the unit when citing one elsewhere (`herdr-delegate O15`).

## What to do when
In the same commit as the change that requires it.

| When you… | Do |
|---|---|
| start a line of work that outlives this session | one plan, `docs/plans/<slug>.md`, with the header lines `Serves`, `Question`, `State`, `Next`; `docmap.py update` puts it into STATUS |
| finish a line of work | its plan's Status becomes `historical (done <date>)`; move its open questions first, with their ids; then `docmap.py archive --apply` |
| finish a unit of work | the plan's `State` and `Next`; the unit's row in `docs/STATUS.md` (overwrite); a new entry at the top of `docs/WORKLOG.md` with commands and results |
| hear the owner change a goal, its order or its reason | `docs/BRIEF.md`, in his own words with the date; then the `Serves` lines of the plans it touches |
| hear the owner say something about aims, preferences or what counts as success, however briefly | the same day, word for word, into the place that carries it, or as a line under `Said by the owner` in `docs/BRIEF.md` until it has one |
| put a line of work on hold | its plan's Status becomes `parked (<date>: waits for <what>)` |
| need an answer from the owner | `Ask <TAG>-Q1 (<who>, <date>): <question>` in the plan or the brief, with what you do meanwhile; the decision that settles it says `Answers: <TAG>-Q1` |
| choose between alternatives about the genome itself | the next D entry in `docs/DECISIONS.md`, with **Decided by** naming who made the call (the owner, his father, or an agent's provisional choice) |
| supersede a decision | the old entry's status says `superseded by D<n>`, or `partly superseded by D<n>: <which part>`; then the live docs `check` lists |
| add a skill or mod | `loop.py new <name> --description ... --category general\|personal [--from DIR] [--mod]` creates the manifest, marketplace entry, README row and unit files; then fill the `TODO(new)` placeholders and real eval cases (strange-loop SKILL.md section 8) |
| change what a plugin does for its users | its README and the root `README.md` table; for a mod also its guide page `site/<mod>.html` (D13) |
| change a format another plugin reads | D11: bump the owning unit and name the readers in its CHANGELOG entry |
| write or revise a doc in `docs/` | its `Status:` line |
| let STATUS or the WORKLOG grow | shrink by moving, not cutting: history goes to the WORKLOG and the units' CHANGELOGs, old WORKLOG entries through `docmap.py rotate` |
| reach a milestone, or are about to hand over a report, a paper draft or a release note | the claims check: at most ten claims people will act on, the strongest first, each compared with its source by a fresh agent; weaken the wording where the source says less (project-foundations' `references/claims-check.md`). When usage is low: the top three yourself, the rest marked "not checked against the source". Never skipped silently: the WORKLOG says what was checked |
| reach a milestone (a major version, an upgrade of the scaffolding) | a cold start (project-foundations' `references/cold-start.md`); then `docmap.py docs`, re-read the oldest docs and re-date those you checked |

- `docmap.py check`'s warnings belong to the project, not to whoever caused them. Fix the "fix now" group whatever its origin (a separate commit when it is not from your change). Re-check a "review" item before touching it: never re-date a doc or a Works row you did not verify. Add each "for the owner" item you cannot settle to STATUS's Waiting for the owner, once. An `info:` line about a newer project-foundations: tell the person once; upgrade only when they ask.
- Prefer a test or a check over a new rule, and add a rule to `AGENTS.md` only when an agent got something wrong for lack of it.

## Units
- `loop.py check --base` fails on a changed plugin with an unchanged version.
- A skill that cannot be cut without harm may exceed the size budget with a front-matter line `size-exception: <reason>`: `check` then stays silent and `loop.py status` shows the reason (owner-approved 2026-11-15). Without it, `loop.py check` warns above 25,000 bytes or ~500 lines.
- Libraries that live elsewhere are found through environment variables or `~/.config/...` files, as `scientific-figures/evals/run.py` shows.
- After a new version is merged: update the marketplace and the plugin in every Claude account of the machine; the owner then runs `/reload-plugins`.

## Commands, in detail
- The genome runs project-foundations' own copy of docmap. Versions of Python older than 3.11 ignore `docmap.toml` and report false errors.
- CI's steps live in `.github/ci.sh` (check.yml calls its stages). `bash .github/ci.sh --container` runs them in a Linux container on a clean clone of HEAD, as the runner does; the first run builds a cached image.
- `loop.py check --base origin/main` also audits staged changes (as the next commit) and warns on the uncommitted tree; run it again after committing, before pushing.

## Git
- `git pull --rebase=merges`, not plain `--rebase`, which flattens a local merge.
- A worktree (`git worktree add ../cp-<topic> -b <branch>`, or `docmap.py worktrees new <topic>`) is for parallel work only; removing it is part of the merge: right after merging, `docmap.py worktrees --remove` (clean merged worktrees and their branches; keeps uncommitted work). `docmap.py check` fails on a merged worktree idle over a day.
- On a branch of a helper, leave `docs/WORKLOG.md` and the hand-written part of `docs/STATUS.md` to the lead, who writes them at the merge. If generated files conflict: `docmap.py merge-fix`.
- Several branches waiting to merge: each runs the evals of its units; then merge them together and run the full pass once on the merged result.
- A merged branch is deleted on GitHub too; only `main` stays.

## Reporting a scaffolding problem
When the docs layout or a `docmap.py` check misleads you, is missing something or costs too much, note it on the skill: `loop.py note project-foundations <kind> "<what happened, what would have helped>" --context "claude-plugins"`.
