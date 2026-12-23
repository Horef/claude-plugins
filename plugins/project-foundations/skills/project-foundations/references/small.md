# Small projects: README, AGENTS.md and one check

Status: current (verified 2026-12-23). Read it when Step 0 finds a small project. It replaces Steps 2 to 4 and 7; Step 1's questions still hold.

**Why.** The memory layer (map, status, plans, logs, `docmap.py`) pays when nobody can read the whole project any more. Below that it is only more to read and to keep true. On six new small repositories, judged blind, an agent without this skill did better than one with it in four and worse in one: the facts were right in both, but the skill had spread them over many files, copied its tooling beside a six-file app and talked about itself (2026-12-23).

## Is it small?
Yes when both hold:
- **One sitting reads it all**: the tracked text (code, docs, settings, not data) is no more than the full layer alone may cost at the start of a session (12,000 tokens, its reading budget; some 40 kB: `git ls-files | xargs wc -c`, or `du` without git).
- **One line of work**, by one person or a few who talk to each other. A new helper, student or developer joining does not change that.

If the owner asks for the full layer, build it. If a project that already has it is small, do not take it away unasked: say so in the report.

## What to write
Fill gaps in what exists before you add a file; keep the names people know.

1. **`README.md`, complete in itself**, for the person who will use or run the project, in their words. In this order, leaving out what does not apply:
   - what it is and what it does today, in two or three lines; what a reader could wrongly take it for
   - **what can go wrong or mislead now**, before how to use it: unsafe outputs, stale or wrong numbers, half-built parts, each with what to do about it
   - how to run it, with one worked example whose output was checked
   - how it works, only as far as someone must know to change it: the rules, units, limits and formats that live only in the code
   - what was decided and what was tried and dropped, with the reason and the evidence, in one table or list; mark what the record does not prove
   - open questions for the owner, and who must approve what
2. **`AGENTS.md`, under about 3 kB**: exact commands; the constraints that are easy to break (no build step, POSIX only, offline); what must not change without whose word; the traps in this code, by file; how to check a change. Not a second README: it links there. `CLAUDE.md` is the line `@AGENTS.md`.
3. **One check, if something can drift**, in the project's own language and test runner, with no new dependency: it runs the program and compares **behaviour** (worked examples, limits, each documented rule) and the numbers and paths the documents state. Checksums and lists of files only say that something changed. Prove that it fails: break a copy.
4. A second document only when the README would hide something its reader needs (a sign-off sheet, a runbook used at night, a long study record).

**Not:** `docmap.py`, `docmap.toml`, MAP, BRIEF, STATUS, WORKLOG, DECISIONS, MAINTENANCE, `AGENTS.local.md`, folder READMEs, sections with `TBD`, a commit-message convention nobody asked for.

A request for a **review only** gets the review and nothing else: what to fix first and why, sized so that it can be scheduled, what is proven and what is a guess.

## Before you finish
- Read every document as its reader: a manager, an operator, a student. Is the most dangerous thing on the first screen? Is each fact in one place?
- Nothing in the project speaks of this skill, its files or its words ("scaffolding", "docmap", "module"); say in your reply, not in the project, how it was made.
- Commands and examples were run, the check passes, and what the owner asked not to touch is unchanged (`git diff --stat`, or a comparison with a copy).
- Tell the person what you found, what you decided, and what waits for them.

## When it outgrows this
Any of: a second line of work; someone built what already existed or repeated what had failed; the README no longer fits one sitting; several agents at once. Then retrofit the full layer: the README's decisions become DECISIONS entries, its open questions `Ask` lines.
