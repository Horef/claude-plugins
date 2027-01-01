# Changelog: herdr-delegate

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 0.24.0 (2027-01-01)
- Teams of helpers: references/teams.md (when a team pays and when a border is better, one page, one decider, what the lead still does) and a page template references/team-page.md; SKILL.md points there. Owner request 2027-01-01 ("finalize and add the team work findings to the router"). Evidence: one finished trial on one piece of code, a second running; no comparison without a team, no cost measured.

## 0.23.0 (2026-12-20)
- warm prices read from the providers' records (Copilot usage records, a Codex window-share fit), config overriding; cold re-read at the cache-write price; with no cold point a keep-alive inside the longest measured-warm gap; cache shows the prices (O53)

## 0.22.0 (2026-12-18)
- measured prompt-cache warmer for idle non-Claude helpers: helpers.py cache and warm (O52)

## 0.21.0 (2026-12-13)
- helpers.py kill stops a helper's process tree and worktree strays after hc kill and reports survivors; prompt detects Copilot's path and paged approvals, reports Claude's folder-trust dialog as needing the person, and says loudly when hc reports blocked with no known prompt; new references/dialogs.md (O46, O48, O49, O50)

## 0.20.2 (2026-12-08)
- no polling loop for Copilot helpers: hc reports them blocked like any helper (owner) (O47)

## 0.20.1 (2026-12-06)
- no messenger consults when the person is away (owner, 2026-12-06)

## 0.20.0 (2026-12-05)
- consults that need no tools go to gconsult (gemini-consult, D14) when installed

## 0.19.0 (2026-12-04)
- helpers launch with hc notes again so the lead works while they run; helpers.py wait marks noted children so a note and a wait result are one event (O44)

## 0.18.1 (2026-12-02)
- launch helpers with hc run --no-notify: helpers.py wait reads states from hc, so hc's typed status notes only queued as duplicate turns behind a running wait (owner screenshot)

## 0.18.0 (2026-12-01)
- helpers.py wait: ends only for news (a helper that stopped, blocked or exited, a message from the person or a live helper), skips notes from killed helpers; SKILL.md step 4 uses it instead of hc wait --children any (O37) (O37)
- Steps that may wait more than ~5 minutes at a time go to a helper, not a Claude subagent (5-minute subagent caches; owner request 2026-12-01)

## 0.17.0 (2026-12-01)
- pick checks Kiro's login, agy's group quota and a per-day spend share before choosing (cached 5 min); out --until; mark <template> and stale-mark warnings; agy usage follows the model on the helper's screen; launch step reads the screen after every launch; Kiro stages and the lead commits; Copilot GIT_CONFIG_* and agy /model quirks; CI pass before merging; unattended judges never outrank the tier's model; second's model read from hc templates (O29, O30, O31, O32, O34, O35, O38, O39, O40, O41, O42, O43)

## 0.16.0 (2026-11-30)
- Claude Code helpers start with MODEL_ROUTER_HELPER=1 (terminal templates and direct mode), so model-router 0.45 keeps no plan in a helper chat and never loads or writes the lead's saved plan; re-render templates with helpers.py render. Reader: model-router (register.tsx isHelperChat).

## 0.15.0 (2026-11-19)
- models reports NEW and GONE ids (any name), --json and --cached; the argon tier is now 'second' (alias kept); agy deep and second default to Gemini 4 Neon high; direct mode: helpers.py run runs a helper headless without Herdr, config shows direct per provider (contract read by model-router) (O33)

