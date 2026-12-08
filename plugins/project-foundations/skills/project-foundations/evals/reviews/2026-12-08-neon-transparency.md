# 2026-12-08: general designs, pipelines, CI parity, and a transparent scaffolding: design and Neon review
Status: historical (2026-12-08; built in project-foundations 6.7.0, owner chose all four parts and "errors in new projects, offered at upgrade")

Design by the lead (Claude Opus 5.5) from O62-O64 and two owner complaints (agents ignore warnings their change did not cause; upgrades are opaque, and people who use the skill cannot learn what is new or what to ask for). Review by Gemini 4 Neon high (agy helper). What was built differs from the review in two places: the pre-push CI line stays under Git in the template (as a placeholder line a project deletes when it has no CI), and warning groups print owner, review, fix (the review listed no order).

## Design (the brief sent to the reviewer)


You are reviewing a design as a second opinion. Be direct: for each proposal say **build / simplify / cut**, why, and what you would do instead. Add ideas we missed. Prefer few mechanisms that cover several problems over one mechanism per problem.

## Context
project-foundations is a Claude Code skill (also used from Copilot, Kiro, Codex and the Claude desktop app) that scaffolds repos so agents and humans can maintain them: `AGENTS.md` (rules, loaded into every agent session, so every line costs tokens forever), `docs/STATUS.md` (snapshot), `docs/WORKLOG.md`, `docs/DECISIONS.md`, a generated `docs/MAP.md`, folder READMEs, file docstrings, and `tools/docmap.py` — a stdlib Python tool copied into each project (`update` regenerates generated blocks; `check` runs in CI, fails on errors such as stale generated blocks, broken links, missing descriptions, and prints warnings such as overdue doc Status lines, citations of decisions that don't exist, ambiguous ids, old WORKLOG months, read-budget growth). Everything is a **module** chosen at setup (core, code-map, architecture, workstreams, lifecycle, facts, experiments, compute, releases, users, public, ...). The skill improves from field observations (O-ids) and bumps a version per change; ~50 versions so far. Each project's copy of docmap carries `DOCMAP_VERSION`. Upgrading a project = an agent loads the skill and follows `references/upgrade.md`, whose step 6b is one very long sentence: "since 5.2: ...; since 5.3: ...; ... since 6.7: ...".

Users: the owner (a researcher; many repos, several machines and Claude accounts) and his father (uses the skill in his own projects through the Claude desktop app; not a developer of the skill).

## Part 1 — generalize the two new AGENTS.md rules, and more rules in this vein

Just shipped in the template's Conventions (owner's wording from a research project, 6.7.0):

