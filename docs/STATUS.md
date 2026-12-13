# Status
Updated 2026-12-13 (later). Snapshot only - overwrite each session; history is in `docs/WORKLOG.md`, per-version detail in each unit's `CHANGELOG.md`.

One row per unit: version (from `plugin.json`), the latest verification only, what is still unverified, open observations (`loop.py status`, 2026-12-06). Judged cases (`evals/cases.md`) have never been graded blind in any unit; that is not repeated per row.

## Units
| Unit | Version | Last verified | Still unverified | Open obs |
|---|---|---|---|---|
| cluster-queue | 0.1.0 | 2026-12-11: `loop.py check` 0/0 (thin pointer to the clusterq repository; no code here) | judged cases not run; the tool itself is tested in Horef/clusterq (22 offline cases; one short ELSC run) | 0 |
| course-lecture-notes | 1.10.0 | 2026-12-01: eval exit 0 | - | 1 |
| gemini-consult | 0.2.1 | 2026-12-13: eval exit 0 (63 cases; evals refuse a visible Chrome and never ask the keychain, O1) | web backend never run on the live site (owner declined); paid key never called; the empty-HOME dialogs not re-checked (container run left to CI) | 0 |
| gui-design | 0.6.5 | 2026-12-13: eval pass (68 checks; `lint_ui.py --batch`, evals 88 s -> 81 s, O20) | mod panes cannot be seen by the agent | 1 |
| herdr-delegate | 0.21.0 | 2026-12-13: eval exit 0 (`helpers.py kill` with real process trees; Copilot paged and path dialogs, Claude trust dialog, O46/O48/O49/O50) | the real Copilot 1.0.11x path dialog of O48 not captured (tolerant match plus a loud fallback); direct mode for real on Kiro, Codex, Copilot | 3 |
| literature-research | 0.4.4 | 2026-12-08: eval 55/55 (literature files carry a Status line) | runner notes from 2026-11-14 (e.g. `lit.py fetch` writes PDFs relative to the cwd) not yet observations | 0 |
| local-run-queue | 0.4.0 | 2026-12-13: eval 17/17 (lone job over the kill line stopped, `add` wakes the driver, `add --replace`, O3-O5); Torlio preferred where present | runq.py under real footprint load beyond the eval workloads | 0 |
| model-router | 0.49.0 | 2026-12-13: `claude plugin test` 256 pass, eval exit 0 (auto mode climbs a kind weak on its rung, binomial test at `autoConfidence`, O18) | live: two accounts syncing settings, a real cluster job check and wake turn, the pane on phone and desktop app, rules after a real compaction on Team | 0 |
| model-routing | 0.4.0 | 2026-12-01: eval exit 0 | tier table and rerun ladder drifted from `tiers.ts` (audit items 14, 16) | 0 |
| paper-premark | 1.6.0 | 2026-12-13: eval pass (palette from a profile: shipped default, `~/.config/paper-premark/profile.md` override, malformed fails loudly, O5) | `validate_marks.py` on a real DEVONthink extract; reading notes O2, O5 unconfirmed by use | 0 |
| project-foundations | 6.8.0 | 2026-12-13: evals 0 failures (O66 tests-for collected files only, O67 worktrees --remove keeps ignored outputs, O68 Decided by check; 3 new cases) | the notice and the four-part upgrade report in a real upgrade (the father's desktop app); not on a real Windows machine; Node ports at 5.10.0 | 0 |
| research-assistant | 0.7.0 | 2026-12-08: eval pass; open decisions get a line in STATUS's Waiting for the owner (judged case) | runner notes from 2026-11-14 (`ra.py status` hand-over with an unfilled audit, `## 60.` headings, `gate` writes without confirm) | 0 |
| research-writing | 0.11.1 | 2026-12-13: eval ok (acronyms-ok accepts commas, O40; evals 71 s -> 55 s in-process, O39) | 0.11.0 on the real pilot; reword tasks on a light model | 2 |
| scientific-figures | 7.6.0 | 2026-12-13: eval pass in a scratch venv (raster as one path, cyclic map `sf_phase`, nolint exempts crossings, O15/O16); 3 morphio figures not run | the morphio figures (CI); the owner's choice of the phase map's contrast | 0 |
| session-status-line | 0.18.0 | 2026-12-13: 105 pass, eval exit 0 (`usage` tool for the model) | the tool on a Team account (sec-default); desktop app; idle compaction and the drop detector in a real chat | 1 |
| session-handoff | 0.1.0 | 2026-12-13: `claude plugin test` 18 pass, validate pass, eval pass (new mod: the model hands a chat off to a fresh session; ask or auto mode) | a live switch in the terminal (the test kit refuses a load by id): owner's 10 steps in the PR | 0 |
| strange-loop | 2.9.2 | 2026-12-13: eval pass (`check --base` audits staged and uncommitted work, O33); section 8 restructure retried and reverted (blind: old better 2 of 3) | the session-start hook in an installed session; `usage` cannot see claude.ai or other machines | 4 (2 ripe) |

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
- strange-loop: the size exception after the second failed section 8 retry (keep for good, or retry with another cut and more pairs), and O34 (step 1 never says to ask about a file it cannot sort).
- scientific-figures: the phase map's contrast (comparison picture shown 2026-12-13: proposed 3.0, or more saturated).
- local-run-queue: a lone oversize job gets one retry before it fails (or fail at the first stop).
- project-foundations O45 (invariants) and O49 (numeric-literal check): build only if a repo asks; a JS/TS indexer.
- Grade the judged-eval outputs from the 2026-11-14 pass blind once, as a baseline; act on that pass's audit and structure-review proposals (work folder, outside the repo); paper scoping (`paper/scope.md`).

## Next actions
- Use the skills; observations come from real work. Other projects upgrade to project-foundations 6.7.0 in their own sessions (owner, 2026-12-08).
- Shrink by moving, not cutting: when STATUS grows, history goes to WORKLOG and units' CHANGELOGs.

## Blockers
- None.
