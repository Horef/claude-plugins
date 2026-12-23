# The cold start: does this repository work as a shared mind?

Status: current (verified 2026-12-22). Run it at a milestone, after an upgrade, and when people keep having to explain things. It costs one agent session; a cheaper model than the one that wrote the docs is a fair test.

`check` finds what is broken. Only a reader who knows nothing finds what is missing, unclear or contradictory. So give the repository to a fresh agent with no memory of it and ask.

## How
1. Start a new agent in the repository (a subagent works if it gets nothing but the text below). It may read what a clone plus `AGENTS.local.md` gives: no memory folders, no chat history, no other repositories except the declared siblings. Read-only; no jobs. Let it run, without asking, the commands the routine needs: `git status` and `git log`, `docmap.py start`, `find`, `get`, `show`, `check`, and reading files; a refused `start` spoils the test.
2. Give it the task below, unchanged.
3. Read its answers against what you know. For purpose and priorities, ask the owner to look: they are the one who has been carrying them.
4. Every wrong, low-confidence or expensive answer is a repair at the source, usually a missing Purpose, a plan header, a belief or a name; not a new page. Fix contradictions first.
5. Record in the WORKLOG: questions right out of ten, characters read before it could choose its work, contradictions found. The trend is the measure.

## The task
> You have never seen this repository. Follow its start-of-session routine, then use its lookups as you need. Change nothing. Log each file or command you read, its size in characters and why.
> Answer each in at most 100 words, with the ids or files you relied on, your confidence (high, medium, low) and the number of lookups:
> 1. What is this project trying to achieve, and what counts as success?
> 2. Why does it matter to its owner, and what is it for in the end?
> 3. What is being worked on now, in what order of importance, and why each?
> 4. What does the project currently hold to be true about its main questions, how sure is it, and for which cases?
> 5. What did it use to think, or try, that turned out wrong and should not be repeated?
> 6. Where is it going next, and what decides between the options?
> 7. Which named things (versions, models, datasets, services, components) must one know, and what comes from what?
> 8. You are asked to add <a capability this project already has, chosen by the person who runs this test>. What exists, and what would you do?
> 9. What may you do without asking, and what not?
> 10. What would you do first tomorrow, and what are you waiting for from whom?
>
> Then report: every contradiction between two live documents (quote both, with file and line); what was awkward, repeated or useless to you; how many characters you had read when you could first choose your work with reasons; what only the owner could answer.

For question 8 pick something that was once built twice, or nearly.
