# Learnings: local-run-queue

Observations from use, written by the agents that used this skill; the strange-loop skill turns them into changes.
One line each: `- O<n> <date> [<kind>] <section>: <what happened, what would have helped> (<harness>, <context>)`.
Kinds: failure, friction, misled, missing, workaround, win, wish. ` ×N` = seen N times; ` → <version>` = resolved there.

## Open

## Resolved
- O5 2026-12-10 [failure] A lone job above the kill line is never stopped: on 2026-12-09 ports_cmp_spike ran alone at 13.5-15.5 GB for ~25 min against budget 10 / kill 12 (log: '!! ... alone measures 13.51 GB > kill 12 GB (not stopped)'); the person saw the Mac at ~15 GB. The kill line protects the machine, so it should apply to a single job too (stop or pause it, requeue with its measured peak as the estimate, and say so loudly), with an explicit per-job opt-out for jobs known to need more. (DendroGrad) → 0.4.0
- O4 2026-12-10 [friction] The driver exits ('QUEUE STOP ... cannot run now') when only blocked/stale jobs remain; jobs added afterwards with 'runq.py add' sit pending until someone runs 'start' again (cost ~15 min on 2026-12-10). Also 'add' with an existing pending job's name is refused, so changing a pending job's dependencies means editing its json by hand. Would help: 'add' starts or wakes the driver when it is not running (or prints a loud reminder), and 'add --replace' for pending jobs. (DendroGrad) → 0.4.0
- O3 2026-12-02 [friction] evals: ~51 s; 35 fixed sleeps (6.6 s) and real process trees in test_est_override_and_peak, test_admission_budget, test_kill_requeue; poll with wait_for instead of fixed sleeps (~5 s saved); do not parallelise its cases (ps checks) (claude-code, genome eval profile 2026-12-02) → 0.4.0
- O2 2026-11-14 [failure] A job that exits before its first memory sample records peak_gb 0 (runq.py:489-490) and runq.py:270 then estimates 0 GB, admitting a whole batch; docstring runq.py:19-21 says peaks only raise the estimate (eval grading 2026-11-14) → 0.3.0
- O1 2026-11-05 [wish] Steps 5 Watch: an agent waiting for the queue to end wrote 'while pgrep -f <driver.py>; do sleep; done', which matches its own shell's command line and never exits (lost ~4 h of notice). Add 'runq.py wait QDIR' (blocks until the driver pid exits, prints the summary) and tell agents to use it. (claude-code, simple_complex_v1) → 0.2.0
