# Changelog: local-run-queue

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 0.4.1 (2026-12-13)
- a lone job over the kill line fails at once, not retried (owner)

## 0.4.0 (2026-12-13)
- Torlio first where present (references/torlio.md); runq: kill line stops a lone job (requeue once with its peak, then failed), add --may-exceed, add --replace, add wakes the driver; evals poll instead of sleeping (O3, O4, O5)

## 0.3.1 (2026-11-15)
- Learning loop footer shortened to the self-contained template (restructure R2, owner-approved 2026-11-15, D12); skill-specific hints kept under '### Observations'.

## 0.3.0 (2026-11-15)
- Skip done_peaks when job exits unsampled; sync docstring and document sample_s (O2)

## 0.2.0 (2026-11-06)
- runq.py wait QDIR: block until the driver exits, print the summary, exit 0/3/4; SKILL Step 5 forbids pgrep loops (O1)

## 0.1.0 (2026-11-05)
- Created at the owner's request (2026-11-05) from the simple_complex_v1 A2-A6 queue (`tools/queue_mel_a2_a6.py`), generalised: `runq.py` (init, add, start detached, run, plan, status, set, stop, measure) with whole-tree private memory (macOS footprint; Linux PSS, untested here), admission by estimate, kill-and-requeue by measurement, estimates that learn from finished peaks, dependencies, dynamic job files, restart safety. Lessons it encodes: RSS vs private, the missed NEURON worker, smoke-run estimates twice the real peaks, a queue that died with its helper. `evals/run.py` 10 tests pass (macOS); judged cases written, not yet run blind (provisional).
