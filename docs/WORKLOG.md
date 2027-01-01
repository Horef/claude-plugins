# Work log
Newest first. Each entry: what changed, how it was verified, what's next. Never edit or delete past entries.
Earlier months: `docs/worklog/YYYY-MM.md`.

## 2027-01-01 - helpers can work as a team: herdr-delegate 0.24.0, model-router 0.53.0

Owner: "Maybe we could finalize and add the team work findings to the router, so we can use it with new accounts?"
- herdr-delegate 0.24.0: `references/teams.md` (team or clear border, one page, one decider, what the lead keeps, meetings) and the page template `references/team-page.md`; O58.
- model-router 0.53.0: the helper rule says when to run a team, in Herdr mode only; no code for teams (O20).
- Evidence is thin: one finished trial, no comparison without a team, no cost measured; the new files were not used yet, and the added judged case was not run.
Commands: `loop.py eval --changed` (herdr-delegate pass, model-router 284 pass), `loop.py check --base origin/main`, `docmap.py check`; CI green. `ci.sh --container` not run (Docker off).
Next: the second trial (two helpers, one shared module) is read at its end; only then a plan step for teams.

## 2026-12-28 - chat-mirror 0.2.0, and nothing the person says gets lost

Owner: a plugin that shows the model the chat as the person sees it; then, after the first recap, one full and current recap at any time, and both proposed changes to the other plugins ("I like those ideas! Let's introduce them to the other plugins").
- chat-mirror 0.2.0, new: `read_chat` and `/mirror` (O1, O2). Built in the owner's project the same morning; the first recap from it found two lost requests and one wrong "unanswered" (O3).
- session-handoff 0.2.0: the new chat reads the person's own words before it goes on (O6).
- project-foundations 7.4.0: every point of a person's message gets an answer or a place (O131); a change fixes the lines people read that it makes untrue (O132). O123 to O130 stay open.
- No blind comparison was run (learn changes).
Commands: the three units' `evals/run.py`, project-foundations in six parallel parts, every case once; `loop.py check --base origin/main`; `docmap.py check`.
Next: `/mirror` over a longer stretch, typed by the owner; the first hand-off with 0.2.0.

## 2026-12-25 - scientific-figures 7.8.0: lessons of two lecture guides

Owner: update the skill now, while the Lecture 10 figures are fresh (76901); all open observations taken (O18-O29).
- New: `N.nuclei` (circuits of brain areas in several states), `An.coronal_section`, `C.hue_meanings` (one hue, one meaning over a whole document), `P.text`, `source_tag`.
- Lint: a halo no longer hides text on a data curve; cut-off curves and text on an axis line are reported; three kinds of false alarm gone. It found one label on a curve in our own ROC example (fixed).
- `C.render` puts at most 6 figures on a sheet; with more it returns a list of paths. For papers a fresh reader and a source tag are required.
- Not made: a sagittal outline. No blind comparison was run (a learn change).
Commands: `evals/run.py` before (31 figures) and after (33), both pass; the 28 Lecture 10 figures through the new lint and hue check; `loop.py check --base origin/main`; `docmap.py check`.
Next: use the circuit helper in the cerebellum lecture.

## 2026-12-23 (night) - project-foundations 7.3.0, scientific-figures 7.7.0, and round 2

Owner: fix the two weaknesses the pilot showed, and write a one-page plan for testing follow-up agents (D18).
- project-foundations 7.3.0 (O122): size first; a small project gets a complete README, a short AGENTS.md and one check (`references/small.md`), no tooling, no word about the skill.
- scientific-figures 7.7.0 (O17): key numbers and the data's gaps stand on the figure; `P.figure(outlines=True)` typesets maths and writes text as shapes; a lint for roots that fall apart.
- Round 2, rules fixed before the first run: 12 new tasks, 48 runs (home and uni), 48 blind judgments: skills 5, no skill 0, 7 ties. Limits in `docs/plans/do-skills-improve.md`.
- A slip: two schedulers were started over one list and stopped before any run began.
- The plan for follow-up agents is a draft with the owner; nothing of it has started.
Commands: `evals/run.py` of both units; `loop.py check --base origin/main`; `docmap.py check`; the pilot's `result.py`. Sol: 471 Copilot credits.
Claims check, short form: the win counts, judgments and medians compared with `RESULT.txt` and the scripts' output.
Next: the owner's comments on the plan.

## 2026-12-23 (evening) - the skills pilot: no gain shown

