#!/usr/bin/env python3
"""Scripted evals for the prompt-cache warmer (O52): `helpers.py cache` measures each provider's cache life from its own
records, `helpers.py warm` keeps an idle helper warm only when that pays, and `helpers.py kill` stops the warmer.
Cases 9-15 (O53): prices read from the records (Copilot usage records, a fitted Codex window share), the config overriding.

Provider records are fake (Codex rollouts and Kiro sessions written into a temp HOME / CODEX_HOME); `warm` runs in-process
with a fake clock and fake hc calls, and once as a real process that `kill` stops (a fake `hc` on PATH). No real terminal,
record or config is touched. Exit 0 when every check passes.
"""
import contextlib
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
tmp = Path(tempfile.mkdtemp(prefix="herdr-delegate-warm-")).resolve()
os.environ["XDG_CONFIG_HOME"] = str(tmp / "cfg")
os.environ["HOME"] = str(tmp / "home")
os.environ["CODEX_HOME"] = str(tmp / "codex")
os.environ["COPILOT_HOME"] = str(tmp / "copilot")
import helpers  # noqa: E402
import cache_life  # noqa: E402

PY = sys.executable
failures = 0


def check(ok, text):
    global failures
    failures += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {text}")


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def codex_session(name, cwd, start, calls):
    """A rollout file: session_meta, then one token_count per call (t, input, cached, output); each call repeated once, as
    Codex does, to check that a repeated total is read once."""
    d = Path(os.environ["CODEX_HOME"]) / "sessions" / "2026" / "12" / "01"
    d.mkdir(parents=True, exist_ok=True)
    lines = [{"timestamp": iso(start), "type": "session_meta", "payload": {"id": name, "timestamp": iso(start), "cwd": str(cwd)}}]
    total = 0
    for t, inp, cached, out in calls:
        total += inp + out
        ev = {"timestamp": iso(t), "type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": {"total_tokens": total},
            "last_token_usage": {"input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out}}}}
        lines += [ev, ev]
    (d / f"rollout-{name}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))


def write_config(over):
    f = Path(os.environ["XDG_CONFIG_HOME"]) / "herdr-delegate" / "helpers.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(over))


def copilot_session(sid, cwd, start, calls):
    """A Copilot events.jsonl: session.start with cwd, then a usage record per call (t end, input, cached, output, model,
    sub-agent?), each lasting 2 s."""
    d = Path(os.environ["COPILOT_HOME"]) / "session-state" / sid
    d.mkdir(parents=True, exist_ok=True)
    lines = [{"type": "session.start", "timestamp": iso(start), "data": {"context": {"cwd": str(cwd)}}}]
    for t, inp, cached, out, model, sub in calls:
        lines.append({"type": "session.usage_record", "timestamp": iso(t), "data": {"usage": {
            "inputTokens": inp, "cacheReadTokens": cached, "outputTokens": out, "duration": 2000, "model": model,
            "accounting": {"sourceSessionId": "sub-" + sid if sub else sid}}}})
    (d / "events.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))


# Measurement records: each sample is a session with a small first call, a large one, and after the gap a third call that
# is warm (all of the large context read from cache) or cold. Gaps per band: up to 8 min warm, from 8 min cold.
past = time.time() - 5 * 86400
PLAN = [(0.5, True), (1.5, True), (3, True), (6, True), (12, False), (40, False)]
k = 0
for gap, warm in PLAN:
    for i in range(6):
        t0 = past + k * 7200
        codex_session(f"s{k}", tmp / "old", t0, [(t0, 1000, 0, 50), (t0 + 6, 60000, 0, 500),
                                                (t0 + 6 + gap * 60, 61000, 60000 if warm else 0, 500)])
        # Copilot, two models: m-short has the same 8 min life; m-long stays warm at every gap (no cold band).
        for model, w in (("m-short", warm), ("m-long", True)):
            copilot_session(f"{model}-{k}", tmp / "old", t0, [(t0 + 2, 1000, 0, 50, model, False), (t0 + 8, 60000, 0, 500, model, False),
                                                             (t0 + 8 + gap * 60, 61000, 60000 if w else 0, 500, model, False)])
        k += 1

out = io.StringIO()
with contextlib.redirect_stdout(out):
    code = helpers.main(["cache", "codex", "--json"])
m = json.loads(out.getvalue())["codex"] if code == 0 else {}
bands = {b["band"]: (b["warm"], b["n"]) for b in m.get("bands", [])}
check(m.get("measurable") and m.get("life_min") == 8 and m.get("horizon_min") == 4 and m.get("samples") == 36
      and bands.get("4-8 min") == (6, 6) and bands.get("8-16 min") == (0, 6),
      f"Codex: cache life 8 min, keep-alive at 4 min from sample rollouts: life {m.get('life_min')}, "
      f"horizon {m.get('horizon_min')}, samples {m.get('samples')}, bands {bands}")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    helpers.main(["cache", "codex"])
check("cache life 8 min, keep-alive at 4 min idle" in out.getvalue() and "8-16 min 0/6" in out.getvalue(),
      f"cache prints the life and the samples per gap band: {out.getvalue().strip().splitlines()[1:3]}")

# Too few samples: two warm calls decide nothing at confidence 0.9 (needs 4).
few = cache_life.analyse([{"calls": [{"t": 0, "start": 0, "input": 50000, "cached": 0, "output": 0, "stream": "m"},
                                     {"t": 60, "start": 60, "input": 50000, "cached": 50000, "output": 0, "stream": "m"},
                                     {"t": 120, "start": 120, "input": 50000, "cached": 50000, "output": 0, "stream": "m"}]}], 0.9)
check(few["life_min"] is None and few["why"] == "too few samples to decide", f"too few samples says so: {few.get('why')}")

# Not measurable: Kiro records whose token counts are all 0, and agy (no readable cache figures; the config says what was looked at).
kd = Path(os.environ["HOME"]) / ".kiro" / "sessions" / "cli"
kd.mkdir(parents=True)
(kd / "k1.json").write_text(json.dumps({"session_id": "k1", "cwd": "/x", "created_at": iso(past), "session_state": {
    "conversation_metadata": {"user_turn_metadatas": [
        {"end_timestamp": iso(past + 60 * i), "turn_duration": {"secs": 5, "nanos": 0}, "input_token_count": 0,
         "cache_read_input_token_count": 0, "output_token_count": 0} for i in range(5)]}}}))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    helpers.main(["cache", "kiro", "agy", "--json"])
got = json.loads(out.getvalue())
check(got["kiro"]["measurable"] is False and "no input token counts" in got["kiro"]["why"] and got["kiro"]["looked"],
      f"Kiro with zero token counts is not measurable, with what was looked at: {got['kiro'].get('why')}")
check(got["agy"]["measurable"] is False and "protobuf" in got["agy"]["why"] and got["agy"]["looked"],
      f"agy is not measurable, never guessed: {got['agy'].get('why', '')[:60]}")

# ---------------------------------------------------------------- warm, in-process with a fake clock and fake hc
NOW = time.time()
helper_cwd = tmp / "wt-h1"
helper_cwd.mkdir()
created = NOW - 3600
codex_session("live", helper_cwd, created + 30, [(created + 40, 40000, 0, 300), (created + 100, 52000, 40000, 700)])
PRICES = {"cached_input_ratio": 0.1, "cache_write_ratio": 1, "request_charge": 0, "source": "eval figures, not real prices"}
write_config({"providers": {"codex": {"warm": PRICES}, "home": {"kind": "claude", "config_dir": str(tmp / "claude-home")}}})


class Fake:
    def __init__(self, idle_since, template="codex-standard", status="idle", turn=1, cwd=None):
        self.clock = idle_since + 60
        self.rec = {"address": "t9", "name": "h1", "state": "live", "template": template, "turn": turn, "cwd": str(cwd or helper_cwd),
                    "created_ms": created * 1000, "pid": 4242, "foreground": {"pid": 4242}, "status": {"state": status},
                    "status_ms": idle_since * 1000}
        self.pings = []
        self.on_ping = None
        self.later = []  # changes that show from the second record read after a ping on (the lead's own message)

    def record(self, name):
        if self.later:
            self.later[0] -= 1
            if not self.later[0]:
                self.rec["turn"] += 1
                self.later.clear()
        return dict(self.rec, status=dict(self.rec["status"]))

    def ping(self, address, timeout):
        self.pings.append(self.clock)
        self.clock += 20  # the keep-alive turn
        self.rec["turn"] += 1
        self.rec["status_ms"] = self.clock * 1000
        if self.on_ping:
            self.on_ping(self)
        return True, "{}"


def run_warm(fake, until_min):
    helpers._clock = lambda: fake.clock
    helpers._sleep = lambda s: setattr(fake, "clock", fake.clock + s)
    helpers.hc_record, helpers.hc_ping = fake.record, fake.ping
    out, err = io.StringIO(), io.StringIO()
    idle_since = fake.rec["status_ms"] / 1000
    until = dt.datetime.fromtimestamp(idle_since + until_min * 60).isoformat(timespec="seconds")
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = helpers.main(["warm", "h1", "--until", until])
    lines = [json.loads(l) for l in out.getvalue().splitlines() if l.startswith("{")]
    return code, lines, err.getvalue()


real = (helpers._clock, helpers._sleep, helpers.hc_record, helpers.hc_ping)
try:
    # 1. one keep-alive at the measured keep-alive time (4 min idle), before the cache life (8 min); then none needed to --until.
    f = Fake(NOW - 60)
    code, lines, err = run_warm(f, 6)
    idle = [round((p - (NOW - 60)) / 60, 2) for p in f.pings]
    check(code == 0 and len(f.pings) == 1 and 4 <= idle[0] < 8 and "--until" in lines[-1]["why"],
          f"warm sends one keep-alive before the cache life: pings at {idle} min idle, exit {code}, last: {lines[-1].get('why') if lines else err}")
    start = lines[0] if lines else {}
    check(start.get("life_min") == 8 and start.get("prices", {}).get("source") and start.get("confidence") == 0.9,
          "warm records the measured life, the prices and the confidence it used")
    # 2. --until stops it: with 10 min, pings at 4 and 8 min idle (each idle span restarts), none at or after --until.
    f = Fake(NOW - 60)
    code, lines, err = run_warm(f, 10)
    until = NOW - 60 + 600
    check(code == 0 and len(f.pings) == 2 and all(p < until for p in f.pings) and "--until" in lines[-1]["why"],
          f"--until stops it: {len(f.pings)} pings, all before --until; {lines[-1].get('why') if lines else err}")
    # 3. no keep-alive when the pings cost more than the cold re-read they save.
    write_config({"providers": {"codex": {"warm": dict(PRICES, cached_input_ratio=0.6)}}})
    f = Fake(NOW - 60)
    code, lines, err = run_warm(f, 6)
    check(code == 0 and not f.pings and "cost more" in lines[-1]["why"] and lines[-1]["context"] == 52700,
          f"no keep-alive when it costs more: {len(f.pings)} pings, {lines[-1] if lines else err}")
    # 3b. a request charge counts: cheap tokens but a charge per request bigger than the saving.
    write_config({"providers": {"codex": {"warm": dict(PRICES, request_charge=1, input_price_per_mtok=2)}}})
    f = Fake(NOW - 60)
    code, lines, err = run_warm(f, 6)
    check(code == 0 and not f.pings and "cost more" in lines[-1]["why"], f"a per-request charge can make it not worth it: {lines[-1] if lines else err}")
    # 4. a missing price fails loudly, naming the field; nothing is sent.
    write_config({"providers": {"codex": {"warm": {"cached_input_ratio": 0.1, "source": "x"}}}})
    f = Fake(NOW - 60)
    code, lines, err = run_warm(f, 30)
    check(code == 1 and not f.pings and "providers.codex.warm.request_charge" in err, f"a missing price fails loudly: exit {code}, {err.strip()[:120]}")
    write_config({"providers": {"codex": {"warm": dict(PRICES, request_charge=0.5)}}})
    code, lines, err = run_warm(Fake(NOW - 60), 30)
    check(code == 1 and "input_price_per_mtok" in err, f"a request charge without the input price fails loudly: {err.strip()[:100]}")
    # 5. never a Claude helper.
    write_config({"providers": {"codex": {"warm": PRICES}, "home": {"kind": "claude", "config_dir": str(tmp / "claude-home")}}})
    f = Fake(NOW - 60, template="home-standard")
    code, lines, err = run_warm(f, 30)
    check(code == 1 and not f.pings and "session-status-line" in err, f"a Claude helper is never warmed: exit {code}, {err.strip()[:100]}")
    # 6. a provider without a measured cache life is not warmed.
    f = Fake(NOW - 60, template="kiro-standard")
    write_config({"providers": {"codex": {"warm": PRICES}, "kiro": {"warm": PRICES}}})
    code, lines, err = run_warm(f, 30)
    check(code == 1 and not f.pings and "no measured cache life" in err, f"no measured cache life, no warming: {err.strip()[:100]}")
    # 7. the lead reuses the helper: after a turn that was not a keep-alive, the warmer stops.
    write_config({"providers": {"codex": {"warm": PRICES}}})
    f = Fake(NOW - 60)
    f.on_ping = lambda fk: fk.later.append(2)  # the lead's own message lands after the keep-alive turn
    code, lines, err = run_warm(f, 30)
    check(code == 0 and len(f.pings) == 1 and "in use" in lines[-1]["why"], f"stops once the helper is in use: {lines[-1] if lines else err}")
    # 8. Copilot measures each model apart and warms by the helper's own model (its last own call; a sub-agent's is left out).
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        helpers.main(["cache", "copilot", "--json"])
    bm = json.loads(out.getvalue())["copilot"].get("by_model", {})
    check(bm.get("m-short", {}).get("life_min") == 8 and bm.get("m-long", {}).get("life_min") is None,
          f"cache measures each model apart: {bm}")
    write_config({"providers": {"copilot": {"warm": PRICES}}})
    for model, cwd in (("m-short", tmp / "wt-c1"), ("m-few", tmp / "wt-c2")):
        cwd.mkdir()
        copilot_session("live-" + model, cwd, created + 30, [(created + 40, 40000, 0, 300, model, False),
                                                            (created + 100, 52000, 40000, 700, model, False),
                                                            (created + 160, 9000, 0, 100, "m-other", True)])
    f = Fake(NOW - 60, template="copilot-standard", cwd=tmp / "wt-c1")
    code, lines, err = run_warm(f, 6)
    check(code == 0 and len(f.pings) == 1 and lines[0].get("model") == "m-short"
          and any(l.get("context") == 52700 for l in lines),
          f"a Copilot helper is warmed by its own model's life and context: exit {code}, model {lines[0].get('model') if lines else err}")
    f = Fake(NOW - 60, template="copilot-standard", cwd=tmp / "wt-c2")
    code, lines, err = run_warm(f, 30)
    check(code == 1 and not f.pings and "m-few" in err and "no measured cache life" in err,
          f"a model whose records decide nothing is not warmed, even when another model's is known: {err.strip()[:120]}")

    # ------------------------------------------------ prices from the providers' own records (O53)
    # 9. no config prices and no Copilot record stating the model's prices: refuses loudly, naming the override.
    write_config({})
    code, lines, err = run_warm(Fake(NOW - 60, template="copilot-standard", cwd=tmp / "wt-c1"), 6)
    check(code == 1 and "m-short" in err and "no usage record states prices" in err and "providers.copilot.warm" in err,
          f"a model missing from the Copilot price records refuses loudly: exit {code}, {err.strip()[:160]}")
    # 10. Copilot's prices from its newest usage record (an older one states other prices), used in the decision, with
    # the cold re-read at the cache-write price: 20 pings at 0.05 cost 1.0 context, the saving is 1.25 - 0.05 = 1.2
    # contexts (at the plain input price it would be 0.95, and no ping would pay).
    def copilot_priced(sid, t, cached_per_m):
        d = Path(os.environ["COPILOT_HOME"]) / "session-state" / sid
        d.mkdir(parents=True, exist_ok=True)
        per_m = {"input": 400e9, "cache_read": cached_per_m, "cache_write": 500e9, "output": 2000e9}
        counts = {"input": 1000, "cache_read": 0, "cache_write": 0, "output": 10}
        details = [{"batchSize": 1000000, "costPerBatch": per_m[k], "tokenCount": counts[k], "tokenType": k, "model": "m-short"}
                   for k in per_m]
        total = sum(counts[k] * per_m[k] / 1e6 for k in per_m)
        (d / "events.jsonl").write_text(json.dumps({"type": "session.usage_record", "timestamp": iso(t), "data": {"usage": {
            "inputTokens": 1000, "cacheReadTokens": 0, "outputTokens": 10, "duration": 1000, "model": "m-short",
            "accounting": {"sourceSessionId": sid}, "copilotUsage": {"tokenDetails": details, "totalNanoAiu": total}}}}) + "\n")
        return d / "events.jsonl"
    copilot_priced("priced-old", NOW - 3 * 86400, 200e9)
    newest = copilot_priced("priced-new", NOW - 86400, 20e9)
    code, lines, err = run_warm(Fake(NOW - 60, template="copilot-standard", cwd=tmp / "wt-c1"), 4 + 4 * 20)
    ping = next((l for l in lines if l.get("event") == "ping"), {})
    pr = ping.get("prices", {})
    check(ping and pr.get("from") == "records" and str(newest) in pr.get("source", "") and pr.get("cached_input") == 0.05
          and pr.get("cache_write") == 1.25 and pr.get("request") == 0 and lines[0].get("prices", {}).get("from") == "records",
          f"Copilot prices come from its newest usage record and are logged per decision: {pr or lines[-1:] or err}")
    check(ping.get("pings_left") == 20 and ping.get("cost") == 52700 and ping.get("saving") == round(52700 * 1.2, 1),
          f"the cold re-read is priced at cache_write (1.25), so 20 pings at 0.05 pay: cost {ping.get('cost')}, "
          f"saving {ping.get('saving')}")
    # 11. a config price overrides the records, and the log says so: at 0.1 and a cache write of 1, 20 pings do not pay.
    write_config({"providers": {"copilot": {"warm": PRICES}}})
    code, lines, err = run_warm(Fake(NOW - 60, template="copilot-standard", cwd=tmp / "wt-c1"), 4 + 4 * 20)
    last = lines[-1] if lines else {}
    check(code == 0 and "cost more" in last.get("why", "") and last.get("prices", {}).get("from") == "config"
          and "overrides the records" in last.get("prices", {}).get("note", ""),
          f"a config price overrides the records, and the log says so: {last or err}")

    # Codex: window share per token type, fitted from whole-percent ticks. Each rollout below is one 300-min window
    # instance: calls 5 min apart whose context grows (each re-reads the last one from cache), and the used_percent the
    # records would show, the floor of an offset plus 40 %/Mtok uncached, 2.4 cached, 300 output (cached/uncached 0.06).
    import random
    W = {"uncached": 40e-6, "cached": 2.4e-6, "output": 300e-6}

    def codex_windows(home, n, seed):
        rng = random.Random(seed)
        d = home / "sessions" / "2026" / "12" / "02"
        d.mkdir(parents=True, exist_ok=True)
        for g in range(n):
            t0, resets = NOW - 20 * 86400 + g * 43200, NOW - 20 * 86400 + g * 43200 + 300 * 60 + rng.randint(-3, 3)
            lines = [{"timestamp": iso(t0), "type": "session_meta", "payload": {"id": f"w{g}", "timestamp": iso(t0), "cwd": "/w"}},
                     {"timestamp": iso(t0), "type": "turn_context", "payload": {"model": "gpt-x"}}]
            used, ctx, total = rng.uniform(0, 5), 0, 0
            for i in range(20):
                unc, out = rng.randint(2000, 20000), rng.randint(50, 3000)
                used += W["uncached"] * unc + W["cached"] * ctx + W["output"] * out
                total += unc + ctx + out
                lines.append({"timestamp": iso(t0 + 300 * (i + 1)), "type": "event_msg", "payload": {"type": "token_count", "info": {
                    "total_token_usage": {"total_tokens": total},
                    "last_token_usage": {"input_tokens": unc + ctx, "cached_input_tokens": ctx, "cache_write_input_tokens": 0,
                                         "output_tokens": out}},
                    "rate_limits": {"primary": {"used_percent": float(int(used)), "window_minutes": 300, "resets_at": resets}}}})
                ctx += unc
            (d / f"rollout-w{g}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))

    def codex_model_session(home, name, cwd, start, calls):
        d = home / "sessions" / "2026" / "12" / "03"
        d.mkdir(parents=True, exist_ok=True)
        lines = [{"timestamp": iso(start), "type": "session_meta", "payload": {"id": name, "timestamp": iso(start), "cwd": str(cwd)}},
                 {"timestamp": iso(start), "type": "turn_context", "payload": {"model": "gpt-x"}}]
        total = 0
        for t, inp, cached, out in calls:
            total += inp + out
            lines.append({"timestamp": iso(t), "type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"total_tokens": total},
                "last_token_usage": {"input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out}}}})
        (d / f"rollout-{name}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))

    def codex_home(name, windows):
        """A Codex home whose cache stays warm at every gap up to 40 min (no cold point), with `windows` fitted windows
        and the live helper's session (model gpt-x, context 52,700) in tmp/wt-<name>."""
        home = tmp / name
        codex_windows(home, windows, seed=len(name))
        for k2, (gap, _) in enumerate(PLAN * 6):
            t0 = past + k2 * 7200
            codex_model_session(home, f"m{k2}", tmp / "old", t0, [(t0, 1000, 0, 50), (t0 + 6, 500000, 0, 500),
                                                                 (t0 + 6 + gap * 60, 501000, 500000, 500)])
        (tmp / f"wt-{name}").mkdir()
        codex_model_session(home, "live", tmp / f"wt-{name}", created + 30,
                            [(created + 40, 40000, 0, 300), (created + 100, 52000, 40000, 700)])
        return home

    saved_codex = os.environ["CODEX_HOME"]
    try:
        write_config({})
        os.environ["CODEX_HOME"] = str(codex_home("cx-fit", 12))
        # 12. the weights fitted from the ticks: the cached/uncached ratio's interval holds the true 0.06 and is narrow.
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            helpers.main(["cache", "codex", "--json"])
        got = json.loads(out.getvalue())["codex"]
        pg = got.get("prices", {}).get("gpt-x", {})
        lo, hi = pg.get("cached_input_range", [None, None])
        check(pg.get("from") == "records" and lo is not None and lo <= 0.06 <= hi < 0.1 and pg.get("cache_write") == 1,
              f"Codex's cached/uncached price is fitted from whole-percent ticks: {pg.get('cached_input')} in [{lo}, {hi}], "
              f"cache write {pg.get('cache_write')}")
        # 13. no cold point: the keep-alive lands inside the longest gap band the records decide warm (32-64 min).
        check(got.get("life_min") is None and got.get("horizon_min") == 32 and got.get("warm_to_min") == 64,
              f"no cold point: keep-alive at the lower edge of the longest warm pool: {got.get('horizon_min')}-{got.get('warm_to_min')} min")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            helpers.main(["cache", "codex"])
        check("no cold point; keep-alive within 64 min, the longest measured-warm gap" in out.getvalue()
              and "prices per uncached input token" in out.getvalue(),
              f"cache says so, with the prices: {out.getvalue().strip().splitlines()[1][:120]}")
        f = Fake(NOW - 60, cwd=tmp / "wt-cx-fit")
        code, lines, err = run_warm(f, 96)
        idle = [round((p - s0) / 60, 1) for p, s0 in zip(f.pings, [NOW - 60] + [p + 20 for p in f.pings])]  # a ping restarts it
        check(code == 0 and idle and all(32 <= i < 64 for i in idle) and lines[0].get("life_min") is None
              and lines[0].get("warm_to_min") == 64 and lines[0].get("prices", {}).get("from") == "records",
              f"a Codex helper with no cold point is kept alive inside its longest warm band: pings at {idle} min idle, "
              f"exit {code}, {lines[-1].get('why') if lines else err}")
        # 14. ... and not when the pings to --until cost more than the one cold re-read.
        f = Fake(NOW - 60, cwd=tmp / "wt-cx-fit")
        code, lines, err = run_warm(f, 32 * 25)
        check(code == 0 and not f.pings and "cost more" in (lines[-1].get("why", "") if lines else ""),
              f"no keep-alive when its pings cost more: {lines[-1] if lines else err}")
        # 15. too few windows to fit: "not decided", with the sample counts; refuses and names the override.
        os.environ["CODEX_HOME"] = str(codex_home("cx-few", 3))
        f = Fake(NOW - 60, cwd=tmp / "wt-cx-few")
        code, lines, err = run_warm(f, 96)
        check(code == 1 and not f.pings and "not decided" in err and "3 windows" in err and "providers.codex.warm" in err,
              f"too few ticks: not decided, refuses, names the override: exit {code}, {err.strip()[:220]}")
    finally:
        os.environ["CODEX_HOME"] = saved_codex
finally:
    helpers._clock, helpers._sleep, helpers.hc_record, helpers.hc_ping = real

# ---------------------------------------------------------------- kill stops a real warmer process (fake hc on PATH)
bindir, fake_dir = tmp / "bin", tmp / "fake"
bindir.mkdir()
fake_dir.mkdir()
(bindir / "hc").write_text(f"""#!{PY}
import json, os, sys
d, a = os.environ['FAKE_DIR'], sys.argv[1:]
open(d + '/hc.log', 'a').write(' '.join(a) + '\\n')
if a[0] == 'ls':
    print(json.dumps({{'terminals': []}}))
elif a[0] == 'get':
    print(open(d + '/t9.json').read())
elif a[0] in ('kill', 'send'):
    pass
else:
    sys.exit(1)
""")
(bindir / "hc").chmod(0o755)
env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}", FAKE_DIR=str(fake_dir))
write_config({"providers": {"codex": {"warm": dict(PRICES, cached_input_ratio=0.01)}}})  # 30 pings to --until 2h pay
sleeper = subprocess.Popen([PY, "-c", "import time; time.sleep(120)"], cwd=helper_cwd)
now = time.time()
(fake_dir / "t9.json").write_text(json.dumps({
    "address": "t9", "name": "h1", "state": "live", "template": "codex-standard", "turn": 1, "cwd": str(helper_cwd),
    "created_ms": created * 1000, "pid": sleeper.pid, "foreground": {"pid": sleeper.pid, "cwd": str(helper_cwd)},
    "status": {"state": "idle"}, "status_ms": now * 1000}))
warmer = subprocess.Popen([PY, str(HERE.parent / "scripts" / "helpers.py"), "warm", "h1", "--until", "2h"], env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
wf = tmp / "cfg" / "herdr-delegate" / "warmers" / "t9.json"
deadline = time.time() + 30
while time.time() < deadline and not wf.exists() and warmer.poll() is None:
    time.sleep(0.1)
started_ok = wf.exists() and warmer.poll() is None
saved_path = os.environ["PATH"]
os.environ["PATH"], os.environ["FAKE_DIR"] = env["PATH"], env["FAKE_DIR"]
try:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = helpers.kill_cmd(["h1", "--grace", "2"])
    try:
        warmer.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass
    rep = json.loads(out.getvalue()) if out.getvalue().strip().startswith("{") else {}
    stdout = warmer.stdout.read() if warmer.poll() is not None else ""
    stderr = warmer.stderr.read() if warmer.poll() is not None else ""
    check(started_ok and warmer.poll() is not None and rep.get("warmer_stopped") == warmer.pid and not wf.exists()
          and '"stop"' in stdout and "send" not in (fake_dir / "hc.log").read_text(),
          f"kill stops the helper's warmer: started {started_ok}, exit {warmer.poll()}, report {rep.get('warmer_stopped')}, "
          f"{err.getvalue().strip()[:120]} {'' if started_ok else stdout[-300:] + stderr[-300:]}")
finally:
    os.environ["PATH"] = saved_path
    for p in (warmer, sleeper):
        with contextlib.suppress(OSError):
            p.kill()
    shutil.rmtree(tmp, ignore_errors=True)

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
