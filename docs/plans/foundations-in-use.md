# project-foundations 7 in real use, and a check on overclaiming
Status: current (verified 2026-12-22)
- **Serves:** G1
- **Question:** Does version 7 make projects a shared mind outside the trial, and can summaries be kept from claiming more than their sources?
- **State:** 7.0.0 released 2026-12-22. One blind trial (3 readers per version, 1 repository): 9.7 of 10 answers right against 9.0; claims beyond their source did not fall (3.7 against 4.0).
- **Next:** add the claims check (7.1.0); then read what the first real upgrades, this repository and DendroGrad, report back.
- **Who:** the lead here; DendroGrad upgrades in its own session, started by Sergiy

## Objective
Follow up what `docs/archive/plans/foundations-7.md` left open. Design, reviews and the trial's limits are there.

## Steps
1. **Claims check** (wording agreed with the owner on 2026-12-22): before a milestone or a write-up, at most ten claims people will act on go to a fresh agent with their source ids; it compares certainty, cases, direction and caveats; the wording is weakened where the source says less. When usage is low: the top three by hand, the rest marked "not checked against the source". Never skipped silently.
2. **This repository's upgrade**: what the written procedure got wrong becomes observations on project-foundations.
3. **DendroGrad's upgrade**: the same, from its own session.
4. Not tested yet: whether beliefs and declared variants stay honest over months; the slow-test guard and `tests-triage` in a real project; Windows; Python 3.11.

Build only when a project asks: executable invariants (project-foundations O45), a check on literal numbers (O49), an indexer for JavaScript and TypeScript.

## Verification
The claims check has eval cases that fail on 7.0.0. If beliefs turn out hollow in use, the module goes again.
