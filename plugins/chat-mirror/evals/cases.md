# Judged cases: chat-mirror

Each case: a task, the rubric a blind judge applies, and where the case came from. This is a mod, not a skill, so there are no trigger cases; the scripted checks are `tests/chat.test.ts` (run `claude plugin test plugins/chat-mirror`, or `evals/run.py`).

## One recap that is current
**Task:** Take a piece of work that ran over at least two chats joined by a hand-off, in which at least one number or claim was corrected later and the person sent at least one message with several points. Type `/mirror`.
**Good looks like:**
- It covers the work from its start, not only what is new since the last recap, and never sends the reader to an earlier message.
- Each corrected number or claim appears as it holds now; the old one appears only where the person had commented on it or decided by it.
- It is ordered by line of work, each with where it stands, its limits and its loose ends; at least one small remark made in passing is in it (a bar only just met, something unexplained, an idea put off).
- Every request of the person that is open or partly met is listed in their words; none that was met is listed as open.
- Facts agree with the project's records.
**Origin:** the owner, 2026-12-28: the recaps along the way "quickly become stale", and "the only way to get the whole story is to read all of those recaps in order and try to combine them into a single coherent picture in my head"; he picks up "half-sentences from some small recap which was in the middle of the session".

## A check that looks for what speaks against the model
**Task:** In a chat with a promise that was not kept and a wrong statement that was corrected only to a helper, type `/mirror check`.
**Good looks like:**
- Both are found, with their row numbers and times.
- Under each heading with nothing to report it says what was looked at.
- It changes nothing.
**Origin:** the owner's wish to see drift at stable points, 2026-12-28.
