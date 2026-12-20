Produces the user docs of the users module: the front-door `README.md`, `docs/guide/README.md`, `docs/guide/quickstart.md`, `docs/guide/howto/<goal>.md` and `docs/guide/glossary.md`; read when the module is chosen in Step 2 or a guide page is written.

Write for someone who has never seen the project. Internal ids (D, RESULTS, run ids), cluster paths and people's names: keep them in an internal lab guide, where they let readers trace a claim to its runs; leave them out only when this repo itself will be exported (`references/users.md`, "Which repo users read"). Every page carries a Status line (the README may use `<!-- Status: current (verified YYYY-MM-DD) -->` instead). Every backticked repo path and `python -m` module must exist: `docmap.py check` warns when it does not.

## Front-door README (`README.md`)

Short, for a human who decides in a minute whether this is for them: it fits one screen, the first line is under 120 characters, and the manual is a link, not a section. Detail belongs in `docs/guide/` (or one `docs/guide.md` with `guide_dir = "docs/guide.md"`).

````markdown
# <Project name>
Status: current (verified YYYY-MM-DD)

<One line, under 120 characters: what it does.> <One more line: for whom, and what it does not do.> Where the project stands: [`docs/STATUS.md`](docs/STATUS.md).

## Prerequisites

<Interpreter version, extras, hardware: one or two lines.>

## First three commands

```bash
<install command>
<the one demo command, no external files, about <time>>
<the command that shows the result>
```

## Next

- <Need 1, as the user words it>: [guide](docs/guide/howto/<goal-1>.md)
- <Need 2>: [guide](docs/guide/howto/<goal-2>.md)
- <Need 3>: [guide](docs/guide/howto/<goal-3>.md)
- Everything else: [user guide](docs/guide/README.md), [glossary](docs/guide/glossary.md).
- Changing the code (agents and human contributors alike): [`AGENTS.md`](AGENTS.md).

## Licence

<Licence and copyright line.>
````

Do not restate what works, what is ported or what is next: that is STATUS, and the one link stays the only place the README mentions it. A README that is already a long manual moves to `docs/guide.md` or `docs/guide/` only with the owner's OK (`references/users.md`, step 4).

## Guide index (`docs/guide/README.md`)

````markdown
# <Project name> user guide
Status: current (verified YYYY-MM-DD)

Start with the [quickstart](quickstart.md). Terms are in the [glossary](glossary.md).

| Goal | Page |
|---|---|
| <goal 1> | [<goal-1>](howto/<goal-1>.md) |
| <goal 2> | [<goal-2>](howto/<goal-2>.md) |
````

Every page under `docs/guide/` must be linked from this index (`check` warns about one that is not).

## Quickstart (`docs/guide/quickstart.md`)

````markdown
# Quickstart: <what the user gets done>
Status: current (verified YYYY-MM-DD)

Goal: <run the real thing end to end in about <time> on <the smallest machine>, see every file it writes, and read the result.> No <heavy dependency, accounts, data downloads> needed.

**This is a demo, not a <real result>.** <What is made up or shortened, and what the demo still shows.>

## 1. Install

```bash
<install command>
```

<What comes with it; what is optional. Say which commands in this page were not run when it was verified.>

## 2. Run

```bash
<the one command, with the demo fixture and a new output folder>
```

<Its options in one line. What it does, in three or four numbered steps.>

What it prints (<time on a named machine>; timings differ on yours):

```
<the real output of a real run, trimmed: keep the lines that show it worked>
```

## 3. The files

In `<output folder>/`:

| File | What it is |
|---|---|
| `<file>` | <what is in it, who reads it> |

## 4. Look at the result

```bash
<the command that summarises the output>
```

<How to read the summary: the lines that matter.>

## How to tell it worked

- <The exact line or file that proves success, and the value to expect.>
- <What a wrong-but-quiet result looks like.>

## When it goes wrong

- `<exact error text>`: <cause and fix>.
- <Much slower than expected: what to check.>

The example is tested: `<tests/test_examples.py>` runs it (<tier and command>).
````

## How-to page (`docs/guide/howto/<goal>.md`)

````markdown
# <Goal, as a verb phrase>
Status: current (verified YYYY-MM-DD)

Goal: <one sentence: what the reader has when they finish.>

## Prerequisites

- <Installed, accounts, access, data, and the pages to read first.>

## Commands

```bash
<the exact commands, in order, with placeholders in angle brackets>
```

## Expected output

```
<a short real excerpt>
```

<What each part of the output means.>

## How to tell it worked

- <The check, with the value to expect.>

## When it goes wrong

- `<exact symptom>`: <cause and fix>.

## Last verification

Run when this page was last verified (YYYY-MM-DD, commit `<short sha>`): <commands that were run>.
Not run (<cluster only, needs a GPU, needs credentials, too slow>): <commands that were not run>.
````

Every command is either run by the tests (it lives in `examples/` or a test) or listed under "Not run" with the reason. A command that was never run is a claim, not documentation.

## Glossary (`docs/guide/glossary.md`)

````markdown
# Glossary
Status: current (verified YYYY-MM-DD)

Terms in the order a new user meets them. Each says what it is in one or two lines and where it lives (a file, and in an internal guide the decision or result behind it).

| Term | Meaning | Where |
|---|---|---|
| <term> | <one or two lines, in words the reader already knows> | `<path/to/file.py>` |
````
