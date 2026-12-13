# Learnings: gemini-consult

Observations from use, written by the agents that used this skill; the strange-loop skill turns them into changes.
One line each: `- O<n> <date> [<kind>] <section>: <what happened, what would have helped> (<harness>, <context>)`.
Kinds: failure, friction, misled, missing, workaround, win, wish. ` ×N` = seen N times; ` → <version>` = resolved there.

## Open

## Resolved
- O1 2026-12-08 [failure] evals / backend_web.py: under an imitation of CI (empty HOME) the evals found the real /Applications Google Chrome and opened it (not headless) with fresh profiles, piling 'Keychain Not Found' dialogs on the owner's screen until he cancelled each; evals should never open a visible browser, and should treat a missing keychain as 'no key' rather than a prompt (claude-plugins) → 0.2.1
