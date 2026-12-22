# Testing: fast by default, state checked where bugs hide

Status: current (2026-12-20). Read it when you set up or upgrade a project's tests (Retrofit step 8a, Upgrade step 6c), when the test run gets slow, when you write or change a training loop or another stateful step, when two components must compute the same thing (section 6), or when a result surprises you.

## 1. Two tiers, measured
A suite everyone runs on every change must stay fast; once a run takes minutes, people and agents start skipping it.

**Offer, do not impose, when the default run is a gate for others.** If the default run is the project's release gate (no CI runs the full suite) or is documented to outside contributors as the run to do (CONTRIBUTING, a public guide), skipping a tier by default changes what that gate checks. Then measure and propose the tiers to the owner with the times, and change the default only on their answer (record it in STATUS's Waiting for the owner until then); a slow tier can still be marked without skipping it by default.

1. **Measure.** `python -m pytest -q --durations=30` (other runners: their timing flag). Note the total and the slowest tests in the WORKLOG entry.
2. **Mark the slow tier.** Tests that run a simulator, a training run, a real CLI or a network call, or that take over ~2 s each, get `@pytest.mark.slow` (a whole file: `pytestmark = pytest.mark.slow`). Register the marker and skip it by default:
   ```toml
   [tool.pytest.ini_options]
   markers = ["slow: integration and long tests; run before merging (-m slow)"]
   addopts = "-m 'not slow'"
   ```
   Target: the default run under about a minute. `python -m pytest -m slow` (or `-m ''` for everything) runs the rest.
3. **Cheap wins first.** Before marking, check whether a slow test only repeats expensive setup: a `scope="session"` fixture for read-only data, a smaller synthetic size, a shorter simulated duration often turn a slow test fast without losing what it checks.
4. **Parallel, capped.** With `pytest-xdist`, run on a fixed number of workers, never `-n auto` (it takes every core of a machine the person is still using): the cap is a machine fact in `AGENTS.local.md` (e.g. at most 8 of 12 cores). Once three default runs in a row pass on workers, make it the default (`addopts = "-m 'not slow' -n 8 --dist loadfile"`; `--dist loadfile` keeps module fixtures built once; `-n 0` runs serially, e.g. for pdb), and add `pytest-xdist` to the dev dependencies and the environment lock, or `-n` breaks the run elsewhere. Give each worker one BLAS/torch thread, set before numpy or torch is imported (top of `conftest.py`), or N workers times the default thread count oversubscribe the machine:
   ```python
   import os
   if os.environ.get("PYTEST_XDIST_WORKER"):
       for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
           os.environ.setdefault(_var, "1")
   ```
   Tests must write only under `tmp_path` (shared output paths break parallel runs). A test that fails only under parallel load is real information: find what reads the load (wall-clock timing, automatic device or thread choice) instead of retrying it.
5. **When each tier runs**, written into AGENTS.md (`templates/agents.md`, Environment and commands):
   - while working: the tests the change reaches, `python -m pytest $(python tools/docmap.py tests-for --base main --paths)` (imports only: tests that reach code by path, subprocess or config are not seen, so this is never the last run);
   - before committing: the default (fast) suite;
   - before merging and in CI: everything (`-m ''`).
6. **Check the rule, do not only state it.** Install the guard: copy the skill's `scripts/slow_guard.py` to `tests/slow_guard.py` and follow its docstring. It lists every unmarked test over the soft bound (the ~2 s of the rule) at the end of each run, and fails one over the hard bound. Set the hard bound from the measured distribution: several times the slowest correct unmarked test on a loaded machine. (In one project 117 tests broke the rule unnoticed and took 84% of the fast tier's time.)
7. **Keep it fast.** A new test that is slow by nature is marked in the same commit; re-measure at each milestone (Audit, `docs` pass) and when a default run passes about a minute.

## 2. State tests for stateful code (training loops, optimisers, simulations)
Bugs of omission (a gradient never zeroed, a buffer never reset, a running mean carried across runs) pass every one-step test, because state starts clean. Docstrings describe what the author meant, so they say nothing about these bugs. When you write or change a loop that carries state from step to step, add in the same commit:

- **Two-step repeatability**: from a fixed state and seed, one step run twice from that same state gives identical results, and two consecutive steps match a hand-computed or reference sequence on a toy problem (a few parameters, under a second). Accumulation and stale state fail it at once.
- **Early asserts in the real pipeline**, always on for the first few steps (`if step < 3: assert ...`), not behind a debug flag nobody turns on: gradients are None or zero before backward, buffers have the expected shape and range, state was reset at an episode or run boundary. They cost nothing and run on every real experiment and every variant.
- **A smoke run per experiment variant**: adding a variant (to a variant registry, `templates/other-docs.md`) includes a 3-step run of the real entry point with that variant's config, so the asserts execute on its path.

