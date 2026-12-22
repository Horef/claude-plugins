# Status
Updated 2026-12-22. Snapshot only - overwrite each session; history is in `docs/WORKLOG.md`, per-version detail in each unit's `CHANGELOG.md`.

One row per unit: version (from `plugin.json`), the latest verification only, what is still unverified, open observations (`loop.py status`, 2026-12-06). Judged cases (`evals/cases.md`) have never been graded blind in any unit; that is not repeated per row.

## Units
| Unit | Version | Last verified | Still unverified | Open obs |
|---|---|---|---|---|
| cluster-queue | 0.1.0 | 2026-12-11: `loop.py check` 0/0 (thin pointer to the clusterq repository; no code here) | judged cases not run; the tool itself is tested in Horef/clusterq (22 offline cases; one short ELSC run) | 0 |
| course-lecture-notes | 1.10.0 | 2026-12-01: eval exit 0 | - | 1 |
| docs-for-people | 0.1.0 | 2026-12-20: eval pass (`readme_check.py` on a good and failing READMEs); `loop.py check` 0/0 | the newcomer reader loop and the judged cases not run; never used on a real repo (first candidate: clusterq's README, owner-approved move into `docs/guide.md`) | 0 |
| gemini-consult | 0.2.1 | 2026-12-13: eval exit 0 (63 cases; evals refuse a visible Chrome and never ask the keychain, O1) | web backend never run on the live site (owner declined); paid key never called; the empty-HOME dialogs not re-checked (container run left to CI) | 0 |
| gui-design | 0.6.5 | 2026-12-13: eval pass (68 checks; `lint_ui.py --batch`, evals 88 s -> 81 s, O20) | mod panes cannot be seen by the agent | 1 |
| herdr-delegate | 0.23.0 | 2026-12-20: eval exit 0 (warm cases 9-15: prices from fake Copilot usage records and a fitted fake Codex window share, config override, keep-alive with no cold point, O53); `cache` on this Mac's records: Copilot Opus 5.5 life 8 min (cached 0.05, write 1.25 of input), Codex gpt-6.3-astra no cold point, keep-alive within 128 min, cached 0.058 [0.047, 0.073] of uncached | `warm` never run against a live helper; the Codex fit on one Mac's rollouts only (use elsewhere on the account lands in the window offsets); the real Copilot 1.0.11x path dialog of O48 not captured; direct mode for real on Kiro, Codex, Copilot | 4 |
| literature-research | 0.4.4 | 2026-12-08: eval 55/55 (literature files carry a Status line) | runner notes from 2026-11-14 (e.g. `lit.py fetch` writes PDFs relative to the cwd) not yet observations | 0 |
| local-run-queue | 0.4.1 | 2026-12-13: eval 17/17 (a lone job over the kill line fails at once, owner; `add` wakes the driver, `add --replace`); Torlio preferred where present | runq.py under real footprint load beyond the eval workloads | 0 |
| model-router | 0.52.1 | 2026-12-22: `claude plugin test` 284 pass (the opus and sonnet aliases mean 5.6); 0.52.0 on 2026-12-18: 284 pass, eval exit 0, `claude plugin validate` passes (ids the plan lacks are answered by name; a hand-off or a branch carries an unfinished plan into the new session, /clear starts clean (owner); `/router plans drop`) | the carry-over never run live (the test kit binds no session; a plugin-made swap is tested through `carriesPlan`); whether Team accounts' sec-default keeps `session.load` from mods; the Ladder row seen in the pane; helper ladders not bounded; live: two accounts syncing settings, a cluster job wake, the pane on phone | 0 |
| model-routing | 0.4.0 | 2026-12-01: eval exit 0 | tier table and rerun ladder drifted from `tiers.ts` (audit items 14, 16) | 0 |
| paper-premark | 1.6.0 | 2026-12-13: eval pass (palette from a profile: shipped default, `~/.config/paper-premark/profile.md` override, malformed fails loudly, O5) | `validate_marks.py` on a real DEVONthink extract; reading notes O2, O5 unconfirmed by use | 0 |
| project-foundations | 7.1.0 | 2026-12-22: eval 0 failures with ruff and pytest; claims check tried once on ten claims (light model: all 5 overstated ones reworded, none of 5 faithful ones rejected); 7.0: blind trial on clones of DendroGrad (three readers per version): 9.7 of 10 answers against 9.0, 30k characters to a reasoned choice of work against 46k; `find` 20 of 22 held-out questions against 1 (`docs/plans/foundations-7.md`) | the claims check's sharpened task text, and the check in a real write-up; a whole upgrade on another repository; beliefs and variants over months; the slow-test guard in a real project; `tests-triage` on a real project; not on a real Windows machine, nor on Python 3.11 | 0 |
| research-assistant | 0.7.0 | 2026-12-08: eval pass; open decisions get a line in STATUS's Waiting for the owner (judged case) | runner notes from 2026-11-14 (`ra.py status` hand-over with an unfilled audit, `## 60.` headings, `gate` writes without confirm) | 0 |
| research-writing | 0.11.1 | 2026-12-13: eval ok (acronyms-ok accepts commas, O40; evals 71 s -> 55 s in-process, O39) | 0.11.0 on the real pilot; reword tasks on a light model | 2 |
| scientific-figures | 7.6.1 | 2026-12-13: eval pass in a scratch venv (phase map default contrast 2.0, the owner's pick; raster as one path, nolint, O15/O16); 3 morphio figures not run | the morphio figures (CI) | 0 |
| session-status-line | 0.20.0 | 2026-12-20: 127 pass, eval exit 0 (Kiro, Copilot, Codex, agy read once per cadence for the whole Mac through a claimed shared file, extra per account, O23) | the claim between two real Claude Code processes, `ln` / `kill -0` through the mod sandbox (tests fake them); reminders landing mid-turn through `session.append` in a live chat; agy tier templates map to all agy groups (a guess); the tool on a Team account (sec-default); desktop app; idle compaction and the drop detector in a real chat | 1 |
| session-handoff | 0.1.2 | 2026-12-18: `claude plugin test` 20 pass (the new chat checks that a model-router plan came along before marking its steps, O5); 0.1.1 live in the terminal, owner: test steps 1-7 passed | a hand-off with a router plan open, live; 0.1.1's opening line not yet seen live; live steps 8-10 (refused load in the desktop app, helper chat, /handoff auto) left to use (owner); the Team account (sec-default) | 2 |
| strange-loop | 2.10.0 | 2026-12-13: eval pass (63 tests; adoption step 1 asks about a file it cannot place, O34; `check --base` audits uncommitted work, O33); size exception kept for good (owner) | the session-start hook in an installed session; `usage` cannot see claude.ai or other machines | 3 (2 ripe) |

## Genome-wide
| What | State |
|---|---|
| Checks | `loop.py check --base origin/main` 0/0 and `docmap.py check` 0 errors, 0 warnings (2026-12-13; decisions from 2026-12-13 name who decided) |
| CI | steps in `.github/ci.sh` (check.yml calls its stages); `bash .github/ci.sh --container` reproduces them in a Linux container: all stages passed on 2026-12-08, as on GitHub (model-router not run in both) |
| Marketplace | 17 plugins, all adopted; installed in the personal, uni and home accounts |
| Guide site (D13) | https://horef.github.io/claude-plugins/ from `site/`; owner guide for project-foundations at `project-foundations.html` |
| Reading budget | session start ~8.5k tokens (`docmap.py stats`, 2026-12-08: the code conventions added ~0.8k), under the 12k budget |

## Machine setup to remember
- Weekly launchd job `com.horef.genome-transcript-archive` (Sundays 12:00) archives genome session transcripts for the paper (E0). Remove when the paper work ends: `launchctl bootout gui/$(id -u)/com.horef.genome-transcript-archive` and delete its plist in `~/Library/LaunchAgents`.
- `gconsult` is a launcher in `~/.local/bin` that runs the newest installed gemini-consult copy.

## Waiting for the owner
- Two audit questions: 3-D and pie charts (research-writing vs scientific-figures), and the DEVONthink osascript fallback (literature-research allows it, course-lecture-notes and paper-premark forbid it).
- project-foundations O45 (invariants) and O49 (numeric-literal check): build only if a repo asks; a JS/TS indexer.
- Grade the judged-eval outputs from the 2026-11-14 pass blind once, as a baseline; act on that pass's audit and structure-review proposals (work folder, outside the repo); paper scoping (`paper/scope.md`).

## Next actions
- Use the skills; observations come from real work. Other projects upgrade to project-foundations 6.7.0 in their own sessions (owner, 2026-12-08).
- Shrink by moving, not cutting: when STATUS grows, history goes to WORKLOG and units' CHANGELOGs.

## Blockers
- None.
