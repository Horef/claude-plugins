# Keeping an idle helper's prompt cache warm (O52, O53)

A helper left idle may lose its prompt cache, and its next turn then re-reads the whole context at the uncached price. A
keep-alive is itself a billed turn, and every provider's cache lives differently. So nothing is assumed: `helpers.py cache`
measures each provider's cache life and prices from its own records, and `helpers.py warm` pings an idle helper only when
that pays.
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
  before it. Pinging there is safe and at most about twice as often as needed.
- **No cold point** (Codex on 2026-12-20: warm in every pool up to 128 min): no cache life is claimed, but the keep-alive
  time is the lower edge of the longest pool decided warm, whose upper edge is the longest gap the records show warm
  (`cache`: "no cold point; keep-alive within 128 min, the longest measured-warm gap (a ping at 32 min idle)"). A ping
  there lands where calls are known to find the cache warm; the band edges are the margin. Beyond that nothing is known:
  `warm` never lets the helper idle past it. With no warm pool either, there is no warming; "too few samples" is said as such.
- Providers whose records name models (Copilot) are also measured per model, and `warm` uses the helper's own model:
  on 2026-12-18 Copilot's claude-opus-5.5 had an 8 min life (keep-alive at 4 min) while Sonnet and GPT were not decided.
  Codex names the model in `turn_context`; each model is its own stream there too.

What each provider records (`cache_source` in `helpers.default.json`; `cache` lists what it looked at):

| Provider | Records | Cache figures |
|---|---|---|
| Codex | `$CODEX_HOME/sessions/**/rollout-*.jsonl` (default `~/.codex`) | `token_count` events: `last_token_usage.input_tokens`, `cached_input_tokens`; the event time is the call's end (no duration), `session_meta` gives cwd, `turn_context` the model |
| Copilot | `$COPILOT_HOME/session-state/<id>/events.jsonl` (default `~/.copilot`) | `session.usage_record`: `usage.inputTokens` (cached included), `cacheReadTokens`, `duration`, `model`, `accounting.sourceSessionId` (another id = a sub-agent); `inuse.<pid>.lock` names the live process |
| Kiro | `~/.kiro/sessions/cli/*.json` (v1); `~/.kiro/sessions/<hash>/sess_*/messages.jsonl` (v3) | v1 has per-turn `input_token_count`, `cache_read_input_token_count`, all 0 when checked; v3 only credits per turn: **not measurable** |
| agy | `~/.gemini/antigravity-cli/conversations/*.db`, `conversation_summaries.db`, `cli.log` | protobuf without field names, no token counts in the logs: **not measurable** (never guessed) |

## Warming: `helpers.py warm <name> --until <90m|2h|17:30|YYYY-MM-DDTHH:MM>`