> **General designs that take their numbers from the data.** The default for every method (schedules, stop rules, judges, thresholds, trial counts, windows, budgets): written for any task, input or run, its numbers set from measured quantities (noise, drift, rates, sizes) rather than constants tuned on today's runs, e.g. add trials until a decision is resolved at a stated confidence instead of a fixed count. A value that must remain (a confidence level, a cost cap, a bar from a decision) is a required argument with no default, named, justified in the docstring, set in config next to the decision behind it and recorded with the run; only the method's own constants stay in code. Task-agnostic machinery (trainer, pipeline, scheduler) stays apart from task-specific parts (loss, evaluator, the task's data): task knowledge lives in the task's own code, never in the general method. A design fitted to one case is built only when the person asks for one.

> **A process that will run again is a pipeline.** A multistep sequence that will be repeated (on other inputs, by other people or agents) gets one entry command; each stage takes its inputs from the previous stage's outputs and the run's own config, never from a hand-written list; stages chain automatically; one health check reports per stage what succeeded, failed or is missing; a how-to lets any person or agent run it. Build it the second time the sequence is done by hand, or the first time when it clearly recurs. Until it exists, keep a friction log beside the work (date, what failed, cost, what the pipeline should do instead): it becomes the pipeline's spec.

Already in the template: "Design for what will vary next" (handle new parameters/kinds from the data, not a hand-written list of today's cases; unlisted cases show or fail loudly), "One id, one meaning", "Surprising result: check the claims first". There is also a "workflow card" (`docs/workflows/<task>.md`: files, line ranges, commands, failure signs) for repeated multi-file tasks that need judgment.

The owner wants the wording to fit classical software and applications as well as research. My proposed generalization: examples mixed across domains — methods "(retry and timeout policies, schedules, stop rules, thresholds, batch, cache and sample sizes, budgets)", measured quantities "(observed latency, load, data size, noise, rates)", machinery vs specifics "(framework, engine, trainer, pipeline vs domain rules, handlers, loss, evaluator)", pipelines "(a release, a data import, a report, an experiment batch)". Also say when a pipeline vs a workflow card: mechanical sequence → pipeline; needs judgment → card.

Candidate additional rules (each would add a line to every project's AGENTS.md; tell me which earn it, which merge into the two above, which are cut):
- R1 **No silent fallbacks.** A missing input, unsupported case or failed stage raises an actionable error (what, where, how to fix); never a quiet default, mock, substitution or skipped item.
- R2 **Reproduce the other environment before claiming it works** (CI, users' machines, production). Concretely shipped with it (field fix O62): a pytest conftest import blocker `CI_BLOCK_IMPORTS=torch,neuron` making optional packages look uninstalled the way CI sees them (meta_path finder raising ModuleNotFoundError; not `sys.modules[name]=None`, which breaks libraries that probe `sys.modules.get`), unsetting env vars CI lacks, golden files guarded to the platform that recorded them, CI concurrency with cancel-in-progress; pre-push rule to run tests that way.
- R3 **A rule broken twice becomes a check** (test, lint or docmap check) rather than another sentence.
- R4 **Stages are rerunnable**: idempotent, resumable, skip finished outputs, write atomically (fold into the pipeline rule?).
- R5 **Outcomes, not activity**: health checks and reports count successes, failures and missing outputs against what was expected, never files written or jobs submitted (fold into pipeline?).
- R6 **Every output traces to its inputs**: generated artifacts record code revision, resolved config and inputs (already in the experiments module; generalize?).
- R7 **Small interfaces at the seams**: general machinery talks to task-specific parts through one small documented interface (a Task/Evaluator protocol, a plugin registry); adding a task = adding a file, not editing the machinery (merge into general designs?).

## Part 2 — the owner's two long-standing complaints

**Complaint A: agents ignore docmap warnings unless their own change produced them.** `check` exits 0 with warnings; agents treat pre-existing warnings as someone else's (AGENTS.md also says "do not overwrite changes you did not make", which they over-generalize). Some warnings need a person's decision (retire a doc? a decision cited from another project?), so agents learn to skip all of them. The genome repo itself has 18 standing warnings today.

**Complaint B: upgrades are opaque.** Some changes in a new version need edits in the project (template lines, config, sometimes code rewrites); others are optional features that a person should be asked about or can request; others arrive automatically by copying the new docmap. Nothing tells the agent which is which except the 6b sentence, nothing tells a human what is new or what he could ask for, and there are no clear points where an agent must ask vs act, or record that the project started using a new property. The father has no way to learn what's new or what he could request. The owner connects this to the "users" module (front-door README + `docs/guide/` how-tos for the project's users): the scaffolding itself lacks a "how to use this / what can I ask for" layer for the people who own projects.

### Proposals

**A1. Warnings carry an action class.** Each warning is one of `fix` (mechanical, any agent fixes it now: stale Status date on a doc it just verified, old WORKLOG month to rotate, missing Status line), `decide` (needs the person: retire a doc, a proposal open too long, a citation it can't resolve), `info`. Output grouped, summary `docmap check: 0 errors, 5 to fix (any agent, now), 2 for the owner`.

**A2. Template rule:** "check's warnings belong to the project, not to whoever caused them: fix every `fix` warning you see, in its own commit (`docs: fix check warnings`), separate from your change; put each `decide` warning you cannot settle under STATUS → Waiting for the owner, once."

**A3. A ratchet.** Either (a) `check --accept-warnings` records the current count (like the existing `stats --accept` for read size, stored as a marker in MAP.md); CI fails when it grows; or (b) `fix`-class warnings are errors by default in new projects, warnings with the ratchet in upgraded ones; or (c) age-based escalation (needs first-seen state; probably too heavy).

**B1. Change catalogue.** Replace the 6b sentence with `references/changes.md`: per version, items tagged `auto` (arrives with the new docmap; nothing to do), `do` (an upgrade must apply it, with how), `offer` (optional; one-sentence pitch, who benefits, how to apply; the agent asks), `note` (behaviour change to tell the person). Machine-readable enough for docmap to parse (a table per version).

**B2. Adoption record in the project.** `[tool.docmap.foundations]` (or docmap.toml): `version`, `modules = [...]`, `declined = {public = "2026-12-06: private by design"}`. Upgrade = diff the catalogue since `version`: apply `do`, ask once per `offer` (one batched question), record answers; declined offers are never re-asked unless the person brings them up.

**B3. Update notice + whatsnew.** `check` prints one `info:` line when a newer project-foundations is installed on this machine (found via env var `PROJECT_FOUNDATIONS_DIR`, a `~/.config/project-foundations/skill` file, or known plugin-cache globs; silent when not found, never fails): "project-foundations 6.9.0 is installed (this project: 6.5.0): 2 changes to apply, 3 new options; ask your agent to 'upgrade project foundations'". `docmap.py whatsnew` prints the catalogue since the project's version in plain language, grouped auto/do/offer.

**B4. Ask points, one list.** One short section (SKILL.md + one AGENTS.md line) of what agents act on vs ask about: act on `auto`, `do`, `fix` warnings; ask about `offer`s, `decide` warnings, anything that deletes or restructures the owner's material, public signature changes. Session-start: if `check` shows the update notice, tell the person once (one line); upgrade only when they say so.

**C1. Owner guide page** on the existing guide website (plain HTML, GitHub Pages; already has pages for two other plugins and "Updating"): `project-foundations.html` — what you get, a menu of what you can ask your agent for (each module/option with a one-sentence pitch and the exact phrase to say), how upgrades reach you.

**C2. A generated `docs/FOUNDATIONS.md` per project** (not loaded at session start): version in use, modules in use (one line each), modules/options available but not in use (pitch + phrase to ask), declined options with reason, how to upgrade. Built by docmap from B2 + the module catalogue it ships. This is the "how to use this scaffolding" page for the project's maintainers, parallel to the users module's guide for the project's users.

**C3. Fixed shape for the upgrade report** the agent gives the person: done automatically / changed in your files / available to ask for (with phrases) / declined earlier.

## Constraints
- docmap stays one stdlib Python package, portable (macOS/Linux/Windows), no network at check time, no machine paths in tracked files.
- AGENTS.md is read every session: each new line must earn its tokens. SKILL.md is at its size budget (24.4/25 KB), so detail goes into references.
- Agents of any brand must be able to follow it; the father uses the desktop app and won't read references.

## What I want back (markdown)
1. Part 1: your wording for the two rules (generalized), and verdicts on R1–R7 with the merged wording you'd ship. Keep total added AGENTS.md text small.
2. Part 2: verdict per proposal (A1–A3, B1–B4, C1–C3), the minimal set you'd build first, what to cut, risks (e.g. agents fixing "fix" warnings in ways that hide real staleness, notices that nag), and anything missing.
3. Anything in the framing you think is wrong.

## Review


Direct second opinion on the proposed rules, warning handling, and upgrade transparency. Grounded in the current skill files (`templates/agents.md`, `references/upgrade.md`, `references/modules.md`, `references/testing.md`, `references/docmap-config.md`, `references/principles.md`, `scripts/docmap/check.py`, `lifecycle.py`, `ctx.py`, `site/index.html`, `site/updating.html`) and a live run of `docmap.py check` on this repo.

---

## Part 1 — Generalized rules and R1–R7

### What's wrong with the 6.7.0 wording right now

The two 6.7.0 bullets in `templates/agents.md` add **223 words** (~15 wrapped lines, ~300 tokens) to *every session of every project*. The proposed generalization adds even longer parenthetical example lists. Long bullets get skimmed by models (O6: bloated context files lower accuracy and raise cost). You can generalize across software + research **and** fold in the best of R1–R7 while coming out **shorter** than 6.7.0.

### Verdicts on R1–R7

| Rule | Verdict | Why / what to do instead |
|---|---|---|
| **R1. No silent fallbacks** | **Build (1 crisp line)** | Earns its tokens across every domain. Quiet `except: return default`, silent skips, and fake mocks are a top-3 LLM failure mode not covered by "Design for what will vary next" (which is scoped to varying schemas/cases). Give it one ~28-word bullet, and trim the redundant "never vanish" tail from "Design for what will vary next". |
| **R2. Reproduce the other environment (O62)** | **Simplify / split out of `AGENTS.md`** | O62 is real and worth shipping, **not** as a universal `AGENTS.md` sermon. Put the `CI_BLOCK_IMPORTS` meta_path finder, env-var unsetting, platform-guarded goldens, and CI `concurrency: cancel-in-progress` into `references/testing.md` (new §5 "Reproduce CI locally") and Step 4.4 / Upgrade 6c. In `templates/agents.md`, add nothing universally; projects that actually have optional deps or platform differences put their CI-parity test command on the existing `Tests` line under `Environment and commands`. |
| **R3. A rule broken twice becomes a check** | **Cut from `AGENTS.md`** | Already in `references/principles.md` (#5). Stateless sessions rarely know whether a prose rule was broken twice before. Instead, tighten existing `templates/agents.md` line 77 (`Keep this file short; add a rule only when an agent got something wrong`) to: `Keep this file short; prefer a test or check over a new rule.` Zero extra lines, placed right where an agent would add prose. |
| **R4. Stages are rerunnable** | **Merge into pipeline rule** | Core property of a pipeline stage, not a separate principle. Fold in 8 words: "stages are idempotent, skip finished outputs, and write atomically." |
| **R5. Outcomes, not activity** | **Merge into pipeline rule** | Already stated in `[compute]` (`templates/agents.md` L13) and `templates/status.md` L34. Fold the negative contrast into the pipeline rule's health-check clause ("against expected, never files written or jobs submitted") so it covers non-compute repos too without a separate bullet. |
| **R6. Every output traces to its inputs** | **Merge into pipeline rule (keep detail in `experiments`)** | Nonsensical as a universal rule for web apps, CLIs, or UIs. Where it *does* apply (pipelines, builds, data imports, experiments), 6 words in the pipeline rule ("outputs record code revision and resolved config") plus existing `experiments` provenance checks cover it cleanly. |
| **R7. Small interfaces at the seams** | **Merge into general-designs rule** | Replaces the wordier machinery-vs-task sentence at the same word count, and turns a vague separation guideline into a diff-testable criterion ("adding a case means adding a file, not editing the machinery"). |

### Ship-ready wording for `templates/agents.md`

Three bullets under `## Conventions` (replacing the two 6.7.0 bullets), plus the 6-word tweak to line 77:

> - **General designs, numbers from data.** Default for every method (timeouts, schedules, stop rules, thresholds, batch/sample sizes, budgets): write it for any input or task and set its numbers from measured quantities (latency, load, noise, rates, sizes), not constants tuned on today's runs. Any policy value that must remain (SLA, confidence level, cost cap, decision bar) is a required argument with no default, justified in the docstring, set in config next to its decision, and recorded with the run; only the method's own structural constants stay in code. Keep general machinery (engine, pipeline, scheduler) apart from domain specifics (rules, handlers, loss, evaluator) behind one small interface so adding a case means adding a file, not editing the machinery. Build a one-off design only when the person asks.
> - **A process that will run again is a pipeline.** Any repeating mechanical sequence (release, data import, report, experiment batch) gets one entry command; if it needs judgment, write a workflow card (`docs/workflows/`) instead. Stages chain automatically from previous outputs and run config (never a hand-written list), are idempotent (skip finished outputs, write atomically), and record code revision and resolved config; one health check counts succeeded, failed, and missing outcomes against expected (never files written or jobs submitted), and a how-to lets anyone run it. Build it the second time done by hand, or the first when it clearly recurs; until then, keep a friction log beside the work (date, failure, cost, desired behaviour) as its spec.
> - **Fail loudly; no silent fallbacks.** A missing input, unsupported case, or failed step raises an actionable error (what, where, how to fix) — never a quiet default, mock, substitution, or skipped item.

And line 77:
> - Keep this file short; prefer a test or check over a new rule, and add a rule only when an agent got something wrong.

**Budget check:** The three bullets total **~245 words** vs 6.7.0's **223 words** (+22 words net — about 1.5 lines — while adding R1, R3, R4, R5, R6, R7, cross-domain framing, and pipeline-vs-workflow-card). Detailed recipes stay in `references/testing.md` (§3 general designs, new §5 reproducing CI locally).

---

## Part 2 — Proposals for Complaints A & B

### Crucial fact from this repo before judging A1–A3

Running `docmap.py check` on `claude-plugins` today produces **18 warnings**:
- **5** in `docs/worklog/2026-11.md` (rotated append-only history citing other projects' D-ids — `id_missing_exempt` defaults to `[]`, unlike `id_scan_exempt`, which already skips `docs/worklog/*` and `docs/archive/*`!).
- **12** in `LEARNINGS.md`, `evals/cases.md`, `evals/reviews/...`, and `references/docmap-config.md` (cross-repo D-ids and the literal example `"cites D57, which is not in DECISIONS.md"`).
- **1** in `docs/literature/ai_research_agents/ledger.md` ("no Status line", even though `docs/literature/**` is in `archive_keep`!).

**17 of the 18 warnings are unfixable history or unconfigured noise.** Remember O28: 21 merged worktrees piled up while a warning, then vanished the day 5.15.0 made idle merged worktrees an **error**. Tagging warnings won't cure warning-blindness if `check` still cries wolf and exits 0.

### Verdicts per proposal

#### Complaint A (warnings ignored)

| ID | Proposal | Verdict | Why & what to do instead |
|---|---|---|---|
| **A1** | Warnings carry an action class (`fix`, `decide`, `info`) | **Simplify** | **Do not classify verification/staleness warnings as `fix (any agent, now)`.** Look at the brief's examples: rotating an old WORKLOG month is mechanical; re-dating an overdue `Status: current (verified ...)` doc or `Works` row is **not** — telling an unrelated feature agent to "fix" it invites rubber-stamping dates without re-verifying! Use **three clean outputs** instead: (1) **CI errors** for deterministic structural breakages (see A3); (2) **`owner` (`decide`) / `audit` (due for verification)** warnings, grouped separately so agents don't mistake overdue docs for mechanical fixes; (3) **`info:`** (uncounted, never warns: `--base` hints, update notice). First, fix the noisy defaults: default `id_missing_exempt` to match `id_scan_exempt` (`docs/archive/*`, `docs/worklog/*`, `docs/WORKLOG.md`, `backlog/*`), exempt `archive_keep` from missing-Status-line or document it clearly, and clean the genome's own 18 warnings to **0**. |
| **A2** | Template rule: warnings belong to the project; fix `fix` in own commit; put `decide` in `STATUS → Waiting for the owner` | **Simplify** | Keep the core ownership rule ("warnings belong to the project, not whoever caused them"), folded into the existing `Before every commit:` line (L75) in 1–2 sentences. Two corrections: (1) explicitly forbid rubber-stamping ("never re-date a doc or `Works` row without verifying it"); (2) `templates/status.md` does **not** currently have a `Waiting for the owner` section (it has `Blockers`, and `BRIEF.md` has `Open questions`). Either add `## Waiting for the owner` to `templates/status.md` (and preserve it across overwrites) or reuse `## Blockers`. Only require a separate commit (`docs: fix check warnings`) when fixing *unrelated pre-existing* warnings, not warnings your own change introduced. |
| **A3** | Warning ratchet (`--accept-warnings`, or `fix` as errors in new projects, or age-based) | **Simplify: split structural vs clock-driven; cut (c)** | **Critical trap in naive (a) and (b):** Several current warnings are **calendar/clock-driven** (`verify_max_days`, `proposal_max_days`, `In-flight` past end, `old WORKLOG months`, `status_max_commits`). Putting clock-driven checks under a CI ratchet or making them errors creates **time-bomb CI failures** on untouched PR branches — and on the 1st of the month, a PR branch *cannot even legally fix* `old WORKLOG months` because `rotate` is forbidden off the default branch (O41)! **What to do instead:** (1) Promote **deterministic structural** warnings (broken STATUS table pipes, missing `Works` paths, broken `guide` paths/modules, missing `readme_status_link`, `UNKNOWN_KEYS`, missing D/typed ids once append-only logs are exempt) to **errors** in new projects, and under a `--accept-warnings` ratchet (or opt-in `strict` flag) in existing ones. (2) Keep **clock-driven / judgment** warnings non-failing (`exit 0`), handled on main (`worklog` auto-rotates) and in Audits. (3) **Cut (c)** age-based escalation (needs persistent state, duplicates git-dated `archive_grace_days`). |

#### Complaint B (upgrades opaque)

| ID | Proposal | Verdict | Why & what to do instead |
|---|---|---|---|
| **B1** | `references/changes.md` catalogue (`auto`/`do`/`offer`/`note`) replacing step 6b | **Build (simplified)** | Highest-leverage change in Part 2. Simplifications: (1) collapse `note` into `auto` (three tags — `auto`, `do`, `offer` — are sharper than four); (2) add a **`Module`** column (`core`, `experiments`, `users`, `*`...) so upgrades skip `do`/`offer` rows for modules the project doesn't use; (3) don't backfill 50 versions in full — summarize pre-6.0 (or pre-6.7) into one legacy block and start the structured table from there. |
| **B2** | `[tool.docmap.foundations]` (`version`, `modules`, `declined`) | **Build** | Essential anchor. Solves module archaeology, prevents re-asking declined offers, and decouples skill upgrade version (`foundations.version`) from script code version (`DOCMAP_VERSION`) — fixing O35/5.14.0-style drift where templates changed without touching `docmap.py`. Add `"foundations"` to `ctx.EXTRA_KEYS`. Define first-upgrade bootstrap in `upgrade.md`: infer `version` from `DOCMAP_VERSION` and `modules` from existing files/config, confirm once with owner, write table. |
| **B3** | Update notice in `check` + `docmap.py whatsnew` | **Build notice (simplified); cut `whatsnew` from `docmap.py`** | **Build generalized skill discovery + `info:` notice:** today `newer_docmap()` (`check.py:31`) only checks `~/.config/strange-loop/genome`, so the father never sees updates! Extend it to check `PROJECT_FOUNDATIONS_DIR`, `~/.config/project-foundations/skill`, `~/.config/strange-loop/genome`, and `${CLAUDE_CONFIG_DIR:-~/.claude}/plugins/installed_plugins.json` (falling back to bounded cache glob, picking highest semver; silent if missing; skip in `CI`). Emit **`info:`**, never `warning:`. **Cut `docmap.py whatsnew` and don't make `check` parse `changes.md`:** an *old* project's `tools/docmap.py` (say 6.8) would have to parse *future* `changes.md` files (say 7.5), creating permanent schema lock-in in every copied script! Keep `check`'s notice to one version line (`info: project-foundations 6.9.0 is installed (this project: 6.5.0); ask your agent "what's new in project foundations" or "upgrade project foundations"`). When asked, the *installed skill* (always newest) reads `references/changes.md` and prints the grouped summary. |
| **B4** | Ask points, one list (`SKILL.md` + `AGENTS.md`) | **Simplify** | Put the upgrade ask-points list in `references/upgrade.md` (with a 1-line pointer in `SKILL.md` — remember `SKILL.md` is at **24.4 / 25 KB**!). Do **not** add a new section to `templates/agents.md`; ordinary sessions only need the `check` warning rule (A2) plus one clause on the update notice ("if `check` prints a newer skill version, mention it once and upgrade only if asked"). |

#### Human-facing layer (C1–C3)

| ID | Proposal | Verdict | Why & what to do instead |
|---|---|---|---|
| **C1** | `site/project-foundations.html` owner guide page | **Build** | High value for the father, zero token cost to repos, always current. Include: what you get in plain language, a **menu of copy-paste phrases** per module/capability (one-sentence pitch + exact phrase to type in Claude Desktop), and a clear **two-step update diagram** (updating the *plugin* vs upgrading a *project*, linked from `site/updating.html`). Keep it at module/capability granularity so it doesn't churn on patch bumps. |
| **C2** | Generated `docs/FOUNDATIONS.md` per project | **Cut** | Violates O51 ("derived over new maintained documents"), adds a tracked file + upgrade diff noise to every repo, and forces `tools/docmap/` to embed a prose module catalogue. Worse, it **fails its own goal**: an old project's `docmap.py` can only generate the catalogue of its *old* version, so it can never tell you what's newly available! `C1` (live web guide) + `B2` (`[tool.docmap.foundations]`, 4 lines of TOML) + `C3` (upgrade report) cover the entire need without another file in every repo. |
| **C3** | Fixed shape for upgrade report | **Build** | Nearly zero cost (~10 lines in `references/upgrade.md`), huge clarity for non-developer users. Four sections: (1) Done automatically, (2) Changed in your files (+ `check` summary), (3) New options available — one batched question with pitches & phrases, (4) Previously declined (one compact line, no re-pitch). |

---

### Minimal set to build first (6.8.0)

Build these **six pieces** in one cohesive release; everything else is cut or deferred:

1. **Part 1 rules** — Generalized 3 bullets in `templates/agents.md` + 6-word tweak to L77 + `references/testing.md` §5 (O62 `CI_BLOCK_IMPORTS`, platform goldens, CI concurrency).
2. **Noise cleanup + structural-vs-clock split (A1/A3 minimal)** — Default `id_missing_exempt` to match `id_scan_exempt`; make `newer_docmap` an `info:` line; separate `fix` (deterministic) from `audit`/`decide` in `check` output; add `--accept-warnings` ratchet **only** over deterministic structural warnings (never clock-driven ones); clean the genome repo itself to 0 warnings.
3. **Warning ownership rule (A2 minimal)** — 2 sentences on `templates/agents.md` L75 (including "never re-date without verifying") + `## Waiting for the owner` (or explicit `## Blockers` note) in `templates/status.md`.
4. **`references/changes.md` + `[tool.docmap.foundations]` + fixed upgrade report (B1 + B2 + C3 + B4-in-upgrade)** — Replace 6b's prose chain with the 3-kind (`auto`/`do`/`offer`) module-scoped table, record `version`/`modules`/`declined` in config, and standardize the 4-part upgrade report + ask-points table in `references/upgrade.md`.
5. **Generalized skill discovery in `check.py` (B3 minimal)** — Check `PROJECT_FOUNDATIONS_DIR`, `~/.config/project-foundations/skill`, `strange-loop/genome`, and `${CLAUDE_CONFIG_DIR:-~/.claude}/plugins/installed_plugins.json` (plus cache fallback); print one `info:` version line when newer.
6. **`site/project-foundations.html` (C1)** — Plain-English menu with copy-paste phrases and the two-step plugin-vs-project update explanation (and cross-link from `site/index.html` and `site/updating.html`).

**Explicitly cut:** `docs/FOUNDATIONS.md` (C2), `docmap.py whatsnew` & `changes.md` parsing inside `docmap.py` (second half of B3), age-based warning escalation (A3c), `note` tag in `changes.md`, standalone `AGENTS.md` bullets for R2–R7, and a separate `AGENTS.md` ask-points block (B4).

---

### Risks to watch

1. **Date rubber-stamping (highest risk in A1/A2):** If overdue `Status: current (verified ...)` docs, missing Status lines on old docs, or stale `Works` rows are ever labeled `fix (any agent, now)`, agents on unrelated tasks will bump dates after a 2-second skim to silence `check`. Keep verification-required items out of `fix`, and state the prohibition explicitly in `AGENTS.md`.
2. **Calendar time-bombs in CI (highest risk in A3):** Putting `verify_max_days`, `proposal_max_days`, `In-flight` past end, or `old WORKLOG months` under a CI-failing ratchet breaks unrelated PRs on the 1st of the month or day 61 — and PR branches cannot even run `rotate`. Keep clock-driven checks non-failing.
3. **Forward-compatibility lock-in (if `docmap.py` parses `changes.md`):** An old repo's `tools/docmap.py` reading a future skill's `changes.md` freezes `changes.md`'s Markdown syntax forever. Avoiding Markdown parsing in `docmap.py` eliminates this class of bug completely.
4. **Orphaned plugin-cache versions & multi-account setups (B3):** Claude Code's cache retains older version directories, and the owner uses several `CLAUDE_CONFIG_DIR` folders. Naive globs can report a stale or wrong-account version. Prefer `installed_plugins.json` in `${CLAUDE_CONFIG_DIR:-~/.claude}` (active install path), falling back to highest semver.
5. **Nagging update notices:** Printing an `info:` line in terminal output is harmless; agents *interrupting every turn* about it is not. Restrict agents to mentioning it once at session start, and skip the notice for patch bumps if you later want less noise.
6. **Overwritten `Waiting for the owner` items (A2):** `STATUS.md` is overwritten every session. Unless `Waiting for the owner` is an explicit template section with a rule to carry unanswered items forward until resolved, agents will silently drop pending `decide` warnings on the next session.

### Things missing from the proposals

- **Default `id_missing_exempt` bug:** `check.py:173-180` checks `docs/worklog/*` and `docs/archive/*` for missing D-ids even though `id_scan_exempt` already skips them as append-only history (O37). Fix that default first.
- **`archive_keep` vs missing Status line:** `lifecycle.py:82-90` skips age expiry for `archive_keep` files but still warns if they lack a Status line (causing 1 of the genome's 18 warnings on `docs/literature/ai_research_agents/ledger.md`). Decide whether `archive_keep` requires a Status line once or is exempt.
- **First-upgrade bootstrap for `[tool.docmap.foundations]`:** Existing projects won't have the table; `upgrade.md` needs a short step to infer `version` and `modules`, show them once, and write the table.
- **`SKILL.md` size budget (24.4 / 25 KB):** Leave `SKILL.md` essentially unchanged (at most ~200 bytes for the `changes.md` / ask-points pointer); put all detail in `references/upgrade.md`, `references/changes.md`, and `references/testing.md`.

---

## Part 3 — Where the framing is off

1. **Treating ignored warnings as a labelling problem instead of a signal-to-noise and enforcement problem.** When the skill's own repo carries 18 warnings and 17 are unfixable history/examples, no warning tag or prompt rule will make agents take warnings seriously. Fix false positives first, make deterministic breakages fail CI, and keep clock-driven checks non-blocking.
2. **Using `AGENTS.md` as a general engineering handbook.** Every session pays for every word in `AGENTS.md`. Reserve it for short, high-leverage rules agents repeatedly violate across domains that cannot be checked mechanically. Push concrete recipes (`CI_BLOCK_IMPORTS`, state tests, constant audits) into `references/testing.md` and project-local commands.
3. **Putting skill-level knowledge inside the copied `tools/docmap.py`.** `tools/docmap.py` is frozen at whatever old version a repo last upgraded to; the *skill* is always the latest version. Keep `tools/docmap.py` as a lean deterministic checker (whose only upgrade job is one semver check + `info:` line), and let the skill (`changes.md`, `modules.md`, `upgrade.md`) and website (`site/project-foundations.html`) own everything about new features and human pitches.
4. **Hiding the two-step update model from non-developer users.** For the father in Claude Desktop, "updating the plugin" and "upgrading a project" are two separate steps. `site/updating.html` currently covers only the first. Making that two-step relationship explicit on `site/project-foundations.html` (and in the `info:` notice) will prevent far more confusion than any generated file inside the repo.
