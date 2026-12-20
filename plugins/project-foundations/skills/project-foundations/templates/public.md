Produces the two public files of the public module: `docs/public/CONTRIBUTING.md` (for people) and `docs/public/AGENTS.md` (for agents); read when the module is added (`references/public.md`). Both live in the private repository and `[tool.docmap.public].rename` places them at the public root as `CONTRIBUTING.md` and `AGENTS.md`.

Write for someone who has never seen the project. No private docs, internal ids (D, RESULTS, run ids), cluster paths or people's names: `docmap.py export` fails on them, and the same holds for the README of every exported folder. Replace every `<placeholder>`; delete a section that does not apply.

## Public CONTRIBUTING.md (`docs/public/CONTRIBUTING.md`)

````markdown
# Contributing to <project name>

Thank you for helping. This page covers setup, tests, style and how to propose a change.

## Set up

```bash
<clone command>
<create the environment and install, e.g. python -m venv .venv && .venv/bin/pip install -e ".[dev]">
```

## Run the tests

```bash
<the fast test command>
```

<One sentence on what the tests need: no accounts, no downloads, how long they take; which tests are slow or need a GPU and how to run them.>

## Style

- <Formatter and linter commands, e.g. `ruff check .`>
- <Naming, docstring and typing conventions that a reviewer would otherwise repeat.>
- Every code file starts with a short comment or docstring saying what it is for.

## Propose a change

1. Open an issue that says what you want to change and why, before a large change.
2. Make the change on a branch, with tests, and keep each change small and focused.
3. Open a pull request: what changed, why, and how you checked it (the test output).

## How this repository is maintained

This repository is generated from the maintainers' private repository at each release: do not expect the history of the work here, and do not send changes that edit generated files. We review pull requests here, and accepted changes land in the maintainers' repository and reach this one in the next release, with credit to you.

## Questions

<Where to ask: issues, discussions, an e-mail address that is meant to be public.>
````

## Public AGENTS.md (`docs/public/AGENTS.md`)

Short on purpose: it lets anyone point their coding agent at the repository.

````markdown
# <project name> - agent instructions

<One sentence: what this project is.> Read `CONTRIBUTING.md` first: it covers setup, tests, style and how a change is proposed.

## Commands
- Install: `<command>`
- Tests: `<command>`
- Lint or format: `<command>`

## Rules
- Run the tests before proposing a change, and say what you ran.
- Keep changes small and focused; add or update a test with every change of behaviour.
- This repository is generated from a private one at each release: never edit generated files or add private paths, ids or names.
````
