# Public module: publishing from a private repository

Read in project-foundations SKILL.md Step 1 (the Users question) and when the public module is added or a release is cut. Templates: `templates/public.md`. Commands: `export` and the leak warnings in `check` (keys: `docmap-config.md`).

## When to add it

The project will publish code, and the private repository stays the source of truth: DECISIONS, RESULTS, WORKLOG and STATUS stay private until you publish (scoop risk). The public repository is generated from release tags and is never edited by hand: two repositories kept by hand drift. Skip the module for projects that are private by design. It serves two of the three cases in `references/users.md`, "Which repo users read": **this repo exported later**, where the allowlist takes the user docs as they are, and **an internal lab repo with a separate public repo**, where the allowlist leaves the lab guide out and takes a public README and guide written for outsiders (`rename`, e.g. `docs/public/README.md` to `README.md`, `docs/public/guide/` to `docs/guide/`), so the lab guide keeps its internal references.

## What it does and does not do

- `docmap.py export --to DIR` writes the public tree of one commit (default HEAD, or a tag) into the git repository DIR: the files an allowlist selects, renames, and no private block. It runs a leak check first and writes nothing when anything is found.
- It never commits, tags or pushes: publishing is irreversible, so it prints the git commands and the person runs them.
- It does not scrub prose. When this repo itself is exported, user docs are written public-ready from day one (`references/users.md`, "Which repo users read", case 2): no internal ids, machine paths or people's names. Marking lines private is explicit, never automatic.

## Setup

1. Ask the owner what is public: usually `src/`, `tests/`, `examples/`, `docs/guide/`, `README.md`, `LICENSE`, `CITATION.cff`, `pyproject.toml`. Everything else stays private because the list is an allowlist.
2. Add the table. Prefer `[public]` in `docmap.toml` and keep `docmap.toml` out of `include`. When `pyproject.toml` or `docmap.toml` is exported, the export removes the public table from it (the plan says so) so the allowlist and the private-doc names do not ship; a table written inline or in dotted form cannot be removed and is an error, so write it as a table:

```toml
[tool.docmap.public]
include = ["src/**", "tests/**", "examples/**", "docs/guide/**", "README.md", "LICENSE", "CITATION.cff", "pyproject.toml"]
exclude = ["tests/private_data/**"]      # removed from include
rename = {"docs/public/AGENTS.md" = "AGENTS.md", "docs/public/CONTRIBUTING.md" = "CONTRIBUTING.md"}   # private path = public path
people = []                              # names that must not appear; nothing detects names for you
leak_patterns = []                       # extra regexes the export must not contain
leak_allow = []                          # "<glob>:<regex>" or a plain regex: findings it matches are accepted
target = "../myproject-public"           # default folder for export --to (optional)
```

   Keep a renamed file at a path both trees share its links to (`docs/public/guide/x.md` linking `../../src/a.py` breaks once it moves to `docs/guide/x.md`): `check` accepts a link that resolves from the rename target's folder, or to a rename target, but only same-depth layouts read right in both trees; a renamed root file (`docs/public/README.md` to `README.md`) is the usual exception.

   `*` also matches `/` in globs, as everywhere in docmap; `**/x` also matches a root-level `x`. A renamed source moves: it is exported even when `include` misses it, it is not exported under its old path, and the rename wins over an included file with the target's name. `leak_allow` matches the matched text itself, whole (`fullmatch`): `README.md:D2` allows exactly "D2" in README, and `D\d+` allows every decision id everywhere.md; a plain regex that contains a colon goes in `(?:...)`.
3. Write the two public files from `templates/public.md`: `docs/public/CONTRIBUTING.md` (for people) and `docs/public/AGENTS.md` (short, points agents to CONTRIBUTING.md; no private docs). They live in the private repo and the renames above place them at the public root. An exported folder's README is public text too: no private doc names (`templates/folder-readme.md`).
4. Mark maintainer-only lines of exported text files (for example the README's STATUS link) as a private block, each marker alone on its line:

```markdown
<!-- private:start -->
State: [STATUS](docs/STATUS.md)
<!-- private:end -->
```

   The lines from start to end, inclusive, are dropped from the export. An unclosed or stray marker is an error in `check` and in `export`.
5. Run `python tools/docmap.py check`. With the module configured it runs the leak check over what `include` would export from the working tree and reports each finding as a warning, so leaks show from day one. `export` is the hard gate.
6. The public repository's own files (CI workflow, `.gitignore`) are not kept by an export: it replaces the whole working tree. Put them in the private repo and in `include`/`rename`.

## The leak check

Run on the exported content (after renames and private blocks), text files only. Each finding is `public-path:line: kind: match` (the line is the source file's line):

| Kind | Finds |
| --- | --- |
| `private doc` | the configured path of the status, worklog (and its folder), decisions and every index file, the run index, `AGENTS.local.md` and its example (also behind `./` or `../`), a Markdown link that resolves to one of them; also exporting one of those files. A bare file name (`STATUS.md` in prose) is not a finding |
| `private path` | a path (with a `/`) naming a tracked file the export lacks, other than the private docs above; a mention a `broken link` already covers is not repeated. Export the file, or reword |
| `broken link` | a relative Markdown link whose target is not in the exported tree |
| `internal id` | ids of the families this repo defines: decision ids (when a decisions file exists), RESULTS ids, `id_resolve` prefixes, families defined in documents that are not exported |
| `machine path` | home paths, and the paths named in `AGENTS.local.md` |
| `person` | a name in `people` |
| `leak pattern` | a regex in `leak_patterns` |

Binary files (a NUL byte, or not UTF-8) cannot be checked: the plan lists them for a person to review.

## A release

1. Tag the private commit (`git tag v1.2.0`); the working tree must be clean for the real export.
2. `python tools/docmap.py export --to ../myproject-public --ref v1.2.0 --dry-run`: read the plan (files added, changed, removed), the binary list and any leaks. A leak is fixed at the source, put in a private block, or accepted in `leak_allow`; never by editing the public folder.
   While writing public docs, `export --to DIR --dry-run --worktree` plans the working tree (tracked and untracked, not ignored) instead of a commit, so findings show before a commit or tag; it is refused without `--dry-run` and with `--ref`. In a repository without docmap installed, run the skill's own `scripts/docmap.py` from the repository root.
3. The public folder must already be a git repository (`git init`). Run the same command without `--dry-run`. The plan and the removed count cover only what the public repository keeps (tracked, or untracked and not ignored): an ignored `__pycache__` is neither counted nor deleted.
4. Run the tests in the public folder: the allowlist can leave a test depending on a private file.
5. The person runs the printed commands (`git -C DIR add -A`, `commit -m "Release v1.2.0"`, `tag v1.2.0`, `push`). The agent does not push, and hands the commands over.

## Limits

- The leak check is a guard, not a guarantee: a regex cannot know that a sentence reveals an unpublished result. Review comments, docstrings, notebooks, fixtures and binary files by eye before the first release and when they change a lot.
- The definitions of ids, the machine paths and the configuration are read from the working tree; the exported content is the commit. Check out the release before a dry run with an older `--ref`.
- Contributions to the public repository come back by hand, as patches applied to the private repository.
- Out of scope: approvers per decision area, containers, DOI assets, a docs site.
