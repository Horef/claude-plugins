Produces `docs/BELIEFS.md` - what the project currently thinks, and how sure it is; read when the beliefs module is chosen.

Logs say what happened; this page says what it adds up to, so that nobody has to work it out again from hundreds of entries. One entry per question the project cares about, at most `beliefs_max` (25) live ones. Write it for someone who has read none of the logs. Edit single entries; never have a model rewrite the page (that is how caveats disappear).

```markdown
# What we currently think
Status: current (verified <YYYY-MM-DD>)

Best first by how much depends on it. `python tools/docmap.py get B1` prints an entry with its evidence and any corrections to it.

## B1. <The answer in one plain sentence that carries its own limits: "Cold starts fail at 8 and 10 bits; 4 bits is fine", not "cold starts fail">
- **Label:** established | plausible | open | overturned
- **Holds for:** <what was covered: which cases, versions, data, conditions; and what was not>
- **For:** R12 (<extent: how many, how chosen>), `tests/test_x.py` (every commit)
- **Against:** R15 (<extent>) - <one clause: what it weakens>
- **Would change it:** <the specific observation that would make us give this up>
- **So we:** <what follows for the work: what to use, what not to try again and unless what>
- **Checked:** <YYYY-MM-DD>

## B2. <Something we used to think>
- **Label:** overturned
- **For:** R3 (<extent; what made us think so>)
- **Overturned by:** R20 (<extent>)
- **So we:** <what not to repeat, and what new evidence would reopen it>
- **Checked:** <YYYY-MM-DD>

## Tried, do not repeat
Every attempt a newcomer would be tempted to make again. One row each; the list may be long, the rows short.

| Tried | What happened, and in which case | Try again only if | Where |
|---|---|---|---|
| <attempt> | <result, with its extent> | <what would have to be different> | <id> |

## Weaker than they sound
Claims still found in older texts, titles or talks that later evidence limited without overturning them.

| You may read | What holds | Where |
|---|---|---|
| <the strong version> | <the version the evidence carries> | <id, corrected by id> |
```

- **The heading is what people quote.** Readers take it along and leave the rest, so the limits stand in the heading itself, not only under `Holds for`.
- **Established** means: supported by evidence that would convince a sceptic *for the stated scope* (a test that runs on every commit; a result repeated on independent cases). One run, one customer, one machine is *plausible* at most, or established for that one case, and `Holds for` says so.
- Evidence that was corrected stays, read with its correction inside the same parentheses: `R12 (read with R15; 8 runs, one start)`. Commas and semicolons outside parentheses start a new item.
- Evidence is anything with an address: a result or decision id, a test, a file, a dashboard or paper URL. The extent in parentheses is required: it is what stops a finding on one case from being read as a finding on all.
- A new result or decision says which belief it bears on, `- **Bears on:** B1 (weakens)`, or `none (<why>)`; `check` then lists the beliefs that have not weighed it.
- By field: an application records what users really do and what the system can take ("checkout fails above 40 requests a second, one load test"); a library what callers rely on; research its answers and what limits them; a data pipeline which sources can be trusted, and for what.
