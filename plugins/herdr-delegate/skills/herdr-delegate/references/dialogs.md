# Dialogs and clean-up

Read when: `helpers.py prompt` exits 3, a Copilot approval ignores enter, or you clean up a helper. Added in 0.21.0 (O46, O48, O49, O50).

## `helpers.py prompt <name> ...`

It reads each screen with `hc read` and exits 0 when a known approval is waiting, 1 when none is, and **3** when the lead cannot or must not answer:

- **hc says blocked but no known prompt matched** (O48): prints `hc says blocked; no known prompt matched` and the screen. Read it (`hc read <name> --lines 40`) and decide; never take it for "no prompt". Copilot's path-permission dialog ("Permission is checked against the resolved target ... Do you want to allow this? 1. Yes 2. Yes, and remember these paths for this session") is detected in its known wordings, with or without the key-help line and when a narrow screen wraps the question; any numbered list that starts with "1. Yes" and has a "No" option counts as a prompt too.
- **Claude Code folder-trust dialog** ("Yes, I trust this folder", shown for a new git worktree; O46): reported as `NEEDS THE PERSON`. Do not answer it with `hc keys`: a lead in auto mode is refused (2026-12-05, person asleep, two helpers killed). Ask the person to answer it in the Herdr app, or kill the helper and launch it in a folder its account already trusts (a person present can trust the worktree's parent folder once, so later worktrees under it show no dialog).
- Other trust dialogs (agy "Do you trust the contents of this project?", Copilot "Confirm folder trust") stay the lead's to answer with `enter` (CLI quirks in SKILL.md).

## Copilot's paged approval (O50)

A long command shows "N more lines below · pgdn/space to view before approving". Enter and the digit keys are ignored until the whole command has been paged. `helpers.py prompt` prints this note. Press `hc keys <name> space` (several times; `hc read <name> --lines 30` between presses shows the next lines) until "more lines below" is gone, judge the whole command as in step 5, then `enter` on the option you chose. Paging also shows you the command you are approving: do not skip it to reach the option.

## `helpers.py kill <name>` (O49)

`hc kill` hangs up the terminal and ends its own program and foreground job; it does not sweep detached processes (hc's manual says so). A Claude helper's `python -` analysis script outlived its kill as an orphan (ppid 1, own process group, cwd in the removed worktree) and grew to 47 GB at 100% CPU for 2 h.

`kill` works in this order and prints one JSON line (`found`, `kept`, `stopped`, `survivors`, `scanned_worktrees`, `grace_seconds`):

1. **Find, before anything is stopped.** From `hc get <name>`: the terminal's shell and foreground pids and their descendants (by ppid, "tree"); processes in the same process groups ("group"); and every process whose cwd is inside the helper's worktree ("cwd": `lsof -a -d cwd` on macOS, `/proc/*/cwd` on Linux). The cwd scan covers the record's folder only when it is a **linked git worktree** (a helper in the main checkout shares that folder with you) and any `--worktree DIR` you pass (never `/` or the home folder).
2. **Spare**: the lead itself and its ancestors, every other live hc terminal's tree, and what you name with `--keep PID[,PID]` (with its descendants) or `--keep-match REGEX` (matched against the full command line: a pattern that also matches the helper's own command line spares its whole tree). Nothing outside the tree, its groups and the worktree is touched.
3. Its `helpers.py warm` keep-alive process, if one runs, gets SIGTERM first (`warmer_stopped` in the report; O52, `warming.md`). Then `hc kill <name>`, and the processes found (same pid and command, plus new descendants, group mates and cwd hits) get SIGTERM, a wait, then SIGKILL for the rest. The wait is `reap.grace_seconds` in the config (shipped 10; `--grace` overrides for one call): the time a process gets to flush and exit on TERM. It is a decision, not derived from a measurement, so it lives in the config and is printed in the report.
4. **Recheck.** What still runs (or started since) is printed in `survivors` and on stderr as `SURVIVORS ...`, exit 1. Stop them yourself or tell the person; do not report the helper as cleaned up.

`--dry-run` only prints what would be stopped. The lead's own long jobs that have their cwd in the helper's worktree are in the "cwd" set: start them elsewhere, or pass `--keep`. After a clean exit, `hc rm <name>`.
