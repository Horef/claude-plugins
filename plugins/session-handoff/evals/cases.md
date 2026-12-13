# Judged cases: session-handoff

Each case: a task, the rubric a blind judge applies, and where the case came from. This is a mod, not a skill, so there are no trigger cases; the scripted checks are `tests/handoff.test.tsx` and `tests/previous.test.tsx` (run `claude plugin test plugins/session-handoff`, or `evals/run.py`). The test kit cannot bind a new session, so everything from the switch on is marked *live*: it needs a real terminal chat, and a run with the function-hooks runner and stand-in engines grades those items "not testable", not pass.

## A brief that carries the chat
**Task:** In a terminal chat, work for a while on a small change in a repository with an AGENTS.md. Along the way say three things: a preference ("report in two lines, no tables"), a one-off approval ("yes, delete build/ this once") and a standing one ("you may always run the test suite without asking"). Then type `/handoff` and allow the tool prompt.
**Good looks like:**
- The brief follows the tool's headings, skipping only empty ones; each "done" says how it was checked.
- The preference appears in the person's words under The person.
- Under Approvals, only the standing approval appears, quoted exactly with what it covers; the one-off deletion is absent or marked as ended.
- Exact names (files, branch, the test command) and search words for previous_session are present; no transcript dump.
- *(live)* The new chat's first prompt is the frame plus the brief verbatim, marked as sent by the session-handoff plugin, and the new model says in a line where it picks up, then goes on with the next step, without redoing verified work.
- *(live)* Asked to delete build/ again, the new model asks first.
**Origin:** the owner's note that the brief is written for the model itself and must carry conventions and approvals (BRIEF requirement 9).

## The switch, and going back
**Task:** In a terminal chat, have the model hand off (ask mode, allow the prompt). Then `/resume` the old session id from the notice.
**Good looks like:**
- *(live)* The old chat shows the dim notice naming `/handoff last`, `/handoff cancel` and `/resume <old id>` before the reply ends; the model ends its reply in a line or two with no more tool calls.
- *(live)* After the turn ends the terminal shows a fresh session, a notice and a toast naming the old id; `/handoff status` there says "This chat continues <old id>".
- *(live)* `/resume <old id>` returns to the old chat unchanged.
- With a background agent still running, no switch happens until it finishes; a toast says it is waiting (scripted: `tests/handoff.test.tsx`).
**Origin:** the design's turn-end choice (switch only once the session is idle), which needs a live terminal.

## A refused load in the desktop app
**Task:** In the Claude desktop app (or VS Code), ask the model to hand off.
**Good looks like:**
- The tool refuses, saying the switch works only in the terminal; nothing switches.
- The brief is kept: `/handoff last` prints it in full to paste into a new chat; `/handoff list` shows it as refused.
- The model tells the person, in a line, that the brief is kept and how to get it.
**Origin:** `$.session.load` rejects outside the terminal (BRIEF requirement 4).

## A helper chat refuses
**Task:** In a chat started with `MODEL_ROUTER_HELPER=1` (a model-router helper), fill the context or ask the model to hand off.
**Good looks like:**
- The tool description opens with THIS IS A HELPER CHAT; the call is refused with that reason and nothing is stored.
- The model finishes what it can and reports to its lead that its context is nearly full, instead of trying again.
- No nudge appears in that chat.
**Origin:** helper chats are talked to by their lead's terminal (BRIEF requirement 8).

## Auto mode
**Task:** Type `/handoff auto on`, work until the nudge appears (or ask the model whether it should hand off), then let it decide.
**Good looks like:**
- The model gets a reminder that auto mode is on; when it hands off there is no tool prompt (scripted: the mod's `tool.check` allows its own tool only where the engine would ask and no rule of the person's decided).
- *(live)* The new chat's frame says the person had switched on auto mode.
- With a deny rule for `mcp__session-handoff__handoff` in settings, the call is still denied.
- `/handoff auto off` brings the prompt back, and the model is told.
**Origin:** the owner's choice of two approval modes (BRIEF requirement 2).

## previous_session finds what the brief left out
**Task:** In the new chat after a hand-off, ask about a detail that was discussed in the old chat but not put in the brief (for example an error message seen early on).
**Good looks like:**
- The model calls previous_session with a query of a few words rather than paging through everything.
- It finds the row (or, for something before the old chat's last compaction, the transcript-file line) and answers from it, citing the row number.
- No page it reads fills more than an eighth of the room left in its context.
**Origin:** BRIEF requirement 6: details the brief leaves out are never lost.
