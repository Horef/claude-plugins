---
name: "project-foundations"
description: "Set up, retrofit, upgrade or audit a repo so agents and humans can maintain and share it: purpose and ranked goals, a STATUS generated from plan headers, decisions, beliefs with their evidence, a short AGENTS.md, a git-ignored AGENTS.local.md for machine facts, a generated map, and docmap checks. Use when bootstrapping or upgrading repo scaffolding (AGENTS.md, WORKLOG/STATUS/DECISIONS, tools/docmap.py), auditing project docs for staleness or bloat, or configuring docmap checks. Not for ordinary feature/bug code edits, drawing figures, or auditing skill definitions themselves."
---

# Project foundations

Make a repository the shared mind of everyone who works in it: any agent (Claude Code, Copilot, Kiro, Codex, Cursor) or person can start cold and know what is being done, why, what is believed, what was tried, where it goes next and what already exists; then do one coherent piece of work and leave the project in a state the next one can trust. Everything is plain Markdown plus one standard-library Python script (`tools/docmap.py`, shipped next to this file as `scripts/docmap.py`), with no plugins, MCP servers or tool-specific hooks. Tracked files hold only project facts; each machine's interpreter, paths, limits and quirks live in a git-ignored `AGENTS.local.md`.

The one principle behind the rest: **a person or agent writes a judgment once, in the place it belongs, in a form the script can read; the script derives everything else and says what does not fit together.** Whatever would be a second hand-written copy of a fact is generated, cited by id, or left out.

Modes - pick one in Step 0:

- **Small** (`references/small.md`): one sitting reads it whole. README, AGENTS.md and one check, nothing more.
- **Bootstrap**: empty or near-empty repo that will grow. Create everything from the templates.
- **Retrofit**: existing project without this scaffolding. Inventory, consolidate, fill gaps, never lose content.
- **Upgrade**: the core docs exist (AGENTS.md, STATUS, WORKLOG, DECISIONS) but not the map layer (`tools/docmap.py`, folder READMEs, docstrings, CI check). Add the layer (see "Upgrade procedure").
- **Audit**: everything exists. Run the checks, find staleness, contradictions and bloat, propose fixes.

Files this skill names (`templates/`, `references/`, `scripts/`) sit next to this file; if this harness shows only SKILL.md, fetch them from `https://raw.githubusercontent.com/Horef/claude-plugins/main/plugins/project-foundations/skills/project-foundations/<path>`.

## What the repository remembers

| Question | Home | Written by | Changes |
| --- | --- | --- | --- |
| Why, for whom, where to? | `docs/BRIEF.md`: Purpose in the owner's words, ranked Goals with ids, non-goals | the owner, through an agent that asks | when direction changes |
| What is being done, and for which goal? | one plan per line of work, `docs/plans/<slug>.md`; its header (`Serves`, `Question`, `State`, `Next`) is the source | whoever does the work | as it moves |
| Where do we stand? | `docs/STATUS.md`: a **generated** block from the plan headers, open questions and declared variants; by hand: jobs in flight, next actions of no plan, blockers, what works | `docmap.py update` + the lead | each session |
| What was chosen, and why? | `docs/DECISIONS.md`: append-only, ids, alternatives, what was tried | whoever decides | per choice |
| What happened? | `docs/WORKLOG.md` (append-only, newest first; old months in `docs/worklog/`); research: `docs/RESULTS.md`, `docs/RUNS.md` | whoever did it | per unit of work |
| What do we think now, how sure, for which cases? | `docs/BELIEFS.md` (module): each belief with its evidence, extent, and what would change it | whoever weighs new evidence | per finding |
| What is this thing called, and what does it come from? | `docs/NAMES.md` (module) | whoever names it | per name |
| What exists, and where? | **generated**: `docs/MAP.md`, folder README tables, `docs/FACTS.md`; on demand: `docmap.py find`, `where`, `show`, `calls`, `why`, `pack` | the script, from docstrings and code | every commit |
| How must I work here? | `AGENTS.md`, under 8 KB: only what must be known before acting; `docs/MAINTENANCE.md`: reasons, details, what to do at an event | agents, sparingly | rarely; pruned |
| What is true on this machine only? | `AGENTS.local.md` (git-ignored; keys in `AGENTS.local.example.md`), with standing permissions | the agent on that machine | with the machine |

