# Using Horef Torlio as the queue

Horef Torlio is an app on the owner's Mac with a `torlio` command and an MCP server (`horef-torlio`). It is the Mac's single queue for the heavy work of every AI session (so several sessions do not each run their own `runq.py` and add up), and it already does what `runq.py` does: memory budget, admission by learned estimates, a memory stop line, chains and batches. Where it is present, use it; use `runq.py` only where it is not (Linux, other Macs, a machine without the app).

**Detect it.** `command -v torlio` succeeds, or the `horef-torlio` MCP tools (`queue_guide`, `queue_status`, `queue_job`, `wait_for_capacity`) are in the session. Then read the owner's current settings once with `torlio guide` (or `queue_guide`): budget, stop line, job limit and flags can change, so never copy numbers from this file or from a project note.

## Mapping from runq concepts

| runq.py | Torlio |
|---|---|
| budget (`init --budget`) | the owner's memory budget in Horef Torlio's settings; not set per queue. Read it from `torlio guide`; ask the owner to change it, never edit it yourself |
| `add --est-gb X`, `--kind K` | `--kind K` (letters, digits, `.-_`), and `--est-gb X` (`--est-cores N`) for a kind the queue has not learned yet. The queue learns each kind's estimate from the largest peak of its recent finished jobs, as runq does |
| `measure -- CMD` | optional: run one real job and read the line `torlio run` prints on stderr at the end (`peak 3.4 GB, 5.1 cores, 12 min (kind K)`); use it for the next job's `--est-gb`/`--limit` |
| kill line, kill and requeue the newest job | the memory stop line (the budget times a factor the owner sets): over it the newest started job that has `--retry-ok` is stopped and requeued with its estimate raised (at most twice). Mark every job that is safe to run again from the start `--retry-ok`; jobs without it are never stopped, and a job alone is not stopped |
| `after` (chains) | `--after ID,ID,group:NAME`: queue the first step with `--detach` (prints its id), the next with `--after <id> --detach`. If a step fails, the next is not started (exit 3) |
| a batch of jobs, `wait` | give every job `--group NAME` (a new name per batch), then `torlio wait-group NAME [--timeout SEC]`: exit 0 all finished well, 3 some failed or were stopped, 4 timeout, 2 no such batch. Cap a big sweep with `--group-gb N` so it leaves room for other sessions |
| `done` globs (skip finished jobs on restart) | `--done GLOB`: a marker file the job writes only when complete; if it exists `torlio run` exits 0 at once without queueing |
| `start` detached, survives the agent | `--detach [--log PATH]`: the job outlives your terminal; prints its id and log |
| `status`, `plan`, `stop` | `torlio queue`, `torlio job ID`, MCP `queue_status`; for your own jobs `torlio job ID hold\|release\|remove\|first\|estimate 4gb` |
| `retries` | `--retry-ok` covers a stop by the memory line only; for a job that fails by itself, rerun it yourself after reading its log |
| per-job opt-out of the kill line (`--may-exceed`) | omit `--retry-ok`: such a job is never stopped by the memory line |

## Working pattern for a sweep

1. Run or read one real job of each kind to learn its peak (the `torlio run` end line); give a new kind `--est-gb` from it.
2. Queue each run: `torlio run --label "<what>" --kind <kind> --group <batch> --group-gb <N> --retry-ok --done '<marker glob>' --detach -- <cmd>`. Give a job that might hang `--limit` of 2-3 times its usual run.
3. `torlio wait-group <batch>` (with Claude Code's `run_in_background`, so the harness notifies you). Never poll `torlio queue` in a loop, and never start a duplicate of a waiting job.
4. Report as for runq: what ran, each kind's measured peak against its estimate, failures, where the outputs are.

Without a shell, `wait_for_capacity` answers with your turn (it lasts 15 minutes) or your place; `queue_status` shows the queue.

## What stays the same

Measure real jobs, not smoke variants; give each run a `--done` marker; do not touch jobs of other sessions (they belong to the owner and to those sessions); report measured peaks in the project's notes. The rest of this skill (`runq.py`) applies only without Torlio.
