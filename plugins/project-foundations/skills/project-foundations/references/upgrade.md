# Upgrade procedure (core docs exist, map layer missing)

For project-foundations' Upgrade mode, and for a project whose `tools/docmap.py` is older than the skill's (compare `DOCMAP_VERSION`; `references/changes.md` lists what each version does, offers or leaves alone). Step numbers (Step 0-7, Step 4.1) are SKILL.md's.

Templates: `agents.md` (steps 3 and 6b), `status.md` (6b, when a row names it), `agents-local.md` (3a), `folder-readme.md` and `file-headers.md` (step 2); `shims.md` when step 6 updates the Copilot fallback. Do not read the others: the core docs already exist.

1. Step 4.1–4.2: install and configure `tools/docmap.py`; turn the invariants already written in AGENTS.md/ARCHITECTURE (e.g. "core never imports heavy backends") into `forbid` rules, and check they pass. If a rule fails on a designed exception (e.g. an optional training package that exists to import torch), add it to `except` and record a decision; if it fails on a real violation, ask the owner.
2. `update`, then work through `check` errors folder by folder: README purpose paragraphs, module docstrings. Commit per folder.
3. Shrink `AGENTS.md`: move folder-specific rules into the folder READMEs (or a nested AGENTS.md if they must load automatically), bring it to the shape of `templates/agents.md` (what must be known before acting), move the rest to `docs/MAINTENANCE.md` (`templates/maintenance.md`), keep it under 8 KB (`check` warns above).
3a. (In a worktree whose `AGENTS.local.md` is a link, as `worktree_links` makes it, an edit changes the main checkout at once, before the merge: keep the new lines in the report and write them at the merge.) Make it shareable: create `AGENTS.local.example.md` and this machine's `AGENTS.local.md`; for every machine-specific path `check` reports (and every host name, user name or machine limit you find), move the value into `AGENTS.local.md` and refer to its key. Use `portable_allow` for paths that are facts about other code. Leave history (WORKLOG, RESULTS, archive) as it is.
4. Split a very long design document into per-component files if agents keep reading all of it; keep `ARCHITECTURE.md` short.
5. `rotate` the WORKLOG; set up `[tool.docmap.runs]` for research repos and run `runs`.
6. Add `python tools/docmap.py check` to CI; update the Copilot shim's fallback rules.
6a. Doc lifecycle: give every doc in `docs/` a Status line (read it against the code, DECISIONS and RESULTS first: current, proposal, superseded or historical; `docmap.py archive --apply` moves fully historical docs to `docs/archive/`). Mark superseded decisions in their status (`status: superseded by D<n>`; partly: `partly superseded by D<n>: <part>`). Configure `[tool.docmap.facts]` with the values docs keep repeating (defaults, presets, counts) and replace copied values with a reference to `docs/FACTS.md`. Keep `lifecycle_strict = false` until every doc has a Status line, then switch it on.
6b. Coming from an older `tools/docmap.py` (compare `DOCMAP_VERSION`): replace the script: `rm -rf tools/docmap && cp -r <skill>/scripts/docmap tools/docmap && cp <skill>/scripts/docmap.py tools/docmap.py`, without `__pycache__` (git-ignore it). Then walk `references/changes.md` from the project's foundations version to the skill's: apply every **do** row of a module the project has, put every **offer** to the person in one question, and leave **auto** rows to the report. Since 6.7 each version is a table there (the 6.7 rows bring "A process that will run again is a pipeline", warning groups and the foundations record); before 6.7, prose. Record the result in `[tool.docmap.foundations]` (below), run `update`, and `stats` to see what a session now reads.
6c. **Test tiers**, every upgrade: measure the suite (`--durations`); if the default run takes over about a minute, mark the slow tier (`references/testing.md`, section 1) and record before/after times in the WORKLOG entry; an offer instead when the default run is the release gate or is documented to outside contributors (same section).
6d. **To 7.0** (from any 6.x): the change from a log of events to a shared mind. Do it in this order, one commit each, and let `check` lead:
   1. *Purpose and goals.* Ask the owner why the project exists, what it should lead to and what comes first; write their words into BRIEF with the date, derive ranked goals, and show them for correction. Collect what they already said in passing (notes, WORKLOG, plans, this chat) into its place or under `Said by the owner`. Without the owner: `TBD (owner)`, and an `Ask` line.
   2. *Plans.* Give every live line of work a plan header (`templates/other-docs.md`); work whose home was a review, a task page or a STATUS row gets a short plan that links it; work on hold gets `Status: parked (<date>: waits for <what>)`, not a place in `archive_keep`. A research folder's README counts as a plan too: close it when its thread is closed. Retire what is finished, first moving what it still owes; archiving finished plans needs no question, but `archive --apply` also rewrites paths in code comments, so when you may not run the tests use `--no-rewrite-paths` and list the mentions. Check each `State` against RESULTS and DECISIONS as you write it: this is where old contradictions surface.
   3. *STATUS.* Account for every line of the old one before you replace it: work goes to plan headers, questions to `Ask` lines, the rest to its section (`templates/status.md`). Add the markers, run `update`. List in the WORKLOG anything dropped and why.
   4. *AGENTS.md* to the template's shape and under 8 KB; the project's own rules keep their wording and move whole, to `docs/MAINTENANCE.md` or their folder. Prohibitions, limits and "ask first" rules never move: list every one the old file and `AGENTS.local.md` hold and check that each stands under "What you may do". Show the owner what moved. Standing permissions found in notes are entered as "inferred, unconfirmed".
   5. *Beliefs and names* are offers. If taken: at most ten beliefs to begin with, from the results people act on, each checked against its entries and their corrections, with its limits in the heading; fill "Tried, do not repeat" from the RESULTS index, the Tried lines of DECISIONS and closed plans, and "Weaker than they sound" from the entries `get` marks as corrected; names only for what STATUS, plans and beliefs use. A new BELIEFS page is finished only after a claims check on its headings (`references/claims-check.md`), in batches of ten: in one upgrade none of ten new claims held as worded, though each had been "checked against its entry" by the agent that wrote it.
   6. *Cold start* (`references/cold-start.md`), and fix what it finds.
