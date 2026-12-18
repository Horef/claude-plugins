# Keeping an idle helper's prompt cache warm (O52)

A helper left idle may lose its prompt cache, and its next turn then re-reads the whole context at the uncached price. A
keep-alive is itself a billed turn, and every provider's cache lives differently. So nothing is assumed: `helpers.py cache`
measures each provider's cache life from its own records, and `helpers.py warm` pings an idle helper only when that pays.
Claude helpers are never warmed here: session-status-line keeps them warm.

## Measuring: `helpers.py cache [provider ...] [--json]`

Read-only, from the provider's records of the last `warming.lookback_days` days (config):

- **Sample:** a call whose previous call in the same stream (one session, one model; a Copilot sub-agent is its own stream)
  had a large input (at least the median input of all the provider's calls) and whose own input did not shrink (a
  compaction or rewind is not a cache test). Its **gap** is the idle time between the previous call's end and its start;
  it is **warm** when it read at least half the previous input from cache.
- **Bands:** gaps in doubling bands (0-1, 1-2, 2-4 ... min). Adjacent bands are pooled upwards until an exact one-sided
  binomial test against 1/2 decides the pool warm or cold at `warming.confidence` (config); a pool needs at least
  `log(1 - confidence) / log(1/2)` samples (4 at 0.9). `cache` prints the samples per band and the pools.
- **Cache life** = the lower edge of the first pool decided cold; **keep-alive time** = the lower edge of the last warm pool
  before it. Pinging there is safe and at most about twice as often as needed. With no cold pool there is no cache life
  (and no warming): the gaps seen stayed warm, or too few to decide; "too few samples" is said as such.
- Providers whose records name models (Copilot) are also measured per model, and `warm` uses the helper's own model:
  on 2026-12-18 Copilot's claude-opus-5.5 had an 8 min life (keep-alive at 4 min) while Sonnet and GPT were not decided.

What each provider records (`cache_source` in `helpers.default.json`; `cache` lists what it looked at):

| Provider | Records | Cache figures |
|---|---|---|
| Codex | `$CODEX_HOME/sessions/**/rollout-*.jsonl` (default `~/.codex`) | `token_count` events: `last_token_usage.input_tokens`, `cached_input_tokens`; the event time is the call's end (no duration), `session_meta` gives cwd |
| Copilot | `$COPILOT_HOME/session-state/<id>/events.jsonl` (default `~/.copilot`) | `session.usage_record`: `usage.inputTokens` (cached included), `cacheReadTokens`, `duration`, `model`, `accounting.sourceSessionId` (another id = a sub-agent); `inuse.<pid>.lock` names the live process |
| Kiro | `~/.kiro/sessions/cli/*.json` (v1); `~/.kiro/sessions/<hash>/sess_*/messages.jsonl` (v3) | v1 has per-turn `input_token_count`, `cache_read_input_token_count`, all 0 when checked; v3 only credits per turn: **not measurable** |
| agy | `~/.gemini/antigravity-cli/conversations/*.db`, `conversation_summaries.db`, `cli.log` | protobuf without field names, no token counts in the logs: **not measurable** (never guessed) |

## Warming: `helpers.py warm <name> --until <90m|2h|17:30|YYYY-MM-DDTHH:MM>`

Start it in the background (`... &` or the harness's background mode) when an idle non-Claude helper will get more work
later. `--until` is required: when you expect to reuse it, or give up on it. Each decision is a JSON line on stdout.

- Refuses (exit 1, nothing sent): a Claude helper; no price figures; no measured cache life for its provider or model; the
  helper not idle; its session not found in the records (matched by its pid's lock file, else its cwd and start time); a
  warmer already running for it.
- Loop: when the helper's idle time reaches the keep-alive time, it sends one short keep-alive (`hc send --if idle --wait`),
  which restarts the idle span. Before each one it checks the pings still needed up to `--until` against the one cold
  re-read they save, and stops if they cost as much or more.
- Stops (exit 0) at `--until`, when the helper is gone, when it is in use (working, or a turn that was not a keep-alive),
  when it is already idle past the cache life, or when no ping is needed or worth it; exit 1 when it is blocked or errored.
- `helpers.py kill <name>` stops its warmer first (`warmer_stopped` in the report). The warmer's pid is in
  `~/.config/herdr-delegate/warmers/<address>.json`.

### Price figures (required config, no defaults)

In the user config (`helpers.py config` prints its path), per provider:

```json
{"providers": {"copilot": {"warm": {"cached_input_ratio": 0.1, "request_charge": 0, "source": "<pricing page, date>"}}}}
```

- `cached_input_ratio`: price of a cached input token / an uncached one, from the provider's or plan's pricing. Copilot's own records carry per-model prices in `usage.copilotUsage.tokenDetails` (claude-sonnet-5.5 on
  2026-12-18: cache read 0.05 of input).
- `request_charge`: what one request costs on top of its tokens (0 for plans billed by tokens).
- `input_price_per_mtok`: uncached input price per million tokens, in the same unit; required only when `request_charge`
  is not 0, since the charge and the tokens must then be added up. `price_unit`: optional label for that unit.
- `source`: where the figures come from, recorded in the warmer's start line.

Cost model: a keep-alive costs `request_charge + context x ratio` (tokens at the input price); one warm re-read saves
`context x (1 - ratio)`. The context is the helper's last own call's input plus output, from the records. Left out: the
keep-alive's own few tokens and any cache-write premium (Copilot charged 1.25x for Claude cache writes), so a keep-alive
costs slightly more than counted, and a decision near even is slightly optimistic.
