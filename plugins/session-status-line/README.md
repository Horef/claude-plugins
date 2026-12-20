# session-status-line

A compact status line above the prompt that shows the state of a session at a glance. Besides what Claude Code exposes to mods, it reads a few outside budgets (Kiro, Copilot, Codex, Antigravity, Claude extra usage) every five minutes where their logins exist, and shows the 5h / 7d limits of your other Claude accounts on the same machine; `/status-line quotas off` stops that. The model in the chat can read the same figures through a `usage` tool (see "For the model").

**Start here**

1. Install: `/plugin install session-status-line --marketplace Horef/claude-plugins` (it adds the marketplace if you have not).
2. Chats that are already open: `/reload-plugins`. New chats show the line by themselves.
3. `/status-line help`: a one-minute tour of the commands.
4. The guide: https://horef.github.io/claude-plugins/session-status-line.html
5. Updates: mods do not update by themselves. The mod checks quietly once a day and shows one toast when a newer version exists; `/status-line update` checks at once and puts the update request in your prompt box (press Enter).
6. How updating works, in the terminal and the desktop app: https://horef.github.io/claude-plugins/updating.html

```
✅ Opus 5.5 ·M │ ctx ▰▰▱▱▱▱ 30% 296k/1M │ 5h 21% ⟳4h14m │ 7d 30% ⟳4d16h
helpers  Kiro    42% ⟳18d3h         │ Copilot 28% ⟳21d16h      │ Codex   5h 4% 7d 1% ⟳4h10m
         agy G   5h 0% 7d 1% ⟳4h10m │ agy C   5h 9% 7d 3% ⟳4h10m │ Argon   36% ⟳5d4h
         uni     5h 21% 7d 30% ⟳3d4h
session  $35.3 │ ⏱8s │ 🗜1 │ 12 turns · 1h20m
```

The budgets shown depend on which CLIs and logins exist on the machine; the example has them all.

## What it shows

| Part | Source |
|---|---|
| ⏳ working / ✅ idle | the band's own "a turn is running" flag |
| model and effort `·H` | `$.session.model()`, re-read each turn, after `/model` and once a minute; the effort each main-loop request actually runs with. A model switch shows `⇄` in magenta for three turns |
| `ctx` bar, %, used/total | `$.session.usage()` and `session.measure`; green under 50%, then yellow, orange, red from 90% with a `/compact` hint |
| `5h` / `7d` limits | the rate-limit windows Claude Code reports (subscription accounts only), with time to reset; `⚠` appears only when the average pace would hit the limit well before the reset. The helpers row gets the same `⚠` after its reset: each other Claude account, Codex and agy group shows the window that would run out first, Argon its week, Kiro and Copilot their month (counted from the same day a month before the reset); a budget already used up shows none. A window is estimated once a tenth of it, at most a day, has passed |
| `Kiro` | credits used of the month's limit, `+$` overage charges once past it, time to the monthly reset; `Kiro log in` when its login has gone stale. Read from the API `kiro-cli` uses, with the token `kiro-cli` keeps in `~/Library/Application Support/kiro-cli/data.sqlite3` (macOS) or `${XDG_DATA_HOME:-~/.local/share}/kiro-cli/data.sqlite3` (Linux; that path is the platform convention, not confirmed by Kiro's docs); the access token lasts about an hour, so an expired one is refreshed by running `kiro-cli whoami` first. Only your own overage is visible, not a shared organization budget |
| `Copilot` | premium credits used of the month's entitlement and time to reset, from `gh api /copilot_internal/user` (an internal GitHub endpoint; needs `gh` logged in) |
| `Codex` | the `codex` CLI's 5h and weekly limits (a monthly one on the free plan, labelled by its length) and the reset of the fullest window. Live from the endpoint Codex itself uses (`chatgpt.com/backend-api/wham/usage`, with the login in `${CODEX_HOME:-~/.codex}/auth.json`; the token goes only there and is never refreshed), else from the newest session rollout under `${CODEX_HOME:-~/.codex}/sessions` that carries `rate_limits` (dimmed when old) |
| `agy`, `Argon` | Antigravity: one `agy` segment per model group (`G` Gemini, `C` Claude and GPT, another group by the first word of its name), each with its own 5h and weekly use and the reset of the fuller window (windows of different groups are never paired), and Gemini 4 Argon's own weekly limit with its reset. From `agy -p /usage --output-format json`, a local command that answers without a model turn; `agy` is looked up on the PATH, then in `~/.local/bin` if it is there, and run with no browser opener (`open`, `xdg-open`) on its PATH, so a login it cannot refresh (offline, expired) makes the read fail instead of opening a login page |
| other accounts (`uni 5h 21% 7d 30% ⟳3d4h`) | every other Claude account on the machine that has run this mod: its label, its 5h and 7d use and the reset of the fuller window; dimmed when its reading is over 6 hours old, 0% for a window whose reset has passed, hidden when there is no other account. See "Several Claude accounts" |
| `extra` | Claude extra usage: credits spent past the plan's limits this month, of the monthly cap. Shown once credits are spent or a 5h / 7d window is full. Read from Claude's own usage endpoint with the session's login (subscription accounts only) |
| cost | the session's running cost, as `/cost` totals it |
| ⏱ last turn | duration of the last main-loop turn |
| 🗜 compactions | how many times this chat was compacted (manual or automatic; precomputed and vetoed ones are not counted). Where Claude Code keeps compactions from mods (see "Team and Enterprise accounts" below) a compaction is noticed by the context falling to 60% or less of its size, so a rewind of that size counts too. Saved per chat in `$.store`, so a resumed chat keeps it; turns orange from 3 |
| ✎ files | distinct files successfully edited or written this session |
| cache, 🔥, ⓘ | at the end of the session row: `cache 42m`, how long the prompt cache has left (from the last request or warm; shown once a request has been seen, warmer on or off; orange `lapsed`, `cold` or `!` while the warmer is on and something went wrong); 🔥, the warmer's switch (dim when off, lit with the number of warms sent when on; a press switches it on for 12 hours or off); ⓘ, its options row. See "Keeping the cache warm" |
| turns · age | completed turns and session length |

