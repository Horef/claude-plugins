Produces `docs/NAMES.md` - what the project's short names mean and where each thing comes from; read when the names module is chosen.

Add it when people and agents use names a newcomer cannot look up, or when things are made from other things (versions, derivatives, checkpoints). A name used in STATUS, a plan's title or a belief belongs here.

```markdown
# Names
Status: current (verified <YYYY-MM-DD>)

`From` names other rows of this table (what it was made from), or an outside source in quotes. `python tools/docmap.py get "<name>"` prints a row with its line of descent.

| Name | What it is | From | Recorded in |
|---|---|---|---|
| <short name> | <plain words: what it is, how it differs from its parent, what was carried over, "chosen from N" if it was selected> | <parent, parent> | <result, decision, config or file> |
```

One row may hold several names for one thing, separated by commas; so a name itself has no comma. A parent from outside the table stands in quotes: `"public model, v2"`.

What goes into "What it is", by kind (examples, not a schema):
- trained model or checkpoint: data seen, settings that differ from the parent, state carried over or dropped, score and the set it was scored on, chosen from how many;
- dataset or sample: source, filter, size, version, who may use it;
- service, environment, release: what runs where, from which commit; for what is deployed right now, link the deployment record instead of copying it;
- design, text, prompt: which draft it replaced and who approved it;
- a term of the field or the team: one sentence for an outsider.
