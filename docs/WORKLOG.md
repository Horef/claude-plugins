# Work log
Newest first. Each entry: what changed, how it was verified, what's next. Never edit or delete past entries.
Earlier months: `docs/worklog/YYYY-MM.md`.

## 2026-12-13 - the owner's calls on the batch

Owner: phase map row 3 (contrast 2.0); keep strange-loop's size exception; ask about a file adoption cannot place (O34); fail a lone oversize job at once (a retry alone cannot fit); model-router needs a lowest and highest allowed level and a way to drop poor-value rungs (xhigh).
- scientific-figures 7.6.1, strange-loop 2.10.0 (O34), local-run-queue 0.4.1 (cases changed in their own commit first), model-router 0.50.0 (`settings.ladder`: floor, ceiling, off; one `allowedLadder` for reruns, auto mode, the raise, exploration and advice; the person's own picks win; `/router ladder`). The ladder change was built by a uni-deep helper (Opus 5.5 high, 1% of uni's 7d) and closed with the new `helpers.py kill` (no survivors).
- Correction: the 0.49.0 report said the owner's auto mode was off; it is on, so a weak kind climbs by itself.
Commands: scientific-figures eval pass (scratch venv; 3 morphio figures not run), strange-loop 63 tests OK, local-run-queue 17/17, model-router 268 pass + eval exit 0; `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors.

## 2026-12-13 - lessons in ten units, session-handoff mod, usage tool

Owner: act on every open lesson; give the model its usage data; let the model hand a chat off to a fresh session (ask or auto mode; the brief written for itself). Approved the owner-call items (paper-premark O5, model-router O18, strange-loop O31 retry).
- Eleven workers, each in its own worktree; the account's 5h limit ran out mid-batch (paused at 81% and again at 99%, resumed after the reset in two rounds); the hand-off mod moved to a copilot-deep helper (925 AIC).
- session-status-line 0.18.0 (`usage` tool), session-handoff 0.1.0 (new mod: `handoff`, `previous_session`, `/handoff`, auto mode through its own tool.check), herdr-delegate 0.21.0 (O46, O48-O50: `helpers.py kill`), local-run-queue 0.4.0 (O3-O5, Torlio preferred), gemini-consult 0.2.1 (O1), research-writing 0.11.1 (O39, O40), scientific-figures 7.6.0 (O15, O16), gui-design 0.6.5 (O20), paper-premark 1.6.0 (O5), model-router 0.49.0 (O18), strange-loop 2.9.2 (O33; the section 8 restructure lost its blind run again, 2 of 3, and was reverted; O34 new).
- Reviewed by the lead: `helpers.py kill`'s protected sets and worktree scoping; the hand-off's tool.check only turns its own tool's ask into allow in auto mode on the main loop.
Commands: each worker's unit evals through torlio (all pass; scientific-figures in a scratch venv, 3 morphio figures not run); `loop.py check --base origin/main` 0 errors (5 warnings: docstring and case-list lines of eval runners, read and harmless); `docmap.py check` 0 errors.

## 2026-12-13 - project-foundations 6.8.0: the three open lessons

Owner: act on project-foundations' open lessons.
- O66: `tests-for` counts only files pytest collects (the project's `python_files` from pytest.ini, pyproject.toml, tox.ini or setup.cfg in pytest's order, else its default); helpers reached under tests/ get a line of their own and never appear in `--paths`.
- O67: `worktrees --remove` keeps a merged worktree holding git-ignored files other than tool caches (`worktree_disposable`), listing them with sizes; `--remove --force` deletes them. Template: long-run outputs go to the main checkout.
- O68: decision entries carry **Decided by**; `check` (for the owner) warns about entries without one where git log shows more than one person, leaving out bots and shared noreply addresses (agents commit as `Claude <noreply@anthropic.com>`). Here: 2 people (owner, his father), so `decided_by_since = "2026-12-13"` and this repo's foundations record moved to 6.8.0.
Commands: project-foundations `evals/run.py` 0 failures (3 new cases); `loop.py check` 0/0; `docmap.py update`, `check` 0/0.

## 2026-12-11 - cluster-queue as a pointer to the clusterq repository

Owner (via the lead): clusterq became its own repository (Horef/clusterq), independent of Claude and of any project; this repository keeps only a thin skill.
- New plugin cluster-queue 0.1.0 (`loop.py new`): SKILL.md says when to use clusterq on ELSC, how to install it, the commands agents use most, and points to `clusterq --help` and the README. No tool code, no design doc, no fake Slurm here; they live in the clusterq repository. Judged cases written (array with a health check, missing tool, failed chain stage, triggers), not run blind.
- Replaces the unmerged skill that carried the code on branch `feature/cluster-queue` (closed by the lead).
Commands: `loop.py check --base origin/main` 0/0, `docmap.py update` and `check` 0/0.

## 2026-12-08 - CI's steps in a container; Copilot helpers unpolled

Owner: Docker may be used for CI's conditions (quit it afterwards); and Copilot helpers send an hc blocked note, so they need no continuous monitoring.
- `.github/ci.sh`: CI's steps in one script; check.yml calls its stages. `--container` builds a cached image (python:3.12-bookworm, git, sudo, Chromium, graphviz, a non-root `runner` user with passwordless sudo, as on GitHub) and runs every stage on a clean clone of HEAD from a read-only mount, with seccomp unconfined so Chrome's own sandbox starts as on the runner's VM.
- Two misses on the way, both from the container differing from the runner: as root, Chromium refused to start (gemini-consult web cases); as non-root under Docker's default seccomp profile it still could not open its debugging port. A one-off container test showed the port opening with seccomp unconfined.
- Result: all stages passed in the container (strange-loop, project-foundations, scientific-figures for the first time on this Mac, every other unit with model-router not run as in CI, genome check, docs check), matching CI. Docker Desktop quit afterwards.
- `.github/` is exempt from the folder-README rule: a README there would replace the root README on GitHub's front page. This repo's foundations record moved to 6.7.1 after its own update notice reported the installed 6.7.1.
- herdr-delegate 0.20.2 (O47): no polling loop for Copilot helpers; the judged case updated in its own commit.
Commands: `bash .github/ci.sh --container` exit 0; herdr-delegate evals exit 0; `loop.py check --base origin/main` and `docmap.py check` below.

## 2026-12-08 - foundations rollout: fix_as_errors, plugins on 6.7, a reverted CI imitation

Owner: turn on fix_as_errors, set up CI's conditions, relabel the two eval cases, and bring each plugin up to the new foundations where relevant.
- Genome: `fix_as_errors = true`.
- CI's conditions: a `loop.py eval --ci` that ran the evals with an empty HOME was tried and reverted, never committed. On macOS the keychain lives under HOME, so gui-design's headless Chrome and gemini-consult's real Chrome (found in /Applications, opened visibly by its web-backend cases) raised "Keychain Not Found" dialogs on the owner's screen, one per launch, until he cancelled them; two units also stalled to timeouts. No Chrome or SecurityAgent process was left afterwards. The faithful way is a Linux container (Docker installed, daemon not running): waiting for the owner.
- gui-design 0.6.3 (O21): headless Chrome gets --use-mock-keychain and --password-store=basic. project-foundations 6.7.1 (O65): testing.md section 5 says to use a container, never an empty HOME on macOS. gemini-consult O1 recorded (evals must never open a visible browser).
- project-foundations evals: the two cases relabelled to the grouped output, in an eval-only commit (owner's permission).
- Plugins: literature-research 0.4.4 (templates carry a Status line; eval), research-assistant 0.7.0 (open decisions get one line in STATUS's Waiting for the owner; judged case), strange-loop 2.9.1 (artifact version checks find every installed copy; changes tagged auto/do/offer; +194 bytes under its size exception). The other units have no foundations touchpoints (the mods check GitHub for updates themselves).
Commands: evals of every changed unit pass (project-foundations 0 failures, literature-research 55/55, gui-design, research-assistant, strange-loop); `loop.py check --base origin/main` and `docmap.py check` below.
Next: the owner decides on Docker for CI's conditions; gemini-consult O1.

## 2026-12-08 - project-foundations 6.7.0: general designs, pipelines, transparent upgrades

Owner: put the general-designs and pipeline rules (O63, O64) into every project's template, written for any kind of project; ship the CI-parity fix (O62); clear the genome's docmap warnings; and make the scaffolding transparent: agents ignore warnings they did not cause, and nobody can tell from an upgrade what changed, what is optional or when to ask (his father uses the skill without reading it). Design drafted here, reviewed by Gemini 4 Neon high (agy-deep, 0.67% of the Gemini weekly quota; record in project-foundations `evals/reviews/2026-12-08-neon-transparency.md`); owner chose all four parts, "errors in new projects, offered at upgrade", and this repo only for the follow-up.
- project-foundations 6.7.0: three template rules (general designs, pipelines, fail loudly; R3-R7 folded in), testing.md section 5 with the conftest import blocker and a pre-push line; `check` groups warnings for the owner / to review / to fix (class read from the message, so no message changed), `fix_as_errors`, `id_missing_exempt` skips history by default, info-line update notice that finds Claude Code installs; `references/changes.md` (auto/do/offer by module; upgrade 6b's chain moved there verbatim), `[tool.docmap.foundations]`, when-to-ask list and four-part report in upgrade.md; STATUS template "Waiting for the owner".
- Genome: docmap warnings 18 -> 0 (17 were other repos' D ids in observations, reviews, eval text and worklog months; one Status line); this repo brought to 6.7.0 (conventions, warning ownership, `[foundations]`).
- Site: `site/project-foundations.html` (what to ask for, the two-step update, when the agent asks, warning groups), linked from every nav, Home and Updating.
- The auto-mode classifier refused an edit of two existing eval cases to the new output; the output was shaped to pass them unchanged instead (groups printed owner, review, fix; the notice keeps the old phrase).
Commands: `loop.py eval --changed -j 4` project-foundations pass (0 failures, 6 new scripted cases, 3 judged); `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors, 0 warnings; ruff F on the docmap package clean; page screenshotted in headless Chrome at 1200 px.
Next: owner answers the two offers for this repo; other projects upgrade in their own sessions.

