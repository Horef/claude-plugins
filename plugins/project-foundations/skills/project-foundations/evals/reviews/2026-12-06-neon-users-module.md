# 2026-12-06: users module, README staleness, runs ledger: design and Neon review
Status: historical (2026-12-06; built in project-foundations 6.3.0 per the review's "build now" list, owner's choice)

Design by the lead (Claude Opus 5.5) from O55-O58 and the DendroGrad user-docs prototype; review by Gemini 4 Neon high (agy helper). The owner accepted the review's build-now list and its cuts, and deferred the public export (O58) to a separate tool with a guide rule now.

## Design

### Context
project-foundations (a Claude Code skill) scaffolds repos so agents and humans can maintain them: AGENTS.md, STATUS/WORKLOG/DECISIONS, a generated MAP, folder READMEs, file docstrings, and `docmap.py` (a stdlib Python tool: `update` regenerates generated blocks, `check` runs in CI and fails on stale generated blocks, missing descriptions, broken links, overdue Status lines, etc.). Everything is a **module** chosen at setup (core, code-map, architecture, workstreams, lifecycle, facts, experiments, compute, releases, reviews, ...). Principles: write what lasts, generate what changes; enforce mechanically; every doc says whether it is still true (a dated `Status:` line); short always-loaded files.

The scaffolding serves **maintainers**. Field reports from real projects:
- **O56** (DendroGrad): the top-level README still said "Scaffolding only: the engine code is not ported yet" after the port was complete, with `docmap check` green: README has no Status line, and the dated-Status checks cover `docs/` only.
- **O57** (DendroGrad, seen twice): nothing serves people who want to **use** the code. Lab members could only learn to run a training from 30-flag cluster scripts; no quickstart with expected output, no how-tos, no runnable examples, no glossary for heavy jargon. A prototype was built in DendroGrad (summary below).
- **O58**: the owner's design for a "public" module (below), wants a review.
- **O53/O54**: research code accumulates backward-compatibility flags for failed variants; wanted: planned consolidation checkpoints (flag inventory + research drift audit).
- **O55**: cluster runs produce no local run manifests, so the generated RUNS.md had to be hand-edited.

### The DendroGrad prototype (what was built and learned)
Built: README rewritten as a **front door forked by task**: "Use it / Understand it / Change it" (plus one link to docs/STATUS.md, no state claims); `docs/guide/` with `quickstart.md` (install, one command, its real output, each output file explained, failures), `glossary.md` (~50 terms, each pointing to its file or decision id), `howto/*.md` (one goal per page: exact commands, expected output, how to tell it worked, common failures); `examples/quickstart.py` (synthetic cell, CPU, 17 s, no external files) run by a slow test; `tools/run_summary.py` (a stdlib run-folder reader). Cluster commands were copied from scripts and marked "not run".

Lessons the prototype's author listed:
1. Commands need provenance **per command**, not per page: each fenced command is either run by a test or marked "cluster only / not run".
2. Pasted output drifts: generate it, or test that the documented key lines appear.
3. The run-file contract (which files a run writes and what they mean) should be data, so the quickstart table and a generic run reader can be generated.
4. A demo fixture (a tiny public input that runs fast with no assets) is the hard part of a quickstart; the project should own it in the package and test it.
5. Glossary pointers rot: check backticked paths exist; list guide words the glossary lacks.
6. User material must not tip maintainer budgets (examples/ and tools/ pushed MAP.md over its file cap, so it collapsed to folders).
7. The front door can be checked mechanically: the three task headings, one STATUS link, no state words ("not yet", "scaffolding", "ported").
8. Writing the docs is a usability review: it surfaced noisy stdout, a warning on every run, a missing run manifest and stale docstrings. Collect these as findings.

### Proposal A: README in the staleness net (O56), part of core
- The top-level README carries a dated Status line like every live doc, and `lifecycle`'s overdue check covers it.
- Rule (AGENTS.md template + check): the README **never restates project state**; it links `docs/STATUS.md` once. `docmap check` warns on state words in README (configurable list, default: "not yet", "not ported", "scaffolding only", "coming soon", "work in progress", "TODO", "planned") and on more than one STATUS link or none.
- Question for the reviewer: is a state-word list too brittle (false positives like "not yet supported on Windows", which is a capability, not state)? Alternative: only require the Status line + the STATUS link, and leave words to the audit.

