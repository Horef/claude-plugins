# claude-plugins - agent instructions

Sergiy Horef's Claude Code marketplace and the **genome** of his self-improving skills: the source copy of every skill and mod, which agents improve from use through the strange-loop procedure. It is **not** a place for project-specific notes: lessons about one project belong in that project's own docs.
Design and rationale: `plugins/strange-loop/README.md`; research behind it: `docs/RESEARCH.md`.

## Start of every session
1. `git status` (and `git pull --rebase=merges` if there is a remote: plain `--rebase` flattens a local merge). Do not commit, discard or overwrite changes you did not make; ask.
2. Read `docs/STATUS.md`; skim the latest entry in `docs/WORKLOG.md`.
3. `python plugins/strange-loop/skills/strange-loop/scripts/loop.py status`: units and the lessons waiting in them.
4. Before changing behaviour covered by a decision: `python plugins/project-foundations/skills/project-foundations/scripts/docmap.py find <topic>`, then `... get D<n>`; never read `docs/DECISIONS.md` whole.

## Finding your way
- Each plugin is `plugins/<name>/` with `.claude-plugin/plugin.json` (name, version, description); skills are `plugins/<name>/skills/<name>/SKILL.md`; the listing is `.claude-plugin/marketplace.json`.
- A **unit** is a skill folder, or a mod's plugin root. Every unit has `LEARNINGS.md` (observations), `CHANGELOG.md` (versions) and `evals/` (`run.py` scripted, `cases.md` judged). `loop.py where` lists them.
- Skill helper code lives in the skill's `scripts/`; file docstrings say what each script does.
- `site/` is the newcomer guide website (GitHub Pages, D13): plain HTML, published on push to `main`.

## Commands
- Unit evals: `python plugins/strange-loop/skills/strange-loop/scripts/loop.py eval <unit>` (exit 2 = not run, e.g. a library that lives on another machine; never report that as a pass).
- Genome check: `python plugins/strange-loop/skills/strange-loop/scripts/loop.py check --base origin/main`.
- Docs check: `python plugins/project-foundations/skills/project-foundations/scripts/docmap.py update`, then `... check` (configuration in `docmap.toml`; Python 3.11 or newer, older versions ignore the config and report false errors). The genome runs the skill's own copy of docmap; there is no `tools/docmap.py` here.
- CI's steps live in `.github/ci.sh` (check.yml calls its stages). Before pushing code, when Docker is running: `bash .github/ci.sh --container` runs them in a Linux container on a clean clone of HEAD, as the runner does (the first run builds a cached image; never imitate CI with an empty HOME on macOS: keychain dialogs). Start Docker only with the owner's OK and quit it afterwards.
- Mod tests (model-router) run inside Claude Code's function-hooks test runner; they are not run in CI.

## Rules for changing a unit
- Follow the strange-loop skill: observations go in `LEARNINGS.md` without a version bump; any other change to a plugin bumps its version with `loop.py bump`, which also writes the CHANGELOG entry and resolves the observations it cites. `check --base` fails on a changed plugin with an unchanged version.
- Change classes (fix, learn, restructure, kernel) and the kernel rules are in the strange-loop SKILL.md, sections 3 and 7. Kernel changes need the owner's approval.
- Never edit or delete an existing eval case in the same commit as the change it grades; adding cases is fine.
- Owner preferences in a skill (marked or obvious from context, e.g. house style) change only when the owner says so.
- Keep each SKILL.md under 25,000 bytes (and ~500 lines; `loop.py check` warns above either) and its description under 1024 characters; move detail into files the skill references. A skill that cannot be cut without harm may exceed the size budget with a front-matter line `size-exception: <reason>`: `check` then stays silent and `loop.py status` shows the reason (owner-approved 2026-11-15).
- Machine paths never go into tracked files: libraries that live elsewhere are found through environment variables or `~/.config/...` files, as `scientific-figures/evals/run.py` shows.