A part with no data is hidden, so each budget appears only where its CLI and login exist. Readings for Kiro, Copilot, Codex and agy are shared across all chats and all Claude accounts on the Mac (one file in `${XDG_CONFIG_HOME:-~/.config}/session-status-line/`, claimed by the chat that reads, so the others wait for its result) and taken at most every five minutes; if that file cannot be used a chat reads for itself and says so in `/status-line debug`. Claude extra usage is per account; a failed reading keeps the last one, marked with a dim `~` before its number after 30 minutes (other accounts: 6 hours); the number keeps its colour, so a stale warning still shows.

Colour means fill only: the context bar is green under 50% and the limits are plain, then both go gold, orange, and bold red from 90% (overage charges are bold red too); labels, resets and the whole session row are dim. Colours keep at least 3:1 contrast on white, off-white and dark backgrounds (checked in `tests/behaviour.test.tsx`); 4.5:1 is out of reach for one colour on both an off-white (#f5f0e6) and a dark (#1e1e1e) background, where the best possible is about 3.8:1. Layout: when everything fits, one line (budgets split by a dim `│`, groups by `┃`). Otherwise grouped rows: Claude's own state (model, context, 5h, 7d, extra usage), then `helpers` (Kiro, Copilot, Codex, Antigravity, other accounts), then `session` (cost, last turn, files, compactions, turns and age). Each group wraps onto as many rows as it needs, and a budget never splits from its reset time. In the terminal the helpers sit in equal columns with their names padded, so wrapped rows line up; the desktop app's proportional font gets plain spacing. A new provider or account goes into `helpers` with no code change (`groups` in `CONFIG` lists only the Claude and session ids). When the rows would not fit the band's height or width, parts go in `dropOrder`, resets first, one account at a time.

## Keeping the cache warm

Claude's prompt cache holds the conversation for an hour on a subscription (5 minutes otherwise). A chat left idle past that is either compacted or, at the next message, read again in full, which costs much more than reading it from the cache. In a long chat that waits for background work (a run that reports back every two hours) that happens at every wake-up: compaction loses detail each time, a full re-read costs usage each time.

The warmer keeps the cache alive while you wait. While it is on, 50 minutes after the last request of the main conversation that reached the cache (or the last warm), it sends one side request over the conversation (`$.model.fork`: the main thread's last request with one short message after it, "Automated cache keep-alive from the session-status-line mod ... reply with the single word ok"). The answer is dropped: nothing is added to the transcript, the context does not grow, and the model is not woken into a turn. Reading the conversation from the cache renews its lifetime; a warm costs the cache-read price of the conversation (about a tenth of a fresh read) plus a few output tokens, and counts toward the session's cost and your limits like any request. Any real request (your message, a background task reporting back) restarts the countdown, so warms happen only in real idle stretches.

**When it warms, and when it waits.** The warmer only keeps a cache that is still alive; it never revives one:
- Switched on before any message, after `/clear`, after a compaction or a `/model` switch, or once the cache has lapsed (the computer slept, the warmer was off), it waits for your next message and counts from there.
- A resumed chat counts from its last response when Claude Code says the cache is likely still warm.
- The cache's lifetime is read from the main conversation's own requests (their 1 h or 5 min cache writes); until one is seen, 1 h is assumed (`(assumed)` in the status). A 5-minute cache is not warmed: a warm every 3 minutes costs more within the hour than one fresh read.
- A failed warm is tried again at the next minute tick while the cache lives (overload, server error, rate limit, a dropped connection; a warm with no answer in 2 minutes counts as failed). If none gets through before the cache lapses, the warmer switches itself off and says so, and nothing is compacted. An error that will not pass (a login, a bad request) or a warm that finds the cache already gone switches the warmer off and says so. A reply with no words that still read the cache counts as a warm.

**Controls.** Press ⓘ on the band for the options row: the state (cache left, end time, next warm, warms sent), wrapped onto as many lines as the band's width needs, then `Warmer On Off · For 2h 4h 8h 12h ∞ until… · Warm now`, `Every 30m 40m 50m` and `Every chat Off On rests after 12h 24h ∞ · Helper chats Off On · Idle compaction Off On`, the current choice bold; `until…` puts `/status-line warm until ` in the prompt for the time; `×` at the end of its first line, or ⓘ again, closes it. While it is open, ⓘ is never dropped from the band, however few rows the band has (the desktop app gives it few). The same as commands:
- `/status-line warm`: on for 12 hours (or off, when it is on); `warm on` the same without toggling; `warm off`.
- `/status-line warm for 8h` / `for 90m` / `for 1h30m`; `warm until 07:30` (local time, the next time the clock shows it); `warm forever` (until switched off).
- `/status-line warm every 50m`: the wait (2 minutes up to 2 minutes short of the cache's lifetime; default 50). A wait you choose stays through updates of the mod; on the default (`warm every default`, or never changed) the wait follows the mod's current default, and a warm already overdue by a new, shorter default goes at the next minute.
- `/status-line warm every-chat on|off`: every chat's warmer switches on by itself (off by default). It warms until 12 hours after the chat's last message, then rests until the next one; `warm every-chat for 24h` (or any span of at least 1h) or `warm every-chat forever` changes that rest, also from the options row (`rests after 12h 24h ∞`, shown while Every chat is on). Switching the warmer off in a chat keeps it off there; one that stopped itself (an error, a lapse) comes back at the next message. The option holds for every chat on this machine's account and reaches open chats within a minute.
- `/status-line warm helpers on|off`: helper chats (on by default). A chat that herdr-delegate started as a helper for a lead (it sets `MODEL_ROUTER_HELPER`) switches its warmer on by itself and keeps it on until the helper is closed: no 12-hour rest, so a helper the lead keeps for a follow-up round stays cached. Switching the warmer off in a helper chat keeps it off there. Like Every chat, it holds for every chat on this machine's account; a helper of another account follows that account's choice.
- `/status-line warm idle-compact on|off`: the mod's own idle compaction (off by default; see "Idle compaction").
- `/status-line warm skip-compact`: keep the chat as it is instead of the compaction owed after the warmer stopped.
- `/status-line warm now`: one warm at once, whatever the switch says (it does not switch the warmer on), and how much the cache served; `warm status`: the cache and the warmer; `warm help`.

**Idle compaction.** The mod's own, under the `Idle compaction` option (off by default): when on, a quiet chat of 200k tokens or more (`CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS`, as Claude Code reads it) is compacted 5 minutes before its 1-hour cache lapses, once per quiet stretch, unless the warmer keeps the cache; then it waits until the warmer stops, as below. Off, the mod never compacts a quiet chat. It is meant to replace Claude Code's own idle compaction, so turn that off with `"idleCompaction": false` in settings.json; while it is on, the ⓘ row and `warm status` say so.

**Team and Enterprise accounts.** There Claude Code (2.1.330) seats a built-in plugin, `cc-plugin-sec-default`, that sends every compaction past the mods a person installs (the chat shows "session-status-line: its session.compact hook was skipped"). No mod can decline or even see Claude Code's idle compaction, which then compacts a quiet chat about 54 minutes after its last message whatever the warmer does. Set `"idleCompaction": false` and use the option above instead.

**Claude Code's idle compaction, where a mod can decline it.** Claude Code compacts an idle chat shortly before it expects the cache to lapse ("Compacted while idle, before the prompt cache expired"), timing from the last turn: it cannot see a warm, so it would compact a chat the warmer keeps warm. While the warmer is on and the cache alive, the mod declines that compaction (one line in the chat may say so); `warm status` lists the times it declined one in the latest quiet stretch, so you can see whether Claude Code tries again. Compaction that the context needs still runs: `/compact`, any compaction within 5 minutes of a request or with the context 80% full or more.

A declined compaction is owed. Once the warmer stops (switched off, its end time, an error) while the chat is still quiet, the mod compacts the chat itself 5 minutes before the cache lapses, as Claude Code would have; `warm status` and the ⓘ row say when ("compacts at 08:25"). A message before then, switching the warmer back on, or a compaction by Claude Code clears the debt; so do `Skip compaction` in the ⓘ row (shown while one is waiting) and `/status-line warm skip-compact`, and switching the warmer off says how. Like a warm, it is retried every minute while the cache is still alive (a lost connection, the service down) and dropped once the cache has lapsed, since then it would pay for a fresh read of the whole chat; the first failure and the drop each show one notice. One that gives no answer in 10 minutes is not tried again (it may still finish), and a warmer stopped by a lasting error or a lapse owes nothing. With the warmer off and nothing declined, idle compaction runs as before; `"idleCompaction": false` in settings.json turns it off for every chat (and then nothing is ever declined or owed).

The switch belongs to the chat: a new chat, `/clear` or `/resume` starts with the warmer off, unless `Every chat` is on or the chat is a helper (`Helper chats`).

**Subagents are not warmed.** Claude Code's subagents write 5-minute caches, and a warm every few minutes costs more than one fresh read; the mod can only warm the main conversation. Steps that may outlast that lifetime belong with a helper (model-router's rules say so).

## Several Claude accounts

Each Claude account has its own config dir (`CLAUDE_CONFIG_DIR`, default `~/.claude`) and so its own *account key*: `default` for `~/.claude`, else the first 8 hex characters of the SHA-256 of the dir as you wrote it (the suffix Claude Code puts on its macOS Keychain item). Whenever a session gets new 5h / 7d windows from Claude Code (at most once a minute) it writes them, atomically, to `${XDG_CONFIG_HOME:-~/.config}/claude-accounts/<key>.json`: version, key, config dir, label, time and the two windows; no token, no email, no org id, and no plan (Claude Code does not give mods the plan). Sessions of the other accounts read those files and show each as a budget. The label defaults to the dir name without `.claude-` (`~/.claude-uni` is `uni`; the default dir is `main`); `/status-line account-label <name>` sets it, `account-label reset` restores it. The same files let other tools (the model-router's helper picker) know when an account is out of quota.

Optional live read: when a reading is over ten minutes old and the other account's OAuth token is readable (macOS Keychain item `Claude Code-credentials[-<key>]`, else `<config dir>/.credentials.json`) and not expired, the mod asks `api.anthropic.com/api/oauth/usage` for fresher figures, at most every five minutes per account. It never refreshes a token (that would log the other session out) and never stores or shows it. On macOS the first read may make Keychain ask for permission; `/status-line live off` turns the live read off.

## For the model: the usage tool

The mod registers one tool, `mcp__session-status-line__usage` (it appears as `usage`), so the model in the chat can read what the line shows: its own usage and limits, and the budgets of the other agents it can hand work to. The model calls it before it starts long or parallel work, before it chooses a helper or another Claude account, and when you ask about limits. You can ask for it as well ("how much of my 7d limit is left? which helper has room?").

Input: `{ "fresh": true }` (optional). Without it the answer comes from the readings the line already has, which are about five minutes old at most in a chat you work in (a headless run reads nothing until a `fresh` call). With `fresh: true` the mod first re-reads the helper budgets and other accounts whose reading is older than five minutes, with the same readers and the same shared reading as the line, and never more often than that cadence allows (a second `fresh` call within five minutes reads nothing; one slow reader, agy, can take up to a minute). No new endpoint is used.

Output: compact JSON with up to three parts, each left out when it has no data, as on the line:
- `session`: model and effort, `context` (used, total, percent), `limits` (`5h`, `7d`: percent, `resetsAt` as ISO, `resetsIn` as "in 4h14m", and `runsOutIn` when the line shows ⚠: at the pace so far that limit is full in that time, before its reset; `out` instead when a window is at 100%, true for the session's own limits or the labels of the full windows, and then no pace is given for that budget), `costUsd`, `lastTurn`, `compactions`, `turns`, `cache` (time left, or lapsed) and `warmer` (on or off, warms sent, end time).
- `helpers`: one entry per outside budget the line shows (Kiro, Copilot, Codex, each agy group, Argon, Claude extra usage) with its percent (or used and limit), reset, `runsOutIn`, `readingAge` and `stale` (the line's dim `~`); a budget with a window at 100% says `out`, never a pace. A budget whose latest read failed keeps its last good figures and says `readFailed: <the error>` with the age of that reading; a Kiro login gone stale says `needsLogin`.
- `accounts`: the other Claude accounts: label, `5h` and `7d` windows with resets, `runsOutIn`, `readingAge`, `stale`.

### Budget reminders

Without being asked, the mod tells the model in the chat when a budget it is using runs low, so a long run does not hit a limit unannounced. The reminder is a short user-style message, sent only when a budget is due, with the percent, the time to run out at the current pace and the reset. A budget gets one reminder when it first shows a pace to run out, another each time the time left to the limit halves, and one when it is used up; a new window starts over. Budgets in use are this account's own limits always, and a helper's or another account's only after this chat has launched work there (a `hc run` or `helpers.py run` of a template such as `kiro-…`, `copilot-…`, `codex-…`, `agy-…`, `home-…`, `uni-…`, `personal-…`, or a `start` of the model-router's plan tool). Helper budgets that were never launched to are never mentioned. In a helper chat only its own account is reminded. `/status-line nudge off` stops all of it (the choice is kept across chats); the line and the `usage` tool are unaffected.

No token, e-mail, organization id, account key or config path is in the answer. `/status-line quotas off` also stops the fresh reads: the answer then carries the session's own figures and `outsideBudgets: off`, and no helpers or accounts. The tool reads only; it changes nothing.

On Team and Enterprise accounts Claude Code's built-in `cc-plugin-sec-default` plugin may withhold the tools a person's mods register (the mod API's `register` says it withholds them while it would refuse them). Where that happens the model never sees `usage`, and the line is the only view: see "Team and Enterprise accounts" above for the same plugin's other effects. `/status-line debug` lists "usage tool" under its last misses when the engine refused the registration; a tool that was registered but withheld shows nothing there, so check the tool list of a chat (`/mcp`) when the model says it has no such tool.

## Commands

- `/status-line help`: a one-minute tour (what it shows, the most useful commands, the guide).
- `/status-line`: toggle; `on` / `off`.
- `/status-line auto|one|rows`: layout. `auto` (default) uses one line when it fits, else the rows; `two` still works and means `rows`.
- `/status-line quotas on|off`: read the outside budgets or not (on by default); `on` reads them now. Off also stops the usage tool's fresh reads.
- `/status-line nudge on|off`: unasked budget reminders to the model (on by default; see "Budget reminders").
- `/status-line account-label <name>`: how this account appears in the other accounts' status lines (`reset` restores the default); with no name it shows the current one.
- `/status-line live on|off`: the optional live read of other accounts' limits (on by default).
- `/status-line warm [on | off | now | forever | for <span> | until HH:MM | every <minutes> | every-chat on|off | every-chat for <span>|forever | helpers on|off | idle-compact on|off | skip-compact | status | help]`: the cache warmer (above).
- `/status-line update`: check for a newer version now (ignoring the daily back-off), say which version is installed and which is the latest, and, if a newer one exists, put an update request in the prompt box (Enter sends it; Claude runs `claude plugin marketplace update` and `claude plugin update` with its shell, which also works in the desktop app, and reminds you to `/reload-plugins`). `update dismiss` stops announcing the latest version; a later one is announced again.
- `/status-line update-check on|off`: the quiet daily check (on by default; `CLAUDE_PLUGINS_NO_UPDATE_CHECK=1` turns it off for strict setups). It reads the published `plugin.json` from GitHub once every 24 hours (6 hours after a failure), with a 5 second limit, never shows an error, and keeps what it found per Claude account, so each account notices on its own. A newer version shows one toast, once per version; nothing is added to the status line. A copy loaded from a folder (a checkout, `--plugin-dir`, `CLAUDE_CODE_PLUGIN_DIRS`) never checks.
- `/status-line debug`: version, surface, measured band width, the width of each drawn line and the last budget readings.

The choices are remembered across chats. `NO_COLOR=1` drops colours; `SESSION_STATUS_ASCII=1` uses plain ASCII glyphs.

## Install

From this marketplace: `/plugin install session-status-line --marketplace Horef/claude-plugins` (or `/plugin install session-status-line@horef-claude-plugins` where the marketplace is already added). To load it from a folder instead, set `CLAUDE_CODE_PLUGIN_DIRS` to the plugin's path in the `settings.json` of `$CLAUDE_CONFIG_DIR` (default `~/.claude`; an `env` entry) and add `CLAUDE_CODE_PLUGIN_DIR_WATCH=1` to reload it on edits.

Colours, thresholds, icons, widths, drop order and the groups are in the `CONFIG` object at the top of `hooks/register.tsx`.

## Known limits

- The `usage` tool is registered at the start of every chat, interactive or not, but is verified only against the function-hooks test runner; whether the engine lists it on a Team or Enterprise account (sec-default) is not verified on one.
- Claude Code does not announce a model or effort change between turns, so those update at the next request (model: at most a minute).
- Chats compacted before this mod was loaded start at 0; `/clear` starts a new conversation and resets the count.
- The Codex limits are verified against a live response (a free plan: one monthly window); how a paid plan's `secondary_window` looks is taken from Codex's rollout format. The Linux Kiro path and the live read of another account's usage (`utilization` field) are not verified against a real install.
- The cache warmer learns the cache's lifetime from the main conversation's cache writes; a request that only read the cache does not say it, so a chat whose first request this session only read assumes 1 h until one writes. That a warm's read renews the 1 h lifetime is the API's documented behaviour, first seen live on 2026-11-21 (`warm now` read 161k tokens); a warm after 50 idle minutes is the check.
- Tests (`tests/render.test.tsx`, `tests/accounts.test.tsx`, `tests/behaviour.test.tsx`, `tests/warm.test.tsx`, `tests/idle.test.tsx`, `tests/update.test.tsx`, `tests/usage.test.tsx`, `tests/nudge.test.tsx`) run in Claude Code's function-hooks test runner: `claude plugin test plugins/session-status-line`. They are not run in CI.
