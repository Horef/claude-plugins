# project-foundations 7: from a log of events to a shared mind

Status: historical (done 2026-12-22; released as project-foundations 7.0.0; what it left open: `docs/plans/foundations-in-use.md`)

## The problem, measured
| Source | What it shows |
|---|---|
| Cold start: a fresh agent on DendroGrad, twelve questions | Confident on the goal, what failed and what to do tomorrow. **Low** on why the project matters to the owner; no priority between goals found. Nine contradictions between live docs; in five, STATUS was the stale side. About 74,000 characters read before it could choose work sensibly; the current beliefs took nine lookups, the descent of the trained cells nine more |
| 84 cases from the owner's own messages where he acted as the project's memory | Of 12 checked "this already exists / was done" cases, 10 were written down, but not where an agent looks at the start; several sat in a sibling repo |
| 16 open lessons (O91, O94-O108) | Most name one gap: events are recorded, what they add up to is not |
| Papers | A list of existing interfaces, **put into the prompt**, raised reuse of the agent's own code from 30% to 68% (one model, one harness); looking up was not the bottleneck. Context files do not raise success in general and cost over 20% more. Agents seldom check whether a constraint was superseded. An AI-scientist system was right in 58% of its synthesis statements, against 82% of its literature ones (102 statements). No controlled study of status or direction files exists: that part is our own bet, so we measure it |

Root cause: the same fact is written by hand in several places, and nothing derives, compares or asks. More rules will not fix that.

## The principle
**A person or agent writes a judgment once, in the one place it belongs, in a form the script can read. The script derives everything else, and refuses what does not fit together.**

## The changes
Reviewed on 2026-12-22 by Neon and Astra; "Changed after review" below says what they moved. Everything here is optional per project except 1, 2, 5, 6 and 9.

### 1. Direction: why, and where to
`docs/BRIEF.md` holds **Purpose** (the owner's own words, dated) and **Goals**: ranked, with ids (`G1`, `G2`), each with how we will know. A plan names the goal it serves. The script reports a live plan that serves no goal or an unknown one, a goal no live plan serves, and a brief whose verification is overdue.

### 2. STATUS: one generated block, the rest by hand
Every line of work has one home, its plan. The plan's header says `Serves`, `Question` (what it finds out or delivers), `State`, `Next`, optionally `Who`. `docmap.py update` writes a block at the top of STATUS from these headers, in goal order, with the open questions and the variants still to merge (change 8). It uses tracked files only, so every clone produces the same text. Jobs in flight, next actions that belong to no plan, blockers, "Works" and "Known issues" stay hand-written below it. A project without plans has no block and loses nothing.

`docmap.py start` is the first command of a session: the purpose, the goals, the block, jobs, what other branches and worktrees are working on, beliefs that need a look, and this machine's standing permissions with their expiry. Those last come from `AGENTS.local.md` and are never written into a tracked file.

### 3. Questions have ids and an addressee
`Ask BILL-Q1 (Dana, 2026-12-22): ...` in a plan or the brief. The decision that settles it says `Answers: BILL-Q1`; only an accepted decision closes it, not a provisional one. Two questions with one id are an error. A plan with an open question cannot be archived: answer it or move it, id unchanged.

### 4. Beliefs (optional)
`docs/BELIEFS.md`, one entry per question the project cares about: the answer in plain words; a label (established, plausible, open, overturned); what it holds for; the evidence for and against, each with its extent ("8 runs, one start", "all 3 regions", "test `x`"); what would change our mind; date checked. It includes what we used to think and what not to retry. A result or decision can say `Bears on: B3`. The script finds broken references, evidence that was corrected or not yet weighed, evidence with no stated extent, stock phrases ("more data"), and "established" with no uncorrected support. It does not judge whether a claim is too strong: it puts the extent next to the claim so that a reader can.

### 5. "Do we already have this?" before building
`find` puts code first, ranked by purpose (name, signature, docstring), then workflows, names, decisions and results, and searches sibling repos too: their names and purposes are tracked in the config, their paths are in `AGENTS.local.md`. The rule in AGENTS.md is one line: `find` before you write a module or launch a run. Afterwards, `finish` shows the nearest existing code to anything new, new functions in old files included: a reminder, never a verdict.

### 6. `docmap.py finish`: what this change still owes
It reads the difference from a base (deleted, renamed, untracked and non-Python files too), does what is mechanical, lists what only the author can do, and ends with three questions a diff cannot answer: was a choice made, did something visible to users change, does a belief move? `AGENTS.md` keeps the rules needed before acting and stays under 8 KB; the rest goes to `docs/MAINTENANCE.md`, read when `finish` or an event points there.

### 7. Names (optional)
`docs/NAMES.md`, one table: name, what it is in plain words, what it comes from, where it is recorded. The script refuses two things with one name, an unknown parent and a cycle, and `find` and `get` know the names. Examples: a trained model and its parent; a dataset and its filter; a service and its release; a design and the draft it replaced. No importers until a second project needs the same one.

### 8. Generalise at the second case, and make sure it happens
*The simplest version that answers the question first; its numbers are arguments or config from the start; generalise when the second real case arrives.* At the second case, either both cases share one implementation, or the new one says `Variant of: <path> (<what differs>; until <date or event>)`. Open variants are listed in STATUS. They are counted along the whole chain, and a second variant of the same root fails `check` until they are merged, or an accepted decision says `Accepts variants of: <path>`. An undeclared copy can still slip through: `finish` hints at it, and the consolidation checkpoint looks for it.

### 9. The cold start becomes the test
Questions that fit any project ship with the skill. A fresh agent answers them at milestones and after an upgrade; what it gets wrong is the repair list.

## Changed after review
| Proposed first | Now | Why |
|---|---|---|
| STATUS generated whole, permissions included | one block from tracked files; `start` shows what is local | one person's permission is not another's; CI could never reproduce the page (both) |
| jobs in the plan header | jobs stay in STATUS | a finished plan would hide a running job (Astra) |
| `Q12` | `BILL-Q1`, closed only by an accepted decision | two branches both create Q12 (Astra) |
| "refuses a belief stronger than its evidence" | checks structure, shows extent | a script cannot judge it; "established" for one case and for all look alike (both) |
| `Compared with` in every new module | `find` first, hints after | it would be filled with empty phrases once the code exists (Neon) |
| names read from any source by configuration | one table | many cases imagined before the second one (both) |

## The open lessons
| Lesson | Where it goes |
|---|---|
| O94, O95, O96, O97, O103, O106, O108 | 6.11.0, in progress: small fixes, corrected entries marked everywhere, title limit |
| O91 slow-test guard | 6.11.0: DendroGrad's guard as a template |
| O99 summaries stronger than their source | change 4 |
| O100 standing permissions | a dated table in `AGENTS.local.md` (what, limit, until); shown by `start` on that machine only, an expired one counts as none |
| O101 AGENTS.md too long, events written four times | changes 2 and 6 |
| O102 the test queue before a push | rule: reached tests per branch, one full and one CI-conditions run for the merged set |
| O104 names and lineage | change 7, for any kind of thing |
| O105 beliefs | change 4 |
| O98 generalising too early | change 8 (the owner agreed on 2026-12-22, provided generalising does happen) |
| O107 cluster clones | belongs to clusterq; passed on there |

## Left out on purpose
A database or embeddings, summaries written by a model over the logs, claim files for parallel work, more always-loaded text. The evidence is against them or missing.

## How we will know
Two clones of DendroGrad, today's version and 7.0, **both given the owner's purpose and the same corrections**, so that the difference is the structure and not the clean-up. Three fresh agents each; a scorer who does not know which is which grades against a key written beforehand. It ships if 7.0
- answers at least as many questions correctly, and more on purpose, priority and current beliefs;
- needs at most 40,000 characters, tool output included, to a correct and sourced choice of next work (74,000 in the first probe);
- finds more of the held-out "this already existed" cases with `find` than today's does (cases from the owner's messages, "plateau" excluded).