## Conventions for code (docmap, loop.py, mods, eval runners)
- **General designs that take their numbers from the data.** The default for every method (timeouts and retries, schedules, stop rules, thresholds, batch, cache and sample sizes, budgets): written for any input, task or run, its numbers set from measured quantities (latency, load, noise, rates, sizes) rather than constants tuned on today's cases, e.g. retry until a stated deadline, or add trials until a decision is resolved at a stated confidence, instead of a fixed count. A value that must remain (a service limit, a confidence level, a cost cap, a bar from a decision) is a required argument with no default, justified in the docstring, set in config next to the decision behind it and recorded with the run; only the method's own constants stay in code. General machinery (engine, framework, pipeline, trainer) stays apart from domain specifics (business rules, handlers, loss, evaluator) behind one small interface: task knowledge lives in the task's own code, and adding a case means adding a file, not editing the machinery. A design fitted to one case is built only when the person asks for one.
- **A process that will run again is a pipeline.** A repeating mechanical sequence (a release, a data import, a report, a migration, an experiment batch) gets one entry command; one that needs judgment at each step gets a workflow card instead. Stages chain automatically, each taking its inputs from the previous stage's outputs and the run's own config, never from a hand-written list; a stage can be rerun safely (it skips finished outputs and writes atomically), and outputs record the code revision and resolved config. One health check counts per stage what succeeded, failed or is missing against what was expected (never files written or jobs submitted), and a how-to lets any person or agent run it. Build it the second time the sequence is done by hand, or the first time when it clearly recurs. Until it exists, keep a friction log beside the work (date, what failed, cost, what the pipeline should do instead): it becomes the pipeline's spec.
- **Fail loudly; no silent fallbacks.** A missing input, unsupported case or failed step raises an actionable error (what, where, how to fix); never a quiet default, mock, substitution or skipped item.

## Keeping the project maintained
| When you… | Update |
|---|---|
| finish a unit of work | `docs/STATUS.md` (overwrite) and a new entry at the top of `docs/WORKLOG.md` with commands and results |
| choose between alternatives about the genome itself | the next D entry in `docs/DECISIONS.md`, with **Decided by** naming who made the call (the owner, his father, or an agent's provisional choice) |
| add a skill or mod | `loop.py new <name> --description ... --category general\|personal [--from DIR] [--mod]` creates the manifest, marketplace entry, README row and unit files; then fill the `TODO(new)` placeholders and real eval cases (strange-loop SKILL.md section 8) |
| change what a plugin does for its users | its README and the root `README.md` table; for a mod also its guide page `site/<mod>.html` (D13) |
| write or revise a doc in `docs/` | its `Status:` line |

- Before every commit: `loop.py check`, `docmap.py update` + `check`, the evals of the units you changed (`loop.py eval --changed -j 4`; `loop.py eval --all -j 4` for a full pass), `git diff --check`. `loop.py check --base origin/main` also audits staged changes (as the next commit) and warns on the uncommitted tree; run it again after committing, before pushing.
- `docmap.py check`'s warnings belong to the project, not to whoever caused them. Fix the "fix now" group whatever its origin (a separate commit when it is not from your change). Re-check a "review" item before touching it: never re-date a doc or a Works row you did not verify. Add each "for the owner" item you cannot settle to STATUS's Waiting for the owner, once. An `info:` line about a newer project-foundations: tell the person once; upgrade only when they ask.
- Never describe planned or partial work as done; say how it was verified.

## Git
- One unit, one logical change per commit. Summary ≤ 72 characters, starting with the unit and version when one changes (`project-foundations 5.2.0: templates on demand`); body says why and cites O-ids and D-ids.
- Observation-only commits (`loop.py sync`) go straight to the current branch, `main` included.
- Owner's standing permission (D10): fix and learn changes (patch or minor bumps) and genome bookkeeping may be merged to `main` by the agent once `loop.py check`, the changed units' evals and CI are green, through a PR the agent merges (or a direct push where there is no PR tool). Major versions, kernel changes, and anything that deletes or restructures the owner's own material: open a PR and ask.
- Never force-push, rewrite pushed history or change repo settings without an explicit request.
- A worktree (`git worktree add ../cp-<topic> -b <branch>`) is for parallel work only; removing it is part of the merge: right after merging, `python plugins/project-foundations/skills/project-foundations/scripts/docmap.py worktrees --remove` (clean merged worktrees and their branches; keeps uncommitted work). `docmap.py check` fails on a merged worktree idle over a day.
