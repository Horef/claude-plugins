# Work log
Newest first. Each entry: what changed, how it was verified, what's next. Never edit or delete past entries.
Earlier months: `docs/worklog/YYYY-MM.md`.

## 2026-12-04 - 2026-12-04: herdr-delegate 0.19.0

Owner: with `--no-notify` (0.18.1) the lead could do nothing itself while helpers ran; it had to stay in the `helpers.py wait` loop to catch blocked helpers (O44). Now helpers launch with hc's notes on, so a blocked or exited helper interrupts the lead, and `wait` is for when the lead has nothing else to do. Live check (two `sh` children): an hc note reaches the lead's input with the next tool result but does NOT end `hc wait <lead>`, so `wait` still ends on child news; children whose record has `notify: true` are reported `noted: true`, and SKILL.md step 4 says the note and the wait result are one event. Copilot (no status, no notes): `helpers.py prompt` between the lead's own steps. Commands: `loop.py eval herdr-delegate` exit 0 (wait_cases 8 new), `loop.py check --base origin/main` 0/0, `docmap.py check` 0 errors (20 earlier warnings), `git diff --check` clean. The 0.18.1 judged case "Helpers launch without status notes" now describes old behaviour; revise it in its own commit.

## 2026-12-03 - 2026-12-03 (later): session-status-line 0.17.1; agy argon-low -> carbon-low

Owner (screenshot after reload): Kiro 56% and Copilot 14% had no ⚠. Cause: pace waits for 10% of a window, 3 days of a month. Now at most a day (5h and 7d unchanged), O21. New render test failed on 0.17.0. Commands: `claude plugin test` 96 pass, `loop.py eval session-status-line` exit 0, `loop.py check --base origin/main` 0/0.
Machine: the owner's custom agy helper gemini-4-argon-low (no longer offered) replaced by gemini-4-carbon-low in ~/.config/herdr-delegate/helpers.json; `helpers.py render` wrote agy-gemini-4-carbon-low and removed the argon template.

## 2026-12-03 - 2026-12-03: session-status-line 0.17.0

