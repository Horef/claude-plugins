# Testing: fast by default, state checked where bugs hide

Status: current (2026-12-02). Read it when you set up or upgrade a project's tests (Retrofit step 8a, Upgrade step 6c), when the test run gets slow, when you write or change a training loop or another stateful step, or when a result surprises you.

## 1. Two tiers, measured
A suite everyone runs on every change must stay fast; once a run takes minutes, people and agents start skipping it.

1. **Measure.** `python -m pytest -q --durations=30` (other runners: their timing flag). Note the total and the slowest tests in the WORKLOG entry.
2. **Mark the slow tier.** Tests that run a simulator, a training run, a real CLI or a network call, or that take over ~2 s each, get `@pytest.mark.slow` (a whole file: `pytestmark = pytest.mark.slow`). Register the marker and skip it by default:
   ```toml
   [tool.pytest.ini_options]
   markers = ["slow: integration and long tests; run before merging (-m slow)"]
   addopts = "-m 'not slow'"
   ```
   Target: the default run under about a minute. `python -m pytest -m slow` (or `-m ''` for everything) runs the rest.
3. **Cheap wins first.** Before marking, check whether a slow test only repeats expensive setup: a `scope="session"` fixture for read-only data, a smaller synthetic size, a shorter simulated duration often turn a slow test fast without losing what it checks.
4. **Parallel.** With `pytest-xdist` installed, `-n auto` for the full run, once tests write only under `tmp_path` (shared output paths break parallel runs).
5. **When each tier runs**, written into AGENTS.md (`templates/agents.md`, Environment and commands):
   - while working: the tests the change reaches, `python -m pytest $(python tools/docmap.py tests-for --base main --paths)` (imports only: tests that reach code by path, subprocess or config are not seen, so this is never the last run);
   - before committing: the default (fast) suite;
   - before merging and in CI: everything (`-m ''`).
6. **Keep it fast.** A new test that is slow by nature is marked in the same commit; re-measure at each milestone (Audit, `docs` pass) and when a default run passes about a minute.

## 2. State tests for stateful code (training loops, optimisers, simulations)
Bugs of omission (a gradient never zeroed, a buffer never reset, a running mean carried across runs) pass every one-step test, because state starts clean. Docstrings describe what the author meant, so they say nothing about these bugs. When you write or change a loop that carries state from step to step, add in the same commit:

- **Two-step repeatability**: from a fixed state and seed, one step run twice from that same state gives identical results, and two consecutive steps match a hand-computed or reference sequence on a toy problem (a few parameters, under a second). Accumulation and stale state fail it at once.
- **Early asserts in the real pipeline**, always on for the first few steps (`if step < 3: assert ...`), not behind a debug flag nobody turns on: gradients are None or zero before backward, buffers have the expected shape and range, state was reset at an episode or run boundary. They cost nothing and run on every real experiment and every variant.
- **A smoke run per experiment variant**: adding a variant (to a variant registry, `templates/other-docs.md`) includes a 3-step run of the real entry point with that variant's config, so the asserts execute on its path.

Other cheap checks worth having where they apply: a known analytic case; conservation, units and shapes; seed determinism; monotonicity in a parameter that must be monotone.

## 3. General code takes its numbers from outside
A task-specific value (a threshold chosen for one task, a bar from a decision) inside code meant to be general silently specialises it.

- General functions take task-scale quantities as **required arguments with no default**; the values live in config or the variant registry, next to the decision that set them. Numerical constants of the method itself (epsilons, `0.5` in a formula) stay in code.
- Set `general_paths` in the docmap config to the general modules: `docmap.py check --base main` then lists new numeric defaults and module-level constants added there (info only, `references/docmap-config.md`).
- For modules that threshold or adapt, a test with inputs concentrated at the extremes (all low, all high) shows a baked-in threshold where rescaling would not (a bar on a normalised index is scale-free).

## 4. When a result surprises you
Docstrings, comments and STATUS lines are claims, not facts. Before theorising about a surprising result:
1. List the few claims on its critical path that the explanation depends on (the update rule, the data split, the units, the config actually loaded).
2. Check each one in the running code: print or assert it in a short run, or find the test that pins it (`docmap.py pack <topic>` marks untested code). A claim with no test and no check is a hypothesis.
3. Fix the claim or the code, and leave the check behind as a test or an early assert.
