"""How long a provider's prompt cache lives, measured from its own local records (O52; stdlib only, read-only).

The machinery here is general: a reader per provider (named by the provider's `cache_source` in the config) turns that
provider's records into sessions of calls {t, start, input, cached, output, model}; everything after that is the same for
every provider. Adding a provider means adding a reader to READERS, not editing the statistics.

What is measured: for each call whose context could have been cached (the previous call in the same stream had a large
input and the context did not shrink: no compaction, no rewind), the idle gap before it and whether it was warm (at least
half of the previous call's input was read from cache). Gaps fall in doubling bands (the method's resolution); adjacent
bands are pooled from the shortest up until each pool is decided warm or cold by an exact one-sided binomial test at the
confidence the config states. The cache life is the lower edge of the first pool decided cold: the gap beyond which a call
is more likely cold than warm. The keep-alive horizon is the lower edge of the last pool decided warm below it: up to there
and through that whole pool calls were mostly warm, so a ping at that idle time lands while the cache is still alive
(at most twice as often as strictly needed, the price of the band resolution). With no pool decided cold there is no cache
life, but the same rule still gives a keep-alive time inside the longest pool decided warm (`warm_to_min` its upper edge,
the longest idle gap the records show warm): beyond that nothing is known, and no life is invented.

"Large" is taken from the data: the median input of the provider's own calls in the window.
"""
import datetime as dt
import glob
import json
import math
import os
from pathlib import Path

BAND_EDGES_MIN = [0, 1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024]  # doubling bands; the last one is open-ended