Owner: pace estimate (⚠) for the other accounts too; the warmer "unreliable" overnight (two chats, ∞ in the options row, both lapsed by morning). Diagnosis: both were Every-chat warmers, which rest 12h after the last message (last message 16:50, rest ~04:50, then the mod's idle compaction); 'For ∞' was lit for them only because an Every-chat warmer also has no end time (O19, O20). Not a Claude Code regression.
- ⚠ time-to-limit on the helpers row: other Claude accounts, Codex, agy groups, Argon (week), Kiro/Copilot (month before the reset); a spent budget shows none (O18).
- Every chat rests after 12h (default), 24h, any span >= 1h or never: `warm every-chat for <span>|forever`, options row `rests after 12h 24h ∞` (owner's choice).
- ∞ lit only for a warmer set to forever (new test fails on the old line).
Commands: `claude plugin test plugins/session-status-line` 95 pass; `loop.py eval session-status-line` exit 0; `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors; `claude plugin validate` passes. One Render expectation (Argon now carries ⚠3d6h) changed in its own commit.
Next: install 0.17.0 in both accounts; owner picks `every-chat forever` (or 24h) in the options row.

## 2026-12-02 - 2026-12-02 (end): herdr-delegate 0.18.1

Owner (screenshot): hc status notes pile up behind `helpers.py wait` and are useless. Launch line now `hc run --no-notify`; live check: a --no-notify child's `hc send` and its exit both reached `wait`, no note typed. `wait` itself unchanged (a sender-less message is also how the person types: evals/wait_cases.py case 4). Commands: `loop.py eval herdr-delegate` exit 0, `loop.py check --base origin/main` 0/0.

## 2026-12-02 - 2026-12-02 (later): simple_complex_v1 tests 20 min -> 74 s; 6.2.1, 6.2.2

Owner: push test-tiers, upgrade its docmap to 6.2, try thread limit and xdist, then finish the tests and merge freely; at most 8 of 12 cores locally.
- simple_complex_v1 PR #1 (merged): slow tier, docmap 6.2.1, report_from_summary moved to a torch-free module (CI had failed since 1 Dec: ruff on the docmap copy, then a torch import in a "no torch" test). PR #2 (merged): fast tier on 8 xdist workers, one thread each, 173 s -> 74 s; load-flaky tests fixed by a Kiro helper (Opus 5.5, 8.57 credits): device='auto' picked MPS under load.
- project-foundations 6.2.1 (PR #169): docmap package passes ruff --select F (11 star re-exports, 1 unused variable); eval case fails on 6.2.0. 6.2.2: testing.md capped workers, thread pin, pinned devices.
- Commands: `loop.py eval project-foundations` exit 0; `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors; scv1 CI green on both PRs; scv1 fast tier 1110 passed in 74 s, slow tier 160 passed in 357 s on 4 workers.
- Not verified: the 2-thread "26 failures" (not reproducible on a clean tree; likely my docmap swap mid-run).

## 2026-12-02 - 2026-12-02: O45/O49 reworked, test tiers, parallel evals

Owner: solve the problems behind O45 (docs claimed behaviour the code lacked) and O49 (a task constant in general code) without the first-proposed mechanisms; talk ideas with Neon (prose only); test suites take ~10 min, make them fast, and make that part of foundations retrofit/upgrade.
- Design: two prose rounds with agy Gemini 4 Neon high (0.3 % of the weekly Gemini limit); dropped invariant tags, docstring-claim coverage, literal provenance, constant duplicates, AST field lifecycle (autograd writes .grad), scale-invariance tests (a bar on a normalised index is scale-free).
- project-foundations 6.2.0 (PR #166): docmap tests-for --base/--paths, pack tested-by/[untested], check --base info hints (docstring drift; new defaults/module constants in general_paths); references/testing.md; Retrofit 8a, Upgrade 6c; template lines; judged case. Code by Copilot helper (Sonnet 5.5, 102 AIC), guidance by the lead.
- strange-loop 2.9.0 (PR #167): loop.py eval several units / --all / --changed / --skip / -j; CI one call. Copilot helper (38 AIC).
- Profiles (Kiro Haiku helpers, 0.18 + 0.32 credits): genome evals 291 s sequential (gui-design 74, research-writing 70, local-run-queue 51); recorded as gui-design O20, local-run-queue O3, research-writing O39. simple_complex_v1: 1199 s, 1270 tests.
- simple_complex_v1 branch `test-tiers` (Copilot helper, 59 AIC; not pushed or merged, owner's call): slow marker + addopts, 161 tests marked, CI -m ''; default run 173 s.
- Commands: `loop.py eval` exit 0 for project-foundations and strange-loop; `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors; CI green on #166 and #167; installed in both accounts.
- Not verified: hints and tested-by used in a real session; simple_complex_v1's docmap copy still older (tests-for --base needs its upgrade); pytest-xdist and thread limits there untried.

## 2026-12-01 - 2026-12-01 (late): split merged, bump sets version constants, variant registry

Owner: merge the split; do O32 and O50; explain O45 and O49 again (the first explanation was easy to miss).
- project-foundations 6.0.0 merged (PR #162, owner's OK); main merged into the branch first, CI green; installed in both accounts.
- strange-loop 2.8.0 (PR #164, lead): `loop.py bump` also sets `*VERSION` constants that hold the old version (evals/ and tests/ left alone) (O32); the new test fails on 2.7.0.
- project-foundations 6.1.0 (PR #164, lead): variant registry suggested in the experiments template, with an eval (O50); its bump set both DOCMAP_VERSION constants by itself.
- Commands: `loop.py eval` exit 0 for strange-loop (57 tests) and project-foundations; `loop.py check --base origin/main` 0 errors; `docmap.py check` 0 errors; CI green on #162 and #164. Installed in both accounts.

## 2026-12-01 - 2026-12-01 (evening): docmap split, helper warmer, wait fix, router /clear fix

Owner request: the points left from the morning pass (docmap split, O52), extend the cache warmer to subagents and helpers, herdr O37, router/band on short terminals; mid-session: per-account settings question, false hc/direct failures in router Settings (screenshot).
- project-foundations 5.24.1 (PR #158, lead): audit applies only STATUS/WORKLOG unasked; reconstructed D entries proposed (O52, owner's choice).
- project-foundations 6.0.0 (PR #162, open, major: waits for the owner): docmap.py split into a 21-line launcher + `scripts/docmap/` (11 modules, 94-593 lines), Neon option A; Copilot helper (Claude Sonnet 5.5, 140.5 AIC), reviewed by the lead, one eval added (SKILL lists every module).
- herdr-delegate 0.18.0 (PR #159; Sonnet subagent, second round fixed a fake-hc race in its evals): `helpers.py wait` ends only for news (O37); long waits go to helpers.
- session-status-line 0.16.0 + model-routing 0.4.0 (PR #160, lead): Helper chats keep their warmer on until closed (default on); subagents not warmed (they write 5-minute caches: 6 of 6 transcripts checked), so sub-agent steps stay short in time (owner's choice instead of warming them).
- model-router 0.47.2 (PR #161; Sonnet subagent, pty-measured): paged pane after Show all is a fixed frame, band 0 -> 2 rows at 48x32, 0 -> 3 at 48x40 (O16 moved; O11 engine limit). 0.48.0 (lead): /clear, /resume, fork raise no session.start, so the router's helper config stayed empty and Settings said hc and direct mode were missing; the chat now begins again on SessionStart source clear/resume/fork; helper rule sends steps with waits over ~5 min to helpers.
- Per-account settings: answered from 0.45.0 (shared settings.json, per-account helper order, per-kind helpers, helpers.py path); owner still to reset the uni account's Order.
- Commands: `claude plugin test` model-router 250 pass, session-status-line 93 pass (new tests fail on the old code); `loop.py eval` exit 0 for project-foundations (289 ok), herdr-delegate, model-router, model-routing, session-status-line; `loop.py check --base origin/main` 0 errors; CI green on #158-#161 (two branches needed main merged in after #158).
- Installed: both accounts updated (project-foundations 5.24.1, herdr-delegate 0.18.0, model-router 0.48.0, session-status-line 0.16.0, model-routing 0.4.0).
- Not verified: helpers.py wait with real helpers; a real /clear in a live chat; a helper chat warming live; the paged frame on the phone.

## 2026-12-01: lessons pass (all open lessons), project-foundations 5.24 from a Neon review, router pane fix, agy groups in the band
Owner request: go over all open lessons, priority project-foundations, herdr-delegate, model-router; Neon to advise on project-foundations' architecture and spec; fix the router pane's text overlap (screenshot); later: agy groups and reset in the status line; mid-session: Claude usage tight, prefer Kiro/Copilot.
- model-router 0.47.1 (PR #152, lead): the plan head's buttons wrap; a test walks the element tree at 48 columns (fails on 0.47.0); evals check VERSION = plugin.json and `claude plugin validate` (O17).
- herdr-delegate 0.17.0 (PR #153; helpers.py by a Copilot Sonnet helper, 106.8 AIC): pre-launch checks in pick, `out --until`, `mark`, agy usage by on-screen model, daily_share; SKILL text for O29-O32, O38, O40, O43.
- session-status-line 0.15.0 (PR #154; Sonnet subagent): agy per model group with resets, headless runs quiet, readers side by side (O5, O17); guide page updated.
- PR #155 (lead): gui-design 0.6.2, course-lecture-notes 1.10.0, scientific-figures 7.5.2, research-assistant 0.6.0; strange-loop §8 restructure (O30) reverted after its blind judged run (old better 2 of 3, O31).
- project-foundations 5.24.0 (PR #156): Neon (agy-deep, Gemini 4 Neon high, 2.06% of the Gemini weekly) reviewed architecture and specs (evals/reviews/2026-12-01-neon-architecture.md); owner chose fixes, field, why, tests-for, pack, conformance evals, a project-name check, the Audit move; built by a Copilot Sonnet helper (46.7 + 349.4 AIC) in phases, reviewed by the lead. Split of docmap.py deferred to the owner.
- Commands: `claude plugin test` model-router 247 pass, session-status-line 88 pass; `loop.py eval` exit 0 for every changed unit except scientific-figures (exit 2, no matplotlib); project-foundations evals 278 ok; `loop.py check --base origin/main` 0 errors on every PR; `docmap.py check` 0 errors; CI green on #152-#156. Blind judged runs: 6 old/new pairs, 6 judges (Claude subagents).
- Installed: both accounts updated to the merged versions.
- Not verified: the router wrap in a real narrow terminal; the new agy band segments live; helpers.py pre-launch checks against real quota outages; field/why/pack beyond one read-only try on simple_complex_v1.

## 2026-11-30: model-router 0.45-0.47 and herdr-delegate 0.16, soundness pass of the 0.31-0.44 work
Owner report: the personal and uni Claude accounts now share settings, which breaks using each as the other's helper; asked to look for other unsound things since the Hydrogen helper work. Cause: both accounts wrote the whole settings to `~/.config/model-router/settings.json`, and from 0.37 each read the other's writes as hand edits (dozens of `mirror-read` log events since 11-28; both stores ended with the `uni-*` helper order). Two Opus subagents reviewed 0.31-0.44 (plans/gates/capture; jobs/mirror/parity); the lead checked the main claims in the code. Owner chose: shared settings with per-account helper parts, an env marker for helper chats, lead-set job commands need an OK (auto-approve still works), fix all confirmed groups.
- herdr-delegate 0.16.0 (PR #147): `MODEL_ROUTER_HELPER=1` on every Claude helper (templates, direct mode); D11 contract row. Two existing eval cases updated in their own commit before the change.
- model-router 0.45.0 (PR #148, lead): `accounts.<key>` part (helper orders, per-kind helpers, helpers.py path) in the shared file, share switch, no-op writes skipped, invalid hand edits kept as `.unreadable`, per-account log folder; helper chats load/save no plans and get a note instead of the rules; `composeHooks` option the router turns off via `$.config.set` when prompt.compose never reaches it (the "hook was skipped" notice); 11 undeclared state values (validate failed since 0.31) and `VERSION` (stuck at 0.30.0) fixed.
- model-router 0.46.0 (PR #149, personal-deep helper): lead-set job commands wait for Allow; arrays/hetjobs; back-off >= interval; idle checks after restart; interval range; Test text.
- model-router 0.47.0 (PR #150, Opus subagent after Copilot, agy and Kiro failed at launch): per-step merge with `changedAt`/`removed`/`statusAt`, closes stick, `isPlanRevision`, person gates, auto-approve after the call, link capture, Open saves or refuses, no throws.
- Commands: `claude plugin test plugins/model-router` 224 -> 234 -> 246 pass, 0 fail (each group's new tests fail on its base); `loop.py eval` model-router and herdr-delegate exit 0; `loop.py check --base origin/main` 0 errors; `claude plugin validate` passes; `docmap.py check` 0 errors; CI green on #147-#150. Existing assertions changed: 2 (settings format), 1 (O14 back-off timing was the bug), VERSION test per bump.
- Installed: both accounts model-router 0.44.0 -> 0.47.0, herdr-delegate 0.15.0 -> 0.16.0; `helpers.py render` added the marker to every Claude template.
- Observations: model-router O17 (validate and VERSION drift unnoticed), herdr-delegate O42 (three helpers out at launch).
- Not verified: two live accounts syncing; composeHooks switched off under the real sec-default; a real lead-set command allowed; two live chats on one plan.

## 2026-11-28 (night): model-router 0.44.0, auto-approve also approves gates the lead set
Owner: gates could not be auto-allowed; wire them into auto-approve. A uni Sonnet helper built (PR #145): with auto-approve on, a lead-set gate is approved when its step starts (details "approved by auto-approve", one note); gates the person added, edited or un-approved in the pane still wait (Step.gateBy); auto off makes unapproved lead gates wait again; Settings help, README, guide page.
- Commands: `claude plugin test plugins/model-router` 214 pass, 0 fail (4 of 5 new tests failed first); `loop.py eval model-router` pass; CI green. Two older O13 gate tests got a setup change (boot with auto-approve off), assertions untouched.
- Not verified: in a real chat; the pane still shows a lead gate as waiting until its step starts.

## 2026-11-28 (evening): model-router 0.43.0-0.43.1, the plan tool does what the pane does
Owner: models using the router should be able to do everything themselves (a simple_complex_v1 lead had to ask the owner to paste the job command into Settings). A uni Sonnet helper built (PR #143): 0.43.0 `jobs` on the plan tool (scope, command, interval, timeout, wake, test; pane marks "set by the lead"); parity audit of 0.31-0.42 controls (only Cluster jobs lacked a tool path; gate approval stays approvedBy-only); hand edits of settings.json adopted before the router's own writes; one sentence in the injected rules; sacct output and "VPN down" exit parsed. 0.43.1: the models-report test's fixture date made relative (fixture only, own commit), so the suite is clean.
- Commands: `claude plugin test plugins/model-router` 209 pass, 0 fail; `loop.py eval model-router` exit 0; CI green.
- Not verified: real ssh/sacct; the 0.43 pane in a terminal.

## 2026-11-28 (later): model-router 0.36-0.42.2, plan features seen and changed in the pane (O14, O15)
Owner, after using 0.35 in simple_complex_v1: most plan features could not be seen or changed in the pane; O15 job checks could not be configured at all; O14 jobs-ended event and back-off. A uni Opus helper audited the pane in a pty (only Approve was changeable), then built (PR #141): 0.36 Settings → Cluster jobs with Test and `/router jobs`; 0.37 settings.json read when newer than the router's write; 0.38 job states and last check in the pane and Herdr; 0.39 idle job watching, an idle chat woken via prompt.submit when every job of a step ends (owner's choice; switch, on), note when busy, back-off 5-120 min on a down route; 0.40 Plans ▾ Save as / Reopen / Close and slash twins; 0.41 waits, gates and links editable in step details; 0.42 ← tXX marks; 0.42.1 pty polish; 0.42.2 hand edits read at chat start.
- Commands: `claude plugin test plugins/model-router` 198 pass, 1 known date-fixture fail (also on main); 16 new tests failed first; pty 150x60 and 48x32 screenshots looked at by the lead; CI green.
- Lost: the simple_complex_v1 job command once written into ~/.config/model-router/settings.json (chat starts rewrite the mirror); the owner re-enters it in Settings → Cluster jobs.
- Not verified: real ssh/Slurm, a real wake turn, a VPN outage (judged case added).

## 2026-11-28: project-foundations 5.18-5.23 and model-router 0.31-0.35.1, lessons from simple_complex_v1
Owner asked to implement the relevant open lessons of both units (from the simple_complex_v1 workstream with many worktree helpers), orchestrated on agy helpers to spare Claude usage. Skipped: project-foundations O38 (Node ports), model-router O11 (host limit, already noted).
- project-foundations (PR #137, #138): 5.18.0 duplicate numeric prefixes warned by `check`, `docmap.py next DIR` (O42); 5.19.0 `merge-fix`, optional `merge-driver --install`, AGENTS template rule that helpers on branches never edit STATUS/WORKLOG (O41); 5.20.0 `map_depth` (O39); 5.21.0 RESULTS provenance block and check, one summary warning until `results_provenance_since` is set (O25); 5.22.0 `id_resolve` typed ids and result Run: references (O26); 5.23.0 workflow cards and START_HERE templates, `check` verifies card paths, ranges and churn (O40).
- model-router (PR #139): O13 plan pane, from a design the owner approved (hard-deny gates, auto-load one open plan, per-project job command): 0.31.0 step links, dependsOn, gates; 0.32.0 named plans per project (git common dir); 0.33.0 links captured from helper `<hc>` messages; 0.34.0 cluster job health checks; 0.35.0 pane, glance alert row, Herdr snapshot, README and guide page; 0.35.1 gate approval through the tool needs the person's quoted words (`approvedBy`), pty polish.
- Commands: project-foundations evals 0 failures (new cases failed first: 5, 3, 3, 4+1, 3, 5); `loop.py check` 0 errors; `claude plugin test plugins/model-router` 184 pass, 1 fail ("the models report": date fixture older than 7 days, fails on main too); pty screenshots at 150x60 and 48x32 looked at by the lead; CI green on all three PRs.
- Helpers: agy Claude Sonnet/Opus hit the shared third-party quota within ~10 min; switched in place to Gemini 4 Hydrogen/Neon (medium) with /model (herdr-delegate O38, O39). Lead review fixes: warning flood on old RESULTS, nested fence in the card template, lead-only gate approval.
- Not verified: any of it in a real project yet (simple_complex_v1 is next); plan persistence across two live sessions; a real job check against the cluster; the glance on the real phone.
