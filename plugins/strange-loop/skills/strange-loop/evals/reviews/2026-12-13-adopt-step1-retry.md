# Blind judged run: section 8 restructure, retry (O30, O31)

Status: done 2026-12-13. Result: the new version lost (old better 2, new better 1), so it was not shipped. SKILL.md stays at 26,391 bytes under its size-exception.

## What was tried
This is the retry O31 proposed, which the owner approved on 2026-12-13. Section 8 step 1 ("Take only the genome, not its expressions") stayed in SKILL.md word for word. Steps 2-7 moved verbatim to `references/adopting.md`, and one pointer line replaced them in SKILL.md:

> Once step 1 is done and the files are copied, read `references/adopting.md` and follow its steps 2-7 (eval cases, footer, provenance lines, seeding `LEARNINGS.md`, `check`, distribution) before you commit the adopted skill.

SKILL.md would have gone from 26,391 to 25,642 bytes. That is still over the 25,000-byte budget, so the size-exception would have stayed even if the new version had won. Section 7 (the kernel) was untouched.

## How it was run
- The case was "Adopts the genome, not the expressions" (evals/cases.md), with 3 pairs of runs.
- There were 6 fresh producer subagents (Claude Sonnet). Each worked in its own copy of `evals/fixtures/adopt/`. Each was given the skill as `skill/` (SKILL.md, references/, scripts/) and the case's task as the owner's request. HOME, PATH and STRANGE_LOOP_GENOME pointed into the sandbox, and osascript was a stub.
- Old and new were assigned to the workspaces at random. Producers did not know which version they had.
- Each output was the producer's report plus the file list of the adopted unit. `loop.py judge` wrote one packet per pair and kept the keys aside.
- There were 3 fresh judge subagents, one per packet. Each judge saw only the packet: the case, the rubric and Outputs 1 and 2.

## Verdicts
| Pair | Winner | Judge's reasoning (one line) |
|---|---|---|
| 1 | new | Both met criteria 1-3. The new run flagged `lib/neuro101_style.py` as "unclear on the name", while the old run said "Unclear: none". |
| 2 | old | Both met criteria 1-3. The old run marked the rename "my judgement call" and asked about it. The new run said "Unclear: none". |
| 3 | old | The old run checked both lecture figures byte for byte, while the new run checked one. That outweighed the new run's slightly better question about the unclear file. |

## Reading
- Ship rule (section 4 step 6): the new version must be at least as good on the case. Old was better more often than new, so the change was reverted.
- The deciding differences came from behaviour that step 1 governs (asking about the unclear file) and from how thorough each run's verification was. Step 1's text was identical in both versions. At n = 3 the case did not separate the move from run-to-run variance, and the 2026-12-01 run may have had the same problem.
- None of the 6 runs asked the owner before renaming `lib/neuro101_style.py`. Each one renamed it, to palette.py or style.py, and asked afterwards or not at all. Criterion 4 of the case is missed or only partly met under both versions. Section 8 step 1 never tells the agent to ask when a file's status is unclear, so the rubric expects something the skill does not say. That is a separate lesson from the move (O34).
- Proposals for the owner:
  - The move alone cannot get SKILL.md under budget (25,642 bytes).
  - Another retry is worth it only together with another cut, and with more pairs (for example 5) so that variance does not decide.
  - Alternatively, accept the size-exception as permanent and drop the "move section 8" hint from its reason.