Three commands carry a session: **`docmap.py start`** (purpose, goals, work, questions, jobs, what others are working on, permissions), **`docmap.py find <what it should do>`** before building or running anything (synonyms joined by `|` find much more: `find "reuse|cache response|answer"`), and **`docmap.py finish`** before the commit (does the mechanical updates, lists what the change still owes, asks what a diff cannot show).

Why it is split this way:
- **Events, understanding and direction change at different rates.** Logs only grow, so nobody can read them; what they add up to is kept apart, short, and revised one entry at a time. An entry that a later one corrects says so wherever it is read (`Corrects: D4 (...)`).
- **Write what lasts, generate what changes.** People write purpose, reasons and states; lists of files, users, rows and values come from the source. CI fails when a generated block is stale.
- **Each file describes itself**: a first line that stands alone, the body only when needed (`references/code-graph.md` says how calls are resolved).
- **The test is a stranger.** A fresh agent answering the questions of `references/cold-start.md` shows what is missing; `check` shows what is broken; the claims check (`references/claims-check.md`, before a milestone or a write-up) shows what is said more strongly than its source.

Read `references/principles.md` when the user asks why, or when a choice is not covered by a step.

## Defaults

Use these unless the project's own rules or the user's defaults file say otherwise; confirm them in the interview instead of asking from scratch. They are generic on purpose, because this skill is meant to be shared.

**User defaults file.** A person's standing conventions (git host and account, commit style, their machines and limits, sensitive-data rules, editor quirks) live outside the skill and outside every repository, in `~/.config/project-foundations/defaults.md` (Windows: `%USERPROFILE%\.config\project-foundations\defaults.md`). Read it in Step 0 if it exists and offer its values as the pre-selected interview answers. If it does not exist and the user states conventions that will recur, offer to create it (template: `templates/user-defaults.md`). Its machine facts go into each project's `AGENTS.local.md`, never into tracked files.

