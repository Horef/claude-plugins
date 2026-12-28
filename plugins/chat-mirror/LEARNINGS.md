# Learnings: chat-mirror

Observations from use, written by the agents that used this plugin; the strange-loop skill turns them into changes.
One line each: `- O<n> <date> [<kind>] <section>: <what happened, what would have helped> (<harness>, <context>)`.
Kinds: failure, friction, misled, missing, workaround, win, wish. ` ×N` = seen N times; ` → <version>` = resolved there.

## Open
- O3 2026-12-28 [win] read_chat: First real use: the person's own words of one day (8 messages in 3 chats) showed two requests the hand-off brief had lost and one it wrongly called unanswered; the owner on the recap written from it: 'much much much better' (claude-code, DendroGrad recap, 2026-12-28)

## Resolved
- O2 2026-12-28 [friction] read_chat: read_chat refused the first 8 characters of a session id, the form in which briefs and people name a chat; two calls were lost (claude-code, DendroGrad recap, 2026-12-28) → 0.2.0
- O1 2026-12-28 [wish] /mirror: The recaps along the way go stale and each covers only what is new, so the person has to join them in their head; they notice things in half-sentences of small recaps. Asked for one full, stable recap built from the history, current throughout (claude-code, owner, 2026-12-28) → 0.2.0