7. Fix what `check` finds in old docs (broken links: fix the link or exempt truly historical folders via `link_exempt`; never delete history to silence a check).
8. WORKLOG entry with the before/after `check` summary; commit; push.

## The foundations record
Each project records its scaffolding in its docmap config (`pyproject.toml` under `[tool.docmap.foundations]`, or `[foundations]` in `docmap.toml`):

```toml
[tool.docmap.foundations]
version = "6.7.0"                                   # the project-foundations release the project was last brought up to
modules = ["core", "code-map", "workstreams", "experiments"]
declined = { fix_as_errors = "2026-12-08: owner, not until the old docs are cleaned" }
```

Bootstrap and Retrofit write it in Step 4. The first upgrade of a project without it infers `version` from `DOCMAP_VERSION` of the old copy and `modules` from the files and keys present (`references/modules.md`), shows both to the person once, and writes the table. Every upgrade then sets `version` to the skill's, adds modules it installed, and adds each declined offer with its date and reason (an offer named by its key or a short slug of its Change cell). `check` compares `version` with the project-foundations installed on the machine and prints one `info:` line when the machine has a newer one.

## When to act and when to ask
Act without asking: **auto** and **do** rows (keeping the project's own wording where it has one), `check`'s "fix now" group, regenerated files. Ask, in one batched question at the end: **offer** rows, `check`'s "for the owner" group, anything that deletes, moves or restructures the person's own material, changes to a public function's signature, and adding or dropping a module. A "review" warning is neither: re-check what it names before you change it, and say what you checked; never re-date a doc or a Works row you did not verify. Questions the person does not answer now go to STATUS's "Waiting for the owner".

## The upgrade report
Tell the person, in this order and in plain words (the people reading it may not know the scaffolding):
1. **Done automatically**: the auto rows, in one line each.
2. **Changed in your files**: the do rows and the files they touched, the before/after `check` summary, and anything kept in the project's own wording.
3. **You could ask for**: each offer with its one-sentence pitch and the exact words to say ("turn on fix_as_errors"); the answers go to the foundations record.
4. **Declined earlier**: one line naming them, without pitching them again.
