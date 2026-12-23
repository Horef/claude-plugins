# Do the skills get better? The evidence, and a possible paper
Status: current (verified 2026-12-23)
- **Serves:** G2
- **Question:** Are current versions of the skills better than frozen earlier ones, and is the record of this loop worth a paper?
- **State:** Open. Blind comparison of the restructured units only (2026-11-15, 33 cases, model judges): new better 14, old better 6, tie 13. No whole-genome comparison with a frozen version.
- **Next:** run and grade the pilot (started 2026-12-23): 2 skills, 12 held-out tasks, current against frozen versions, blind. If current is no better, a short negative report.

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

## What exists
- The baseline is the tag `phase-1` (2026-11-14). The scope document, the outputs of the 81 judged cases and their grades are in the owner's work folder, outside this repository.
- Baseline grades of 2026-11-14, by Opus graders and not blind: 61 pass, 17 partial, 3 fail, of 81. They say how the skills did, not whether they improved.
- The weekly transcript archive (`docs/STATUS.md`, Machine setup) feeds the cost analysis. Remove it when this plan closes.

## Risks
Cases added during the loop encode the lessons the current version learned, so it wins on them by construction: a fair test needs held-out tasks.