## 2026-12-06 - 2026-12-06 (late): STATUS rewritten as a snapshot

Owner: fix the genome's own reading budget (13.7k tokens at session start against 12k). STATUS.md had kept every past verification per unit and finished next actions; rewritten to one row per unit (latest verification, still unverified, open obs) plus the decisions waiting for the owner. Dropped as done: Mac setup (auto_sync on, figure profile saved), reload reminders, the `tools/docmap.py` MAP issue (fixed since 5.13). History stays in this WORKLOG, `docs/worklog/` and units' CHANGELOGs. `docmap.py stats`: STATUS 7245 -> 1177 tokens, session start 13748 -> 7680. `docmap.py check` 0 errors.

## 2026-12-06 - 2026-12-06 (night): project-foundations 6.6.0

Owner upgraded DendroGrad and simple_complex_v1 to 6.5.0 and found O59-O61. O59: the package ships `scripts/docmap/README.md` (upgrades replaced the folder and left a TODO stub). O60: `stats --accept` writes the session-start total into a marker at the end of MAP.md that update keeps; check warns only on growth past it (`read_growth_max` 0.15) and its advice trims AGENTS/AGENTS.local/STATUS/WORKLOG first, never a map below about half the files. O61: users.md "Which repo users read": private by design, this repo exported later, or an internal lab repo plus a separate public repo (default for labs; the lab guide keeps internal references); templates' "no internal ids" lines made conditional; public.md serves cases 2 and 3.
Commands: `loop.py eval project-foundations` 0 failures (O59 and O60 cases fail on 6.5.0); `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors. The genome itself is over its own read budget (STATUS ~7k tokens): not accepted, STATUS should shrink.

## 2026-12-06 - 2026-12-06 (evening): project-foundations 6.4.0, 6.5.0

Owner: finish the open points; public export bundled in project-foundations (his view: it needs the foundations' context; agreed, against the review's "separate tool"), merge on green.
- 6.4.0 (PR #180): MAP.md collapses the largest folders first above map_files_max instead of dropping every file line; the large-map case made behaviour-neutral in its own commit first. Copilot standard helper (49 AIC). DendroGrad clone: 83 files listed again.
- 6.5.0: consolidation checkpoint (references/consolidation.md: research audit, flag and variant inventory, verdicts by the person, reproducibility tag before deleting; review template; no docmap command, per the review) and the public module (references/public.md, scripts/docmap/public.py: allowlist include/exclude/rename, private blocks, leak check reusing docmap's private-doc list, id families, AGENTS.local paths; `export --to DIR [--ref] [--dry-run]` writes REF content, prints the publish commands, never commits or pushes). Copilot standard helper (133 AIC). Trial on a DendroGrad clone: 173 internal ids (decision and plan ids in code comments), 36 private-doc mentions, 7 links leaving the export; a summary line added here; leak_allow wording fixed (matches the matched text).
Commands: `loop.py eval project-foundations` 0 failures; `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors.
Next: DendroGrad upgrade to 6.5.0 (owner, another session); its comments cite D/W ids, which matters only if it goes public.

