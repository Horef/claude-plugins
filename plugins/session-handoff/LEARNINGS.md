# Learnings: session-handoff

Observations from use, written by the agents that used this plugin; the strange-loop skill turns them into changes.
One line each: `- O<n> <date> [<kind>] <section>: <what happened, what would have helped> (<harness>, <context>)`.
Kinds: failure, friction, misled, missing, workaround, win, wish. ` ×N` = seen N times; ` → <version>` = resolved there.

## Open
- O1 2026-12-13 [win] live test: live test 2026-12-13 (PR #189 steps 1-6): /handoff status correct; /handoff submitted the prompt; the switch opened a fresh session with the 13.4k-char brief as its first prompt; previous_session found a detail not in the brief (strange-loop blind verdicts, query 'Pair 1' plus the transcript-file hits); /resume to the old id returned to the old chat unchanged (claude-code, claude-plugins)
- O4 2026-12-13 [win] background wait: Step 7 passed: handoff armed 12:39:06 while a background agent slept 150 s; the owner saw the 'waiting for the session to go idle' toast; the agent finished 12:41:08 and ran one more turn in the old chat (12:41:09); the new session opened 12:41:13, after it. (claude-code, claude-plugins)

## Resolved
- O6 2026-12-28 [missing] opening prompt: A 13k-character brief lost two small requests of the person and called an answered question unanswered; reading the person's own messages of the old chat showed all three. The opening prompt should send the new chat to them first (claude-code, DendroGrad, 2026-12-28) → 0.2.0
- O5 2026-12-18 [missing] switch / opening prompt: the switch does not carry a model-router plan: the old chat's plan (s1-s5) stayed in its session, the brief named its step ids, and the new chat marked steps of a plan it did not have (see model-router's observation of the same day). The brief or the opening prompt should tell the new chat to re-post the unfinished steps (or the router should take the plan over) (claude-code, Neuroscience/simple-complex-v1, 2026-12-17) → 0.1.2
- O3 2026-12-13 [friction] notices: both notices were written (system informational rows: old chat 'this chat moves...', new chat 'a fresh session continuing ...'), yet the owner saw neither: the old one goes as the switch replaces the screen at once, the new one sits above a 13k-char brief, and he missed the toast; what he saw was the model's own closing line. Would help: one short line the person cannot miss in the new chat (e.g. the opening prompt's first line names the old session and /resume), and the tool result asking the model to end with the /resume line (claude-code, claude-plugins) → 0.1.1
- O2 2026-12-13 [friction] approval (ask mode): in 'ask' mode no permission prompt appeared: the account runs Claude Code's auto mode, whose classifier approved mcp__session-handoff__handoff by itself, so 'ask' never reaches the person there. Would help: README says so; owner to decide whether tool.check should force a prompt for its own tool in ask mode (claude-code, claude-plugins) → 0.1.1
