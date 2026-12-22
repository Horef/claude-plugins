# project-foundations 7: from a log of events to a shared mind

Status: proposal (2026-12-22)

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
### 1. Direction: why, and where to
`docs/BRIEF.md` gains **Purpose** (the owner's own words, dated) and **Goals**: ranked, with ids (`G1`, `G2`), each with its bar. Every line of work names the goal it serves. The script reports work that serves no goal, goals nobody works on, and a brief older than the decisions that changed it.

### 2. STATUS is generated
Each line of work already has a plan file. Its header holds five lines: `Serves`, `Question`, `State`, `Next`, `In flight` (with its health check). `docmap.py update` builds STATUS from them: goals, live work in goal order, jobs, questions for the owner, what is believed. Finishing a plan removes its row. Only "Works" and "Known issues" stay hand-written. A session reads this one page after the rules.

### 3. Questions for the owner have ids
`Ask: Q12 ...` in a plan; the decision that settles it says `Answers: Q12`, and the question leaves STATUS. (DendroGrad's STATUS still asks for the V1 loss that its decision 19 settled on 9 December.)

### 4. Beliefs
`docs/BELIEFS.md`, one entry per question the project cares about: the answer in plain words, a label (established, plausible, open, overturned), evidence ids, limits (seeds, starts, selection), what would change our mind, date checked. It includes what we used to think and what not to retry. A new result must say which belief it bears on, or `none`. The script then lists beliefs with newer or corrected evidence, and refuses a belief stated more strongly than its evidence. Entries are edited one by one, never rewritten as a whole.

### 5. "Do we already have this?" is asked at the moment of building
- `find` puts code first, ranked by purpose, then workflows, results and decisions, and also searches sibling repos named in `AGENTS.local.md`.
- When a change adds a module, the script shows the three nearest existing ones, and the new module's header must say how it differs (`Compared with: ...`). Tried on DendroGrad: the right neighbours are near the top for two of three plateau detectors, but the scores cannot tell a duplicate from a relative. So it asks; it does not judge.

### 6. The script says what a change still owes
`docmap.py finish` reads the diff and prints only the duties that apply ("new module without a header", "this decision supersedes an older one that three docs still cite"), and does the mechanical ones itself. It replaces the maintenance table of over 25 rows. `AGENTS.md` gets a hard limit of 8 KB (the template is 18.5 KB now).

### 7. Names and descent (research projects)
`docs/NAMES.md`, generated from run manifests plus one hand-written line per name: what "floor twin" or "B" is, its run, parent, what was carried over, its score and on which set, "chosen from N".

### 8. The cold start becomes the test
The twelve questions ship with the skill. A fresh agent answers them at milestones and after an upgrade; what it gets wrong is the repair list. This measures whether a repo works as a shared mind.

## The open lessons
| Lesson | Where it goes |
|---|---|
| O94, O95, O96, O97, O103, O106, O108 | 6.11.0, in progress: small fixes, corrected entries marked everywhere, title limit |
| O91 slow-test guard | 6.11.0: DendroGrad's guard as a template |
| O99 summaries stronger than their source | change 4 |
| O100 standing permissions | a dated table in `AGENTS.local.md` (what, limit, until); shown in STATUS, flagged when expired |
| O101 AGENTS.md too long, events written four times | changes 2 and 6 |
| O102 the test queue before a push | rule: reached tests per branch, one full and one CI-conditions run for the merged set |
| O104 names and lineage | change 7 |
| O105 beliefs | change 4 |
| O98 generalising too early | needs the owner (question 1) |
| O107 cluster clones | belongs to clusterq; passed on there |

## Left out on purpose
A database or embeddings, summaries written by a model over the logs, claim files for parallel work, more always-loaded text. The evidence is against them or missing.

## How we will know
On a clone of DendroGrad upgraded to 7.0, three fresh agents answer the same questions, and three more on the version of today (one run is noise). It ships if, against that baseline:
- the purpose and the ranking of goals are answered with a source (after the owner has given them);
- live docs contradict each other at most twice (nine today);
- work can be chosen after at most 40,000 characters (74,000 today);
- `find plateau` names `progress_stats` among its first three hits.

If beliefs or `Compared with` lines turn out to be filled in without thought, they go again.

## Order
1. **6.11.0**: the small fixes; merged under the standing permission (D10).
2. **7.0.0**: changes 1-8 on a branch, tried on the DendroGrad clone, then a PR for the owner.
3. The real DendroGrad, in its own session, when the owner says so.

## Questions for the owner
1. **Generality (O98).** Your rule today is "general by default". Proposed: *the simplest version that answers the question first; generalise at the second real case; numbers still come from the data.* It changes your own preference, so it is yours to decide.
2. **DendroGrad's purpose and ranking.** Two or three sentences: why it matters to you, what it should lead to, and the order of d10, d12, V1 and networks. Only you have this.
