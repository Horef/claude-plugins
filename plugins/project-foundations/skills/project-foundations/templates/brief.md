Produces `docs/BRIEF.md`; read in Bootstrap, in Retrofit when no brief exists, and in an upgrade to 7.0 (Purpose and Goals). Purpose and the order of the goals come from the person: ask, and write `TBD (owner)` rather than a guess.

```markdown
# Brief
Status: current (verified <YYYY-MM-DD>)

## Purpose
> <Why this exists and what it should lead to, in the owner's own words, 2-6 sentences.> (<who>, <YYYY-MM-DD>)

<If the words assume background a newcomer lacks, one or two plain sentences after the quote. Motives and hopes are the owner's, not findings: do not restate them elsewhere as facts.>

## Goals
In order of importance now. Plans name the goal they serve (`Serves: G1`); an id is never reused.
- **G1. <Goal>.** Why: <what it gives the purpose>. We will know by: <observable, checkable>. <Only for a goal that routine work serves, with no plan of its own: Kept up by: <how>.>
- **G2. <Goal>.** Why: <...>. We will know by: <...>.

Later, not now: <directions that must not be started yet, and what they wait for>.

## Non-goals
- <Explicitly out of scope, and why.>

## Users / stakeholders
<Who uses it, who approves what.>

## Constraints
<Data sensitivity, compute, deadlines, platforms.>

## Said by the owner
<What the person said in passing about aims, preferences or what counts as success, and that has no place yet: word for word, the same day. `start` shows these lines to every session. Once a goal, belief, plan or rule carries it (quoted and dated there), delete the line. A request not met yet ends with `(open)` and leaves when it is met.>
- <YYYY-MM-DD> (<who>): "<their words>"

## Open questions
- Ask <TAG>-Q1 (<who>, <YYYY-MM-DD>): <question; what it blocks>
```

`docmap.py start` shows the first paragraph of Purpose, up to `start_purpose_max` (600) characters. If the owner said more, open with the sentences that carry it, in their words, and quote the rest below. If `G1` already means something else in the project, set `goal_prefix` in the docmap config.

When the owner changes direction, add the new words with their date above the old ones (keep at most the last two; older ones stay in git) and re-order the goals; then fix the `Serves` lines `check` lists.