### Proposal B: a `users` module (O57)
When: others run the code (lab members, users of a library/CLI, reviewers who reproduce results). Not for code only its author runs.

Files:
- `README.md` as front door: one paragraph on what it is; `## Use it` (install, quickstart command, table of how-tos), `## Understand it` (glossary, architecture, decisions/results for the curious), `## Change it` (AGENTS.md / CONTRIBUTING); one STATUS link; origin and licence.
- `docs/guide/README.md` (purpose + page table), `docs/guide/quickstart.md`, `docs/guide/glossary.md`, `docs/guide/howto/<goal>.md` (template: goal, prerequisites, commands, expected output, how to tell it worked, common failures, "last verified").
- `examples/` with runnable scripts, each run by a test (slow tier allowed) with a small demo fixture owned by the package.
- Optional (experiments projects): a run reader script and a declared run-file contract.

Templates: front-door README, guide README, quickstart, howto, glossary entry.

docmap support (new `check` items, all configurable, warnings by default):
1. **Command provenance**: every fenced shell block in `docs/guide/` must be marked: ` ```bash run ` (executed by `docmap.py guide run`, which runs marked blocks in a temp copy or the repo with a timeout and compares an optional `# expect:` line or an output block) or ` ```bash norun ` with a reason comment on its first line (`# cluster only`, `# needs NEURON`, `# not run: <why>`). Unmarked blocks warn.
2. **Output blocks**: ` ```text output-of=<id> ` after a ` ```bash run id=<id> ` block; `docmap.py guide refresh` re-runs and splices the output; `check` warns when an output block is older than the code it documents (by the example's last commit), or simply when `guide refresh --check` differs. (Simpler alternative: the test asserts key lines; no splicing.)
3. **Glossary**: backticked paths and D/RESULTS ids in `glossary.md` must exist; `guide terms` lists capitalised or backticked words used in two or more guide pages that the glossary lacks (advice, not a check).
4. **Front door**: README has the three task headings (names configurable), one STATUS link, and links to every page in `docs/guide/howto/` (or the guide README does).
5. **Budgets**: `examples/` and `tools/` do not count toward `map_files_max` (a `map_count_exclude` glob list, defaulting to them).
6. **Usability findings**: the module's procedure ends with a "found while writing the guide" list (noisy output, warnings, missing manifests, stale docstrings) that goes to STATUS next actions; no tool.

Interview additions (Step 1): who runs the code and how (laptop, cluster), the one thing a new user does first, the demo fixture (tiny input that runs in under a minute on a CPU).

Question for the reviewer: is `docmap guide run` (shell doctest) worth its complexity versus "every runnable command lives in examples/ and is run by tests; the guide only quotes examples/ scripts and marks the rest norun"? The second is simpler and keeps all execution in the test suite.

### Proposal C: a `public` module (O58, the owner's design)
One private repo stays the source of truth; a public repo is **generated from release tags**, never hand-maintained (two kept repos drift).
- An allowlist manifest of public paths (src, tests, examples, docs/guide, README, LICENSE, CITATION.cff).
- An export command: one squashed commit per release onto the public repo.
- A leak check that fails on private references in the public tree: D/RESULTS ids, cluster paths, AGENTS.local keys, people's names.
- Public contributions come back as patches applied to the private repo.
- In the public tree a human `CONTRIBUTING.md` replaces the private AGENTS.md, plus a light public AGENTS.md that points to CONTRIBUTING.md so anyone can aim their agent at it.
- DECISIONS/RESULTS/WORKLOG/STATUS stay private until publication (scoop risk).
- Optional, not default: projects private by design skip it.
- A docs site (mkdocs over docs/guide + API reference from docstrings): optional for closed projects, more useful for public ones; how-tos first.
- Scale items for many contributors: per-workstream status files with owners instead of one STATUS/WORKLOG, named approvers per DECISIONS area, assets via a DOI archive + hash-checked fetch, a container for environments, semver releases and pip packaging.
Interaction with B: the public tree's README is B's front door; the guide must pass the leak check (no D ids in public pages?), which conflicts with B's glossary pointing to D ids: in the export, strip or rewrite private references, or forbid them in public paths from the start?

### Proposal D: consolidation checkpoints (O53, O54), sketch
A planned stop (after a method stabilises, before a paper or a release) with two parts:
- **Flag inventory**: `docmap.py flags [PATH...]` lists CLI flags (argparse in Python) with defaults, help text, and D/RESULTS ids cited near them; the person marks each non-default value as desired / superseded / failed; superseded and failed ones are deprecated (warning) and removed after a tagged release that keeps old runs reproducible (the tag is recorded in DECISIONS).
- **Research audit**: drift from the brief's aims, conclusions later fixes invalidated (results whose provenance commit predates a bug fix that touched their code path: `docmap why` + results provenance), directions taken on weak evidence; output `docs/reviews/YYYY-MM-DD-consolidation.md` + a STATUS line.

### Proposal E: `docmap.py runs add` (O55)
`docmap.py runs add <id> --commit SHA --config PATH --path REMOTE --note TEXT` writes a manifest stub under the runs folder (or a `docs/runs/remote.jsonl` ledger) so RUNS.md regenerates without hand edits; `runs import <dir>` reads manifests copied back from a cluster.

### What we ask the reviewer
For each proposal: does it solve the reported problem, what would go wrong in practice (false positives, maintenance load, agent behaviour), what is missing, what to cut. Then: an order of work (what to build first, what to defer), and specifically for C, whether it should be a module of this skill at all or a separate tool.

## Review (Gemini 4 Neon)

The DendroGrad prototype validates the core problem—maintainer scaffolding alone leaves users stranded—and its content patterns (task-forked README, CPU quickstart, how-tos, glossary, usability sweep) are strong. The recurring weakness across Proposals A–E is trying to enforce editorial judgment and release engineering via brittle regexes and new subsystems inside `docmap.py`.

---

### Proposal A: README in the staleness net (O56)

1. **Solves the problem?** Partially. Covering `README.md` with `lifecycle`'s dated `Status:` check and linking `docs/STATUS.md` would have surfaced DendroGrad's stale "not ported yet" README eventually, though not immediately when the port finished.
2. **What goes wrong in practice?**
   - *False positives and false negatives*: State-word lists misfire on capability statements ("not yet supported on Windows"), dependency notes, and CLI examples, while missing natural phrasing. DendroGrad's own rewritten `README.md` already violates the spirit of the rule on its final line ("The repository is private for now") without triggering a single default word.
   - *Agent misuse*: Agents optimize for green CI. Faced with a word check, they paraphrase ("not yet ported" becomes "currently absent"). Faced with an overdue `Status:` date, they bump the date without re-reading—which already happened in DendroGrad (`docs/ARCHITECTURE.md` line 2 still claimed modules were empty despite sitting inside `docs/`).
   - *Public awkwardness*: A bare `Status: current (verified ...)` line directly under `# Project` looks like internal clutter on a public README.
3. **What is missing?** Folder READMEs (`src/dendrograd/README.md` had the exact same stale clause) and milestone-triggered review (checking README when a `STATUS.md` phase flips, not only on a calendar timer).
4. **Cut or simplify:** Cut the state-word list and the "at most one STATUS link" cap (require ≥1 link). Keep `README.md` in `lifecycle` (allowing an HTML comment form for public repos) and keep "don't restate state in README" as a prose rule verified during reviews.

---

### Proposal B: `users` module (O57)

1. **Solves the problem?** Yes. The document structure, fast no-assets demo fixture, tested `examples/`, and "found while writing" usability sweep directly solve O57—as DendroGrad proved.
2. **What goes wrong in practice?**
   - *`docmap guide run` and output splicing*: Building a Markdown shell-doctest runner and output splicer inside a stdlib tool is a maintenance trap. DendroGrad's `quickstart.md` and `read-a-run.md` show why: real guides have timings (`17 s`), elided paths (`.../outputs/quickstart`), placeholders (`<run folder>`, `<cluster>`), platform float differences, and GPU/SLURM/install commands. Splicing breaks on harmless formatting shifts and drags slow runs into `docmap check`.
   - *Agent misuse and rendering*: Requiring `run`/`norun` on every bash block pushes agents to rubber-stamp `# norun: needs env` to silence warnings, and custom fence info-strings (`bash run id=...`, `text output-of=...`) degrade rendering in GitHub, mkdocs, and editors.
   - *Over-abstracting the run reader*: A `[tool.docmap.run_files]` schema won't replace either prose or code. `quickstart.md`'s table needs conditional prose ("Not written by the fixed schedule"), and `tools/run_summary.py` works because it encodes domain semantics (controller events, V1 vs. parity metrics, NEURON verdicts), not flat JSON dumps.
   - *Budget loophole*: Excluding `examples/` and `tools/` from `map_files_max` either hides user-facing code or busts the context budget.
3. **What is missing?**
   - Testing the documented install command and console entry points in a clean venv in CI (DendroGrad left `pip install -e '.[dev]'` unverified).
   - Lightweight symbol verification for `docs/guide/` (checking that backticked file paths and `python -m <pkg.mod>` targets actually exist), which catches drift in unrunnable cluster how-tos too.
4. **Cut or simplify:** Cut `docmap guide run`, `guide refresh`, custom fences, the generic run-reader schema, and `guide terms` (capitalised-word counting spams `CPU`, `GPU`, `JSON`, `Mac`; an agent reviewing five pages spots undefined jargon better). Keep the templates, interview prompts, package-owned demo fixture, `examples/`-in-pytest rule, usability-findings list, and path checks on `docs/guide/`.

---

### Proposal C: `public` module (O58)

1. **Solves the problem?** Conceptually addresses single-source-of-truth publishing, but bundles four unrelated concerns (release export, leak sanitization, docs site, org-scale governance/packaging) into one sprawling module.
2. **What goes wrong in practice?**
   - *False security*: Regex leak checks (`D\d+`, cluster paths, people's names) miss the most damaging leaks: unpublished ideas in comments, internal repo names (DendroGrad's `README.md` mentions `simple_complex_v1`), paths embedded in `.npz`/JSON fixtures, or unnamed lab conventions. Green CI will lull agents and humans into publishing unsanitized trees.
   - *Reverse-patching friction*: Applying external PRs back onto a private repo with different paths, stripped references, and squashed release commits creates painful merge conflicts and loses contributor workflow/attribution.
   - *Doc drift*: Maintaining private `AGENTS.md`, public `CONTRIBUTING.md`, and a light public `AGENTS.md` guarantees rule divergence.
3. **What is missing?** An irreversible-boundary workflow: dry-run export, `git diff` against the last public tag, and mandatory human sign-off—plus a policy for code comments, docstrings, and binary fixtures, not just Markdown.
4. **Cut or simplify:** Cut the scale wishlist (per-workstream status, named approvers, DOI archives, containers, semver/pip packaging)—none of it has field evidence yet. Move release export out of `project-foundations` entirely.

---

### Proposal D: Consolidation checkpoints (O53, O54)

1. **Solves the problem?** Only loosely. Flag cleanup (O53) and research drift audits (O54) are real needs, but the proposed mechanics don't match how research code is actually written.
2. **What goes wrong in practice?**
   - *`docmap flags` fragility*: Static `argparse` parsing misses dynamic plug-in flags (DendroGrad's own `add-a-task` uses `add_args(parser)`), dataclass/Hydra/tyro configs, SLURM env vars (`LOSS`, `CYCLE_RATE_FLOOR`, `EXTRA_ARGS`), and non-Python repos.
   - *Provenance false positives*: Flagging any result whose commit predates a bug fix touching its code path will invalidate nearly all historical results whenever a central file like `trainer.py` gets a minor logging or warning fix.
   - *Agent misuse*: Without concrete usage data, agents either write vague audit essays or propose deleting flags still invoked by cluster `.sbatch` scripts.
3. **What is missing?** Usage cross-referencing (where each flag appears in `cluster/`, `configs/`, `examples/`, `tests/`, `docs/guide/`) so deletion decisions have evidence.
4. **Cut or simplify:** Cut `docmap flags` and automated provenance invalidation. Ship consolidation as a lightweight procedural checklist + review template (`docs/reviews/YYYY-MM-DD-consolidation.md`): dump `--help` + `rg` usage counts, review `RESULTS`/`DECISIONS` against `BRIEF`, tag a reproducibility release before deleting dead code.

---

### Proposal E: `docmap.py runs add` (O55)

1. **Solves the problem?** Yes—cleanly and directly.
2. **What goes wrong in practice?**
   - *Split storage*: Allowing either per-run stubs or `docs/runs/remote.jsonl` creates two code paths and merge ambiguity.
   - *Duplicate/overwrite bugs*: Running `runs add` manually and later `runs import <dir>` for the same run can duplicate rows or clobber `--note` unless upsert semantics are explicit.
   - *Treating the symptom*: DendroGrad's trainer didn't emit `manifest.json` yet (`user_docs_report.md` finding #3). Manual CLI entry is better than hand-editing `RUNS.md`, but still manual until trainers write manifests.
3. **What is missing?** One canonical ledger (`docs/runs/remote.jsonl`, cleanly diffable in git), idempotent upsert-by-run-ID so `runs import` enriches stubs without erasing human notes, and fast validation (`--commit` exists in git, `--config` exists).
4. **Cut or simplify:** Pick `remote.jsonl` only; keep `runs add` and `runs import` minimal so `docmap update` simply merges local manifests and remote ledger rows into `RUNS.md`.

---

### Explicit Questions from `design.md`

- **State-word list vs. Status line only (A):** Status line + `STATUS.md` link only. The word list has both false positives and obvious false negatives, and trains agents to paraphrase around it.
- **`docmap guide run` vs. `examples/` + tests (B):** Keep all execution in `examples/` and `pytest`. One test runner, standard Markdown fences, no timing/path/rounding flakiness, and key-line assertions handle output drift cleanly. Mark unrunnable commands in plain prose.
- **`public` module inside this skill or a separate tool (C):** Separate tool. Publishing from a private repo is a security-sensitive release-engineering workflow, not repo scaffolding, and should not live inside `docmap.py`.
- **Glossary D-ids vs. public leak check (B/C):** Solve this by audience separation, not export-time regex stripping (which leaves broken sentences and misses context). Write `docs/guide/` (including `glossary.md`) for users—linking code paths and papers, not private D/RESULTS IDs. Keep internal IDs in `ARCHITECTURE.md`, `DECISIONS.md`, and `RESULTS.md` (or a clearly isolated private section if a repo is permanently private).

---

### Recommended Order of Work

**Build now**
1. **Proposal A (simplified: README in `lifecycle` + ≥1 STATUS link):** Fixes O56 in ~20 lines with negligible maintenance risk.
2. **Proposal E (`runs add` / `runs import` on one `remote.jsonl` ledger):** Directly fixes O55 with clean, bounded scope.
3. **Proposal B core (templates, interview prompts, demo-fixture + `examples/`-in-pytest rule, usability-findings list, guide/glossary path checks):** Captures almost all of O57's proven value without brittle tooling.

**Build later**
4. **Proposal D as a procedural checklist/template (no new `docmap` commands):** High value before papers/releases, best executed by an agent + human using `--help` and `rg`.
5. **CLI/module symbol check for `docs/guide/` + graceful `MAP.md` degradation:** Catches real drift in cluster how-tos and fixes the 150-file map cliff properly.
6. **Optional `mkdocs` template for `docs/guide/`:** Cheap add-on once the guide structure settles across several repos.

**Never (or outside this skill)**
7. **State-word regexes (A), `docmap guide run`/output splicing/generic run-reader schema (B), `docmap flags` AST parser & provenance graph (D):** High maintenance and false-positive costs for weak guarantees.
8. **Proposal C (`public` mirror/export + org-scale wishlist) inside `project-foundations`:** Wrong boundary; build as a standalone release tool with dry-run diffs and human review if ever needed.

---

### What to Design Differently From Scratch

1. **Keep `docmap.py` narrow and deterministic.** It works because it is a fast, stdlib structural checker and index generator. Push execution to `pytest`, semantic audits to skill checklists, and publishing to a separate tool.
2. **Check code references, not prose.** Verifying backticked paths, `python -m` targets, and tested `examples/` catches real rot without gaming. To stop rubber-stamped `Status:` bumps, require a brief verification scope note instead of blind date updates.
3. **Replace `MAP.md`'s 150-file cliff with gradual degradation.** Collapse only the largest leaf folders (or cap lines) rather than punching `map_count_exclude` holes.
4. **Make public-readiness structural from day one.** Keep `docs/guide/`, `README.md`, and `examples/` free of internal IDs and cluster paths from the start—or keep private logs (`WORKLOG`, `RESULTS`, `DECISIONS`) in a sibling repo—instead of scrubbing at export time.
