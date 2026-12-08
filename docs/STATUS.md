# Status
Updated 2026-12-08. Snapshot only - overwrite each session; history is in `docs/WORKLOG.md`, per-version detail in each unit's `CHANGELOG.md`.

One row per unit: version (from `plugin.json`), the latest verification only, what is still unverified, open observations (`loop.py status`, 2026-12-06). Judged cases (`evals/cases.md`) have never been graded blind in any unit; that is not repeated per row.

## Units
| Unit | Version | Last verified | Still unverified | Open obs |
|---|---|---|---|---|
| course-lecture-notes | 1.10.0 | 2026-12-01: eval exit 0 | - | 1 |
| gemini-consult | 0.2.0 | 2026-12-06: eval exit 0 (56 cases); live api (free key, gemini-4-hydrogen) and a messenger round trip | web backend never run on the live site (owner declined); paid key never called | 1 (O1: evals opened a visible Chrome under an imitated CI) |
| gui-design | 0.6.3 | 2026-12-08: eval pass (headless Chrome never asks the OS keychain) | mod panes cannot be seen by the agent | 2 |
| herdr-delegate | 0.20.1 | 2026-12-06: eval exit 0 | direct mode for real on Kiro, Codex, Copilot; agy print mode outside the allowlist; Fusion quality below Max | 4 |
| literature-research | 0.4.4 | 2026-12-08: eval 55/55 (literature files carry a Status line) | runner notes from 2026-11-14 (e.g. `lit.py fetch` writes PDFs relative to the cwd) not yet observations | 0 |
| local-run-queue | 0.3.1 | 2026-11-15: eval exit 0 | - | 1 |
| model-router | 0.48.0 | 2026-12-01: `claude plugin test` 250 pass, eval exit 0 | live: two accounts syncing settings, a real cluster job check and wake turn, the pane on phone and desktop app, rules after a real compaction on Team | 1 |
| model-routing | 0.4.0 | 2026-12-01: eval exit 0 | tier table and rerun ladder drifted from `tiers.ts` (audit items 14, 16) | 0 |
| paper-premark | 1.5.1 | 2026-11-15: eval exit 0 | `validate_marks.py` on a real DEVONthink extract; reading notes O2, O5 unconfirmed by use | 1 |
| project-foundations | 6.7.1 | 2026-12-08: evals 0 failures (warning groups, fix_as_errors, notice via installed_plugins.json, changes.md covers every release); design reviewed by Gemini 4 Neon | the notice and the four-part upgrade report in a real upgrade (the father's desktop app); not on a real Windows machine; Node ports at 5.10.0 | 0 |
| research-assistant | 0.7.0 | 2026-12-08: eval pass; open decisions get a line in STATUS's Waiting for the owner (judged case) | runner notes from 2026-11-14 (`ra.py status` hand-over with an unfilled audit, `## 60.` headings, `gate` writes without confirm) | 0 |
| research-writing | 0.11.0 | 2026-11-17: eval exit 0; tried on a pilot copy | 0.11.0 on the real pilot; reword tasks on a light model | 3 |
| scientific-figures | 7.5.2 | 2026-12-01: eval NOT RUN here (no matplotlib); CI runs it with MorphIO | a local venv run on the Mac | 1 |
| session-status-line | 0.17.1 | 2026-12-03: 96 pass, eval exit 0 | desktop app; idle compaction and the drop detector in a real chat; a fresh machine without helpers | 1 |
| strange-loop | 2.9.1 | 2026-12-08: eval pass (artifact version checks find every installed copy; changes tagged auto/do/offer) | the session-start hook in an installed session; `usage` cannot see claude.ai or other machines | 4 (1 ripe) |

## Genome-wide
| What | State |
|---|---|
| Checks | `loop.py check --base origin/main` 0/0 and `docmap.py check` 0 errors, 0 warnings (2026-12-08; was 18 warnings) |
| CI | every unit's `evals/run.py` (exit 2 = not run, exit 1 fails) plus both checks; green on PRs #176-#182 |
| Marketplace | 15 plugins, all adopted; installed in the personal, uni and home accounts |
| Guide site (D13) | https://horef.github.io/claude-plugins/ from `site/`; owner guide for project-foundations at `project-foundations.html` |
| Reading budget | session start ~8.5k tokens (`docmap.py stats`, 2026-12-08: the code conventions added ~0.8k), under the 12k budget |

## Machine setup to remember
- Weekly launchd job `com.horef.genome-transcript-archive` (Sundays 12:00) archives genome session transcripts for the paper (E0). Remove when the paper work ends: `launchctl bootout gui/$(id -u)/com.horef.genome-transcript-archive` and delete its plist in `~/Library/LaunchAgents`.
- `gconsult` is a launcher in `~/.local/bin` that runs the newest installed gemini-consult copy.

## Waiting for the owner
- CI's conditions for this repo: run the workflow's steps in a Linux container (Docker is installed but not running). Not set up; `fix_as_errors` is on (2026-12-08).
- Two audit questions: 3-D and pie charts (research-writing vs scientific-figures), and the DEVONthink osascript fallback (literature-research allows it, course-lecture-notes and paper-premark forbid it).
- strange-loop O31: retry the section 8 restructure (O30) as O31 proposes, or keep the size exception.
- project-foundations O45 (invariants) and O49 (numeric-literal check): build only if a repo asks; a JS/TS indexer.
- Grade the judged-eval outputs from the 2026-11-14 pass blind once, as a baseline; act on that pass's audit and structure-review proposals (work folder, outside the repo); paper scoping (`paper/scope.md`).

## Next actions
- Use the skills; observations come from real work. Other projects upgrade to project-foundations 6.7.0 in their own sessions (owner, 2026-12-08).
- Shrink by moving, not cutting: when STATUS grows, history goes to WORKLOG and units' CHANGELOGs.

## Blockers
- None.