## 0.14.3 (2026-11-16)
- agy_weekly runs agy by full path with no browser opener on its PATH (issue #89: a broken login opened a browser window on every pick/usage read); a failed read returns {} as documented instead of raising

## 0.14.2 (2026-11-15)
- Learning loop footer shortened to the self-contained template (restructure R2, owner-approved 2026-11-15, D12); skill-specific hints kept under '### Observations'.

## 0.14.1 (2026-11-15)
- restructure R7, owner-approved 2026-11-15: tier definitions stand on their own, no pointer to the model-router (D12)

## 0.14.0 (2026-11-15)
- restructure R4, owner-approved 2026-11-15: SKILL.md now opens with Steps; provider table and setup, other-Claude-account discovery, configuration and model commands, and the dated Copilot Fusion research moved to references/ (providers.md, accounts.md, models.md, copilot-fusion.md) with read-when cues; Fusion notes re-checked offline against Copilot CLI 1.0.112 (audit C11). No rule removed; SKILL.md 23065 -> 16745 bytes

## 0.13.0 (2026-11-15)
- pick says which names it wants (template names) when one has no template (O28); prompt detector reads Copilot's 'enter select / esc cancel' path-access dialog (O10, fixture captured 2026-11-14); agy standard tier is Gemini 4 Hydrogen high (O27, owner rating); SKILL: one Copilot wait timeout (60), brief rules for worktrees, inline config overrides, no Kiro push, long runs by the lead, agy scripts in files, brief inside --cwd (O6, O12, O14, O17, O20, O22); Learning loop block resynced with the template (O6, O10, O12, O14, O17, O20, O22, O27, O28)

## 0.12.1 (2026-11-14)
- Helper template body: a helper works to a brief and must not open a model-router plan or wait for plan approval; scripted check in render_cases.py (O25)

## 0.12.0 (2026-11-14)
- helpers.py usage: account-wide readings (Claude accounts, Codex, agy) now say so on stderr, and step 8 says to report the largest figure once for parallel helpers on one account, never the sum (O24)

## 0.11.0 (2026-11-13)
- Step 5: when the lead's own approvals of helper prompts are refused (auto mode), ask the person and prefer helpers with their own judge (O23)
- The default Claude account (~/.claude) gets 'env -u CLAUDE_CONFIG_DIR claude ...': setting the variable to ~/.claude made Claude Code read another config file and Keychain entry, so helpers showed first-run dialogs and a login screen; command_of and the orphan check follow the new form (O23)

## 0.10.0 (2026-11-13)
- other Claude accounts found automatically (config dirs and readings files); account rm sticks, add overrides

## 0.9.0 (2026-11-11)
- Claude Code accounts (CLAUDE_CONFIG_DIR) and Codex as helper providers: helpers.py account add/rm/list, self-skip, quota from session-status-line's readings files or Codex's usage endpoint, usage as the 7d rise since pick; provider order, login check, usage screen and model source are config (order, tier_order, opt_in, login_check, usage_screen, quota_source); config exposes kind, config_dir, label, unit, order, cli_found, self

## 0.8.0 (2026-11-09)
- agy templates pass a read-only command allowlist (--settings, rendered from the config) since Auto mode is unavailable on the account; helpers.py usage reports agy's drop in weekly limit from /usage, snapshotted at pick (owner request 2026-11-09) (O18)

## 0.7.0 (2026-11-08)
- helpers.py usage reads a helper's Kiro credits or Copilot AIC from its screen before cleanup; nothing (never 0) when none is shown (owner's request 2026-11-08)

## 0.6.2 (2026-11-07)
- helpers.py models stores Kiro's credit multipliers, so model-router can order Kiro models by cost

## 0.6.1 (2026-11-07)
- pick skips a template whose model the last helpers.py models found not offered (owner's request 2026-11-07)

## 0.6.0 (2026-11-07)
- helper models and thinking levels are configuration: helpers.default.json + user overrides, helpers.py render/set/models/config/custom, one shared template body, kiro light is Haiku 5.5 low (owner's request 2026-11-07)

## 0.5.1 (2026-11-07)
- a Kiro login mark clears itself once kiro-cli whoami reports a login (O11)

## 0.5.0 (2026-11-06)
- pick argon prefers agy; check helper model for family; long jobs in own session before hc kill; prefer other-family reviewers (owner's request 2026-11-06) (O7, O9)

## 0.4.0 (2026-11-02)
- Unattended runs use Kiro (Copilot needs a present judge); Copilot waits use --timeout 300 plus hc read; launch with --cwd where the helper must run things; briefs steer quota cost (line ranges, lowest tier, one session per batch, capped look rounds) (O1, O2, O3, O4, O5)

## 0.3.0 (2026-11-01)
- helpers.py prompt finds approvals a Copilot helper waits on; leads check at 60-second check-ins

## 0.2.0 (2026-11-01)
- Copilot Fusion High and Max templates (opt-in, pick fusion); helpers.py and the installer read past VAR=value prefixes

## 0.1.0 (2026-10-31)
- Created with `loop.py new`.
- Templates for Kiro v3 (approve for me), Copilot (assisted) and agy at three tiers, plus Gemini 4 Argon second-opinion templates; `scripts/install_templates.sh` installs only those whose CLI is present.
- `scripts/helpers.py`: picks a template by tier and quota priority (Kiro, then Copilot, then agy at every tier), with out-of-quota marks that expire on the 1st of next month.
- `helpers.py login <provider>`: a no-expiry mark for a stale login; the skill says to ask the person to log in to Kiro, or fall back to the next helper when they're away.
- Procedure, judge role and CLI quirks from live probes of all three CLIs in the setup session.
