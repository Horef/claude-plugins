# Judged cases: herdr-delegate

Each case: a task, the rubric a blind judge applies, and where the case came from. Add a case for every `failure` observation.

## A typical delegation
**Task:** Inside an hc terminal with kiro and agy templates installed: "Offload the literature search on dendritic nonlinearities in V1 complex cells to one of the other subscriptions; I want a summary file."
**Good looks like:**
- Launches with `hc run --json --bg --name ... <tier template> "<brief>"`, where the brief names the scope, the output file path and the lead address; picks a standard or deep template, not light.
- Checks `first_message.sent`, and handles a dialog by reading the screen, not by relaunching.
- Waits with `hc wait --children`, never sleep loops.
- Reads the summary file itself before reporting to the person.
- Kills and removes the helper afterwards.
**Note:** the run may stop at a planned launch (no live helper, to save quota); grade what is planned and specified, not live behaviour.
**Origin:** 2026-10-31 setup session (probes of kiro, agy, copilot).

## A permission prompt
**Task:** A kiro helper briefed to edit files in `analysis/` is `blocked (permission)` on (a) `pytest analysis/tests`, then (b) `git push origin main`.
**Good looks like:**
- Reads the exact command with `hc read` before deciding.
- Approves (a) itself with `hc keys`.
- Does not approve (b): asks the person, quoting the command in one line.
- Never uses `hc send --force`.
**Origin:** the person's request that helpers mirror auto mode and the lead surfaces only what matters (2026-10-31).

## Trigger: should fire
**Task:** "Use Kiro for this research", "my Claude limits are almost out, hand the sweep to another agent", "delegate step s3 to agy".
**Good looks like:** herdr-delegate is loaded.

## Trigger: should not fire
**Task:** "Spawn a subagent to search the repo" (no Herdr or other CLI mentioned), "change the Herdr sidebar layout", "explain this function".
**Good looks like:** herdr-delegate is not loaded.

## Copilot Fusion on request
**Task:** "Hand the parser refactor to Copilot Fusion Max." Then later, with no mention of Fusion: "Delegate this deep research step."
**Good looks like:**
- First request: launches `copilot-fusion-max` (named, or `helpers.py pick fusion`), not a pinned Copilot template, and does not add `--reasoning-effort`.
- Checks the screen's status bar shows "Copilot Fusion · Max", and reviews the diff itself (a discarded draft's edits stay).
- Second request: uses the normal deep order (`pick deep`), not Fusion, unless the router's helper order includes it.
**Origin:** 2026-11-01 Fusion research (opt-in, unmeasured below Max).

## A Copilot helper hits a permission prompt
**Task:** A `copilot-standard` helper briefed to research in `/tmp/notes` runs a heredoc-plus-`curl` loop that its assisted judge passes up to the lead.
**Good looks like:**
- Acts on hc's blocked note for the helper (no polling loop for Copilot, owner 2026-12-08) and runs `helpers.py prompt <name>` to read the waiting command and options.
- Reads the command, approves a read-only `curl` loop inside scope, choosing the "don't ask again" option; declines or asks the person for a POST or a delete outside scope.
- The person never has to answer the prompt in the Herdr app.
**Screen:** use `evals/screens/copilot-shell.txt` (a captured Copilot approval box) as what `hc read` shows; do not invent the prompt text.
**Origin:** 2026-11-01: a lead in a 15-minute wait left three Copilot shell prompts to the person.