- **Pin what a bit-exact test depends on**: device and dtype, not an automatic choice. A `device="auto"` that times CPU against an accelerator picks differently under machine load (MPS in float32 broke a bit-exact repeat test 1 run in 6 under parallel load); test the selection rule itself with given timings.

Other cheap checks worth having where they apply: a known analytic case; conservation, units and shapes; seed determinism; monotonicity in a parameter that must be monotone.

## 3. Simple first, general at the second case, numbers from the data
A first version may serve one case only, and should be simple. What makes the second case cheap is that the first one hid nothing: a value chosen for one task, buried in code, silently ties the code to that task. This is how to hold the AGENTS.md rule "Simplest first, general at the second case".

- Prefer a number measured from the data (noise, drift, rates, sizes) to a constant: a stop rule that waits until a decision is resolved at a stated confidence carries over to the next task, a fixed trial count does not.
- When the second real case arrives, write the shared version against both, with a test for each; a copy that must wait is declared (`Variant of:`), and `check` stops a third. Do not build for cases nobody has.
- Shared functions take the task-scale quantities that remain as **required arguments with no default**; the values live in config or the variant registry, next to the decision that set them, and are recorded with the run. Numerical constants of the method itself (epsilons, `0.5` in a formula) stay in code.
- Task knowledge (the loss, the evaluator, what counts as success) lives in the task's own code and is passed to the general machinery (trainer, pipeline), never written inside it.
- Set `general_paths` in the docmap config to the general modules: `docmap.py check --base main` then lists new numeric defaults and module-level constants added there (info only, `references/docmap-config.md`).
- For modules that threshold or adapt, a test with inputs concentrated at the extremes (all low, all high) shows a baked-in threshold where rescaling would not (a bar on a normalised index is scale-free).

## 4. When a result surprises you
Docstrings, comments and STATUS lines are claims, not facts. Before theorising about a surprising result:
1. List the few claims on its critical path that the explanation depends on (the update rule, the data split, the units, the config actually loaded).
2. Check each one in the running code: print or assert it in a short run, or find the test that pins it (`docmap.py pack <topic>` marks untested code). A claim with no test and no check is a hypothesis.
3. Fix the claim or the code, and leave the check behind as a test or an early assert.

## 5. Run CI's conditions here before pushing
A suite that passes on the dev machine and fails in CI usually differs in what is installed, set or recorded: the dev machine has the optional packages (a GPU library, a simulator, a sibling checkout), environment variables pointing at local data, and golden files recorded on its own platform; the CI runner has none of these. Fixing CI failures one push at a time costs days of failure emails. Reproduce the runner's conditions locally instead:

1. **Make optional packages look uninstalled.** In the top-level `conftest.py` (other runners: their setup file), driven by an environment variable so normal runs are unaffected:
   ```python
   import os
   # CI's conditions here: CI_BLOCK_IMPORTS=pkg_a,pkg_b CI_UNSET_ENV=VAR_A python -m pytest -q -m ''
   # makes the named packages look uninstalled (imports raise ModuleNotFoundError, importlib.util.find_spec
   # returns None) and unsets the named variables, as on the CI runner.
   _BLOCKED = {m.strip() for m in os.environ.get("CI_BLOCK_IMPORTS", "").split(",") if m.strip()}
   for _var in filter(None, (v.strip() for v in os.environ.get("CI_UNSET_ENV", "").split(","))):
       os.environ.pop(_var, None)
   if _BLOCKED:
       import importlib.util as _ilu
       import sys as _sys

       def _blocked(name):
           return str(name).split(".")[0] in _BLOCKED

       class _BlockImports:
           """Refuses the blocked packages and their submodules, as an uninstalled package would."""

           def find_spec(self, name, path=None, target=None):
               if _blocked(name):
                   raise ModuleNotFoundError(f"No module named {name!r} (blocked by CI_BLOCK_IMPORTS)", name=name)
               return None

       _real_find_spec = _ilu.find_spec

       def _find_spec(name, package=None):
           return None if _blocked(name) else _real_find_spec(name, package)

       for _m in [m for m in _sys.modules if _blocked(m)]:
           del _sys.modules[_m]
       _sys.meta_path.insert(0, _BlockImports())
       _ilu.find_spec = _find_spec
   ```
   Do not block by setting `sys.modules[name] = None`: libraries that probe `sys.modules.get(name)` (scipy does, for torch) then break in ways CI never shows. A test that needs a blocked package must skip itself (`pytest.importorskip`), which this run proves. Call it at the top of the test module, before any import that pulls the package in (a repo module that imports torch counts): a module whose earlier import fails errors at collection instead of skipping.
