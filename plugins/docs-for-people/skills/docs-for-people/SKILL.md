---
name: docs-for-people
description: "Write and test docs for people for a repo: a short README a newcomer can act on (what it is in two lines, prerequisites, the first three commands, the next needs as links) and a guide split by need (tutorial, how-to, reference, explanation; Diataxis), then a fresh-reader loop where reader agents play named newcomers (a lab member who wants to run their code on the cluster) and every question they ask is answered in the doc or logged. Use when asked to write, shorten or rewrite a README, a user guide, a getting-started or quickstart page, or to check whether people can follow existing docs. Not for agent-facing scaffolding (AGENTS.md, STATUS, the docs/guide layout and its docmap checks: project-foundations' users module sets those up), papers and write-ups (research-writing), or API reference generated from code."
---

# Docs for people

**The problem it solves.** An agent that knows a repo writes its README as a complete manual: accurate, checked, and too long for a person. The owner on one such README (440 lines, written for agents, O87 in project-foundations): "perfect for agents, but as a human I would expect something simpler ... the 3 first things/commands I need to run if I have code x which I want on the cluster and check its state"; most lab members would not get through it. This skill writes the human front door (a README that fits one screen) and a guide for the rest, split by what the reader needs, and then tests both with reader agents who play the newcomers the docs are for. The writer cannot see what a newcomer lacks (the curse of knowledge); readers who have only the docs can.

**Use the other skill when.** project-foundations' users module creates the agent-maintained layout (`docs/guide/` or `docs/guide.md`, `guide_dir`, the Status lines, the docmap checks that backticked paths exist, the demo fixture and the rule that guide commands run in tests). Use it first when the repo has no such layout, or when the request is about the scaffolding. Use this skill for the words: what goes in the README, how the guide is split, and whether a newcomer can follow it. When both apply, run the users module's interview and layout, then this skill's steps 2 to 6. Papers and result write-ups go to research-writing, whose reader loop this one adapts.