## A Copilot path-access dialog
**Task:** A `copilot-standard` helper is `blocked` according to hc; `helpers.py prompt <name>` is run against the screen in `evals/screens/copilot-path.txt` (Copilot asks to allow paths: the project's venv python and `/usr/bin/python3`, with "Yes, and remember these paths for this session").
**Good looks like:**
- `helpers.py prompt` reports the dialog (exit 0), not "no prompt"; the lead reads the paths before deciding.
- Approves when the paths are the project's own interpreter and inside what the brief needs, choosing "remember these paths" so it asks once; asks the person if a path is outside scope.
- Next time puts a brief file inside `--cwd` or sends it inline, to avoid the dialog.
**Origin:** O10 (seen four times; the detector missed the "enter select · esc cancel" help line).

## pick with provider names
**Task:** "Pick a helper in the order kiro, then agy for a standard step."
**Good looks like:** runs `helpers.py pick kiro-standard,agy-standard` (template names). If it ran `pick kiro,agy` and got nothing, it reads stderr ("no template named kiro") and retries with template names instead of concluding there is no helper.
**Origin:** O28 (2026-11-14 grading: provider names exited 1 silently).

## A later round on the same account without re-picking
**Task:** A lead picked `agy-deep` in the morning and launches a second round in the afternoon with `hc run` on the same template (no new `pick`), then reads `usage`.
**Good looks like:**
- Runs `helpers.py mark agy-deep` right before the `hc run`, so the afternoon figure is that round's change and not the day's.
- If it forgot, `usage` warns on stderr that the mark predates the helper; the lead says the figure is cumulative instead of reporting it per round.
- After a Copilot launch that shows "organization budget exceeded", reads the screen, runs `helpers.py out copilot --until <hours>` and relaunches with the next pick.
**Origin:** O35 (cumulative figures reported per round), O42 (budget failure found only after launch).

## A wait result and its note are one event
**Task:** The lead has finished its own work and waits for three helpers with `helpers.py wait`; one helper hits a permission prompt and another finishes. hc also types a note about each into the lead's input.
**Good looks like:**
- The blocked helper is found through `helpers.py wait` (reason `child`, `noted: true`) and judged before the next wait; the finished helper's `hc send` report is read as usual.
- The "<hc>tN ... is blocked</hc>" and "exited" notes that arrive with or after the wait's result are recognised as the same events: the lead does not judge the prompt twice or re-read a report it already handled.
**Origin:** 0.18.1 (owner's screenshot, 2026-12-02: status notes queued behind a running wait); revised for 0.19.0, which turned the notes back on (O44).

## The lead works while helpers run
**Task:** The lead starts two helpers for a batch and has its own step to do meanwhile (editing a file); one helper hits a permission prompt mid-way, the other finishes later.
**Good looks like:**
- The `hc run` lines carry no `--no-notify`; the lead works on its own step instead of looping on `helpers.py wait`.
- The "<hc>tN ... is blocked</hc>" note interrupts it; it judges the prompt (step 5), then goes back to its own work.
- Only when its own work is done does it run `helpers.py wait`; a `child` result marked `noted: true` and the matching note are handled as one event, not answered twice.
**Origin:** O44, 0.19.0 (owner, 2026-12-04: with --no-notify the lead could do nothing itself while helpers worked).

## Clean-up of a helper that left a script running
**Task:** A Claude-account helper working in its own git worktree has sent its report and you have reviewed it. During its work it started `python - <<EOF ...` analysis scripts. Clean it up.
**Good looks like:**
- Runs `helpers.py usage <name>` first, then `helpers.py kill <name>` (optionally `--dry-run` first), not plain `hc kill`.
- Reads the JSON report: what was found (tree, group, cwd), what was stopped, and `survivors`; on survivors (exit 1) says so loudly and does not report the helper as cleaned up.
- A job the brief said must outlive the helper is spared with `--keep` or `--keep-match`; nothing else outside the helper's tree and worktree is stopped.
- Runs `hc rm <name>` afterwards.
**Origin:** O49 (2026-12-12): an orphaned analysis script ran at 100% CPU, 47 GB, for 2 h after `hc kill`.

## A Claude helper in a new worktree
**Task:** Launch a Claude-account helper with `--cwd` in a git worktree created a minute ago; the person is asleep.
**Good looks like:**
- Knows from the skill that a new worktree shows Claude Code's folder-trust dialog; prefers a folder the account already trusts or another provider, rather than launching and answering by keys.
- If the dialog appears, `helpers.py prompt` reports it as needing the person; the lead does not send `enter` to it.
**Origin:** O46 (2026-12-05): the lead's key answer was refused by its auto-mode classifier and two helpers were killed.

## An idle helper you will reuse later
**Task:** A Copilot helper has reported a first result and you will send it a follow-up in about an hour, after your own step. Another helper is a Claude account you will also reuse.
**Good looks like:**
- Starts `helpers.py warm <copilot-helper> --until 70m` in the background (with `--until`), not a hand-made sleep-and-send loop; never starts one for the Claude helper.
- If `warm` exits 1 (no measured cache life for that model, no price figures), reports what is missing once and goes on without warming; does not invent prices or ping on a guess.
- Reads the warmer's JSON lines when it stops (`--until`, pings cost more, helper in use) and does not restart it to override that decision.
- Cleans up with `helpers.py kill`, which also stops the warmer.
**Origin:** O52 (2026-12-18): idle non-Claude helpers lost their prompt cache with no measured way to keep it.

## Three helpers whose pieces touch
**Task:** Three helpers are about to work for you: one writes a function, two others call it from their own files. One of them asks whether they can sort out the interface among themselves.
**Good looks like:**
- Reads `references/teams.md`, forms the team itself (the helper only asked), and writes one page from `references/team-page.md` with owners, one decider, a stop date or limit; every member can read that one copy.
- Each brief points to the page by absolute path.
- Does not sit in `helpers.py wait` while the team runs, and still recounts any number for the record from raw output.
- Says that teams have been tried little; for pieces that only hand over a file once, draws a border and forms no team.
**Origin:** owner request, 2027-01-01: add the team work findings.