## 2026-12-06 - 2026-12-06 (later): gemini-consult 0.2.0, herdr-delegate 0.20.1, project-foundations 6.3.0

Owner: (1) when he is away, no messenger consults; (2) a stable gconsult install; (3) project-foundations usability lessons.
- PR #178 (merged): herdr-delegate 0.20.1 and gemini-consult 0.1.1, away rule (api only if allowed unattended, else a second helper or wait); gemini-consult 0.2.0, install.sh copies a launcher that runs the highest installed version from any Claude config dir (GCONSULT_ROOT for development). The install case changed to check behaviour in its own commit first. Installed in all three accounts; `gconsult --which` moved to 0.2.0 without a reinstall.
- project-foundations 6.3.0 (O55, O56, O57): design drafted here from the DendroGrad prototype; review by Gemini 4 Neon high (agy-deep helper, 0.27% of the Gemini weekly quota) cut the state-word list, the doc-shell runner and output splicing, the run-file schema, the flag parser and the jargon heuristic. Owner chose its build-now list and deferred the public export (O58) to a separate tool, with a public rule in the guide now. Implementation by a Copilot standard helper (Sonnet 5.5) in worktree cp-pf-users; reviewed here. Trial on a clone of DendroGrad: the path check gave ~80 false positives (package-relative paths, bare output names, the backticked index), fixed here with a new case; 2 real warnings remain (a path into another repo, a placeholder file). Design and review: plugins/project-foundations/skills/project-foundations/evals/reviews/2026-12-06-neon-users-module.md.
Commands: `loop.py eval project-foundations` 0 failures; `loop.py eval gemini-consult` (56 cases) and herdr-delegate exit 0; `loop.py check --base origin/main` 0/0; `docmap.py check` 0 errors.
Next: O53/O54 consolidation checklist and the MAP cliff (owner deferred); upgrade DendroGrad's docmap to 6.3.0 and add `guide_path_exempt` for its placeholder.