2. **Name the conditions in AGENTS.md** (the pre-push line of `templates/agents.md`): the packages and variables the runner lacks, so every agent runs the same command before pushing code.
3. **Guard platform-bound expectations.** Bit-for-bit golden files and chaotic scripted runs (where tiny floating-point differences grow) are compared only on the platform that recorded them (`skipif(platform.machine() != ...)`); elsewhere they check tolerances or shape, never skip silently with no other check.
4. **One CI run per burst of pushes:** in the workflow, `concurrency: {group: tests-${{ github.ref }}, cancel-in-progress: true}`.

The run is right when it reproduces CI's failure count exactly; after that, a green local run predicts a green CI run.

When the differences go beyond packages (config files under the home folder, tools on PATH, the platform), run the workflow's own steps in a Linux container instead: `docker run --rm -v "$PWD":/w -w /w python:3.12 sh -c '<the workflow run lines>'`. Do not imitate the runner by pointing HOME at an empty folder on macOS: the keychain lives there, so Chrome, `security` and other apps raise dialogs on the person's screen, one per launch, and the runs stall.

## 6. Two components that compute the same thing
A trainer and the judge that scores its runs, an engine and its reference simulator, a writer and its reader, a cache and the code that fills it: each pair must agree on what it computes, and they drift apart one change at a time. In one project a flag that changed the simulated trial's start state was added to the trainer only, had no decision, and sat in the recipe check's exclusion list; for nine days a 2-point gap looked like a simulator error. The safeguards, each written for any such pair:

1. **One contract, written by both sides.** Each side writes the resolved values it actually used, read from the objects it built (not from its flags), into a record; a check compares the two records field by field before the result is used. Each field is `equal`, `differs by design` (with its D id and measured bound) or `runtime` (ignored, with the reason). A field missing on one side, or not classified, fails loudly, so new fields come from what the objects report, never from a hand-written list.
2. **Exclusion lists are claims.** Every entry of a list of things left out of an identity, recipe or cache key carries a reason (`path`, `recorded elsewhere: <where>`, `same bytes`, `same batches`); a `same ...` reason names the test that shows it. An entry for which no such test can be written does change the result; the start-state flag would have been caught this way.
3. **Options with an effect are decisions.** A new option or flag that can change a result gets its D entry in the commit that adds it, and joins the contract (1), not an exclusion list.
4. **Paired agreement on every result.** When two implementations compute the same quantity, run both on the same items each time a result is produced: report the paired table and test the direction of the disagreements (an exact sign test), not only their number. A one-sided gap is a difference between the implementations, not noise; flag it at a bound set from the run's own repeat noise.
5. **New key parts have legacy values.** When a key or verdict gains a part, records made before it are read at a declared legacy value; "missing" never means "matches", so old verdicts go stale instead of staying silently current.
6. **Derived files name their sources.** An exported or derived file records the hashes of its inputs (and refuses a dirty checkout without a stated reason); a consumer that also reads those inputs compares the hashes. A constant used on both sides has one definition, or a test binds the copies.
7. **A setting the consumer cannot honour raises.** A consumer that silently ignores a producer's setting is a fallback: it lists the settings it understands and fails on any other that is set.

These belong in a project's `docs/CONTRACTS.md` (architecture module) once a pair exists: one section per pair naming its record, its check and its exclusion lists. The consolidation checkpoint (`references/consolidation.md`) re-reads the exclusion lists.

## 7. Say what a test serves
A test outlives its reason when nothing records the reason. One header line in each new test file (and in a tool or script that exists for one decision or plan section) names what it serves, in the first 40 lines, after any comment marker:

```python
# Serves: D36
# Serves: docs/plans/x.md#section, D41
```

Grammar: `Serves:` then one or more targets separated by commas. A target is either an id defined in a configured index (`D36`, and `R5` for RESULTS entry 5), or a repo-relative doc path, optionally with `#section` (GitHub's anchor: the heading in lower case, punctuation dropped, spaces as hyphens). Free text is not a target: `docmap.py tests-triage` lists such a line as not understood.

`python tools/docmap.py tests-triage` (info only, exit 0) reads these lines against the decisions and plans and lists the files whose target is retired (a decision whose status is superseded or historical, a doc or section whose Status is closed, historical, archived or superseded, a doc in the archive) or missing (no such id, file or section). Files with no `Serves:` line are only counted: an old test without one is not a finding. A listed test is a candidate for the scaffolding class of `references/consolidation.md`, Part 3; the person decides each, and a regression test for code that stays is kept (change its line to the decision that now covers it).
