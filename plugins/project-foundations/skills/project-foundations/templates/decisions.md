Produces `docs/DECISIONS.md` - append-only, stable IDs; read when it is first written or when decisions are backfilled.

```markdown
# Decision log
Every choice between alternatives, and every gap the code or sources leave that we filled ourselves. IDs are permanent. To change a decision, add a new entry and set the old one's status to "superseded by" the new ID; do not rewrite it. If the new entry replaces only part of it, keep the status accepted and add "partly superseded by D<n>: <which part>" (`check` reads that as partial and warns about no citations of it).

## D1. <Decision title> (<YYYY-MM-DD>; status: accepted | provisional - confirm with owner | superseded by D7)
- **Decided by:** <who made the call, by name or role: "Dana (PM)", "Sergiy (owner)", "agent, provisional"; never "the user", which names nobody once two people work here>
- **Context:** <the problem and constraints>
- **Decision:** <what we do>
- **Alternatives:** <option> - <why not>
- **Tried:** <attempt> - <what happened> (<date or run id>) (optional: attempts that failed, so nobody retries them without new evidence)
- **Depends on:** <model, platform, library or data version it holds for> (optional; `docmap.py depends` lists these after a switch)
- **Answers:** <question id, e.g. BILL-Q1> (optional: closes that question in STATUS once the decision is accepted)
- **Bears on:** <belief id> (<supports | weakens | overturns>) (optional; beliefs module)
- **Consequences:** <what this makes easy/hard; when to revisit>
- **Evidence / source:** <link, paper, benchmark, commit; research: established/plausible/unresolved>
```

Three lines the script reads: `Answers:` closes a question (a provisional decision does not: it is listed as waiting for its person); `Corrects: D4 (<what changed>)` marks the older entry wherever it is read; `Accepts variants of: <path>` allows more than two versions of one thing to stay (AGENTS.md, "general at the second case").

`docmap.py update` inserts and refreshes an ID index after the intro paragraph; `check` warns when a doc cites a D-id that doesn't exist. Headings must match `## D<n>. <title>`. Where git log shows more than one person, `check` warns about entries without a Decided by line (`decided_by`, `decided_by_since` in the config): who decided is the conversation's speaker or the commit's author, not whoever reads the entry later. For many large independent decisions in a team service, one file per decision (`docs/decisions/NNNN-title.md`, MADR) also works; then set `indexes` in the config accordingly.
