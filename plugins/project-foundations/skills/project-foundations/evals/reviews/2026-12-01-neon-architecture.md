# Architecture and Spec Review: `project-foundations` (`docmap`) — Second Opinion

Date: 2026-12-01  
Reviewed at: `project-foundations` `5.23.0` (`scripts/docmap.py`: 3,163 lines / 166.7 KB / 23 commands / 45 config keys; `SKILL.md`: 185 lines / 24,950 B of 25,000 B; `evals/run.py`: 1,456 lines; `LEARNINGS.md` O38, O43–O51).  
Owner priority (O51): navigation still feels hard despite the map; prefer automatic, **derived** views (invariants as tests, field index, why-from-git, context packs) over hand-maintained docs or per-change token taxes.

---

## 1. Architecture Review

### 1.1 Is one 3,163-line `docmap.py` still the right shape?
**No — it has crossed the maintainability knee.** At 166.7 KB (~41.7k tokens read whole), 155 `def`s, 23 subcommands (`docmap.py:3152-3156`), and 45 `DEFAULTS` keys (`docmap.py:74-126`), agents maintaining it already have to grep/slice ranges, `cmd_check` alone is a 225-line God function (`docmap.py:1475-1699`), and adding O46–O48 + O45 will push it past ~4,000 lines (~55k tokens).

At the same time, **do not turn `docmap` into a pip-installed package or plugin framework.** Zero-install, stdlib-only, copy-into-repo portability (`SKILL.md:8, 57, 125`) is a core strength — fresh clones, offline CI, clusters, and non-Python machines must keep running `python tools/docmap.py <cmd>` with no install step.

**Recommended shape: modular stdlib source package, zero dependencies, clean language boundary.**
Split `scripts/docmap.py` into a 7-module stdlib package `scripts/docmap/` (~300–550 lines each, strict DAG) with a 15-line `scripts/docmap.py` entry-point shim:

| Module | ~Lines | Owns |
|---|---:|---|
| `ctx.py` | ~200 | `Context(root, cfg)` dataclass (kills import-time globals `ROOT`/`CFG` at `L63, L151`), `DEFAULTS`, `load_config` (with unknown-key warning), `tracked_files`, `git_out`, `matches`, `under`, unified Markdown code-masking |
| `lang_py.py` | ~550 | Python AST indexer (`Module`, `analyse`, `stub_targets`, `edges_via`, `Graph`, `Def`, `sccs`) returning language-neutral records (`FileInfo`, `ImportEdge`, `SymbolDef`, `CallRef`, plus O46 `FieldAccess`) |
| `docs.py` | ~500 | Summaries, `build_map`, `folder_table`, `build_index`, `build_facts`, `build_archive_readme`, `doc_entries`, `update`, `get`, `find`, `depends`, `stats`, `runs`, `local` |
| `ids.py` | ~320 | ID family analysis, `supersessions`, `typed_id_warnings`, `id_warnings`, `ids` |
| `lifecycle.py` | ~550 | `doc_status`, `lifecycle_findings`, `results_provenance_warnings`, `result_run_warnings`, `workflow_card_warnings`, `docs`, `archive` + link/path rewriters |
| `git_ops.py` | ~380 | `worklog`, `rotate`, `worktrees`, `merge-fix`, `merge-driver`, `next`, `why` (O47), `conflicted`, `heal_generated_conflicts` |
| `check.py` + `cli.py` | ~350 | Declarative check registry (`list[CheckFn] -> list[Finding(severity, rank, msg)]`), `pack` (O48), `COMMANDS` dispatch |

**Deployment trade-off for the owner to pick:**
- **Option A (Recommended): copy `tools/docmap/` + 15-line `tools/docmap.py` launcher.** Target-repo agents also read small files; zero build step; `python tools/docmap.py ...` is unchanged. Cost: Upgrade copies a folder instead of 1 file (`rm -rf tools/docmap && cp -r ...`).
- **Option B (If single-file copy / single raw-GitHub URL is a hard preference):** author in `scripts/docmap/`, run a ~30-line deterministic stitcher to emit `scripts/docmap.py`, and assert `bundle == source` in `evals/run.py`. Keeps 1-file copy UX while giving genome maintainers modular files.

**Why not plugins/dynamic command loading?** Over-engineered for 23–27 stdlib commands; a static module split + a clean `lang_*.py` indexer boundary gets 95% of the benefit with zero runtime magic.