## 2026-12-06 - 2026-12-05/06: gemini-consult 0.1.0, herdr-delegate 0.20.0

Owner: use the Gemini app quota (separate from Antigravity's) for consult steps; first idea a browser connector. Research (2026-12-05): Gemini CLI's Google login stopped serving AI Pro/Ultra on 2026-06-18, Jules shuts down 2026-12-31, so no supported CLI reaches the app pool; Gemini 4 Neon is not on the API free tier. Decision D14: plugin gemini-consult with `gconsult` (stdlib only), backends messenger (owner's idea; the default by owner's choice 2026-12-06, since he fears losing his account), api (free/paid key profiles, a paid-only model on the free key fails with a hint, never a silent paid retry) and web (dedicated Chrome profile over CDP, opt-in; sign-in without the debugging port, Chrome closed after each run). Code by two Sonnet subagents in parallel against references/design.md; reviewed here. herdr-delegate 0.20.0: tool-free consults go to gconsult; not a picker provider (pick feeds Herdr terminal launches).
Live: free key gemini-pro-latest (= gemini-3.1-pro) and gemini-4-carbon have 0 free quota; gemini-4-hydrogen answered a real review (90 s, 7.6k tokens), now the default model. Messenger round trip through the owner and the Gemini app. The two live reviews of backend_messenger.py found 3 real bugs (blank answer accepted, answer at the deadline missed, answer.md.txt/Answer.md never found), fixed with cases. Web backend not tried live (owner: no throw-away account). Test bundles had leaked into the real ~/GeminiConsult (removed; tests now set GCONSULT_OUTBOX).
Commands: `loop.py eval gemini-consult` exit 0 (52 cases), `loop.py eval herdr-delegate` exit 0, `loop.py check` 0/0, `docmap.py check` 0 errors, `git diff --check` clean. gconsult linked into ~/.local/bin (install.sh, every account's shell).
Next: install the plugin in both accounts after merge; a live web check only if the owner gets a spare account.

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
