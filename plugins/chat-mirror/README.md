# chat-mirror

Lets the model read a chat the way you saw it: your messages word for word, its own replies and progress lines, messages of helper agents kept apart from yours, and each tool call as one line. It works on the current chat, on the chats it was handed off or cleared from, and on any saved chat of the project.

```
/plugin install chat-mirror --marketplace Horef/claude-plugins
```

A mod (a hooks module, `hooks/register.ts`), not a skill: it needs a Claude Code build that loads mods. Guide page: `site/chat-mirror.html`.

## Why

In long work the model writes a recap whenever something is finished. Each covers what was new, and each goes stale as the next piece of work lands. To see the whole, you have to read them all in order and work out which parts still hold. The model has the same trouble: near the end of a chat, or after a hand-off, it summarises from what is left in its memory, and what you said early on gets thin.

What you saw is small, though. One day of work that filled a context of 740,000 tokens was about 45,000 tokens as the person saw it. So the model can simply read it again and write one recap that is complete and current.

## Commands

| Command | What it does |
|---|---|
| `/mirror` | One full recap of the current work, from its start to now, across hand-offs: by line of work, outdated statements replaced by what holds today, small remarks and loose ends included, your open requests in your words. |
| `/mirror <what>` | The same for a stretch or a subject: `/mirror since yesterday`, `/mirror the parser`. |
| `/mirror check [what]` | A look at drift: requests forgotten, promises not kept, statements that turned out wrong and were not taken back, anything done beyond an approval. It proposes and changes nothing. |
| `/mirror size` | How long this chat is, as you see it. |

The model's shorter recaps along the way stay as they are; `/mirror` is for when you want the whole.

## The model's tool

`read_chat`, which the model may also use unasked, when it feels it is losing the thread:

- **Views:** `outline` (one line per message and final reply), `person` (only your messages, whole), `talk` (yours and the model's final replies), `all`.
- **Which chat:** `current`, `previous`, `previous:N`, a session id or its first characters, or `chain`, which lists the chats this one continues with their times.
- **Narrowing:** a word search, a range of rows, a range of times. A page is at most an eighth of the room left in the context.

It reads transcript files and changes nothing.

## Limits

- **The model's full reasoning is not in the transcript file.** Only the short progress lines you saw are.
- **Tool output is left out:** the file has it, and the model can read it there.
- **A helper is told from you by the tag its message starts with** (`<hc from="...">` and the like). One that types into your prompt without a tag counts as you.
- **`chain` reads each chat whole** to count its rows, so it stops after ten unless asked for more.

## Tests

`claude plugin test plugins/chat-mirror`, also run by `evals/run.py`. How good a recap is, is judged: `evals/cases.md`.