- Canonical rules in `AGENTS.md`; `CLAUDE.md` is `@AGENTS.md` plus Claude-only notes; `.github/copilot-instructions.md` is a pointer with a top-3 fallback; Kiro reads `AGENTS.md` natively, so steering files hold only Kiro-specific additions.
- Portable tooling only: no plugins, MCP servers or tool-specific hooks in the project setup. Everything must work for Claude Code, Copilot, Kiro and a human with a shell.
- Machine facts in `AGENTS.local.md` (git-ignored, one per checkout), with a tracked `AGENTS.local.example.md` listing the keys; agents create it when missing and keep it current.
- Git: an `origin` remote (the account comes from the user's defaults file or the interview), branch `main`, direct commits unless the project uses PRs.
  - Start with `git status` (and `git pull --rebase=merges` when there is a remote). Never commit, discard or overwrite changes you did not make - ask.
  - One logical, tested change per commit; Conventional Commits unless the project documents another style; summary ≤72 chars, body says why; cite D/R ids.
  - Before a code commit: tests green, `python tools/docmap.py check` green, `git diff --check` clean. Docs-only commits still run `docmap.py check`.
  - Push after committing. If the SSH key prompts for a passphrase, run the push unpiped so the user can type it; never ask for, echo or store it. If you cannot push, say so.
  - Never force-push, rewrite pushed history, amend pushed commits, delete remote branches or change repo settings without an explicit request.
- Never commit: secrets (`.env`, keys, tokens), data, outputs, caches, checkpoints, machine-local config, copies of papers or internal documents, files over ~5 MB without approval. Check `git status` and the staged diff; never `git add -f` an ignored path.
- Internal/sensitive data (e.g. an employer's internal documents): never in commits, docs, docstrings or tests; use short synthetic fixtures.
- Research projects (experiments module): label claims *established* (cited source or code you read), *plausible* (reasoned, untested) or *unresolved*; append-only results; external code and published models are read-only; units and species/conditions with every number.
- Compute (compute module): ask before compute-heavy work; local runs stay within the `memory_budget` in `AGENTS.local.md`.
- Environments: the exact interpreter or toolchain is the `python` key in `AGENTS.local.md` (for a Python project the interpreter; otherwise whatever runs the project's tests and tools); never the base interpreter. Give commands that work on macOS, Linux and Windows (`python tools/docmap.py ...` does).
- Parallel agents: only once the user runs several at the same time - then one branch (or git worktree) per agent; branch helpers put their STATUS/WORKLOG entry in their report (lead writes them at merge), reserve script numbers with `docmap.py next <dir>`, and remove the worktree right after (`docmap.py worktrees --remove`). `docmap.py merge-fix` resolves and stages generated-file merge conflicts (`merge-driver --install` avoids them).

## Step 0 - Detect the mode and gather facts

Inspect before asking, so questions are only about what can't be inferred:

```bash
git rev-parse --is-inside-work-tree 2>/dev/null && git status -sb && git remote -v && git log --oneline | head -20
ls -la; ls docs tools 2>/dev/null
ls CLAUDE.md CLAUDE.local.md AGENTS.md AGENTS.local.md AGENTS.local.example.md GEMINI.md .cursorrules .windsurfrules \
   .github/copilot-instructions.md .github/instructions .kiro/steering .cursor/rules .claude 2>/dev/null
cat ~/.config/project-foundations/defaults.md 2>/dev/null   # the user's defaults, if any
ls pyproject.toml setup.cfg requirements*.txt environment*.yml package.json Makefile .github/workflows 2>/dev/null
cat .gitignore 2>/dev/null; python3 --version
```

Read every instruction file and doc before changing anything. Note: languages, env manager, test command, layout, data/output dirs, sensitive material, what works, and which facts are machine-specific (absolute paths, interpreter, host, memory limits) - those will move to `AGENTS.local.md`. Run the test suite once for a baseline; if the declared env isn't available, use a scratch env outside the repo and say so wherever you report results. `docmap.py` needs Python ≥ 3.11 to read its config (it runs on 3.10 with defaults).

**Size first.** A project that one sitting reads whole (about 40 kB of tracked text without data) and that has one line of work is **small**: follow `references/small.md` instead of Steps 2 to 4 and 7 (a complete README, a short AGENTS.md, one check of behaviour; no `docmap.py`, no status or log files). The full layer costs a small project more than it gives. Asked only for a review: write the review, change nothing else.

Mode, for the rest: no meaningful code → Bootstrap. Code but no core docs → Retrofit. Core docs but no `tools/docmap.py` → Upgrade. Everything present → Audit.

## Step 1 - Interview (short)

Ask only what Step 0 didn't answer; offer the owner defaults as the pre-selected option; use a multiple-choice question tool if available:

1. **Purpose, goals and non-goals.** Why does this exist, what should it lead to, for whom; what comes first now, what later; what is it not? Keep the answer word for word with its date (BRIEF, Purpose): this is what no agent can find out and every one needs. Rank the goals back to the person and let them correct the order.
2. **Project type** - application, library/CLI, research/experiments, data/ML pipeline, scripts. Types combine (a lab analysis package is library + research).
3. **Agents used** - which shims to create.
4. **Git** - remote, branch model, push policy.
5. **Boundaries** - never-commit paths, read-only paths, sensitive data, architectural rules that could be checked (which packages must not import what).
6. **Environment and limits** - interpreter, test command, memory/compute limits, where heavy jobs run. Machine values go to `AGENTS.local.md`; how to build the env and the test command go to `AGENTS.md`.
7. **People** - who approves what.
8. **Users** - who else runs the code (lab members, users of a library or CLI, people reproducing results) and where; and whether it is private by design, exported itself later, or an internal repo with a separate public one later (`references/users.md`, which decides if internal ids stay). If anyone runs it, add the users module. If the code will be published from this private repo, also offer the public module (`references/public.md`); skip it for private-by-design projects.

**If the user is unavailable** (or says "just do it"): don't block. Use the defaults, record assumptions that matter as provisional decisions (`status: provisional - confirm with owner`), write `TBD (owner)` for genuine unknowns in BRIEF → Open questions, and list them in the summary. Never invent a goal, non-goals or a file's purpose: describe only what the code or the user shows. Don't add a git remote the user hasn't confirmed.

**When owner defaults and a project's existing rules disagree**, the project's explicit rule wins unless unsafe; record the resolution in DECISIONS and mention it.

## Step 2 - Choose modules

Everything the skill builds is a module. **Core** is always installed; every other module is chosen from the catalogue in `references/modules.md` (Step 1 answers and what Step 0 found decide): read it now; per module it gives the files it adds, its template, its keys, its AGENTS.md tag and when to add it. A module owns its files, its templates, its `docmap.py` / `AGENTS.local.md` keys and the lines of `templates/agents.md` tagged `[module]`: when you write AGENTS.md, include a tagged line only if its module is chosen, and drop the tag. A module added later (Audit, Upgrade) brings its tagged lines along; one dropped takes them away.

A nested `AGENTS.md` in a folder is not a module: write one when that folder has rules an agent must see automatically whenever it works there (agents auto-load nested AGENTS.md; they only read a README if they choose to). It follows `templates/agents.md`'s shape but keeps only the folder's rules.

Git-ignored directories that docs mention (`data/`, `outputs/`) don't exist in a fresh clone: track a short README in each (`/data/*` + `!/data/README.md` in `.gitignore`).

## Step 3 - Write the files

Fill templates with real, specific facts; delete sections that don't apply; no `<placeholder>` may survive (except in `AGENTS.local.example.md`, which is a template); absolute dates (`2026-10-23`). Write for the project's readers, in their words: except the one Scaffolding line in AGENTS.md, no file of the project speaks about this skill. Tracked files must stay machine-independent: where a template needs a path, interpreter or limit, name its `AGENTS.local.md` key.

The templates are not in this file: for each module chosen in Step 2, read its template from `templates/` (next to this file; the Template column of the catalogue) when you write that file, and only those. Keep the template's headings and section order; delete a section only when it does not apply.

No template: `tools/docmap.py` with `docs/MAP.md` and the CI workflow (Step 4), `docs/CONTRACTS.md`, `docs/FACTS.md` (generated), `docs/archive/` and `backlog/` (write them from the catalogue's "Adds" column in Step 2).
Write a workflow card (`docs/workflows/`, `templates/workflow-card.md`) when a multi-file task repeats; use `templates/start-here.md` for a human+agent landing page.

## Step 4 - Install the map and the checks

1. Copy `scripts/docmap.py` (a short launcher) and the `scripts/docmap/` folder (the package it runs) from this skill's folder to `tools/docmap.py` and `tools/docmap/`, unchanged: `cp scripts/docmap.py <project>/tools/ && cp -r scripts/docmap <project>/tools/` (never `__pycache__`; ignore it), or read and write each file whole; never retype them. If this harness shows only SKILL.md and not the skill's other files, download the launcher and every module of the package from the canonical repository: `https://raw.githubusercontent.com/Horef/claude-plugins/main/plugins/project-foundations/skills/project-foundations/scripts/docmap.py` and `.../scripts/docmap/<module>.py` for `__init__ ctx lang_py code_cmds docs ids lifecycle archive git_ops check hints pack runs users public triage work variants status_block start beliefs names nearest relevance search finish cli`. The launcher carries `DOCMAP_VERSION` near the top: when a project's copy is older than the skill's, replace the launcher and the folder (Upgrade procedure); when a project changed its copy, carry the change back to the skill (Learning loop below) instead of letting copies diverge. Add a `tools/README.md` purpose paragraph if the folder is new.
2. Configure it in `pyproject.toml` (or `docmap.toml` with the same keys at top level for non-Python projects). In globs, `*` also matches `/`.

Start with the keys the project needs (most need only `exclude` and `forbid`; a new project also sets `fix_as_errors = true` and writes `[tool.docmap.foundations]`, `references/upgrade.md`); every key with its default and an example is in `references/docmap-config.md`. Porting docmap to another runtime: `references/port-spec.md` (`evals/run.py --cmd` checks a port).

   Only module-level imports count for `forbid`, so deliberate lazy imports inside functions stay allowed. For the experiments module: if the project has no run manifests yet, have the run code write one JSON per run (run id, UTC time, git revision and dirty flag, config hash, seeds, runtime) - it is the cheapest reproducibility record there is.
3. `python tools/docmap.py update`, then `python tools/docmap.py check`. docmap reads tracked files plus untracked files that are not ignored (so new files appear before `git add`); ignore scratch folders first or they show up in the map and the checks. Fix every error: replace each `TODO(docmap)` README stub with a real purpose paragraph and give every code file a header (read the file first; describe what it does, not what its name suggests). Work folder by folder and commit per folder or per few folders, so each commit is reviewable. These commits cannot all pass `check` (it turns green with the last README): say so in their messages and make sure the last one is green. If a README's first paragraph is a status note ("Paused since ..."), add a standalone purpose sentence above it, because the first sentence is what the map shows. If a README already has a hand-written file table, move any information it holds that the generated table lacks into the files' docstrings or the purpose paragraph, then delete the duplicate table; if something would be lost, keep it and say so in WORKLOG.
4. CI (`.github/workflows/tests.yml`), Python ≥ 3.11 - add the docmap step once `check` passes locally:

```yaml
      - run: python -m pip install -e '.[dev]'
      - run: python -m pytest -q   # or: python -m unittest discover -s tests
      - run: python tools/docmap.py check
```

   What `check` fails and warns on, with the key behind each warning: `references/docmap-config.md`, "What `check` reports"; read it when a result surprises you or before tuning a key.
   Tests come in two tiers from the start: slow tests marked and skipped by default, the full run before merging, state tests for stateful code (`references/testing.md`).
5. Experiments module only: `python tools/docmap.py runs` after runs; commit `docs/RUNS.md` (rows from other machines, e.g. a cluster, are kept). Runs without a local manifest: `runs add ID --path WHERE` or `runs import DIR` write `docs/runs/remote.jsonl`, which `runs` merges (`references/docmap-config.md`).

## Retrofit procedure

Retrofit mode: follow `references/retrofit.md`, step by step, before Step 5.

## Upgrade procedure (core docs exist, map layer missing)

Upgrade mode, or a project's `tools/docmap.py` older than the skill's: follow `references/upgrade.md`, step by step (6b walks `references/changes.md`: do, offer, auto; it ends with the foundations record, when to ask, and the report's shape), before Step 5.

## Step 5 - Verify

```bash
python tools/docmap.py update && python tools/docmap.py check   # expect 0 errors
<test command>                                                  # passes, or record why not in STATUS
python tools/docmap.py start                                    # reads well to someone who knows nothing?
wc -c AGENTS.md; grep -n '^@AGENTS.md' CLAUDE.md
for p in .env .env.local CLAUDE.local.md AGENTS.local.md <each never-commit path>; do git check-ignore -q "$p" || echo "NOT IGNORED: $p"; done
python tools/docmap.py local                                    # compare with AGENTS.local.md
git ls-files | grep -iE '(^|/)\.env(\.|$)|\.pem$|\.key$|secret' | grep -v '\.example$' || echo "no secrets tracked"
python tools/docmap.py where <a central class>                  # sanity: definition, importers and uses look right
```

Also check that every file written has the headings of its template (compare each against its `templates/` file; a missing heading means the section was dropped, not that it did not apply). Also read: no rule contradicts another across AGENTS.md, shims and nested files; STATUS has a date and every "Works" row a verification; the brief has the owner's purpose, ranked goals and non-goals (or `TBD (owner)`); every live plan serves a goal; a few generated README tables and docstrings read correctly. Then offer the cold start (`references/cold-start.md`): a fresh agent answers ten questions, and what it gets wrong is fixed at the source.

## Step 6 - Audit mode

Read `references/audit.md` and follow it: Step 5, then `docmap.py docs`, then the staleness, clutter, bloat, drift, portability and gaps checks, with a findings list. A **consolidation checkpoint** (research audit, flag and variant cleanup, test triage; planned after a method stabilises or before a paper or release) is a separate procedure: `references/consolidation.md`.

## Step 7 - Finish

1. WORKLOG entry ("Set up / upgraded project foundations") with the Step 5 output; STATUS reflects the result.
2. Commit (the worklog entry in the same or final commit); push if a remote exists, otherwise say it wasn't pushed.
3. Tell the user briefly: mode, what was created or changed, the `check` summary, what went into `AGENTS.local.md`, anything `TBD (owner)`, and the habit that matters: each session starts with `docmap.py start`, looks with `find` before it builds, and ends with `docmap.py finish` and a commit - which AGENTS.md tells every agent to do.

## Learning loop

This skill improves itself from use. When a step here misleads you, is missing, needs a workaround, or clearly pays off, record one line (`<kind>`: failure, friction, misled, missing, workaround, win or wish):

- If `~/.config/strange-loop/genome` exists, run this (in claude.ai, on the connected computer):
  `python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note project-foundations <kind> "<section>: <what happened, what would have helped>" --harness <harness> --context "<context>"`
- Otherwise, only if the person takes part in improving their skills (their standing instructions say so), end your reply with a block headed `Observations for project-foundations` holding the line `- <YYYY-MM-DD> [<kind>] <section>: <text> (<harness>, <context>)`; if not, add nothing about it, except one line when the skill clearly failed.

### Observations

Note too when `docmap.py` gets something wrong (a check that is noisy, a lookup that costs too much).
