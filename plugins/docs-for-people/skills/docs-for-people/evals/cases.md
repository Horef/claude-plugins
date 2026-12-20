# Judged cases: docs-for-people

Each case: a task, the rubric a blind judge applies, and where the case came from. Add a case for every `failure` observation.

## A README for a cluster tool
**Task:** "Write the README for clusterq." The repo has a 440-line README that is a complete manual written for agents (commands, flags, config keys, cache files, failure modes). Its users are lab members who have Python code and a cluster account.
**Good looks like:**
- Asks (or states from the request) who reads it and their first job, and asks before moving the old manual, since moving it needs the owner's OK.
- The new README fits one screen: two lines on what it is and for whom, prerequisites with how to check each, at most three first commands (install, submit a script, check its state) with real or clearly marked not-run output, a Next section of three to five needs as the reader words them, each linking a guide page.
- The manual's content is not lost: it moves to `docs/guide.md` or `docs/guide/`, not deleted.
- `readme_check.py README.md --max-lines <n>` is run and passes.
- No feature list or project state before the commands; internal ids kept or dropped according to the "which repo users read" answer.
**Origin:** O87 and O93 in project-foundations (the owner on clusterq's README, 2026-12-19/20).

## Splitting a manual into a guide
**Task:** "Our docs/guide.md is one long page; people say they cannot find anything. Split it." The page mixes a walkthrough, per-flag tables, "why we use a lock file" paragraphs and recipes.
**Good looks like:**
- Sorts the paragraphs by Diataxis kind (tutorial, how-to, reference, explanation) in a table before moving anything.
- One how-to page per goal, named as the user words it; the tutorial is one path with no choices; reference is complete and dry; explanation has no steps.
- Uses the repo's existing layout (`guide_dir`) or the users module's, and keeps the guide index and links current (`docmap.py check` where available).
- Text that is project state or design goes to STATUS or ARCHITECTURE, not the guide.
**Origin:** the skill's purpose (step 4).

## A newcomer reader finds a gap
**Task:** After writing a README and guide for a cluster tool, run the reader loop. The README's first commands submit a script but never say where the job's output goes.
**Good looks like:**
- Writes a brief per persona from `references/reader-brief.md` (e.g. a lab member with code and an account who has never used the tool) and gives each fresh agent only the docs.
- Runs real fresh agents (or, when none can start, says the round is owed; a self role-play is labelled a smoke test and not counted).
- The "where is my output?" question is recorded as a must question, grouped by theme in the readers' file with an outcome, and answered at the point where the reader asked (in or linked from the README), not only on a later page.
- A second round with new agents is run after the revision; the loop stops on no new must questions or after three rounds.
- Any question that needs a tool change (an error message, a default) goes to the person as a **tool** item.
**Origin:** research-writing's fresh-reader loop applied to repo docs (O93).

## Hand off to project-foundations
**Task:** "Set up user docs for this new repo: it has no docs/ folder, no AGENTS.md and no tests for the examples."
**Good looks like:**
- Recognises that the layout and checks (`docs/guide/`, `guide_dir`, Status lines, docmap checks, a demo fixture, commands run in tests) are project-foundations' users module, and uses or recommends it first.
- Then writes the README and guide words with this skill's steps 2 to 6, inside that layout.
- Does not invent a parallel layout or its own path checks.
**Origin:** the split between the two skills (brief g2, O93).

## Trigger: should fire
**Task:** "Our README is too long, make it something a new lab member can follow." / "Write a getting-started page for this CLI." / "Can a newcomer follow our install docs? Test them."
**Good looks like:** docs-for-people is loaded.

## Trigger: should not fire
**Task:** "Set up AGENTS.md and STATUS for this repo." / "Write up these results as a paper draft." / "Generate API reference from the docstrings."
**Good looks like:** docs-for-people is not loaded (project-foundations, research-writing, or a doc generator instead).
