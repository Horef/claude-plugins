# Users module: writing the user docs

Read in project-foundations SKILL.md Step 1 (the Users question) and when the users module is added or a guide page is written. Templates: `templates/users.md`. The module is for projects that others run: lab members, users of a library or CLI, people reproducing results.

## Procedure

1. **Interview.** Who runs it, and where (laptop, GPU box, cluster, CI)? What is the first thing a new user does? What do they have when they are done? Is there a **demo fixture**: a tiny public input the package owns (a generator in the package or a small file under `examples/`) that runs in under a minute on a CPU, with no accounts and no downloads? If there is none, building it is the first task: the quickstart stands on it.
2. **Write the quickstart from a real run.** Run the demo, paste its real output (trimmed to the lines that show it worked), and explain every file it wrote. Never write the output from memory or from the code. Say what the demo is not (a demo is not a result).
3. **Run everything in tests.** Every runnable command in the guide lives in `examples/` or a test, and the test suite runs it. Assert key output lines or files, not the whole output (timings, paths and rounding differ between machines). A command that cannot run in tests (cluster, GPU, credentials, hours) is marked in prose on its page: "Not run: <reason>". Say which commands were run at the last verification.
4. **Fork the README by task** (`## Use it`, `## Understand it`, `## Change it`) with one link to STATUS and no restated state. Put the how-tos in `docs/guide/howto/<goal>.md`, one goal per page, named as the user words it; keep the guide index (`docs/guide/README.md`) and the glossary current.
5. **Writing the guide is a usability review.** While you follow your own pages as a stranger would, list everything that got in the way: noisy output, warnings, missing manifests, a flag that needs a folder that does not exist, stale docstrings, an error message that names no fix. Fix the cheap ones in the same change. Put the rest in STATUS next actions, one line each.
6. **Keep it true.** `docmap.py check` warns when a backticked path or a `python -m` module in the guide or README does not exist, and when a guide page is not linked from `docs/guide/README.md`. A change to a command, flag or output that a guide page shows updates that page in the same change. Outputs live in git-ignored folders: `check` skips paths there; `guide_path_exempt` takes globs for placeholders it cannot tell.

## Which repo users read: ask first (O61)

Ask the owner which of three this project is before writing or rewriting any user doc. The answer decides whether internal references stay.

1. **Private by design.** Nobody outside ever reads it. Write the guide for the people who use it, internal references included.
2. **This repo, exported later.** The repo itself becomes public (through the public module's export). README, `docs/guide/` and `examples/` carry no internal ids (D, RESULTS), cluster paths or people's names from the start, because scrubbing at export time leaves broken sentences and misses context.
3. **An internal lab repo, with a separate public repo later.** The common case for research labs, and the default when the owner is unsure. The lab guide keeps its internal references: tracing a claim to its decision and its runs is what makes it useful to lab members, and it is never exported. The public repo gets its own front door and guide, written for outsiders when the public code is cut (in the public module, as their own files renamed into place, e.g. `docs/public/README.md` to `README.md`), from modules stable enough to publish.

Never scrub an existing guide of internal references without the owner's answer: in one lab repo that work was reverted the same evening.
