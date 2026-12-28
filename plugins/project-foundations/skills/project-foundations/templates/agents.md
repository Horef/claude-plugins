Produces `AGENTS.md`; read when it is written (Bootstrap) or restructured (Retrofit, Upgrade 3 and 6b), and by Audit to compare a drifted one. Its longer companion is `templates/maintenance.md`.

Every session and every helper pays for this file, so it holds only what must be known *before* acting and cannot be found out: `check` warns above `agents_max_bytes` (8 KB). A rule needed at an event goes to `docs/MAINTENANCE.md`, a rule for one folder to that folder. A line tagged `[module]` is included only when the project has chosen the module; drop the tag.

```markdown
# <Project name> - agent instructions

<One or two sentences: what this project is.> It is **not** <the main non-goal>.
Why it exists and where it is going: `docs/BRIEF.md`. How we maintain it, in full: `docs/MAINTENANCE.md`. Scaffolding: the project-foundations skill.

## Start of every session
1. `git status` (and `git pull --rebase=merges` if there is a remote). Do not commit, discard or overwrite changes you did not make; ask.
2. Read `AGENTS.local.md` (git-ignored): this machine's interpreter, paths, limits and quirks. If it is missing, create it from `AGENTS.local.example.md` with `python tools/docmap.py local` and the user's answers.
3. Run `python tools/docmap.py start`: purpose, goals, work and its state, open questions, jobs, what others are working on, standing permissions (`docs/STATUS.md` holds the same work table: no need to read both). Say in one line which goal your task serves; if none, ask before you start.
4. [compute] Check every row of STATUS's In-flight table with its command before other work; report successes and failures, not file counts.

## Before you build, run or change something
- **Look first.** `python tools/docmap.py find <what it should do>` searches code by purpose, workflows, names, decisions, results and the sibling projects. It matches words, so give other words for each idea: `find "reuse|cache|repeat response|answer"`. What exists is used or extended; what was tried and failed is not repeated without new evidence.
- [beliefs] What we think, what was tried and what sounds stronger than it is: `docs/BELIEFS.md`. [names] What a short name means: `docs/NAMES.md`. When you repeat a claim, repeat its limits.
- Behaviour covered by a decision: read it with `get D<n>` first. An entry marked CORRECTED or superseded no longer says what we think: read the one it names. Never read `docs/DECISIONS.md` [experiments] or `docs/RESULTS.md` whole.
- [code-map] Find your way with `docs/MAP.md`, then the folder's `README.md`, then the file's header (`show <path>`).
- [python-graph] Before changing a function or class: `where <Name>` (definition, importers, uses), `calls <Name>`.
- Repeated tasks have cards in `docs/workflows/`; [workstreams] `docs/START_HERE.md` says what breaks, how to tell, how to fix.

## Environment and commands
- `python` means the interpreter named by `python` in `AGENTS.local.md`; never the base interpreter. (Another toolchain: name its key.)
- Install: `<command>`. Tests (offline, fast): `<command>`. Docs check: `python tools/docmap.py check`.
- [python-graph] While working, run the tests your change reaches: `python -m pytest $(python tools/docmap.py tests-for --base main --paths)`; before committing, the default run; before merging, everything. A test that is slow by nature is marked slow in the same commit.

## What you may do
- **Freely:** <e.g. read, edit and test in this repository within the machine's limits (`memory_budget`, `cores` in AGENTS.local.md)>.
- **Ask first:** <heavy or paid work, long jobs, bulk downloads, anything others will see, ...>, unless a standing permission shown by `start` covers it.
- **Never:** delete or overwrite a person's files, <...>; commit <paths/patterns> (in `.gitignore`; never `git add -f`); change read-only <paths>.
- <The required way to do a risky thing, e.g. "jobs only through <tool>, never by hand">.
- Tracked files name AGENTS.local.md keys, never their values: no absolute paths, user or host names.
- [architecture] Import boundaries are enforced by `check` (`docs/MAP.md` lists them).
- <Sensitive-data rule, if any.>

## Conventions
Each in one line; the reasons and details are in `docs/MAINTENANCE.md`.
- **Simplest first, general at the second case.** Build the simplest version that answers the question, its numbers as arguments or config; when a second real case arrives, make one general version, or declare the copy with `Variant of:` in its header.
- **Fail loudly; no silent fallbacks.** A missing input, unsupported case or failed step raises an error that says what, where and how to fix it.
- **Say no more than the evidence.** A summary carries the label, the extent (how many cases, how chosen) and the caveats of what it summarises, and never states more.
- **Write a fact once.** One event has one home (a result, a decision, a plan's header); everywhere else cites its id.
- **A process that will run again is a pipeline**: one entry command, built the second time it is done by hand.
- **Surprising result: check the claims first.** Docstrings and docs are claims; check the few on the critical path in a short run.
<Only project-wide rules an agent would get wrong.>

## Before you finish
- `python tools/docmap.py finish` updates what is generated, lists what this change still owes and asks three questions only you can answer. Settle its list in the same commit.
- Close the unit of work: the plan's `State` and `Next`, and `python tools/docmap.py worklog "TITLE" body.md`. A question for a person gets an id: `Ask <TAG>-Q1 (<who>, <date>): ...` in the plan.
- What the person said about aims, preferences or what counts as success is written down the same day, in their words: where it belongs, or under `Said by the owner` in `docs/BRIEF.md`. Of several points in one message, each is done, answered, declined with a reason, or written down there as `(open)`.
- Never describe planned or partial work as done; say how it was verified.
- The scaffolding itself misled you or costs too much: see "Reporting a scaffolding problem" in `docs/MAINTENANCE.md`.

## Git
- One logical, tested change per commit: <commit style>, summary ≤72 chars, body says why; cite D/R ids. Then push; if you can't, say so.
- Never force-push, rewrite pushed history or amend pushed commits. Ask before anything destructive or outward-facing.
- Parallel work: `python tools/docmap.py worktrees new <topic>`, one branch each; on a branch leave `docs/WORKLOG.md` and the hand-written part of `docs/STATUS.md` to the lead. Before pushing code and when merging: `docs/MAINTENANCE.md`, Git.
```
