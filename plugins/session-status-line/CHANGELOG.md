# Changelog: session-status-line

Newest first. Entries are reconstructed from the conversation the mod was built in; dates are approximate. Later entries cite observations (O-ids in LEARNINGS.md) or evals.

## 0.20.0 (2026-12-20)
- One outside-budget reading for the whole Mac: Kiro, Copilot, Codex and agy are read by one chat at a time and shared by all chats of all accounts through ~/.config/session-status-line/quota-readings.json, claimed by a lock file with time and pid; Claude extra usage stays per account (O23) (O23)

## 0.19.0 (2026-12-18)
- Unasked budget reminders to the model: this account's limits, and a helper's or another account's once this chat launched work there; /status-line nudge on|off (O22)

## 0.18.1 (2026-12-18)
- A window already at 100% is out: the usage tool reports out (the window's label) instead of a runsOutIn from the budget's other window, and the line shows no ⚠ for it (owner report 2026-12-18, agy Gemini Models 7d 100% shown as runsOutIn 7m)

## 0.18.0 (2026-12-13)
- usage tool for the model: mcp__session-status-line__usage returns the session's limits, the helpers' budgets and the other accounts' (fresh: true re-reads old readings within the 5-minute cadence; failed reads reported with error and age; quotas off stops fresh reads); failed-read errors kept in the shared store (owner request)

## 0.17.1 (2026-12-03)
- Kiro, Copilot and other monthly budgets get the ⚠ pace warning from their second day, not after 3 days (O21) (O21)

## 0.17.0 (2026-12-03)
- ⚠ time-to-limit on the helpers row (other Claude accounts, Codex, agy, Argon, Kiro, Copilot); Every chat's rest span: 12h, 24h, any span or never (owner requests); 'For ∞' is lit only for a warmer set to forever, not an Every-chat one (O18, O19, O20)

## 0.16.0 (2026-12-01)
- Helper chats: a helper started by herdr-delegate keeps its warmer on until it is closed, by default (owner request)

## 0.15.0 (2026-12-01)
- agy shows each model group on its own (G Gemini, C Claude and GPT) with its 5h and weekly use and its reset, never pairing windows of different groups (owner request); headless runs start no minute tick or budget reads, and the budget readers run side by side so a slow agy read holds up no other (O5, O17)

## 0.14.1 (2026-11-25)
- ⓘ and a × on the options' first line stay in view while the options are open, however few rows the band has (O15)

## 0.14.0 (2026-11-23)
- First-use help and an update check: /status-line help (a short tour), a one-time welcome toast on a fresh store, a quiet daily check for a newer release (one toast per version, /status-line update fills the prompt with an update request, update dismiss, update-check on|off, off for checkouts and with CLAUDE_PLUGINS_NO_UPDATE_CHECK=1); the installed version is read from plugin.json instead of a stale constant; README Start here

## 0.13.0 (2026-11-22)
- idle compaction owned by the mod (off by default) where Claude Code's sec-default keeps compactions from mods; compactions noticed by the context's drop; Every chat warmer option; both in the ⓘ row (O13, O14)

## 0.12.1 (2026-11-21)
- the made-up compaction is retried each minute while the cache lives, like a warm, and dropped with one notice once it has lapsed; a failed warm no longer cancels it (O12)

## 0.12.0 (2026-11-21)
- Skip compaction (ⓘ row, warm skip-compact) cancels the owed compaction; it runs once and only after a warm that got through; warms with no answer in 2 min count as failed; a warmer whose warms fail into the lapse stops and owes nothing (O11)

## 0.11.1 (2026-11-21)
- the options row's status wraps between its parts onto as many lines as the band's width needs, instead of being cut off (O10)

## 0.11.0 (2026-11-21)
- warm status logs each declined idle compaction; once the warmer stops, the mod makes up a declined one itself 5 minutes before the cache lapses unless a message comes first (O9)

## 0.10.2 (2026-11-21)
- cache warmer declines Claude Code's idle compaction while it keeps the cache; a chosen warm interval stays through updates, the default one follows the current default (every default) (O7, O8)

## 0.10.1 (2026-11-21)
- a chat that ran 0.9.0 moves from its 55 min default wait to 50 min when the mod reloads; lifetime reads '1h cache', not '1h00m cache' (O6)

## 0.10.0 (2026-11-21)
- cache countdown on the band and in status, warmer only keeps a live cache (waits for the next message after a lapse, /clear, /resume, compaction, /model; lifetime learned from turn.step cache writes, 5-minute caches not warmed), 50 min wait and 45 s retries for passing errors only, warm now one-shot, ⓘ options row with buttons; fixes from a Gemini 4 Neon review (O4)

## 0.9.0 (2026-11-21)
- cache warmer (owner request): /status-line warm and a 🔥 band button keep a waiting chat's prompt cache alive with a fork every 55 min after the last request, never added to the transcript; for/until/every/now, retry after a failed warm; tests/warm.test.tsx

## 0.8.1 (2026-11-16)
- agy quota read runs agy by full path with no browser opener (open, xdg-open, ...) on its PATH: with a login it could not refresh, every poll opened a browser login page (issue #89, fix by unzim; agy resolved once instead of a second fallback run)

## 0.8.0 (2026-11-15)
- README matches the code on context colour under 50% and states the 3:1 contrast bar (4.5:1 is unreachable on off-white and dark together); tests/behaviour.test.tsx checks the compaction counter (subagent exclusion, resume), a saved layout loading at the start, and the colours' contrast (O2)

## 0.7.1 (2026-11-13)
- separators between budgets, old readings keep their colour (marked ~), overage bold red, session row dim

## 0.7.0 (2026-11-13)
- grouped rows that wrap as needed (Claude, helpers, session), aligned helper columns, calmer look

## 0.6.0 (2026-11-11)
- Other Claude accounts' 5h/7d limits (readings files, label command, optional live read), Codex budget, Kiro Linux path, agy fallback only if present, per-reader labels

## 0.5.0 (2026-11-09)
- Three rows (Claude: model, context, 5h, 7d; helpers: Kiro, Copilot, Antigravity, extra; the rest); Antigravity's 5h/weekly and Argon weekly limits read from agy -p /usage; layout 'rows' (two = alias) (owner request 2026-11-09) (O1)

## 0.4.0 (2026-10-31)
- Outside budgets on the budget line: Kiro credits with overage charges and reset, Copilot premium credits and reset, Claude extra usage once credits are spent or a window is full; `Kiro log in` when its login is stale
- Read every five minutes in the background, shared across chats; `/status-line quotas on|off`; `debug` shows the readings
- Owner's request (2026-10-31); sources found by probing each CLI and API read-only

## 0.3.0 (2026-10-11)
- Two-line layout when one line does not fit (`/status-line auto|one|two`, remembered); `/status-line debug` reports version, surface and measured width
- Dedicated compaction counter, shown from 0, saved per chat so a resumed chat keeps it; precomputed and vetoed compactions are not counted
- Colours chosen for 3:1 contrast on white, off-white and dark backgrounds
- Desktop bar glyphs that draw at an even size; pace warning only when the limit would be hit well before the reset

## 0.2.0 (2026-10-06)
- Narrower row: dropped the session token totals, cache hit rate and tool count; limits shown without bars
- Added the pace warning, last-turn duration and files-edited count

## 0.1.0 (2026-10-04)
- First version: model with effort tag, context bar, session tokens, 5h and weekly limits with reset, cost