def _ts(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def home():
    return Path(os.environ.get("HOME") or Path.home())


# ---------------------------------------------------------------- readers (the domain specifics, one per provider)

def codex_reader(since):
    """~/.codex/sessions/**/rollout-*.jsonl (or $CODEX_HOME/sessions): session_meta {cwd, timestamp}; turn_context {model}
    (the model of the calls after it; each model is its own stream); event_msg token_count events with
    info.last_token_usage {input_tokens, cached_input_tokens, output_tokens} and a timestamp (the call's end). A
    token_count whose total_token_usage repeats the previous one is the same call reported again and is skipped."""
    root = Path(os.environ.get("CODEX_HOME") or home() / ".codex") / "sessions"
    looked = [f"{root}/**/rollout-*.jsonl: token_count events (info.last_token_usage.input_tokens, cached_input_tokens)"]
    sessions = []
    for path in sorted(root.glob("**/rollout-*.jsonl")):
        if path.stat().st_mtime < since:
            continue
        meta, calls, last_total, model = {}, [], None, None
        with open(path, errors="replace") as fh:
            for line in fh:
                if '"session_meta"' not in line and '"token_count"' not in line and '"turn_context"' not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                p = e.get("payload") or {}
                if e.get("type") == "turn_context":
                    model = p.get("model") or model
                    continue
                if e.get("type") == "session_meta":
                    meta = {"cwd": p.get("cwd"), "started": _ts(p["timestamp"]) if p.get("timestamp") else None, "id": p.get("id")}
                    continue
                info = p.get("info") if p.get("type") == "token_count" else None
                if not info or not info.get("last_token_usage"):
                    continue
                total = json.dumps(info.get("total_token_usage"), sort_keys=True)
                if total == last_total:
                    continue
                last_total = total
                u = info["last_token_usage"]
                t = _ts(e["timestamp"])
                calls.append({"t": t, "start": t, "input": u.get("input_tokens") or 0, "cached": u.get("cached_input_tokens") or 0,
                              "output": u.get("output_tokens") or 0, "model": model, "stream": model or "main"})
        if calls:
            sessions.append({"id": meta.get("id") or path.stem, "path": str(path), "cwd": meta.get("cwd"),
                             "started": meta.get("started") or calls[0]["t"], "pids": set(), "calls": calls})
    return sessions, looked


def copilot_reader(since):
    """~/.copilot/session-state/<id>/events.jsonl (or $COPILOT_HOME): session.usage_record events, data.usage {inputTokens
    (all input, cached included), cacheReadTokens, outputTokens, duration (ms), model, accounting.sourceSessionId}, the
    event's timestamp being the call's end; a call whose sourceSessionId is not the session's own is a sub-agent's (main
    False). inuse.<pid>.lock in the folder names the live process; session.start gives cwd."""
    root = Path(os.environ.get("COPILOT_HOME") or home() / ".copilot") / "session-state"
    looked = [f"{root}/*/events.jsonl: session.usage_record (usage.inputTokens, cacheReadTokens, duration, model)"]
    sessions = []
    for folder in sorted(p for p in root.glob("*") if p.is_dir()):
        ev = folder / "events.jsonl"
        if not ev.is_file() or ev.stat().st_mtime < since:
            continue
        cwd, started, calls = None, None, []
        with open(ev, errors="replace") as fh:
            for line in fh:
                if '"session.usage_record"' not in line and '"session.start"' not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                d = e.get("data") or {}
                if e.get("type") == "session.start":
                    ctx = d.get("context") or {}
                    cwd = ctx.get("cwd") or d.get("cwd") or cwd
                    started = _ts(e["timestamp"]) if e.get("timestamp") else started
                    continue
                u = d.get("usage") or {}
                if not u.get("inputTokens") or not e.get("timestamp"):
                    continue
                t = _ts(e["timestamp"])
                dur = (u.get("duration") or 0) / 1000
                src = (u.get("accounting") or {}).get("sourceSessionId")
                stream = (src or "main") + "/" + (u.get("model") or "")
                calls.append({"t": t, "start": t - dur, "input": u["inputTokens"], "cached": u.get("cacheReadTokens") or 0,
                              "output": u.get("outputTokens") or 0, "model": u.get("model"), "stream": stream,
                              "main": src in (None, folder.name)})
        if calls:
            pids = {int(p.name.split(".")[1]) for p in folder.glob("inuse.*.lock") if p.name.split(".")[1].isdigit()}
            sessions.append({"id": folder.name, "path": str(ev), "cwd": cwd, "started": started or calls[0]["start"],
                             "pids": pids, "calls": calls})
    return sessions, looked


def kiro_reader(since):
    """~/.kiro/sessions/cli/<id>.json (Kiro CLI v1): session_state.conversation_metadata.user_turn_metadatas[] with
    end_timestamp, turn_duration, input_token_count and cache_read_input_token_count, one entry per turn (not per call).
    Kiro v3 (sessions/<hash>/sess_*/messages.jsonl) records only credits per turn (promptTurnSummaries[].usage)."""
    root = home() / ".kiro" / "sessions"
    looked = [f"{root}/cli/*.json: user_turn_metadatas[] (input_token_count, cache_read_input_token_count)",
              f"{root}/*/sess_*/messages.jsonl: promptTurnSummaries[] (credits only, no tokens)"]
    sessions = []
    for path in sorted((root / "cli").glob("*.json")):
        if path.stat().st_mtime < since:
            continue
        try:
            data = json.loads(path.read_text(errors="replace"))
        except ValueError:
            continue
        turns = (((data.get("session_state") or {}).get("conversation_metadata") or {}).get("user_turn_metadatas")) or []
        calls = []
        for turn in turns:
            if not isinstance(turn, dict) or not turn.get("end_timestamp"):
                continue
            t = _ts(turn["end_timestamp"])
            d = turn.get("turn_duration") or {}
            calls.append({"t": t, "start": t - (d.get("secs") or 0) - (d.get("nanos") or 0) / 1e9,
                          "input": turn.get("input_token_count") or 0, "cached": turn.get("cache_read_input_token_count") or 0,
                          "output": turn.get("output_token_count") or 0, "model": turn.get("model"), "stream": "main"})
        if calls:
            sessions.append({"id": data.get("session_id") or path.stem, "path": str(path), "cwd": data.get("cwd"),
                             "started": _ts(data["created_at"]) if data.get("created_at") else calls[0]["start"],
                             "pids": set(), "calls": calls})
    return sessions, looked


READERS = {"codex-rollouts": codex_reader, "copilot-events": copilot_reader, "kiro-sessions": kiro_reader}


def read_sessions(prov, since):
    """(sessions, looked) for a provider config, or raise LookupError naming what is missing."""
    source = prov.get("cache_source")
    if not source:
        raise LookupError(prov.get("cache_note") or "no cache_source in the config: its records were never examined")
    if source not in READERS:
        raise LookupError(f"cache_source {source!r} has no reader (known: {', '.join(sorted(READERS))})")
    return READERS[source](since)


# ---------------------------------------------------------------- statistics (general)

def binom_tail_le(k, n):
    """P(X <= k) for X ~ Binomial(n, 1/2)."""
    return sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n


def verdict(warm, n, confidence):
    """'warm', 'cold' or None (undecided) by an exact one-sided binomial test against 1/2 at `confidence`."""
    alpha = 1 - confidence
    if n == 0:
        return None
    if binom_tail_le(n - warm, n) <= alpha:  # P(X >= warm) under p = 1/2
        return "warm"
    if binom_tail_le(warm, n) <= alpha:
        return "cold"
    return None


def min_samples(confidence):
    """Fewest samples that can decide anything: all of them agree and 0.5**n <= 1 - confidence."""
    return math.ceil(math.log(1 - confidence) / math.log(0.5))


def median(values):
    s = sorted(values)
    if not s:
        return None
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def samples(sessions):
    """(gap_minutes, warm, share) per call whose previous call in the same stream had a large input and whose context did
    not shrink; plus the 'large' threshold used (median input of all calls)."""
    large = median([c["input"] for s in sessions for c in s["calls"] if c["input"] > 0])
    out = []
    if large is None:
        return out, None
    for s in sessions:
        streams = {}
        for c in sorted(s["calls"], key=lambda c: c["t"]):
            streams.setdefault(c["stream"], []).append(c)
        for calls in streams.values():
            for prev, cur in zip(calls, calls[1:]):
                if prev["input"] < large or cur["input"] < prev["input"]:
                    continue
                gap = max(0.0, cur["start"] - prev["t"]) / 60
                share = min(1.0, cur["cached"] / prev["input"])
                out.append((gap, share >= 0.5, share))
    return out, large


def band_of(gap):
    for i in range(len(BAND_EDGES_MIN) - 1, -1, -1):
        if gap >= BAND_EDGES_MIN[i]:
            return i
    return 0


def band_label(i):
    lo = BAND_EDGES_MIN[i]
    hi = BAND_EDGES_MIN[i + 1] if i + 1 < len(BAND_EDGES_MIN) else None
    return f"{lo}-{hi} min" if hi is not None else f"{lo}+ min"


def analyse(sessions, confidence):
    """The measurement for one provider: per band counts, pooled verdicts, cache life and keep-alive horizon (minutes)."""
    got, large = samples(sessions)
    bands = [{"band": band_label(i), "lo": BAND_EDGES_MIN[i], "n": 0, "warm": 0} for i in range(len(BAND_EDGES_MIN))]
    for gap, warm, _ in got:
        b = bands[band_of(gap)]
        b["n"] += 1
        b["warm"] += warm
    pools, cur = [], None
    for i, b in enumerate(bands):
        if not b["n"]:
            continue
        if cur is None:
            cur = {"lo": b["lo"], "n": 0, "warm": 0}
        cur["n"] += b["n"]
        cur["warm"] += b["warm"]
        cur["hi"] = BAND_EDGES_MIN[i + 1] if i + 1 < len(BAND_EDGES_MIN) else None
        v = verdict(cur["warm"], cur["n"], confidence)
        if v:
            cur["verdict"] = v
            pools.append(cur)
            cur = None
    if cur:
        cur["verdict"] = None
        pools.append(cur)
    life = horizon = warm_to = None
    for p in pools:
        if p["verdict"] == "cold":
            life = p["lo"]
            break
        if p["verdict"] == "warm":
            horizon, warm_to = p["lo"], p["hi"]
    result = {"samples": len(got), "large_input": large, "confidence": confidence, "min_samples": min_samples(confidence),
              "bands": [b for b in bands if b["n"]], "pools": pools, "life_min": life,
              "horizon_min": horizon, "warm_to_min": warm_to if life is None else None}
    if life is None:
        result["why"] = ("too few samples to decide" if not any(p["verdict"] for p in pools) else
                         f"no gap band is decided cold: calls stayed mostly warm up to {warm_to} min idle, and the longer "
                         "gaps are too few to decide" if warm_to else "no gap band is decided cold")
        if not horizon:
            result["horizon_min"] = None
    elif not horizon:
        result["why"] = "no gap band before the cache life is decided warm, so there is no safe idle time to ping at"
    if life is not None and any(p["verdict"] == "warm" and p["lo"] > life for p in pools):
        result["note"] = "a longer gap band is decided warm again after the first cold one (mixed cache behaviour)"
    return result


def measure(prov, confidence, lookback_days, now=None, model=None):
    """{measurable: bool, looked, ...analyse()} for one provider config; never guesses: no figures -> measurable False.
    With `model`, only that model's calls count (a provider serving several models keeps each one's cache apart: Copilot's
    Claude and GPT models measured differently, 2026-12-18); without it, records that name models also get `by_model`."""
    since = (now or dt.datetime.now().timestamp()) - lookback_days * 86400
    try:
        sessions, looked = read_sessions(prov, since)
    except LookupError as err:
        return {"measurable": False, "why": str(err), "looked": prov.get("cache_looked", [])}
    if model:
        sessions = [dict(s, calls=[c for c in s["calls"] if c["model"] == model]) for s in sessions]
        sessions = [s for s in sessions if s["calls"]]
    calls = [c for s in sessions for c in s["calls"]]
    head = {"looked": looked, "calls": len(calls), **({"model": model} if model else {})}
    if not calls or not any(c["input"] > 0 for c in calls):
        return {"measurable": False, **head,
                "why": f"its records hold no input token counts ({len(calls)} calls, all 0)" if calls else
                       f"no calls{' by ' + model if model else ''} in its records in the last {lookback_days:g} days"}
    if not any(c["cached"] > 0 for c in calls):
        return {"measurable": False, **head, "why": f"its records hold no cached-input figures ({len(calls)} calls, cached all 0)"}
    out = {"measurable": True, **head, **analyse(sessions, confidence)}
    models = sorted({c["model"] for c in calls if c["model"]})
    if not model and len(models) > 1:
        out["by_model"] = {}
        for name in models:
            sub = [dict(s, calls=[c for c in s["calls"] if c["model"] == name]) for s in sessions]
            a = analyse([s for s in sub if s["calls"]], confidence)
            out["by_model"][name] = {k: a.get(k) for k in ("samples", "life_min", "horizon_min", "warm_to_min", "why")}
    return out


def helper_session(prov, pids, cwd, created):
    """The provider session of a live helper: the one whose lock names one of its pids, else the one in its cwd that started
    after the helper did. Raises LookupError when none or several match (never picks one at random)."""
    sessions, _ = read_sessions(prov, created)
    by_pid = [s for s in sessions if s["pids"] & set(pids)]
    if len(by_pid) == 1:
        return by_pid[0]
    cands = by_pid or [s for s in sessions if cwd and s.get("cwd") and os.path.realpath(s["cwd"]) == os.path.realpath(cwd)
                       and s["started"] >= created]
    if len(cands) == 1:
        return cands[0]
    if not cands:
        raise LookupError(f"no session in the provider's records matches the helper (pids {sorted(pids)}, cwd {cwd})")
    raise LookupError("several sessions match the helper: " + ", ".join(s["path"] for s in cands))


def last_main_call(session):
    """The helper's own latest call (a sub-agent's calls are left out; all calls when none is marked)."""
    main = [c for c in session["calls"] if c.get("main", True)] or session["calls"]
    return max(main, key=lambda c: c["t"])


def context_tokens(session):
    """Tokens the helper's next call re-reads: its own last call's input plus that call's output."""
    last = last_main_call(session)
    return last["input"] + last["output"]


def session_model(session):
    """The model of the helper's own last call, or None when its provider's records do not name models."""
    return last_main_call(session)["model"]
