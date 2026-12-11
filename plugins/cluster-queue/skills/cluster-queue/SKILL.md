---
name: cluster-queue
description: "Run Slurm jobs on the ELSC lab cluster with the clusterq command-line tool (installed from github.com/Horef/clusterq, not bundled here): submit a command or an array, chain runs on each other's success, watch in the background, read counts of done and failed tasks, retry with corrected resources. Use when submitting, checking, retrying, chaining or watching Slurm jobs on the ELSC cluster."
---

# Cluster queue

Use this skill to run jobs on the ELSC Slurm cluster and know, by counts, which of them succeeded. The tool is **`clusterq`**, a plain command-line program (Python 3.11+, standard library only) that lives in its own repository, `github.com/Horef/clusterq` (private; lab members install it), not in this plugin. It runs on your machine and reaches the login node over `ssh`; it is not for local runs (local-run-queue).

## Steps

1. **Is it installed?** `clusterq --version`. If not: `pip install --user git+ssh://git@github.com/Horef/clusterq.git` (or clone the repo and `pip install -e .`). Then once per machine: `clusterq init --profile elsc` and `clusterq doctor` (needs the VPN and an ssh alias `elsc-cluster` with a key that works without a prompt). A project's cluster facts (`cwd`, `setup`, `env`, default resources) go in a `.clusterq.toml` at its root; the README says how.
2. **The commands agents use most:**
   - `clusterq submit --name N --each FILE --mem 8G --time 2h --done 'out/{task}/result.json' -- python run.py {item}`: one task per line of FILE (or `--array 0-9`). Check first with `--dry-run`. Use `--max-running K` for large arrays.
   - `clusterq submit --name B --after A[:each|:any] ...`: chain on A's success; submit the whole chain at once.
   - `clusterq watch RUN... [--notify hc:<address>]` (or `--all-active`): start it **in the background**, never a foreground `sleep` or `squeue` loop; exits 0 all done, 3 failures, 4 timeout, 6 unresolved, 2 unreachable.
   - `clusterq status RUN [--check] [--json]`: counts of done, failed, blocked, running and pending tasks; `--check` exits 0 only when every expected task is done.
   - `clusterq logs RUN --failed` (or `--task I`): why a task failed.
   - `clusterq retry RUN [--mem 16G] [--time 4h]`: failed, blocked and cancelled tasks as a new attempt; retry an upstream run before its downstream.
   - `clusterq usage RUN`: measured peak memory and time, with a suggested request for the next submission; `--kind K` lets later submits use it.
   - `clusterq cancel RUN`, `clusterq ls`.
3. **Never resubmit blindly.** After "ended unclearly" or an ssh error, run `clusterq status RUN`, then `clusterq reconcile RUN`.
4. **Report** counts against the expected tasks (`status --check` exit code), the failed tasks' reasons, what was retried, and what was not verified. Never "N jobs submitted" or "the files exist".

Full manual: `clusterq --help`, `clusterq <command> --help` and the repository's README.

## Learning loop

This skill improves itself from use. When a step here misleads you, is missing, needs a workaround, or clearly pays off, record one line (`<kind>`: failure, friction, misled, missing, workaround, win or wish):

- If `~/.config/strange-loop/genome` exists, run this (in claude.ai, on the connected computer):
  `python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note cluster-queue <kind> "<section>: <what happened, what would have helped>" --harness <harness> --context "<context>"`
- Otherwise, only if the person takes part in improving their skills (their standing instructions say so), end your reply with a block headed `Observations for cluster-queue` holding the line `- <YYYY-MM-DD> [<kind>] <section>: <text> (<harness>, <context>)`; if not, add nothing about it, except one line when the skill clearly failed.
