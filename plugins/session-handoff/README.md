# session-handoff

Lets the model move a chat into a fresh session by itself near the end of its context: it writes a detailed brief for its successor and calls the handoff tool (you approve it in the usual tool prompt, or let it decide with /handoff auto on); when the turn ends the mod opens a new session, submits the brief as its first prompt, and gives the new session a previous_session tool to search the old transcript. Terminal only.

```
/plugin install session-handoff --marketplace Horef/claude-plugins
```

A mod (a hooks module, `hooks/register.ts`), not a skill: it needs a Claude Code build that loads mods. Guide page: `site/session-handoff.html`.

## Why

When a chat's context fills up, Claude Code compacts it: a summary replaces the conversation, and details go with it. The usual cure is to ask for a hand-off message, open a new chat and paste it in. This mod does that for you, and the brief is written by the model for itself, so it can be far more complete than a message written for a person: what you prefer, what was approved and in which words, what failed, where the details are.

## What you will see

1. **The call.** Near the end of its context (or when you type `/handoff`), the model writes a brief and calls the `handoff` tool. In the default mode you get the usual tool prompt: allowing it is your OK to switch. In auto mode there is no prompt.
2. **In the old chat**, a dim notice: *"this chat moves to a fresh session when this reply ends. The brief is below (verbose view, ctrl+o) and in /handoff last; /handoff cancel stops it; /resume <old id> comes back here."* The model finishes its reply in a line or two.
3. **The switch.** When the turn has ended and the session is idle (no background agent still running), the mod opens a new session in the same terminal, as `/clear` would. If a background agent is still working, a toast says it is waiting.
4. **In the new chat**: a notice naming the old session and how to go back, a toast with the same, and the first prompt, labelled as sent by the session-handoff plugin: a short frame (old session id, folder, model, time, how the hand-off was approved), the brief verbatim, and a line about `previous_session`. The model's first reply opens with a line saying it is a fresh session handed off from the old one, with the `/resume` command, then it reads what you yourself wrote in the old chat (through [chat-mirror](../chat-mirror) where that is installed), because a brief can lose a small request, and starts working.
5. **Going back**: the old chat is a saved session like any other; `/resume <old id>` returns to it, untouched.

If the switch cannot happen (a dialog is open, the turn was interrupted, you are not in the terminal), nothing is lost: the brief is kept, a notice and a toast say why, and `/handoff resume` tries again; `/handoff last` prints it so you can paste it by hand.

## Commands

| Command | What it does |
|---|---|
| `/handoff` | Asks the model to write its brief and call the tool now. |
| `/handoff status` | Approval mode, nudge setting, any hand-off pending here, and which chat this one continues. |
| `/handoff last [n]` | The brief of this chat (or the n-th newest of `/handoff list`), in full. |
| `/handoff list` | The briefs kept, newest first, with their state. |
| `/handoff resume` | Switches with a brief that was held or refused, or sends it in the new chat if it did not arrive. |
| `/handoff cancel` | Drops the brief pending in this chat; nothing switches. |
| `/handoff auto on\|off` | Auto mode: the model hands off without the tool prompt (on), or asks each time (off, the default). Remembered across chats. |
| `/handoff nudge <1-99>\|auto\|off` | One reminder to the model per chat that a hand-off is available: at that context percentage, shortly before auto-compaction (`auto`, the default), or never. |

## Approval: ask or auto

- **ask** (default): the call goes through Claude Code's normal permission check. Allowing it in the prompt is the OK; a permission rule of your own (`mcp__session-handoff__handoff` in allow or deny) is respected as always. Under Claude Code's own auto mode there is no prompt either: its classifier decides on the call, as it does for any tool.
- **auto**: the mod's `tool.check` hook allows its own tool where the engine would otherwise ask. It never overrides one of your rules (a deny rule still denies), never applies to a subagent's call, and in plan mode or other modes that only tighten, the engine's verdict stands.

The tool description tells the model which mode was on when the chat started, and a reminder tells it when you switch modes mid-chat, so it knows whether it may hand off unasked.

## The brief

The model reads only the first 4096 characters of a tool description, so the tool lists compact headings; this is the full guidance behind them. The brief is for the model itself, a fresh copy with no memory of the chat, so it asks for much more than a message to a person would:

1. **Goal**: what you want, and the decision or outcome it serves.
2. **State**: what is done and *how each piece was verified*; what is in progress; the next steps, in order.
3. **Decisions**: what was decided, why, and who decided (you, the model, a project rule).
4. **The person**: your preferences, working style and standing instructions learned in this chat (tone, what not to do, how you like reports), in your own words where the wording matters.
5. **Approvals**: only those you made standing, quoted exactly, with what they cover. Every other approval ends with the old chat, and the successor asks again.
6. **Project rules** that mattered (AGENTS.md, CLAUDE.md, docs) and where they live.
7. **Failed attempts**: what was tried, why it failed, what not to try again.
8. **Open questions**, and what is waiting on whom.
9. **Exact names**: files and paths, branches, commits, PRs, commands that worked, job and helper ids, background tasks still running and how they report back.
10. **Gotchas**: traps in the code, the tools or the environment.
11. **Search words**: terms the successor can give `previous_session` to find what the brief leaves out.

As long as the content needs (a structured brief of a few thousand words is fine), never padded, never a transcript dump. Facts, not impressions: how each "done" was checked, guesses marked as guesses. The new session is told to treat the brief as its own notes: check what matters before acting, and ask you where it is unclear.

## previous_session

The new session gets a `previous_session` tool that reads the old chat (or any saved session of this project, by `id`): rows since its last compaction, numbered, tool calls shortened. `query` finds rows containing all its words and also lists matching lines of the transcript file, which reach back before compaction; `last`, `from` and `before` page; `row` shows one row whole. A page takes at most an eighth of the room left in the context, and never more than 100,000 characters, so reading the old chat cannot itself fill the new one; each page says how to get the next.

## What is kept

The briefs live in the mod's store (`/handoff list`), newest kept, within a quarter of the store's 4 MiB per-plugin limit (1 MiB), so a few long briefs fit and the rest of the store stays free. A single brief over that share is refused with a request to shorten it.

## Limits

- **Terminal only.** Claude Code switches sessions only in the terminal. In the desktop app, VS Code or the SDK the tool keeps the brief and says so; `/handoff last` prints it to paste into a new chat.
- **A model-router plan belongs to its session.** model-router carries an unfinished plan into the new session where it can; the new chat is also told to check that its plan holds a step before marking it, and to post the remaining steps again if not (the brief names their ids).
- **Helper chats never hand off.** A chat started for a lead (`MODEL_ROUTER_HELPER` set, as model-router's helpers are) is refused, and told to report to its lead instead; such chats are never nudged.
- **Team and Enterprise accounts**: the built-in sec-default plugin may withhold mod tools and skip mod hooks, in which case the model never sees the tool.
- **Cold cache**: the new session starts with an empty prompt cache, so its first turn costs more than a compacted chat's would.
- **The old chat stays** available through `/resume`; the mod deletes nothing.
- An interrupted turn holds the hand-off instead of switching; `/handoff resume` or `/handoff cancel` decides.

## Tests

`claude plugin test plugins/session-handoff` (also run by `python plugins/strange-loop/skills/strange-loop/scripts/loop.py eval session-handoff`). The test kit cannot bind a new session, so the tests cover everything up to the switch (the load asked for at the right moment, a refused load) and the switch itself is a live check in `evals/cases.md`.