A second round tests writing, not only reading: seed a correction and an open question, merge two branches, and ask a fresh reader what changed and what is blocked. Nothing owed may be lost. The same on a small library without plans or results, to see that the core stays light.

If beliefs turn out hollow in use, the module goes again.

## What the trial showed (2026-12-22)
**Reading**, on two clones of DendroGrad with the same corrected facts, three fresh Sonnet 5.6 readers each, graded blind by Opus 5.6 against a key written beforehand:

| Mean of three | Today's version | 7.0, first try | 7.0, corrected (graded again with today's) |
|---|---|---|---|
| Answers right, of 10 | 8.7 (9.0 in the second grading) | 8.2 | 9.7 |
| Characters before a reasoned choice of work | 46,000 | 30,600 | 29,800 |
| Contradictions that hold, as reported | 4.0 | 1.7 | 1.3 |
| Claims beyond their source | 2.3 (4.0) | 3.3 | 3.7 |

The first try missed the bar: beliefs were quoted without their limits, dead ends were thinner than in the logs, and the short AGENTS.md had lost prohibitions. So a belief's heading now carries its limits, the page lists what not to repeat and what sounds stronger than it is, and "What you may do" never moves out of AGENTS.md. **Limits:** three readers per version, one repository, and the correction was made after seeing which of these questions were lost, so 9.7 is weaker evidence than a first try would be. Purpose was answered fully by both, because both had been given the owner's words. Overclaiming did not improve.

**Searching**, 22 held-out questions about two other repositories, written by an agent that did not know the search: the right place was shown 1 time by the old `find`, 17 by the new one, 20 when the question carried synonyms (`reuse|cache`). The old one asked for every word at once, so whole questions are unfair to it; the first version of the new one was hardly better and was reworked on a separate development half.

**Writing**, two branches merged in a small service project: both open questions, the running job, the correction and the declared variant survived, and a plan resting on the decision that the other branch corrected was named. This is now an eval case.

**The upgrade itself**, done by a fresh agent from the written steps alone: 10 commits, 0 errors, and 17 problems with the instructions and the tool, fixed since.

Not tested: a repository other than DendroGrad through a whole upgrade; whether beliefs and variants stay honest over months of use.

## Order
1. **6.11.0**: the small fixes; merged under the standing permission (D10).
2. **7.0.0**: changes 1-9 on a branch, tried on the DendroGrad clone, then a PR for the owner.
3. The real DendroGrad, in its own session, when the owner says so.

## Settled with the owner (2026-12-22)
- The design is approved. Everything in it stays free of any one domain; domains appear as examples and optional directions.
- Generality: change 8.
- DendroGrad's purpose and order, in his words, are kept with that project for its brief.
- Neon and Astra reviewed the design before it was built (see "Changed after review").