### 1.2 Making ports checkable (O38)
Node ports (`scripts/docmap.mjs` in `wonderful-agent` / `rights_authority`) hurt for two reasons:
1. **The only spec is 3,163 lines of Python.** A port author has to diff Python internals across 8 minor releases (~1,000 lines for `5.9 -> 5.17.2`).
2. **`evals/run.py` is already ~95% a black-box CLI test suite**, yet hardcodes `[sys.executable, str(DOCMAP)]` at `evals/run.py:19, 49-50`.

**Two complementary fixes:**
- **Make `evals/run.py` a portable conformance harness** (`--cmd "node /path/to/docmap.mjs"`, `--tier core,lifecycle,git`, `--since 5.10`), backed by a short ~120-line `references/port-spec.md` defining exit codes, config defaults, sentinels, and 3 capability tiers (Core, Lifecycle/Git, Code-graph). See §2 (O38) for full spec.
- **For repos that DO have Python 3.11+ and only ported for JS/TS navigation:** adding a ~180-line `lang_js.py` indexer under the `lang_*.py` boundary (§3 #6) removes the need to maintain a separate Node port at all. Reserve full Node ports for strictly Python-free runtimes/CI.

### 1.3 `SKILL.md` / `references/` split (byte-budget crunch)
`SKILL.md` is at **24,950 / 25,000 bytes** (50 bytes left; `loop.py status` already prints `24.9/25.0 KB`). Any new command or rule breaches the cap. Measured section breakdown:

| `SKILL.md` lines | Bytes | Status / Action |
|---|---:|---|
| `165-168` (`Step 6 - Audit mode`) | 2,248 B | Single dense paragraph, Audit-only. Move verbatim to `references/audit.md` (matches `retrofit.md` 101 B & `upgrade.md` 244 B). **Saves ~2.0 KB.** |
| `118` (`Step 3` templates-by-module list) | ~650 B | Exact duplicate of `references/modules.md` `Template` column (which Step 2 just instructed the agent to read). Delete duplicate list. **Saves ~0.65 KB.** |
| `32-47` (project-level docs table) | ~2,100 B | Heavily overlaps `references/modules.md` `Adds` column. Keep the 6-layer list (`L23-28`) and move the per-file table to `references/modules.md`. **Saves ~1.9 KB.** |
| `50-71` (`Defaults`) | 3,924 B | `L59-70` restate `templates/agents.md` rules (Git, never-commit, research, compute, parallel agents). Keep user-defaults + portable-tooling/shims/local-file rules (`L54-58`) and point to `templates/agents.md`. **Saves ~2.0 KB.** |

Doing the first two alone saves **~2.65 KB** (bringing `SKILL.md` to ~22.3 KB); all four bring it to **~18.4 KB** with zero paraphrasing/compression (obeying `strange-loop` §4.5).

### 1.4 Concrete fragile, duplicated, and dead code (`file:line`)

| Severity | Location | Finding |
|---|---|---|
| **Bug** | `docmap.py:396-397`, `2495-2508` | `doc_entries()` calls `strip_block()`, which deletes `BEGIN..END` **without preserving newlines**. Every line number printed by `find` (`L2583`), `get` (`L2551`), and `depends` (`L2606`) for `DECISIONS.md`/`RESULTS.md` is shifted upward by the height of the generated index table (60–200 lines off in large logs). |
| **Bug** | `docmap.py:942, 947` | `lifecycle_findings()` strips fenced code with `re.sub(r"```.*?```", "", ...)` without preserving newlines (wrong `{f}:{n}` after any multi-line fence), misses `~~~` fences, double-backticks, and `BEGIN..END`. |
| **Bug (O43)** | `docmap.py:984, 1001` | `results_provenance_warnings()` and `PROVENANCE_FIELDS` use ISO-only `DATE` (`L128`), ignoring `row_dates()` (`L1419-1440`) which already parses `28 November 2026`. |
| **Bug (O44)** | `docmap.py:1094, 1534` | `result_run_warnings()` regex matches prose/file paths (`configs/demo_synthetic.json`, `tools/circle1_rescore.py`); `number_prefix_exempt` (`L1534`) matches folder globs only, not per-number/file globs (`52_*`). |
| **Fragile** | `docmap.py:741, 830, 942, 1079, 1505-1506, 1522, 1598, 2775-2786, 2820, 2879-2898` | **Six separate Markdown code-stripping implementations** with diverging edge-case handling; `INLINE_CODE` is defined at `L2820` yet copy-pasted raw at 5 other sites (`L830, 1079, 1506, 1598, 2785`). |
| **Fragile** | `docmap.py:1729-1738, 2337` | `relink()` (used only by `cmd_rotate`) rewrites Markdown links **without masking code blocks**, unlike `rewrite_links()` (`L2789-2813`). Can corrupt example links inside WORKLOG code fences. |
| **Fragile** | `docmap.py:1105, 1131` | `workflow_card_warnings()`: `git log --since=<card_date>` includes same-day commits made *before* (or in) the verification commit; `WF_RANGE_RE` (`L1105`) checks `file.py:10-20` in Failure Signs tables, not just `## Files to read`. |
| **Fragile** | `docmap.py:63, 133-151` | `ROOT` and `CFG` evaluate at import time; `cfg.update(data)` (`L147`) silently ignores misspelled config keys; `tracked_files` (`L156`), `cmd_check` (`L1630, 1679-1682`), `cmd_local` (`L2640`) call `subprocess.run(["git", ...])` without `cwd=ROOT` instead of `git_out()`. |
| **Wasted work** | `docmap.py:293, 438, 664, 1663, 1667, 1776-1777` | `cmd_check` calls `read_whole_costs()` twice (`L1663, L1667`); `glob_facts()` re-runs `tracked_files()` (`git ls-files`) once per glob fact (`L664`); `stub_targets()` is recomputed inside `edges_via` (`L293`), `folder_table` (`L438`), and twice in `cmd_show` (`L1776-1777`). |
| **Dead test** | `evals/run.py:707-711` | Tolerates `DOCMAP_VERSION` 1 minor behind `plugin.json`; completely superseded by strict equality at `evals/run.py:1447-1449`. |
| **Note (keep)** | `docmap.py:64` | `BEGIN` hardcodes `tools/docmap.py` (noted in `docs/STATUS.md:41`); **do not change the sentinel string** or every existing repo's generated blocks will churn. Only `MAP.md` / help text should use `self_cmd()` (already fixed at `L466, L3162`). |

---

## 2. Specs, Verdicts, and Ranking for Wishes (O38, O45–O50)

### 2.1 Ranking by Value to an Agent Navigating an Unfamiliar Research Repo per Token Spent

| Rank | Obs | Capability | Verdict | Est. size | Navigation value / token |
|---:|---|---|---|---|---|
| **1** | **O46** | `docmap.py field NAME` (AST attr + dict-key reads/writes); opt-in config-key check | **Build now** (`field`); **Build later** (config check) | ~120 ln (+80 ln later) | **Highest.** Closes the biggest blind spot of `where`/`calls` in Python research repos (dict/config/flag data flow) in ~300–1,200 tok, 100% derived. |
| **2** | **O47** | `docmap.py why TARGET` (`git log -s -L` + cited & reverse-matched D/R titles) | **Build now** | ~110 ln | **Very high.** Answers "why does this exist?" in ~250–600 tok instead of trawling `git log -p` + ledgers; 100% derived, zero upkeep. |
| **3** | **O48** | `docmap.py pack QUERY --budget N` (multi-view budgeted orientation brief) | **Build now** (after O46/O47) | ~200 ln | **High.** Replaces 15–40k tok of repeated subagent orientation with a single 3–4k tok derived brief; largest gain for smaller models. |
| **4** | **O38** | Conformance eval runner (`evals/run.py --cmd --tier --since`) + `port-spec.md` | **Build now** | ~60 ln + 120 ln doc | **Portfolio multiplier.** Stops 1,000-line manual port guesswork and forces `evals/run.py` modularization. |
| **5** | **O45** | Test-anchored `Invariant:` index (`show`/`pack` + target/assert check); *no* NLP docstring check | **Build later** (Half A); **Don't build** (Half B) | ~110 ln | **Medium.** Useful once a repo tags tests, zero prose duplication, but lower cold-navigation ROI than O46–O48; NLP prose check is unbuildable cleanly. |
| **6** | **O50** | Variant registry pattern in `templates/other-docs.md` (`[experiments]`) + `FACTS.md` note | **Build now (docs only)** | ~15 ln template | **Low-medium (authoring pattern, not lookup).** Nearly free, extends O11 concretely; no `docmap.py` code needed. |
| **7** | **O49** | Numeric-literal provenance check in `general` modules | **Don't build** | — | **Negative net value.** High FP noise on scientific Python + per-edit comment tax (violates O51); belongs as a 25-line project-specific pytest. |

---

### 2.2 Detailed Specs

#### O46 — Field & Key Index (`docmap.py field NAME`)
- **Command / config / check surface:**
  - `python tools/docmap.py field NAME [PATH] [--writes | --reads | --attrs | --keys] [--limit N]` (accept `key` as a CLI alias to `field` so agents don't guess which verb).
  - Supports simple names (`valid`) and dotted nested paths (`training.lr` → matches `cfg["training"]["lr"]`, `cfg.get("training", {}).get("lr")`, and `obj.training.lr`).
  - *Phase 2 (opt-in `check`, build later):* `[tool.docmap.config_keys]` with `configs = ["configs/**/*.json"]`, `readers = ["src/**/*.py"]`, `vars = ["cfg", "config"]`, `exempt = []`. Warns only on hard indexing `cfg["k"]` (not `.get("k", default)`) whose key never appears in any matching JSON/TOML config.
- **Derived from:** Existing Python `ast` trees from `analyse()` (no extra parse pass) + optional scan of tracked JSON/TOML config files (using `load_structured`, `docmap.py:627`) to show where the key is defined. Never written to disk.
- **Output shape & token budget:**
  ```text
  field/key 'valid' (4 writes, 9 reads, 2 config files):
  WRITES:
    src/sim/state.py:31       class TrialState          valid: bool = True
    src/sim/filter.py:88      in mark_artifacts         rec["valid"] = False
  READS:
    src/analysis/osi.py:42    in compute_gosi           if not rec.get("valid", True):
  CONFIGS:
    configs/base.json:        filter.valid = true
  ```
  Default cap: 30 writes + 50 reads + 10 configs (~300–1,200 tokens); prints `... +K more; narrow PATH or pass --writes`.
- **Classification rules (AST):**
  - **Write:** `ast.Attribute`/`ast.Subscript` with `Store`/`Del` ctx; `AnnAssign` in class body; dict literal `{"NAME": ...}`; calls `.setdefault("NAME", ...)`, `.pop("NAME", ...)`, `.update({"NAME": ...})`, `setattr(..., "NAME", ...)`.
  - **Read:** `ast.Attribute`/`ast.Subscript` with `Load` ctx; `.get("NAME", ...)`, `"NAME" in d`, `getattr(..., "NAME", ...)`, `hasattr(..., "NAME")`.
  - Ignore `ast.Call` where the attribute is the callee (`obj.valid()` → that's `calls`, not a field; optionally note `(+N method calls; see docmap calls)`).
- **False-positive risks:**
  - `field` command: **Low.** Generic names (`id`, `name`) return many sites, mitigated by `WRITES`/`READS` split, enclosing function, expression snippet, `PATH` scoping, and hard cap.
  - Config-key `check`: **Medium-High.** Sub-dict aliasing (`sub = cfg["model"]; sub["lr"]`), runtime-injected keys, `.get()` defaults, and YAML configs (no stdlib YAML parser!) cause noisy FPs. Keep opt-in and defer until `field` proves itself on `simple_complex_v1`.
- **Evaluation:** Fixture with dataclass field, `obj.valid = False`, `d["valid"] = 1`, `d.get("valid")`, `"valid" in d`, nested `cfg["a"]["b"]`, and a method `obj.valid()` (must not appear as a field read). Assert WRITES vs READS buckets, enclosing owner, line numbers, `--writes`, and cap.
- **Rough size:** ~120 lines (`field`), ~80 lines (deferred config-key check).
- **Verdict:** **`field`: Build now. Config-key `check`: Build later (opt-in after measuring FP rate on real configs).**

#### O47 — Derived History with Reasons (`docmap.py why TARGET`)
- **Command / config / check surface:**
  - `python tools/docmap.py why TARGET [--limit N]` (default `N = 8`). No config keys; no `check` rule.
  - `TARGET` accepts: Python symbol (`func`, `Class.method`, `mod.func`, `path.py:Class.method` — resolved via `Graph`/`find_defs` to `(path, line, end)`), a file (`path/to/file.py`), or any-language line range (`path/to/file.sh:10-45`).
- **Derived from:**
  1. `Graph.defs` (`docmap.py:1805-1817`) for symbol line spans.
  2. `git log -s --no-merges -n N -L <start>,<end>:<path> --format=%H%x1f%as%x1f%s%x1f%b%x1e` (`-s` suppresses patches!). Falls back to file-level `git log` if `-L` fails.
  3. Configured index IDs (`CFG["indexes"]` + `CFG["id_resolve"]`) matched in commit subject/body and resolved to their one-line titles + supersession status (`superseded_ids()`).
  4. Reverse lookup: scan `DECISIONS.md`/`RESULTS.md` entries mentioning the symbol or path (not already cited in commits), capped at 5 newest — rescues repos whose older commits omitted D/R IDs.
- **Output shape & token budget:**
  ```text
  src/train.py:42-88  def clip_and_step(model, opt)
  Commits touching this span (5 shown; git log -L):
    2026-11-28  a1b2c3d  Zero model.w.grad before backward [R199]
                         R199: Gradient accumulation bug in clipped Adam
    2026-11-12  9f8e7d6  Data-scaled clip threshold [D56]
                         D56: Task-agnostic gradient clipping
  Ledgers mentioning clip_and_step / src/train.py (not cited in commits):
    D41 (superseded by D56): Fixed-norm clipping at 1.0
  ```
  Strictly capped: ~250–600 tokens.
- **False-positive / failure risks:**
  - Shallow clones (`--depth 1`): detect via `git rev-parse --is-shallow-repository` and append `(shallow clone: history incomplete)`.
  - Bulk reformat commits (black/ruff): add `--ignore-revs` only if `.git-blame-ignore-revs` exists? Keep simple: `-w` works with `git log`? Note `git log -L` supports `-w` in Git 2.30+ (check exit code, fallback without `-w`).
  - Reverse lookup on short/common symbol names (`run`, `step`): require `len(symbol) >= 5` or path match for reverse ledger scan so `why run` doesn't match every decision containing the English word `"run"`.
- **Evaluation:** Fixture git repo with 4 commits across two functions in one file (citing `D2`, `R1`, editing the other function) + one unlinked `D1` mentioning the function name (superseded by `D2`). Assert `why fn_a` excludes `fn_b`'s commit, prints `D2`/`R1` titles, flags `D1` superseded, and works on non-Python `file.sh:1-5`.
- **Rough size:** ~110 lines.
- **Verdict:** **Build now.** Zero maintenance cost, cannot rot, immediately useful on any repo with git history.

#### O48 — Context Packs (`docmap.py pack QUERY... --budget N`)
- **Command / config / check surface:**
  - `python tools/docmap.py pack QUERY... [--files PATH...] [--budget TOKENS]` (default `--budget 4000`). No config keys; no `check` rule; stdout only (never committed).
- **Derived from:** Pure composition of existing + O46/O47 primitives:
  - Folder/file summaries + `importers` (1-hop expansion from matched files)
  - `Graph` + `cmd_map` signature renderer (`docmap.py:2251-2283`)
  - `doc_entries` + `find_tier` + `superseded_ids` (`DECISIONS`, `RESULTS`, live docs, `FACTS.md`, workflow cards)
  - O46 `field` hits (when a query token matches an attribute/key name)
  - Recent 3 git commits touching the matched files + test files importing them (§3 #5)
- **Matching fix (critical!):** Do **not** use `cmd_find`'s strict `all(w in low)` (`docmap.py:2578`) across code and docs — docs say `"gradient clipping"` while code says `clip_grad`. Split query + code identifiers on `_`/camelCase and score by `(distinct_query_terms_matched, tf, live_tier)`.
- **Output shape & token budget:** Single Markdown document with proportional slice caps (unused slice budget rolls into the next slice):
  1. **Header + scope** (~50 tok): disclaimer (`derived orientation pack; read target lines before editing`), matched counts, omitted counts.
  2. **Files & folders** (~12%): purpose lines + importer counts + matching workflow card paths.
  3. **Key signatures** (~33%): budgeted `map`-style symbol signatures for matched files.
  4. **Field / key flow** (~15%): top writes/reads if a query token is a field/key in the matched scope.
  5. **Decisions, Results & Facts** (~30%): live-first hits with titles, best snippet, and `[SUPERSEDED by D<n>]` badges, plus matching `FACTS.md` rows.
  6. **Tests & recent changes** (~10%): test files importing matched modules + 3 newest commit one-liners + exact drill-down commands (`get`, `calls`, `why`, `field`).
  Hard guarantee: `tokens(out) <= budget` via per-slice greedy fill + final truncation guard.
- **False-positive / failure risks:**
  - Broad queries (`pack model`) pull noisy matches → mitigate by showing `Top N of M files; narrow with --files <dir>` and allowing `--files src/train.py` to seed the pack deterministically.
  - Agents treating the pack as ground truth without reading source lines → explicit 1-line header + line ranges on every symbol.
- **Evaluation:** Fixture repo with two unrelated subsystems (`clipping` vs `plotting`), a superseded decision, a live result, a fact row, and a test importing `clipping`. Assert `pack clipping --budget 900` stays `<= 900` tokens, includes `clipping` symbols/tests/result, flags the superseded decision, and excludes `plotting`.
- **Rough size:** ~180–220 lines.
- **Verdict:** **Build now (right after O46 and O47).** Directly attacks the 15–40k token subagent orientation tax.

#### O38 — Checkable Ports (`evals/run.py --cmd` + `references/port-spec.md`)
- **Command / config / check surface:**
  - `python evals/run.py [--cmd "node /path/to/docmap.mjs"] [--tier core,lifecycle,git,python-graph] [--since 5.10] [--only PATTERN]`
  - New `references/port-spec.md` (~120 lines): canonical CLI contract (exit codes, `BEGIN`/`END` sentinels, config defaults, required stdout tokens, and 3 capability tiers).
- **Derived from:** Existing black-box CLI tests in `evals/run.py` refactored from one 1,456-line `main()` (`L53-1452`) into small `@case(tier="...", since="5.x")` functions. No hand-maintained per-version prose list — `--since 5.10` derives the exact delta checklist from the tests themselves!
- **Output shape & token budget:** Standard `ok / FAIL / SKIP` summary lines (~30–60 lines; <500 tokens).
- **False-positive risks:** Low. ~6 tests in `evals/run.py` are Python-implementation-specific (`L165-173` genome version drift, `L707-711` & `L1447-1449` `DOCMAP_VERSION`, `L750-764` `self_cmd`, `L774` `windows_paths.py`, `L415` literal `"docmap.py ids L"`). Tag those `tier="python-impl"` so `--cmd` skips them automatically and normalize `docmap.py` vs command name in hint assertions.
- **Evaluation:** Run `evals/run.py --cmd "python3 scripts/docmap.py"` (must match default run 100%) and `--tier core --since 5.18` (runs only 5.18–5.23 core cases); test against a deliberately broken stub script to verify non-zero exit.
- **Rough size:** ~60 lines CLI harness + refactor of `evals/run.py` (in its own commit per `strange-loop` §5!) + ~120 lines `references/port-spec.md`.
- **Verdict:** **Build now.** High leverage for multi-repo Node ports, zero bloat in `docmap.py` or `SKILL.md`.

#### O45 — Executable Invariants
- **Split into two halves — critically different feasibility:**
  - **Half B ("`check` flags docstring claims no test covers") — DON'T BUILD.** A stdlib script cannot semantically map English prose ("Adam on the clipped gradient") to whether a test asserts it. Keyword heuristics will either flood every docstring with FPs or pass theatre tests.
  - **Half A (Test-anchored invariant index) — BUILD LATER:**
    - **Surface:** No separate registry file. In tests, declare invariants directly on the test that enforces them via a comment/docstring line `# Invariant: <module.symbol> — <short claim>` (or `@pytest.mark.invariant(...)`).
    - Command `docmap.py invariants [PATH]` lists all verified invariants grouped by target module; `docmap.py show PATH` and `pack` automatically append a compact `invariants (verified by tests):` block.
    - `check` (always on when any `Invariant:` tag exists; silent otherwise): warns if an `Invariant:` tag names a target module/symbol that no longer exists, if the test file does not import the target (transitively via `importers`), or if the test function body contains no `assert` / `raises` / `assert_*` call. Optional opt-in `invariants_required = ["src/core/*.py"]` warns when a listed module has zero tagged invariant tests.
- **Derived from:** Python `ast` over test files + existing `Graph.defs` and `importers`. Zero prose upkeep: deleting or breaking the test updates the derived index automatically.
- **Output shape & token budget:** 1 line per invariant (`  zeroes model.w.grad before backward  [tests/test_train.py:44 test_grad_zeroed]`), ~100–400 tokens.
- **False-positive risks:** Near zero for Half A (opt-in tags + structural target/assert checks). Honest limitation: it catches regression and stale invariant claims, not bugs nobody ever thought to test.
- **Evaluation:** Fixture with 1 valid `Invariant:` test, 1 pointing to a deleted symbol, 1 with no `assert`; verify `invariants`, `show`, and `check` warnings.
- **Rough size:** ~110 lines.
- **Verdict:** **Half B: Don't build. Half A: Build later** (after O46–O48; wait until a real repo tries tagging 5–10 invariant tests to confirm the syntax feels natural).

#### O50 — Variant Registry Pattern
- **Surface:** Template guidance only — **no `docmap.py` command, config key, or check.**
  - Add a ~15-line **Variant registry** bullet to `templates/other-docs.md` (under `experiments`) showing one data-driven table (`variants.json` / `VARIANTS` dict: id, flags, pairing, report role) read by all run/plot/report scripts, and note that `[tool.docmap.facts]` can project it into `docs/FACTS.md`.
  - Add 1 cross-reference phrase in `references/modules.md` (`experiments` row). Zero `SKILL.md` bytes needed.
- **Derived from:** Already covered in spirit by O11 (`templates/agents.md:35`, "Design for what will vary next"); this makes it concrete for experiment arms (`v8`, `v81`, `v84p`).
- **False-positive risks:** Zero (no check). Trying to AST-detect "scattered experiment arms across scripts" would be noisy and fragile.
- **Evaluation:** Template presence check in `evals/run.py` (1 line).
- **Rough size:** ~15 lines of Markdown.
- **Verdict:** **Build now (docs/template only; do not add code to `docmap.py`).**

#### O49 — Numeric-Literal Provenance Check
- **Why it looks tempting:** Catching `g_min = 0.30` leaking into task-agnostic schedule code sounds mechanical via AST.
- **Why it fails in practice:**
  - Scientific Python is saturated with legitimate non-task literals: array axes/indices (`0, 1, 2, -1`), shapes/dims (`3`, `4`), degrees/percentiles (`180`, `360`, `0.25`, `0.75`, `0.95`, `1.96`), tolerances (`1e-6`, `1e-8`), format precisions, plotting sizes, bit/unit scales (`60`, `100`, `1024`).
  - Whitelisting enough literals to stop false positives leaves loopholes (`0.3` vs `0.25`); requiring inline `# prov:` comments on every non-whitelisted float imposes a per-edit token/friction tax directly violating O51.
  - Worse, `"general"` vs `"task-specific"` is a project-local architectural rule (like `simple_complex_v1`'s D56), not a universal repo invariant. Under `strange-loop` §1 ("Lessons flow down when they specialise"), it belongs in **`simple_complex_v1`'s own `tests/test_general_no_task_constants.py`** (~25 lines of AST pytest tuned to that repo's exact conventions — a textbook O45 executable invariant!).
- **Verdict:** **Don't build into `docmap.py`.** At most add one example line in `templates/architecture.md:12` showing AST tests as a way to enforce project-specific code invariants.

---

## 3. Other Improvement Ideas (Ranked, Max 8)

| # | Idea | Value | Cost | Risk |
|---|---|---|---|---|
| **1** | **Fix `doc_entries()` & `lifecycle_findings()` line-number drift + unify Markdown masking** (`docmap.py:396, 741, 942, 1505, 1522, 1729, 2497, 2775, 2820, 2879`). Replace 6 ad-hoc strippers + `relink` with one newline-preserving masker. | **High.** Fixes silently wrong `file:line` pointers from `find`/`get`/`depends`/`lifecycle` (off by 60–200 lines in `DECISIONS`/`RESULTS`) and prevents `rotate` from mangling code-fence links. | **Small** (~40 ln net deletion). | **Low**; verify with line-number regression tests in `evals/run.py`. |
| **2** | **Fix O43 & O44 in `check`** (`docmap.py:984, 1001, 1094, 1534`): reuse existing `row_dates()` (`L1419`) for `results_provenance_since` + date field (and/or allow `results_provenance_since_id`); restrict `result_run_warnings` to explicit `Run:` lines whose value isn't a file path; allow file globs (`cluster/52_*`) in `number_prefix_exempt`. | **High.** Unblocks `results_provenance` and removes 4+ permanent false warnings in `simple_complex_v1`. | **Small** (~30 ln). | **Low.** |
| **3** | **Add `docmap.py tests-for PATH...` (transitive test discovery).** `SKILL.md:30` promises `Imported by` tells agents which tests to run, but `importers()` (`L328-333`) is 1-hop only and misses indirect test importers (`test_pipe -> pipe -> core`). BFS over `importers()` filtered to test files (`test_*.py`, `tests/**`). | **High.** Lets agents run exact affected tests after editing deep core modules instead of guessing or running slow suites. | **Very small** (~30 ln; also feeds O48 `pack`). | **Low** (summarize when >20 test files match). |
| **4** | **Resolve `self.<attr> = Class(...)` in `__init__` inside `Graph`** (`docmap.py:1920-1986`). Currently listed as a known gap (`references/code-graph.md:19`), yet PyTorch/simulator code routes most calls via `self.engine.step()`. | **Medium-High.** Cuts `"by name only"` noise in `calls` and improves `map` ranking on OOP research repos. | **Very small** (~25 ln). | **Low** (only unambiguous literal `self.x = RepoClass(...)` in `__init__`). |
| **5** | **Warn on unknown `[tool.docmap]` config keys** (`docmap.py:133-148`). Today `cfg.update(data)` silently ignores typos (`workflow_dir`, `results_provenance_since_id`). Print a rank-0 warning listing unknown keys (never error, so older `docmap` tolerates newer configs). | **Medium-High.** Prevents silent misconfiguration across all 45+ keys. | **Tiny** (~8 ln). | **Very low.** |
| **6** | **Lightweight JS/TS indexer (`lang_js.py`, stdlib regex/lexer)** under the §1.1 `lang_*.py` boundary: ESM `import`/`export`, top-level `function`/`class`/`const`, and `forbid` rules for `.js/.ts/.tsx/.jsx`. | **Medium-High.** Gives TS repos (`model-router`, `session-status-line`, Wonderful repos) real `show`/`uses`/`deps`/`where`/`forbid` and eliminates Node ports where Python is available. | **Medium** (~180 ln). | **Medium** (regex limits on complex TS syntax — mark unresolved honestly, as `code-graph.md` does). |
| **7** | **Optional `--json` output on read/audit commands** (`check`, `where`, `calls`, `field`, `why`, `find`, `stats`). Refactor commands to return structured dicts and format text in a thin printer. | **Medium.** Decouples `pack`, O38 conformance tests, and helper scripts from scraping human prose (eliminating fragile re-parsers like `archive_rows` `L551` and `runs_index_ids` `L1023`). | **Medium** (~15 ln per command). | **Low** (opt-in; default output unchanged). |
| **8** | **Cache per-run recomputations + tidy `cmd_check` subprocesses** (`docmap.py:293, 438, 664, 1663, 1667, 1776-1777`). Pass `files` into `glob_facts()`, cache `read_whole_costs()` and `stub_targets(mods)`, and route all git calls through `git_out()` with `cwd=ctx.root`. | **Medium.** Faster `check`/`update` on large repos and cleaner testability. | **Small** (~30 ln). | **Very low.** |

---

## 4. Suggested Execution Sequence

1. **Bug-fix & hygiene patch (`5.23.1`):** Fix `doc_entries` / `lifecycle_findings` line-number drift, unify Markdown code masking, fix O43 & O44, add unknown-config-key warning, cache duplicate calls.
2. **Eval refactor + O38 (separate commit for existing evals per `strange-loop` §5):** Split `evals/run.py` into tiered cases with `--cmd` / `--tier` / `--since` and write `references/port-spec.md`.
3. **Budget & architecture restructure (`5.24.0` or `6.0.0` if folder copy changes install layout — owner choice):** Move `Step 6 - Audit` to `references/audit.md` and deduplicate `SKILL.md` (~24.9 KB → ~19–22 KB); split `docmap.py` into `scripts/docmap/` (`Context`-based, `lang_py.py` isolated).
4. **High-ROI navigation wave (minor bumps):** Ship **O46 `field`** + **O47 `why`** + **`tests-for`** + **`__init__` `self.attr` resolution** + **O50 template note**, then **O48 `pack`** composing them.
5. **Defer:** **O45 Half A** (revisit once a real repo trials `Invariant:` test tags) and **O46 config-key `check`** (measure FP rate on `simple_complex_v1` first). **Drop:** **O45 Half B** and **O49**.