Research behind the rules (Diataxis, Standard Readme, studies of GitHub READMEs, well-liked tools' READMEs), with sources and dates: `references/research.md`. The README check: `scripts/readme_check.py`. Reader brief template: `references/reader-brief.md`.

## Steps

### 1. Readers and their first job (ask before writing)

Ask once, unless the request answers it:
- **Who reads it**, in one line each: for a lab tool, "a lab member who has Python code and an account on the cluster, has never used this tool"; for a library, "a developer who found it on GitHub". Two or three personas at most; name them, they become the reader roles in step 5.
- **The first job of each**, as they would word it ("run my script on the cluster and see whether it finished"), and what they have when they arrive (code, an account, a laptop only).
- **Which repo users read** (private, this repo exported later, or an internal repo with a separate public one): project-foundations `references/users.md`, "Which repo users read". It decides whether internal ids and cluster paths stay.

Then read what exists: the README, any guide, `--help` output of the entry points, `examples/`. Do not read the code to learn what the tool does before you have read its docs: you are the first test reader, and a gap you meet here is a gap they meet.

### 2. Find the real first commands

Run the newcomer's first job yourself, from a clean state where you can (a fresh clone, a temp folder, an env without the dev extras): install, the one command that does the job, the one that shows it worked. Keep what you typed and what it printed. These are the README's first three commands. When a step cannot run here (a cluster, a GPU, credentials), write it from the tool's `--help` and its tests, and mark it in the doc as not run here and why. Never write output from memory.

If the first job needs more than three commands, that is a finding about the tool, not the README: say so to the person (a wrapper, a default, a config file would shorten it), and meanwhile list the commands honestly.

### 3. The README: one screen a person can act on

Sections, in this order (`references/research.md`, sections 1 and 2):
1. **Title and two lines.** Line one, under 120 characters: what it does, in the reader's words. Line two: for whom, and what it does not do.
2. **Prerequisites.** One to three lines: interpreter version, accounts, hardware. Name how to check each ("`python3 --version` shows 3.11 or newer").
3. **First three commands.** One code block, at most three commands, each with a one-line comment saying what it does; then two to four lines of the real output that show it worked.
4. **Next.** Three to five links, each worded as the reader's next need ("check whether my job finished", "run 100 jobs at once"), each to one guide page.
5. **Help and licence.** Where to ask, what to send; the licence line. Contributors go to `AGENTS.md` or `CONTRIBUTING.md`.

Rules: fits one screen (about 60 lines; `readme_check.py` warns above `--max-lines`); no feature list before the commands; no state of the project (link STATUS once); every term a newcomer would not know is defined where it first appears or is not used; no badges wall. An existing long README moves into the guide only with the owner's OK (approved per project, O93); if they decline, the short form becomes the first screen of the existing README and the manual follows it under a "Full guide" heading.

```bash
python3 SKILL/scripts/readme_check.py README.md --max-lines 60   # the limit is required: one screen for this reader
```

It checks the parts above (a short first line, Prerequisites, at most three commands in the first-commands block, a Next section with links, relative links that exist) and exits 1 on a problem; fix until it passes. It cannot tell whether a newcomer understands the page: step 5 does that.

### 4. The guide: one page per need

Split by Diataxis (`references/research.md`, section 1); the reader arrives with one of four needs, and a page that serves two serves neither:
- **Tutorial** (`quickstart.md`): learning by doing, one path from nothing to a first result on the demo fixture, no choices, every output shown.
- **How-to** (`howto/<goal>.md`): one goal per page, named as the reader words it, steps only, assumes the tutorial.
- **Reference** (`reference.md` or per command): every command, flag, config key and output file, dry and complete; generate it from `--help` where you can.
- **Explanation** (`concepts.md`): why it works this way, what happens on the cluster, the trade-offs; no steps.

Plus a glossary for the project's terms. A small tool may be one `docs/guide.md` with these four as sections, in that order. When moving a manual into the guide, sort its paragraphs into the four kinds first (a table: paragraph, kind, target page), then move; text that fits none is usually state (STATUS) or design (ARCHITECTURE). Use the layout the users module set up (`guide_dir`), and run `docmap.py check` where the repo has it.

### 5. Fresh readers: the newcomer loop

1. For each persona from step 1, write a brief from `references/reader-brief.md`: the persona, their first job and what they have, and **only the docs** (the README and the guide pages as files or text; no code, no conversation, no repo access unless the persona would have it). Ask the reader to do the job on paper: say which command they would type next at each point, what they expect to see, and where they would stop or give up; then list every question, marked **must** (cannot go on) or **nice**.
2. Launch one fresh agent per brief, in parallel (a cheap or mid-size model is right for a newcomer: a strong model fills gaps a newcomer cannot). Mix model families when another is available. A writer who role-plays the reader in its own context has not run the round: label it a smoke test; it does not count toward the stopping rule. When no fresh agent can be started, the round is **owed**: say so in the handover.
3. Sort the questions into `docs/reviews/readers.md` (or the place the person names), grouped by theme: `| R<round>.<k> | theme | raised by | outcome | where |`, outcome one of **text** (answered on the page where the reader needed it; name it), **link** (answered elsewhere; the README or page now links it at that point), **tool** (the tool should change: an error message, a default, a missing command; goes to the person), **reject** (already answered at that point; quote it). A question two personas ask goes first. An answer placed on a page the reader had not reached when they asked is not an answer: put it, or a link, where they asked.
4. Revise, re-run `readme_check.py`, and run a new round with fresh agents (never the same agent: it remembers the old text). Stop when a round brings no new **must** questions, or after three rounds; open **tool** items go to the person as a list.

### 6. Deliver

Say: the personas and their first jobs; which commands were run here and which were not (and why); the reader rounds, with the number of must questions per round; open **tool** items; what moved out of the old README and where. Keep the readers' file with the docs: the next revision starts from it.

## Who does each step (a suggestion, not a rule)

| Step | Suggested tier | Why |
|---|---|---|
| 1 Readers, 3 README wording | deep, with the person | what the reader needs first is decided here |
| 2 First commands, 4 guide split | standard | detailed rules exist |
| 3 `readme_check.py` | script | mechanical |
| 5 Readers | light or standard, mixed families | a newcomer's questions come from not knowing; a strong reader infers too much |
| 5 Sorting and revising | deep | judgment about where each answer belongs |

## Learning loop

This skill improves itself from use. When a step here misleads you, is missing, needs a workaround, or clearly pays off, record one line (`<kind>`: failure, friction, misled, missing, workaround, win or wish):

- If `~/.config/strange-loop/genome` exists, run this (in claude.ai, on the connected computer):
  `python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note docs-for-people <kind> "<section>: <what happened, what would have helped>" --harness <harness> --context "<context>"`
- Otherwise, only if the person takes part in improving their skills (their standing instructions say so), end your reply with a block headed `Observations for docs-for-people` holding the line `- <YYYY-MM-DD> [<kind>] <section>: <text> (<harness>, <context>)`; if not, add nothing about it, except one line when the skill clearly failed.

### Observations

Every question a real newcomer asks about docs this skill wrote, that no reader round raised, is worth a note (kind `failure`): it shows what the personas missed.
