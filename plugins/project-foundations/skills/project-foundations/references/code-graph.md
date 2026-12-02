# docmap code graph: `calls`, `deps`, `map`, `field`, `tests-for`, `why`, `pack`

On-demand views of a repository's Python code (`why` also reads git history), built from the standard library's `ast` in one pass per run and never written to disk, so they cannot go stale. Other languages are not read: the commands say so instead of guessing.

## `calls NAME [--depth N]`
What a function, method or class calls inside the repository, and who calls it, with `file:line` and the calling function. NAME is `func`, `Class.method`, `module.func` or `path/to/file.py:Class.method`; more than five matches print the list to choose from. `--depth N` follows callees of callees and callers of callers (default 1). For a class, the calls of all its methods are included.

A call is **resolved** when its target follows from the code without running it:
- names defined or imported in the module, including `import pkg.mod as m; m.f()` and re-exports (`from pkg import f` where `pkg/__init__.py` imports `f` from a submodule);
- `self.m()` / `cls.m()` inside a class, looked up in the class and its base classes in the repository;
- `x = SomeClass(...)` followed by `x.m()` in the same function;
- `self.x.m()` where the class's `__init__` sets `self.x = SomeClass(...)` (also `self.x: T = SomeClass(...)`); base classes in the repository are searched too. Attributes set anywhere else, or from a parameter (`self.x = x`), stay by name only.

Everything else is kept apart and labelled:
- **by name only**: calls such as `obj.step()` whose receiver is unknown, with the repository definitions of that name it *could* be. The callers section lists such calls of the name elsewhere, too.
- **not guessed**: `.get()`, `.items()` and other dict/list/str method names; they are too common to list as candidates.
- **outside the repo**: calls into the standard library and installed packages, by their imported name (`json.dumps`, `numpy.zeros`).
- **(reference, not a call)**: the function is passed or stored (`COMMANDS = {"x": cmd_x}`, callbacks) rather than called there.

Not handled: dynamic dispatch (`getattr`, registries, decorators that replace a function), attributes not built by `Class(...)` in `__init__` (`self.engine = engine`), return-type inference, `super()`, star imports, and closures reading an enclosing function's variables. When the graph says nothing, `where NAME` still lists every textual reference.

## `deps [PATH] [--mermaid]`
For the modules under PATH (a folder or file; default the whole repository): which in-scope modules each one imports, imports from the rest of the repository (`| outside:`), and who imports the folder from outside. `~` marks imports made inside a function (lazy). Import cycles are flagged twice over: cycles of top-level imports (these break at import time) and cycles that only close through function-level imports. `--mermaid` prints a `graph LR` block for a doc, lazy imports dashed and members of top-level cycles outlined in red.

## `map [PATH] [--budget TOKENS]`
A ranked map of the repository (or PATH) that fits a token budget (default 2000; about 4 characters per token). Each symbol is ranked by the number of distinct files that reference it, then by the number of references, then by how many modules import its module. The largest number of top-ranked symbols that fits the budget is shown, grouped by file (files with the highest-ranked symbols first), each with its line, signature and `[N files]`. The last line says how many symbols were left out.

The ranking follows Aider's repo map (definitions and references ranked to fit a token budget), with plain reference counts instead of PageRank so that each number can be checked with `calls`.

## `field NAME [PATH] [--writes|--reads] [--limit N]` (alias `key`)
Where an attribute or dict key is written and read: the data flow `calls` cannot show in research code that passes config dicts and records around. NAME is a name (`valid`) or a dotted path (`training.lr`: matches `cfg["training"]["lr"]`, `cfg.get("training", {}).get("lr")` and `obj.training.lr`; the root variable is ignored). PATH limits the search to a file or folder. Output: a header with the counts, then WRITES and READS as `file:line  in function  source line`, then CONFIGS: JSON/TOML files in the repository that define the key (hits of one key path in one file are one line with `xN`, and up to three distinct values, so an array of rows takes one line).

- **write**: a store or `del` (`x.a = 1`, `d["a"] = 1`, `d["a"] += 1`), a class-body definition (`a: int = 0`), a dict-literal key, `.setdefault("a", ...)`, `.pop("a")`, `setattr(x, "a", ...)`;
- **read**: a load (`x.a`, `d["a"]`), `.get("a")`, `"a" in d`, `getattr(x, "a")`, `hasattr(x, "a")`;
- `obj.a()` is a method call: not listed, counted in the header (`+N method calls`), use `calls`.

Matching is by name, not by type: a generic name (`id`, `name`) lists every object that has one, so give a PATH or a dotted path. Each bucket is capped (30 writes, 50 reads, 10 configs; `--limit N` sets all three; with `--writes` or `--reads` alone, 100); the last line says how much was left out. Keys built at run time (`d[name]`) are not found. It does not check config keys against the code.

## `tests-for [PATH...] [--base REF] [--paths]`
The test files that import PATH (several allowed), directly or through other modules, each with the shortest import chain (`via p/pipe.py`). Test files are `test_*.py`, `*_test.py` and anything under a `tests/` or `test/` folder; `conftest.py` is not one. At most 20 are listed. `--base REF` adds, as start modules, the Python files changed between the merge base of REF and HEAD and the working tree (committed since, uncommitted and untracked; deleted files are skipped; a changed test file counts as its own test). `--paths` prints only the test paths, sorted, space-separated on one line, nothing when none (`pytest $(docmap.py tests-for --base main --paths)`). It follows Python imports only: a test that runs a script by path, or reads a file, is not found.

## `why TARGET [--limit N]`
Why a piece of code exists, from git history, without reading diffs. TARGET is a function, `Class.method`, `module.func` or `path.py:name` (its line span is looked up), a file, or `path:START-END` for any language. Output: the span, the commits that touched exactly those lines (`git log -L`, newest first, default 8), the decisions and results those commits cite (`D12`, `R5`, any id of a configured index) with their titles and supersession, and up to five ledger entries that name the symbol or the path without being cited by a commit. A symbol name shorter than five characters is not matched against ledger text (`run` would match every entry that uses the word); its path still is. A file or a span git cannot follow falls back to the file's history. A shallow clone is noted, because its history is incomplete.

## `pack QUERY... [--files PATH...] [--budget TOKENS]`

One budgeted orientation brief (default 4000 tokens, never exceeded) for a topic, composed from the other views and printed to stdout; nothing is stored. Query words are split on `_`, case and whitespace and compared as word stems (`clip` finds `clip_grad` and "clipping"). Files rank by distinct query words, then occurrences (path, summary and signatures are searched); source files come before test files (tests have their own section), and the top 6 are shown (`--files` seeds files or folders instead, up to 12, and then a query is optional). Sections, each with a share of the budget and a `... +K more` line when cut: Files, Signatures with line numbers, Fields (reads and writes of a query word that is an attribute or key in those files), Decisions / Results / docs / facts (live before `[SUPERSEDED by D<n>]`), Tests and recent commits with the drill-down commands. In Files and Signatures every source module also carries `[tested by ...]` (the test files that import it, directly or through other modules) or `[untested]`; a function line carries `[tests: ...]` (the test files among those that mention its name, as a call, reference or attribute) or `[untested]` when its module has tests but none uses the name. Unused budget rolls on to the next section. No match prints "nothing matched" and exits 0. It is a starting point: read the target lines before editing.

## Cost
Parsing dominates. On a 1470-module repository (about 290 000 lines), `map` takes about 3 s, `calls` about 3.5 s and `deps` about 2 s on an Apple-silicon laptop.