Owner: approved the design, chose home and uni at an even pace and Sol as the GPT judge (D17).
- 12 tasks by Gemini 4 Neon, frozen and fingerprinted before the first run; 60 runs with Sonnet 5.6 (none failed; 3 cut short by a limit and repeated), 72 blind judgments by Gemini 4 Neon and GPT-6.2 Sol.
- Current against the version before the loop: 4 wins, 5 losses, 3 ties. Current against no skill: 2 wins, 7 losses, 3 ties. By the rule fixed beforehand: stop. A flaw in the name-hiding makes the first verdict less safe; both are in `docs/plans/do-skills-improve.md` with what was not tested.
- Lessons noted: project-foundations O122, scientific-figures O17, strange-loop O35.
Commands: `scripts/run.py`, `pace.py`, `judge.py`, `checks.py`, `result.py` in the pilot's own repository. Cost: $38 of runs at list prices, 753 Copilot credits.
Claims check, short form: the win counts, the sensitivity figures and the medians compared with `RESULT.txt` and the scripts' output; the judges' reasons are a reading of their texts, not a count.
Next: PAPER-Q3; a reflection pass on the three lessons.

## 2026-12-23 - project-foundations 7.2.0: what the owner says is kept

Owner: take the notes from the simple_complex_v1 and DendroGrad upgrades first, and the goal warning; then the pilot.
- All 13 open notes (O109-O121) in one pass. New: `Said by the owner` in the brief, shown by `start`, asked for by `finish`; corrections reach the people who were told the old reading; parked plans; `Kept up by:` for goals. Fixed: a note after a sibling's path hid the sibling, `until <event>` and `re-confirm by <date>`, the block marker's path, undated sub-entries, Python 3.11 syntax, `start` cutting work lines to stumps.
- Trying it read-only on both projects showed two flaws in the first draft (a path wrong on one machine failed `check` under `fix_as_errors`; `start` dropped worktrees and beliefs too early), fixed before release. simple_complex_v1's search of DendroGrad had been silently broken by a note after the path; 7.2 reads it. In DendroGrad `start` still cuts the State lines, now to 76 instead of 60 characters, for 16 live plans; parking some would help more.
- This repository: goals 3-5 say how they are kept up, so `docmap.py check` has no warning left.
Commands: `evals/run.py` 714 ok, 0 failures, nothing skipped, in 37 s with its five groups side by side; the 10 new cases fail on 7.1.0 (20 assertions); `loop.py check --base origin/main` 0/0; `docmap.py check` 0/0.
Claims check, short form: 3 checked (the two projects' counts, Python 3.12 needed by 7.0 and 7.1, the new cases failing on 7.1.0), all hold; the rest of the change table not checked against the source.
Next: the pilot, designed in `docs/plans/do-skills-improve.md`, once the owner has looked at it (PAPER-Q2).

## 2026-12-22 (night) - this repository upgraded to project-foundations 7.1 (from 6.8.0)

Owner: approved the upgrade, and the merge after a summary of what moved out of `AGENTS.md`.
- `docs/BRIEF.md` (his words as Purpose, five goals; he confirmed the order, D16), two live plans (`foundations-in-use`, `do-skills-improve`: he approved the pilot, D16), STATUS's work table generated, `foundations-7` archived, the WORKLOG rotated to its six newest entries.
- `AGENTS.md` 9,403 to under 6,700 bytes; the rest in `docs/MAINTENANCE.md`; each sentence of the old file compared with the two new ones: only the old generality rule is gone (D15). Module workstreams added.
- Dropped from STATUS: the 3-D/pie and DEVONthink osascript questions (settled 2026-11-15), "grade the 2026-11-14 outputs once" (graded that evening by Opus, 61/17/3 of 81, not blind) with the audit's proposals (done 2026-11-15), and the "Open obs" column (`loop.py status` has it; three cells checked were out of date).
- Cold start (Sonnet 5.6, a fresh agent): ten of ten answers right as the lead reads them (not checked by the owner), five of them at medium confidence; about 20,000 characters before a reasoned choice of work; two contradictions that hold (plugin count, the marker's script path) and one arguable.
- Claims check, short form: 4 claims checked, 3 weakened (the trial's 9.7 without its first try, `find` 20 of 22 without its condition, the harm of self-written changes in the brief); the unit rows of STATUS not checked against the source.
- What was awkward: project-foundations O109-O113.
- Not installed: `AGENTS.local.md` (no machine facts are needed here). Offers declined for now: beliefs, names, sibling search.
Commands: `docmap.py check` 0 errors, 1 warning for the owner; `loop.py check --base origin/main` 0/0. No code changed, so no evals run.
Next: design the pilot; DendroGrad's upgrade in its own session.

## 2026-12-22 (night) - project-foundations 7.1.0: the claims check

Owner: agreed to the wording ("Okay, sounds great"), workable when usage is low, because overclaiming did not fall in the 7.0 trials.
- `references/claims-check.md`: at most ten claims with their source ids go to a fresh agent, which compares certainty, cases, direction and caveats; the short form checks three by hand and marks the rest. A maintenance row says when; a judged and a scripted case added (the scripted one: 13 assertions fail on 7.0.0).
- No helper command: `docmap.py get` already prints several entries at once.
- Trial: ten claims about this repository, key written first, Haiku 5.5: all 5 overstated claims got a weaker wording (one was still labelled "holds"), none of 5 faithful ones rejected; 74k tokens, 33 s. The task text was sharpened after it and not tried again.
Commands: `evals/run.py` 684 ok, 0 failures, nothing skipped (the claims-check page was edited afterwards; its case re-run); `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors.
Next: the upgrade of this repository to 7 (branch genome/foundations-7), for the owner's review.

## 2026-12-22 (evening) - project-foundations 7.0.0: a project as a shared mind

Owner: approved the design, asked for it to stay domain-agnostic, agreed to "general at the second case" provided it does happen, and asked for Neon's and Astra's view first.
- Neon and Astra reviewed the design; both found that one machine's permissions would have reached a tracked file, that a script cannot judge a belief's strength, and that `Compared with` would be filled in emptily ("Changed after review" in the plan).
- Built by two Sonnet 5.6 helpers on the uni account (`start`, plan headers, questions, variants, the STATUS block; `find`, `finish`, beliefs, names), merged and reviewed by the lead, who wrote the templates and reworked the ranking of `find`.
- Trials: search on held-out questions, a two-branch merge, a full upgrade of a DendroGrad clone, and a blind cold-start comparison that the first version did not win; numbers and limits in `docs/plans/foundations-7.md`.
- Two eval cases that grade template text were changed in commits of their own before the templates (one by the owner's decision on generality).
Commands: `evals/run.py` 0 failures, `loop.py check --base origin/main`, `docmap.py check`.
Next: the owner's review of the pull request; then DendroGrad in its own session.

## 2026-12-22 (afternoon) - project-foundations 6.11.0, and a proposal for 7.0.0

Owner: go over the new lessons, look at the whole skill again with Opus 5.6, and make a project an external mind that any agent can join; research included; automate what can be exact.
- Evidence: a cold-start probe (a fresh agent, twelve questions on DendroGrad), 84 cases from the owner's own messages where he acted as the project's memory, a source review by a Copilot helper (114 AIC; its three key papers re-checked at the source), and a trial of a purpose-similarity ranking (it can remind, not judge).
- `docs/plans/foundations-7.md`: the proposal, each open lesson mapped; waits for the owner.
- 6.11.0 (O91, O94, O95, O96, O97, O103, O106, O108): corrected entries marked wherever they are read, title and description limits, citations of missing results, `worktrees link`, `rotate --dry-run`, `check --all`, the slow-test guard `scripts/slow_guard.py`. Built by a subagent in a worktree, reviewed by the lead, who kept the two new length warnings from turning CI red on upgrade.
- DendroGrad was not changed; a list of its stale docs is in its git-ignored `.helper_briefs/2026-12-22/stale_docs_todo.md`.
Commands: `evals/run.py` 0 failures (new cases fail on 6.10.0: 31 assertions), `loop.py check --base origin/main`, `docmap.py check`.
Next: the owner's answers in STATUS.

## 2026-12-22 - model-router 0.52.1: opus and sonnet mean 5.6

Owner: research the two models Anthropic released on 2026-12-21 and make Opus 5.6 high the deep default and Sonnet 5.6 high the standard one everywhere.
- The three Claude accounts already resolve `opus` and `sonnet` to 5.6 (one print-mode call per account and alias, `modelUsage` read); the router tiers and the account templates use the aliases at high, so nothing changed there.
- Kiro 3.13.0, Copilot CLI 1.0.129 and agy 1.6.1 refuse 5.6 (asked directly), so `helpers.default.json` and the owner's templates keep 5.5 for them; GitHub announced both for Copilot on 2026-12-21 with a gradual rollout.
- model-router 0.52.1: the shipped aliases and notes say 5.6; notes for both models stored in the owner's `model-notes.json`.
Commands: `loop.py eval model-router`, `claude plugin test` 284 pass, `loop.py check --base origin/main`, `docmap.py check`.
Next: `helpers.py models` when Copilot, Kiro or agy list 5.6, then `helpers.py set <provider> deep|standard`.

## 2026-12-20 (evening) - project-foundations 6.10.0 (tests-triage) and a new skill, docs-for-people 0.1.0

Owner: build O92 (test triage from `Serves:` lines; job scripts as live uses if simple; not coverage) and O93 (a docs-for-people skill with a newcomer reader loop) on Kiro, overage accepted, before leaving at 16:45; finish after.
- g1 (kiro-standard, stopped 16:22): `# Serves: D36` / `# Serves: docs/plans/x.md#section` in a test's first 40 lines; `docmap.py tests-triage` lists tests whose target is superseded, historical, closed or gone (info only). Job scripts left out: the runs ledger has no standard run-to-script field (spec in the helper's report). The lead bumped 6.10.0 (O92) and wrote the changes.md tables for 6.10.0 and 6.9.1; the 2 new cases fail on 6.9.0 (12 failures, run against a `git archive` of origin/main).
- g2 (kiro-deep, stopped 16:30): new skill docs-for-people 0.1.0 (`loop.py new`, category general): a one-screen README for people and a guide split by Diataxis, real first commands run where possible, `scripts/readme_check.py`, a newcomer reader loop adapted from research-writing; project-foundations 6.9.1 points its users module to it (O93). The lead read SKILL.md before merge.
- Both helpers were given a hard stop at 16:35 with a written report, so closing the Mac lost nothing; the Mac's queue was full most of the afternoon (DendroGrad suites), so g2's evals ran only at merge.
Commands: `loop.py eval project-foundations` 0 failures; `loop.py eval docs-for-people` all passed; o92 cases against 6.9.0: 12 failures (as they should).

## 2026-12-20 - project-foundations 6.9.0: reflection pass on 22 lessons; agy-standard on Gemini Helium

Owner: a new pass on project-foundations; a new model in the router; Kiro back in the pool to share work with Copilot (Kiro went past its monthly allowance into paid overage, $10.69 at the time; the owner let f1 finish).
- Router models (m1, kiro-standard): notes on gemini-helium and gpt-6.3-astra; one proposal, agy-standard gemini-4-hydrogen -> gemini-helium high, applied on the owner's word (`helpers.py set agy standard model=gemini-helium effort=high`; Hydrogen is to be deprecated). No change for gpt-6.3-astra (2x Opus 5.5's price in Copilot, not clearly better).
- project-foundations 6.9.0, three helpers in parallel, one bump at merge: f1 docmap (kiro-standard; O69 O70 O71 O73 O74 O75 O77), f2 public and users modules (copilot-standard, 231 AIC; O79-O82 O85-O89), f3 practice and template guidance (kiro-deep; O72 O76 O78 O83 O84 O90). Each group's new eval cases fail on 6.8.0. The lead wrote the `changes.md` table and committed the Kiro groups (Kiro cannot commit).
- O90: an import-graph probe on DendroGrad (136 test files) found no test whose subjects are all unused outside tests, so no helper yet; the owner chose `Serves:` lines (3) and, if simple, run-ledger use of job scripts (2), not coverage (O92). O87: the owner wants a docs-for-people skill with a newcomer reader loop (O93).
- The session-status-line budget reminder arrived unasked in a live chat (5h on pace to run out): the last untested live point of 0.19.0.
Commands: `loop.py eval project-foundations` 0 failures (through torlio; the Mac's queue held helper evals for over an hour); genome checks in the merge commit.

## 2026-12-20 - the lead: shared readings and record prices (PR for both)

Owner: agy's usage rises with nobody using it; the polling is not the cause by the logs (every agy run on 2026-12-18/19 was `/usage`, with `loadCodeAssist` and `fetchAvailableModels` only, no generate call; HorefPulse's history shows the quota spent in bursts at times nothing on this Mac ran agy), but one reading for the Mac was worth having (O23). Prices pulled automatically, and a Codex warmer for multi-hour jobs (O53).
- Two helpers (copilot-standard 116 AIC, copilot-deep 613 AIC); the lead declined one whole-disk `find /`, fixed the session-status-line open count (O3 still open) and the root README herdr-delegate row.
