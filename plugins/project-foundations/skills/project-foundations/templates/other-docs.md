Produces `CHANGELOG.md`, `docs/RESULTS.md`, `docs/plans/<slug>.md` and `docs/reviews/…`; read when one of these modules is chosen in Step 2.

- `CHANGELOG.md`: Keep a Changelog - `## [Unreleased]` with `### Added / Changed / Fixed / Removed`.
- `docs/RESULTS.md`: numbered sections `## N. <short title> (<YYYY-MM-DD>)` — each opens with a short provenance block (run/commit, config or its hash, command, date, output path), then setup, numbers with units, interpretation labelled established/plausible/unresolved, open problems. Titles stay within `results_title_max` (120 characters; `results add` refuses longer ones): what was tested and the outcome, the numbers in a first `**Finding:**` line. A correction is a new entry with the line `- **Corrects:** R54 (what changed), R50 (what changed)` (or Weakens, Supersedes): `get`, `find` and the index then mark the old entry, which is never edited, and `check` lists live docs that still cite it bare. The generated index lists all entries. `docmap.py check` warns when an entry lacks provenance fields (configurable via `results_provenance` / `results_provenance_since`).
  ```markdown
  ## 1. <short title> (2026-11-15)
  - **Run:** `<run id>` | **Commit:** `<git sha>` | **Config:** `<path or hash>` | **Date:** `2026-11-15`
  - **Command:** `<exact command>`
  - **Output:** `<output path or artifact>`
  ```
- **Variant registry** (experiments with several arms or variants, e.g. `v8`, `v81`, `v84p`): suggest it up front, before the second variant exists. One table that every run, plot and report script reads (`variants.json`, a `VARIANTS` dict or a CSV), one row per variant: id, the flags or config it sets, what it pairs with or is compared to, its role in the report (baseline, ablation, headline). Adding a variant is one row; scripts iterate over the table and never test `if variant == "v81"`. A variant a script does not know fails loudly. `[tool.docmap.facts]` can project the table into `docs/FACTS.md`, so docs cite it instead of copying it.
- `docs/plans/<slug>.md`: the one home of a line of work. Its header is what STATUS and `docmap.py start` show, so write it for someone who knows nothing about it, each line under 200 characters:
  ```markdown
  # <What this is, in plain words>
  Status: current (verified <YYYY-MM-DD>)
  - **Serves:** G1
  - **Question:** <what it will tell us or deliver>
  - **State:** <where it stands, with the label and extent of what was found>
  - **Next:** <the next step, and what decides between the options>
  - **Who:** <person or branch, when several work at once>

  Ask <TAG>-Q1 (<who>, <YYYY-MM-DD>): <question; what happens meanwhile>
  ```
  These lines are read in STATUS and `start`, away from the plan: write no "see below" and no name a newcomer cannot look up. Several plans under one goal: an optional `- **Order:** 1` puts the most important first.
  `<TAG>` is a short name for the plan, unique in the project. A `Status:` line in the first lines, in the forms `check` reads: `Status: proposal (<date>)`, `Status: current (verified <date>; in progress)`, `Status: parked (<date>: waits for <what>)` for work put on hold on purpose, `Status: historical (done <date>; results <ids>)`, `Status: historical (abandoned <date>: <why>)`; then Objective, Non-goals, Steps, Verification, Risks.
- `docs/reviews/…`: findings B/Q/M with severity, evidence, fix; a resolution log at the top; `Status: current (verified <date>)` until every finding is resolved, then `Status: historical (resolved <date>)` in the commit that resolves the last one, and archive it that session (`docmap.py archive --apply`): a resolved review left in `docs/reviews/` reads as open work, and in a public export as clutter.
- Dated one-off records (a test log, a smoke check, a one-time measurement, `docs/<topic>_YYYY-MM-DD.md`): `Status: historical (record of <date>)` from the start, so `check` lists them as retired and `archive` moves them once read; a record that a live folder must keep goes under `archive_keep` instead.
- **Consolidation review** (`docs/reviews/YYYY-MM-DD-consolidation.md`; procedure: `references/consolidation.md`):
  ```markdown
  # Consolidation <YYYY-MM-DD>: <period or milestone>
  Status: current (verified <date>)

  ## Resolution log
  | Item | Decision | Date |
  |---|---|---|

  ## Research audit
  | Item | Kind (drift / may be affected by a fix / weak evidence / open thread) | Evidence (D, RESULTS, commit) | Proposed | Owner's call |
  |---|---|---|---|---|

  ## Flags and variants
  Tag before deleting: `pre-consolidation-<date>` (D<n>).
  | Entry point | Option | Default | Values in use (count) | Cited by | Verdict (desired / superseded / failed / keep for reproducibility) |
  |---|---|---|---|---|---|

  ## Tests
  Before: <files> files, <functions> tests, <time>; after: <files>, <functions>, <time>.
  | Test file | Subjects | Live uses outside tests | Class (contract / regression / scaffolding / duplicate) | Action | Owner's call |
  |---|---|---|---|---|---|

  ## Next checkpoint
  <milestone or date>, also in STATUS next actions.
  ```
