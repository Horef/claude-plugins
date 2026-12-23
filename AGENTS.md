# claude-plugins - agent instructions

Sergiy Horef's Claude Code marketplace and the **genome** of his self-improving skills: the source copy of every skill and mod, which agents improve from use through the strange-loop procedure. It is **not** a place for project-specific notes: lessons about one project belong in that project's own docs.
Why it exists and where it is going: `docs/BRIEF.md`. How we maintain it, in full: `docs/MAINTENANCE.md`. Design and rationale of the loop: `plugins/strange-loop/README.md`; research behind it: `docs/RESEARCH.md`.

Two scripts are named short here: `docmap.py` is `python plugins/project-foundations/skills/project-foundations/scripts/docmap.py` (Python 3.11 or newer; there is no `tools/docmap.py` here), `loop.py` is `python plugins/strange-loop/skills/strange-loop/scripts/loop.py`.

## Start of every session
1. `git status` (and `git pull --rebase=merges` if there is a remote). Do not commit, discard or overwrite changes you did not make; ask.
2. `docmap.py start`: purpose, goals, work and its state, open questions, blockers, the last work log entry. Say in one line which goal your task serves; if none, ask before you start.
3. `loop.py status`: units and the lessons waiting in them. What was last verified in a unit, and what never was: the Units table of `docs/STATUS.md`.

## Before you build or change something
- **Look first.** `docmap.py find <what it should do>` searches code by purpose, decisions and docs. It matches words, so give other words for each idea: `find "reuse|cache|repeat response"`. What exists is used or extended; what was tried and failed is not repeated without new evidence.
- Behaviour covered by a decision: `docmap.py get D<n>` first; never read `docs/DECISIONS.md` whole.
- Each plugin is `plugins/<name>/` with `.claude-plugin/plugin.json` (name, version, description); skills are `plugins/<name>/skills/<name>/SKILL.md`, their helper code in `scripts/` (file docstrings say what each does); the listing is `.claude-plugin/marketplace.json`.
- A **unit** is a skill folder, or a mod's plugin root. Every unit has `LEARNINGS.md` (observations), `CHANGELOG.md` (versions) and `evals/` (`run.py` scripted, `cases.md` judged). `loop.py where` lists them.
- `site/` is the newcomer guide website (GitHub Pages, D13): plain HTML, published on push to `main`.

## Commands
- Unit evals: `loop.py eval <unit>`, `loop.py eval --changed -j 4`, `loop.py eval --all -j 4`. Exit 2 = not run (e.g. a library that lives on another machine): never report that as a pass.
- Genome check: `loop.py check --base origin/main`. Docs check: `docmap.py update`, then `docmap.py check` (configuration in `docmap.toml`).
- CI's steps under CI's conditions, before pushing code when Docker is running: `bash .github/ci.sh --container`.
- Mod tests (model-router) run inside Claude Code's function-hooks test runner, not in CI.

## Changing a unit
Follow the strange-loop skill; change classes (fix, learn, restructure, kernel) and the kernel rules are in its SKILL.md, sections 3 and 7.
- Observations go in `LEARNINGS.md` without a version bump; any other change to a plugin bumps its version with `loop.py bump`, which also writes the CHANGELOG entry and resolves the observations it cites.
- Keep each SKILL.md under 25,000 bytes (and ~500 lines) and its description under 1024 characters; move detail into files the skill references. Exceptions: `docs/MAINTENANCE.md`.
- A skill works when installed alone (D12), and a general one holds no person's or project's facts (D8, D9).

## What you may do
- **Freely** (owner's standing permission, D10): fix and learn changes (patch or minor bumps) and genome bookkeeping, merged to `main` once `loop.py check`, the changed units' evals and CI are green, through a PR you merge (or a direct push where there is no PR tool). Observation-only commits (`loop.py sync`) go straight to the current branch, `main` included.
- **Ask first:** major versions, kernel changes, and anything that deletes or restructures the owner's own material: open a PR and ask. Owner preferences in a skill (marked or obvious from context, e.g. house style) change only when the owner says so. Start Docker only with the owner's OK and quit it afterwards. Upgrade this repository's scaffolding only when asked.
- **Never:** edit or delete an existing eval case in the same commit as the change it grades (adding cases is fine); force-push, rewrite pushed history or change repo settings without an explicit request; put machine paths into tracked files; re-date a doc or a verified row you did not check; imitate CI with an empty HOME on macOS (keychain dialogs).

## Conventions
Each in one line; the reasons and details are in `docs/MAINTENANCE.md`. They hold for docmap, loop.py, the mods and the eval runners.
- **Simplest first, general at the second case.** Build the simplest version that answers the question, its numbers as arguments, config or measured quantities; when a second real case arrives, make one general version, or declare the copy with `Variant of:` in its header.
- **Fail loudly; no silent fallbacks.** A missing input, unsupported case or failed step raises an error that says what, where and how to fix it.
- **Say no more than the evidence.** A summary carries the label, the extent (how many cases, how chosen) and the caveats of what it summarises. Never describe planned or partial work as done; say how it was verified.
- **Write a fact once.** One event has one home (a decision, a CHANGELOG entry, a plan's header); everywhere else cites its id.
- **A process that will run again is a pipeline**: one entry command, built the second time it is done by hand.

## Before you finish
- `docmap.py finish` lists what this change still owes; "What to do when" in `docs/MAINTENANCE.md` has the rest (a new skill, a mod's guide page, a decision). Settle it in the same commit.
- Before every commit: `loop.py check`, `docmap.py update` + `check`, the evals of the units you changed, `git diff --check`.
- Close the unit of work: the plan's `State` and `Next`, the unit's row in `docs/STATUS.md`, an entry at the top of `docs/WORKLOG.md` with commands and results. A question for the owner gets an id: `Ask <TAG>-Q1 (<who>, <date>): ...` in the plan; what the owner said about aims or preferences is written down the same day, in his words.

## Git
- One unit, one logical change per commit. Summary ≤ 72 characters, starting with the unit and version when one changes (`project-foundations 5.2.0: templates on demand`); body says why and cites O-ids and D-ids.
- A worktree is for parallel work only, and removing it is part of the merge: `docs/MAINTENANCE.md`, Git.
