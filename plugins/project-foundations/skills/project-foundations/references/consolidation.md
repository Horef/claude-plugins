# Consolidation checkpoint

Read when a method has stabilised, before a paper, a thesis chapter or a release, when STATUS's planned checkpoint comes due, or when the owner asks to "stop and take stock". Long research code piles up debt that no `check` sees: **flags and variants** kept only so old runs still work (schedule v1 to v8, clip orders, top-K modes), **conclusions** that later fixes or later results quietly undermined, and **tests** whose subject was retired. A consolidation is a planned stop that pays all three. It is a procedure with a review document, not a tool: the judgment is the person's, and the agent gathers the evidence.

## When
- Plan it: when a line of work starts, STATUS's next actions get one line, "Consolidation after <milestone>". Typical points: a method stops changing for a week of runs, before writing up, before tagging a release, after a bug fix that touched the main code path.
- Do not run it in the middle of an exploration: flags for live variants are not debt yet.

## Part 1: the research audit (O54)
Gather, then ask the person to judge each item. Write everything to the review document as you go.
1. **Drift from the aims.** Read `docs/BRIEF.md` (goal, non-goals, success criteria) and list the workstreams and results of the period. For each: does it serve the goal, does it touch a non-goal, did the success criteria move without a decision?
2. **Results a later fix may have touched.** List fix commits since the last consolidation (`git log --oneline -i -E --grep='fix|bug|wrong|correct'`), and for each the files it changed. For each result in `docs/RESULTS.md` whose provenance commit is older than the fix, ask: did that result's code path go through the changed lines? Use `docmap.py why <file>` and `tests-for` to see what the change reached. List only the results where the answer is yes or unclear. Never mark a result invalid yourself: write "may be affected by <commit>: <why>" and let the person decide (rerun, annotate, or leave).
3. **Directions on weak evidence.** Decisions whose evidence is one run, one seed, a smoke test or "looked better": list them with their D id and what would settle them.
4. **Open threads.** Plans with no commits for a month, proposals never decided, hypotheses never tested, questions (`Ask`) nobody answered.
5. **Beliefs.** Read each entry of `docs/BELIEFS.md` against its evidence: does the extent carry the wording? Merge, retire or lower the label; a script cannot do this part. Before a write-up, run the claims check on the strongest ones (`references/claims-check.md`).
6. **Undeclared copies.** For each area that grew, `docmap.py find <what it does>`: several modules for one purpose are one owed merge, declared or not.

## Part 2: flags and variants (O53)
1. **Inventory.** For each entry point (CLI scripts, `python -m` modules, cluster job scripts), dump the options (`--help`) and the other knobs (config keys, environment variables the job scripts read). One table row per option: name, default, values seen in use, the D/RESULTS ids that mention it.
2. **Usage.** Count where each option and value appears: `rg -n -- '--<flag>'` over job scripts, configs, examples, tests, docs and run manifests. An option no run uses since the last consolidation is a candidate.
3. **Verdict per non-default value**, by the person: *desired* (becomes or stays the default), *superseded* (a later variant replaced it), *failed* (tried, did not work), or *keep for reproducibility* (a cited result needs it). Superseded and failed values cite the D or RESULTS entry that says so.
4. **Tag before deleting.** Tag the last commit that runs every old variant (`git tag pre-consolidation-YYYY-MM-DD`) and record the tag in a D entry, so old results stay reproducible from the tag.
5. **Deprecate, then delete.** Superseded and failed values print a deprecation warning naming the tag for one release (or one consolidation period), then go. Update the guide pages, examples and job scripts in the same change.
6. **Exclusion lists.** For every list of options or fields left out of an identity, recipe, cache key or two-sided contract, check each entry's reason and, for a "cannot change the result" reason, its test (`references/testing.md`, section 6); an entry with neither is a finding.

## Part 3: test triage (O90)
Every change brings its own tests, and many outlive what they guarded: a diagnostic, tool, experiment or code path is retired and its tests stay, slowing every run and hiding the tests that matter. Going forward, the maintenance row "retire a tool, diagnostic, experiment script or code path" (`templates/agents.md`) takes the tests with their subject; this part pays the backlog.
1. **Measure.** Count test files and test functions, and time the suite per file (`python -m pytest -q --durations=0`, summed per file); record both in the review.
2. **Candidates from the data.** For each test file, list its subjects: the repo modules it imports and the scripts it runs by path. A candidate is a file whose every subject is used by nothing live outside the tests: `docmap.py tests-for <subject>` and `docmap.py uses <subject>` show the importers; `rg -n <subject>` over code, configs, job scripts and live docs (not the archive, WORKLOG or retired docs) shows the other uses; `docmap.py why <subject>` names the decision or section it served, and whether that is closed. `docmap.py tests-triage` lists the files whose `Serves:` line names a retired or missing decision, plan section or doc (`references/testing.md`, section 7), and counts those with no line; start with them. Retire finished reviews, reports and plans first (`docmap.py archive`): a subject that only an unretired report or an unused job script still names looks live. Where `coverage` is available, `coverage run --context=test -m pytest` then `coverage report --contexts` (or `coverage json --show-contexts`) shows which test files cover lines no other test covers.
3. **Classify each candidate**, and let the person decide each one that is not mechanical:
   - *contract*: pins public behaviour (a CLI, a file format, an API users call): keep;
   - *regression*: pins a fixed bug whose code path still exists: keep (merge with its neighbours when several pin the same path);
   - *scaffolding*: tests a one-off diagnostic, tool, section or experiment whose subject is retired or superseded: delete it with its subject, or move both to the archive or `backlog/`;
   - *duplicate*: covers nothing that another test does not (coverage contexts): merge or delete.
4. **Rules.** Delete a test only together with its subject, or when coverage shows it redundant; never drop a regression test for live code without a replacement. Re-run the full suite (`-m ''`) and record the before/after counts and times.

## Output
`docs/reviews/YYYY-MM-DD-consolidation.md` (template: `templates/other-docs.md`, "Consolidation review"), a WORKLOG entry, a STATUS line with the outcome and the next planned checkpoint, D entries for each flag verdict that changes behaviour, for the tag, and one for the test triage's verdicts (counts per class, what was deleted with which subject). Findings the person has not decided stay open in the review's resolution log.
