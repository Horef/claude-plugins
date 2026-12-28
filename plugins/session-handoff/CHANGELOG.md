# Changelog: session-handoff

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 0.2.0 (2026-12-28)
- the new chat reads the person's own words in the old chat before it goes on; where they and the brief differ, their words count (O6)

## 0.1.2 (2026-12-18)
- the new chat checks that a model-router plan came along before marking its steps; the brief names the plan's open steps (O5)

## 0.1.1 (2026-12-13)
- Command output no longer repeats the mod name Claude Code already shows; the new chat's first reply opens with a line naming the old session and /resume; README and guide page say Claude Code's auto mode decides 'ask' calls itself (O2, O3)

## 0.1.0 (2026-12-13)
- Created with `loop.py new`: the `handoff` tool (a brief under eleven headings, stored and shown in the old chat), the switch to a fresh session once the turn has ended and the session is idle, a refused or interrupted switch kept for `/handoff resume`, ask and auto approval modes, `previous_session` (search and page the old chat within the room left), a once-per-chat nudge before auto-compaction, `/handoff` and its subcommands; helper chats and subagents never hand off. Engine tests in `tests/`; the switch itself is judged live (`evals/cases.md`).
