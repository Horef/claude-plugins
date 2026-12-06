# Consolidation checkpoint

Read when a method has stabilised, before a paper, a thesis chapter or a release, when STATUS's planned checkpoint comes due, or when the owner asks to "stop and take stock". Long research code piles up two kinds of debt that no `check` sees: **flags and variants** kept only so old runs still work (schedule v1 to v8, clip orders, top-K modes), and **conclusions** that later fixes or later results quietly undermined. A consolidation is a planned stop that pays both. It is a procedure with a review document, not a tool: the judgment is the person's, and the agent gathers the evidence.

## When
- Plan it: when a line of work starts, STATUS's next actions get one line, "Consolidation after <milestone>". Typical points: a method stops changing for a week of runs, before writing up, before tagging a release, after a bug fix that touched the main code path.
- Do not run it in the middle of an exploration: flags for live variants are not debt yet.

## Part 1: the research audit (O54)
Gather, then ask the person to judge each item. Write everything to the review document as you go.
1. **Drift from the aims.** Read `docs/BRIEF.md` (goal, non-goals, success criteria) and list the workstreams and results of the period. For each: does it serve the goal, does it touch a non-goal, did the success criteria move without a decision?
2. **Results a later fix may have touched.** List fix commits since the last consolidation (`git log --oneline -i -E --grep='fix|bug|wrong|correct'`), and for each the files it changed. For each result in `docs/RESULTS.md` whose provenance commit is older than the fix, ask: did that result's code path go through the changed lines? Use `docmap.py why <file>` and `tests-for` to see what the change reached. List only the results where the answer is yes or unclear. Never mark a result invalid yourself: write "may be affected by <commit>: <why>" and let the person decide (rerun, annotate, or leave).
3. **Directions on weak evidence.** Decisions whose evidence is one run, one seed, a smoke test or "looked better": list them with their D id and what would settle them.
4. **Open threads.** Plans with no commits for a month, proposals never decided, hypotheses never tested.

## Part 2: flags and variants (O53)
1. **Inventory.** For each entry point (CLI scripts, `python -m` modules, cluster job scripts), dump the options (`--help`) and the other knobs (config keys, environment variables the job scripts read). One table row per option: name, default, values seen in use, the D/RESULTS ids that mention it.
2. **Usage.** Count where each option and value appears: `rg -n -- '--<flag>'` over job scripts, configs, examples, tests, docs and run manifests. An option no run uses since the last consolidation is a candidate.
3. **Verdict per non-default value**, by the person: *desired* (becomes or stays the default), *superseded* (a later variant replaced it), *failed* (tried, did not work), or *keep for reproducibility* (a cited result needs it). Superseded and failed values cite the D or RESULTS entry that says so.
4. **Tag before deleting.** Tag the last commit that runs every old variant (`git tag pre-consolidation-YYYY-MM-DD`) and record the tag in a D entry, so old results stay reproducible from the tag.
5. **Deprecate, then delete.** Superseded and failed values print a deprecation warning naming the tag for one release (or one consolidation period), then go. Update the guide pages, examples and job scripts in the same change.

## Output
`docs/reviews/YYYY-MM-DD-consolidation.md` (template: `templates/other-docs.md`, "Consolidation review"), a WORKLOG entry, a STATUS line with the outcome and the next planned checkpoint, D entries for each flag verdict that changes behaviour and for the tag. Findings the person has not decided stay open in the review's resolution log.
