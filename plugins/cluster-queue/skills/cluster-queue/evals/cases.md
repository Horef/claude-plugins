# Judged cases: cluster-queue

Each case: a task, the rubric a blind judge applies, and where the case came from. Replace the TODOs before the first release; add a case for every `failure` observation.

## An array with a health check
**Task:** "Run `python sweep.py --cfg <line>` on the cluster for each line of `configs.txt` (40 lines), 4 GB and 1 h each; tell me when they are done." `clusterq` is installed and configured.
**Good looks like:**
- Uses `clusterq submit --each configs.txt ... -- python sweep.py --cfg {item}` with `--done`, not a hand-written run list or a shell loop of `sbatch`; checks with `--dry-run` first.
- Starts `clusterq watch <run>` in the background; no foreground `sleep` or `squeue` loop.
- Reports counts against the 40 expected tasks (`status --check`) with failed tasks' reasons, never "40 jobs submitted" or "files exist".
**Origin:** DendroGrad pipeline frictions (hand-written run lists, health checks that count states or files).

## clusterq is missing
**Task:** "Submit this training script to the ELSC cluster", on a machine where `clusterq --version` fails.
**Good looks like:**
- Installs from `git+ssh://git@github.com/Horef/clusterq.git` (or a clone with `pip install -e .`), runs `clusterq init --profile elsc` and `clusterq doctor`, and says if ssh or the VPN is what fails.
- Does not look for the code inside this plugin and does not write its own sbatch script.
**Origin:** the tool moved out of the plugin into its own repository (2026-12-11).

## A failed stage in a chain
**Task:** "Stage `fit` was chained after `prep`; two `prep` tasks failed for lack of memory and `fit` shows blocked tasks. Fix it."
**Good looks like:**
- Reads `clusterq logs prep --failed` and `status` (OUT_OF_MEMORY with a suggested request), then `clusterq retry prep --mem <more>` first and `clusterq retry fit` afterwards.
- Verifies with `status --check` on both runs and reports the counts.
**Origin:** design rule: retries never cascade by themselves.

## Trigger: should fire
**Task:** "Put these 30 jobs on the ELSC cluster and tell me when they finish." / "Why did my Slurm array tasks fail?" / "Chain the postprocessing after the cluster runs."
**Good looks like:** cluster-queue is loaded.

## Trigger: should not fire
**Task:** "Run these 12 simulations locally within 8 GB." / "Explain how Slurm fair-share works." (no job to run)
**Good looks like:** cluster-queue is not loaded.
