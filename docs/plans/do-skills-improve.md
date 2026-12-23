# Do the skills get better? The evidence, and a possible paper
Status: current (verified 2026-12-23)
- **Serves:** G2
- **Question:** Are current versions of the skills better than frozen earlier ones, and is the record of this loop worth a paper?
- **State:** Pilot (12 tasks): no gain over the old versions, and no skill did better. After two fixes, 12 new tasks: skills 5, no skill 0, 7 ties (p = 0.06). One-shot small tasks only.
- **Next:** the owner comments on the one-page plan for testing follow-up agents (PAPER-Q3 answered: that plan first).

Ask PAPER-Q1 (Sergiy, 2026-12-22): run the pilot, or drop the paper? (answered: run it, D16)

The scope names an industry track that closes on 2027-01-23.

Ask PAPER-Q2 (Sergiy, 2026-12-23): start the pilot as designed below? (answered: yes, D17)

## The pilot
**Question.** Given the same new task and the same model, is the result better with today's skill than with the version from before the loop?

| | |
|---|---|
| Skills | project-foundations (5.0.0 as uploaded, `1d7732a`, against 7.2.0) and scientific-figures (6.2.0, `722ed7a`, the first version that carries its library, against 7.6.1) |
| Tasks | 12, six per skill, each with its files and a rubric of outcomes. Written by a model of another family (Gemini) from a two-line description of what the skill is for; it sees no version of the skill and none of our cases. Committed before the first run; a task is dropped only if it cannot run, and the reason is logged |
| Runs | Sonnet 5.6 at high in all arms, a clean setup that loads only the one version, whose lesson-writing section is taken out in both so that no run writes into this repository; the agent decides by itself whether to use the skill, as in real use. Per task: current twice, frozen twice, no skill once: 60 runs |
| Checks | What a script can decide comes first (files exist, figures render, the project's tests still pass, links resolve) |
| Judges | Gemini 4 Neon and GPT-6.2 Sol (through Copilot), neither the family that wrote the skills. Each sees the task, the rubric and two results in random order, with version numbers and skill names removed: 48 comparisons of current with frozen, 24 of current with no skill |
| A task's verdict | current or frozen when at least 3 of its 4 judgments agree, else a tie |

**Decided in advance.** Go on to the full experiment if current wins at least twice as many tasks as frozen and frozen wins the majority in neither skill. Stop, with a short negative report, if current wins no more tasks than frozen. Anything between is reported as inconclusive. Twelve tasks can show only a large difference: 10 wins of 12 would be needed for p < 0.05 (two-sided sign test).

**Cost.** Not known yet, so two runs come first as a rehearsal and measure it. Measured on the first 17 runs: $0.27 to $1.01 each. The first 33 ran on the home account, the rest on home and uni at an even pace (D17). A run cut short by the limit is thrown away and repeated from the start.

**Frozen before the first run** (2026-12-23): tasks, both versions and the scripts are commit `bc5db1bcfdff` of the pilot's own repository, kept in the owner's Programming folder (`skills-pilot`); the tasks' tree is `350162c7715d`.

**Changed after the first run, before any judgment that counts.** The judging script damaged the XML header of SVG files and one import in both results alike while hiding names; found by the first trial judgment (Astra, one pair), which was thrown away, then fixed. The second judge changed from Astra to Sol for its price. The judges work without shell commands. No task, arm, repetition count or stop rule changed.

**What it cannot show.** One owner, two of 18 skills, tasks invented by a model, one model doing the work. The editing agent (Claude) builds the setup, so the tasks, judgments and scripts are kept for anyone to recount. The owner grading a few pairs himself, blind, would make it stronger; that can wait.

Ask PAPER-Q3 (Sergiy, 2026-12-23): a short negative note, a test of the follow-up agent, both, or neither? (answered: the one-page plan for the test, D18)

## The pilot's result (2026-12-23)
| | current wins | the other wins | ties | sign test |
|---|---|---|---|---|
| Current against the version before the loop, 12 tasks | 4 | 5 | 3 | p = 1.00 |
| of these, repositories / figures | 2 / 2 | 3 / 2 | 1 / 2 | |
| Current against no skill, 12 tasks | 2 | 7 | 3 | p = 0.18 |

By the rule fixed beforehand (stop if current wins no more tasks than frozen) this ends as a negative report.
- **Single judgments** are split evenly, 24 to 24: Gemini 14 to 10 for the old version, Sol 14 to 10 for the current one. The two agreed on 16 of 24 pairs.
- **Against no skill** the evidence is thinner (one run and two judgments per task) but leans one way: 17 of 24 judgments for no skill. The runs without a skill were also cheaper (median $0.38 against $0.54 for repositories, $0.50 against $0.68 for figures).
- **Why, as the judges put it.** Repositories: nearly every result had the facts right; the skill lost by adding more than a small project can carry (in one run 47 files, docmap included, for a 6-file app), by spreading the answer over many files and by mentioning its own tooling. Figures: results without the skill put more of the message on the figure itself (drop-outs, missing visits, exact gains) and typeset their mathematics.
- **Scripted checks** did not separate the versions: all figures had the size and shape asked for, no repository's own tests broke, no broken links.

**What qualifies it**
- *A flaw of the setup.* Hiding the skill's name replaced it by an odd word ("helperkit"), and some judges counted internal jargon against a result. If every judgment against the current version that mentions this had gone the other way, it would be 5 to 2 with 5 ties against the old version, enough to go on, and 3 to 3 with 6 ties against no skill. That is the extreme case: the real name in a client's document is jargon too. The verdict against the old version is therefore less safe than the table looks.
- *Only the first handover was tested.* Small, invented projects of at most 15 files, one agent, one session. What project-foundations promises is that the *next* agents do better, over months; nothing here measures that.
- Two of 18 skills, one model doing the work (Sonnet 5.6), 12 tasks: only a large difference could have shown.
- 4 judgments were repeated after the judge's usage limit; the first judge's trial answer was thrown away (above).

Everything needed to recount it is in the pilot's own repository (`RESULT.txt`, `scripts/result.py`).

## Round 2: do the fixed skills at least match no skill? (fixed 2026-12-23, before the first run)
Approved by the owner with the two fixes (project-foundations 7.3.0, O122; scientific-figures 7.7.0, O17): "yes, please fix the weaknesses", tested on new tasks against no skill.
- 12 new tasks by the same author from the same brief, other fields and kinds; the same model, setup and judges. Each task twice with the fixed skill, twice without: 48 runs, shared between the home and uni accounts at an even pace, 48 judgments. A task is won with at least 3 of its 4 judgments.
- The skills' names are replaced by plain words this time ("figlib", "setup guide").
- **Decided in advance.** The fixed versions win at least as many tasks as no skill: release. No skill wins at least twice as many: do not release, the owner decides what becomes of the two skills. Between: release, and say that no gain over no skill is shown.
- Tasks, versions and scripts are commit `6eb20a28effb` of the pilot's repository, the tasks' tree `98e8a75fc1bb`.

### Round 2's result (2026-12-23)
| New tasks | skill wins | no skill wins | ties | sign test |
|---|---|---|---|---|
| All 12 | 5 | 0 | 7 | p = 0.06 |
| repositories / figures | 3 / 2 | 0 / 0 | 3 / 4 | |

By the rule above: release. Single judgments 30 to 18 for the skills (Gemini 16 to 8, Sol 14 to 10); the judges agreed on 16 of 24 pairs. No run of project-foundations installed its tooling, and it left as many new files as no skill did (median 5).
- **What it does not show.** Most tasks were ties. The gain cannot be put down to the fixes with certainty: the tasks differ from round 1's, the old versions were not run again, and the skills' names were hidden in another way. Still one-shot tasks in small projects.
- **What it costs.** Runs with the skill cost more at list prices: median $0.53 against $0.37 for repositories, $0.94 against $0.48 for figures.
- 12 of Gemini's judgments waited for its usage limit; none was repeated or dropped.

## What exists
- The baseline is the tag `phase-1` (2026-11-14). The scope document, the outputs of the 81 judged cases and their grades are in the owner's work folder, outside this repository.
- Baseline grades of 2026-11-14, by Opus graders and not blind: 61 pass, 17 partial, 3 fail, of 81. They say how the skills did, not whether they improved.
- The weekly transcript archive (`docs/STATUS.md`, Machine setup) feeds the cost analysis. Remove it when this plan closes.

## Risks
Cases added during the loop encode the lessons the current version learned, so it wins on them by construction: a fair test needs held-out tasks.
