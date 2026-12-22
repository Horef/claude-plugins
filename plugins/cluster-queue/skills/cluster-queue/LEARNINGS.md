# Learnings: cluster-queue

Observations from use, written by the agents that used this skill; the strange-loop skill turns them into changes.
One line each: `- O<n> <date> [<kind>] <section>: <what happened, what would have helped> (<harness>, <context>)`.
Kinds: failure, friction, misled, missing, workaround, win, wish. ` ×N` = seen N times; ` → <version>` = resolved there.

## Open
- O1 2026-12-22 [missing] An upgrade of clusterq (0.4.x) adds a required config key (plan_max_age_s for chains), and an older ~/.config/clusterq/config.toml fails only at the first chain submit; the upgrade steps or doctor should list keys the shipped profile has and the config lacks (claude-code, DendroGrad)

## Resolved