Start it in the background (`... &` or the harness's background mode) when an idle non-Claude helper will get more work
later. `--until` is required: when you expect to reuse it, or give up on it. Each decision is a JSON line on stdout.

- Refuses (exit 1, nothing sent): a Claude helper; no measured keep-alive time for its provider or model; prices not
  decided for its model; the helper not idle; its session not found in the records (matched by its pid's lock file, else
  its cwd and start time); a warmer already running for it.
- Loop: when the helper's idle time reaches the keep-alive time, it sends one short keep-alive (`hc send --if idle --wait`),
  which restarts the idle span. Before each one it reads the prices again and checks the pings still needed up to
  `--until` against the one cold re-read they save, and stops if they cost as much or more.
- Stops (exit 0) at `--until`, when the helper is gone, when it is in use (working, or a turn that was not a keep-alive),
  when it is already idle past the cache life (or, with no cold point, past the longest measured-warm gap), or when no
  ping is needed or worth it; exit 1 when it is blocked or errored, or the prices are no longer decided.
- `helpers.py kill <name>` stops its warmer first (`warmer_stopped` in the report). The warmer's pid is in
  `~/.config/herdr-delegate/warmers/<address>.json`.

## Prices: from the records (`prices.py`), the config overriding

Every price is in units of one uncached input token of the helper's model, so the provider's currency cancels out. Each
decision reads them again (the newest record is the current price list) and logs them with where they came from; `cache`
shows them per provider and model. The provider's `price_source` in `helpers.default.json` names the reader.

- **Copilot** (`copilot-usage-details`): every `session.usage_record` states its prices in `usage.copilotUsage.tokenDetails`
  (`costPerBatch` nano-AIU per `batchSize` tokens, per `tokenType`: input, cache_read, cache_write, output). The newest
  record holding the helper's model's prices is used (any session). The per-request part is what `totalNanoAiu` holds
  beyond the token charges: 0 in all 12,363 records on 2026-12-20, so Copilot is billed per token. On that day Claude
  and GPT models alike charged 0.05 of input for a cached token and 1.25 for a cache write. A model no record prices
  refuses, naming the override.
- **Codex** (`codex-window-share`): billed as a share of its rate-limit windows, which the rollouts report only as a whole
  percent (`rate_limits.primary/secondary.used_percent`, `window_minutes`, `resets_at`) beside each call's tokens. The
  share per token of each model and type (uncached input, cached input, cache write, output) is fitted by least squares:
  in each window instance (one `resets_at`, give or take half the window), the first call reporting each higher whole
  percent is a point (that percent, the instance's cumulative tokens per model and type up to it); one offset per instance
  absorbs use before the records and elsewhere. Concurrent sessions report stale snapshots (a lower percent after a
  higher one), so only new highs count. Errors are clustered by instance: the covariance is cluster-robust, the t quantile
  has instances - 1 degrees of freedom, and a fit needs more instances than weights (else "not decided"). The cached price
  is the ratio of the cached to the uncached weight, with Fieller's interval at `warming.confidence`: decided only when
  the interval is bounded and not wholly below 0 (the uncached weight resolved above zero). Each window is fitted on its own and the
  narrowest decided interval is used (on 2026-12-20 the 7-day window had 2 instances, too few). Codex records no
  cache-write tokens (`cache_write_input_tokens` all 0), so a cold re-read is plain uncached input (1). A per-request
  column, tried on 2026-12-20, was not resolved from zero for any model, so none is fitted. On 2026-12-20 (761 ticks in 20
  five-hour windows): gpt-6.3-astra 0.058 [0.047, 0.073], gpt-6.2-sol 0.023 [0.019, 0.027] at confidence 0.9.
  Undecided: "not decided" with the sample counts, and `warm` refuses, naming the override.

**Cost model:** a keep-alive costs `request + context x cached_input`; the cold re-read it saves costs
`context x cache_write` instead of the keep-alive's `context x cached_input`. Each price is taken at the end of its interval
least favourable to pinging (the cached price's upper end, the cache write's lower end), so a ping is sent only when it
pays across the whole interval. The context is the helper's last own call's input plus output, from the records. Left
out: the keep-alive's own few tokens (and its output, priced higher), so a decision near even is slightly optimistic.

### Overriding the prices in the config

In the user config (`helpers.py config` prints its path), per provider; when any is set, all are required and they win
over the records (the warm log and `cache` say "from the config ..., overriding the records"):

```json
{"providers": {"codex": {"warm": {"cached_input_ratio": 0.1, "cache_write_ratio": 1, "request_charge": 0, "source": "<pricing page, date>"}}}}
```

- `cached_input_ratio`: price of a cached input token / an uncached one; `cache_write_ratio`: price of a token written to
  the cache / an uncached one (1 where the provider charges no write).
- `request_charge`: what one request costs on top of its tokens (0 for plans billed by tokens).
- `input_price_per_mtok`: uncached input price per million tokens, in the same unit; required only when `request_charge`
  is not 0, since the charge and the tokens must then be added up. `price_unit`: optional label for that unit.
- `source`: where the figures come from, recorded in every warm decision.
