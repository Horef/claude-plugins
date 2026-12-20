"""What a provider charges per token, read from its own local records (O53; stdlib only, read-only).

The warmer weighs a keep-alive (the context re-read at the cached price) against the cold re-read it saves (the context
written to the cache again). Both are priced here in units of one uncached input token of the helper's model, so a
provider's currency (nano-AIU, a share of a rate-limit window) cancels out:

    {"cached_input": r, "cached_input_range": [lo, hi], "cache_write": w, "cache_write_range": [lo, hi], "request": q,
     "source": ..., "from": "records"}

`cached_input` is the price of a cached input token, `cache_write` the price of a token written to the cache (what a cold
turn pays for its context; 1 where the provider charges no write), `request` a per-request part in uncached-token
equivalents. `cached_input_range` is the interval the records support at the stated confidence (one point when the records
state prices outright); a decision uses the end of each range least favourable to a keep-alive. Nothing is assumed: a model or figure the records do not hold raises PriceError saying what was
read and that providers.<p>.warm in the config can state the prices instead.

The machinery is general: a reader per record format (named by the provider's `price_source` in the config) returns the
prices of one model; adding a provider means adding a reader to READERS.

- copilot-usage-details: Copilot states its prices in every usage record (`usage.copilotUsage.tokenDetails`: costPerBatch
  nano-AIU per batchSize tokens for input, cache_read, cache_write, output). The newest record holding the model's prices
  is the current price list. The per-request part is what the record's totalNanoAiu holds beyond its token charges.
- codex-window-share: Codex bills a share of its rate-limit windows, reported only as a whole percent per window
  (`rate_limits.primary/secondary.used_percent`, with `window_minutes` and `resets_at`) next to each call's tokens
  (`info.last_token_usage`). The share per token of each type and model is fitted: in each window instance (one
  `resets_at`), every whole percent the records first reach is a point (level, cumulative tokens of each model and type
  since the instance began); level = instance offset + sum(weight x tokens) + rounding, fitted by least squares with one
  offset per instance (within-instance demeaning). Errors are clustered by instance (stale snapshots from concurrent
  sessions, use on other machines), so the covariance is cluster-robust and the t quantile has instances - 1 degrees of
  freedom. The cached/uncached ratio's interval is Fieller's: it is decided only when that interval is bounded, i.e. the
  uncached weight is resolved away from zero at the confidence. Each window is fitted on its own (same ratio, different
  scale); the narrowest decided interval is used. No per-request column is fitted: one tried on this Mac's rollouts
  (2026-12-20) was not resolved from zero for any model, so `request` is 0; Codex records no cache-write tokens, so a
  cold re-read is plain uncached input (cache_write 1).
"""
import datetime as dt
import json
import math
import os
from pathlib import Path

import cache_life


class PriceError(LookupError):
    pass


def _override_hint(provider):
    return f"set providers.{provider}.warm (cached_input_ratio, cache_write_ratio, request_charge, source) to state them"


# ---------------------------------------------------------------- statistics (general)

def _betacf(a, b, x):
    """Continued fraction of the regularized incomplete beta (modified Lentz)."""
    tiny, eps = 1e-300, 1e-15
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 1000):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1 + aa * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1) < eps:
            break
    return h


def betainc(a, b, x):
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0 or x >= 1:
        return 0.0 if x <= 0 else 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1 - front * _betacf(b, a, 1 - x) / b


def t_cdf(t, df):
    p = 0.5 * betainc(df / 2, 0.5, df / (df + t * t))
    return 1 - p if t > 0 else p


def t_quantile(p, df):
    """The t value with P(T <= t) = p (p > 1/2), by bisection."""
    lo, hi = 0.0, 1.0
    while t_cdf(hi, df) < p:
        hi *= 2
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if t_cdf(mid, df) < p else (lo, mid)
    return (lo + hi) / 2


def _solve(a, b):
    """x with a x = b (Gaussian elimination, partial pivoting); ZeroDivisionError when singular."""
    n = len(a)
    m = [row[:] + [v] for row, v in zip(a, b)]
    for i in range(n):
        piv = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[piv] = m[piv], m[i]
        if m[i][i] == 0:
            raise ZeroDivisionError("singular")
        for r in range(n):
            if r != i and m[r][i]:
                f = m[r][i] / m[i][i]
                for c in range(i, n + 1):
                    m[r][c] -= f * m[i][c]
    return [m[i][n] / m[i][i] for i in range(n)]


def _inverse(a):
    n = len(a)
    cols = [_solve(a, [1.0 if r == c else 0.0 for r in range(n)]) for c in range(n)]
    return [[cols[c][r] for c in range(n)] for r in range(n)]


def fixed_effects_fit(points):
    """Least squares of level on cumulative counts with one offset per instance, cluster-robust (CR1) covariance by
    instance. points: [(instance, level, {column: cumulative count})]. Returns {columns, weights, cov, instances, points,
    df}, or {why} when the points cannot identify the weights (the covariance needs more instances than weights). Columns are scaled to millions to keep the normal equations
    well conditioned; weights are per million."""
    groups = {}
    for inst, level, cum in points:
        groups.setdefault(inst, []).append((level, cum))
    groups = {g: pts for g, pts in groups.items() if len(pts) >= 2}
    cols = sorted({c for pts in groups.values() for _, cum in pts for c in cum})
    rows = []  # (instance, y, x)
    for g, pts in groups.items():
        my = sum(p[0] for p in pts) / len(pts)
        mx = {c: sum(p[1].get(c, 0) for p in pts) / len(pts) for c in cols}
        rows += [(g, y - my, [(cum.get(c, 0) - mx[c]) / 1e6 for c in cols]) for y, cum in pts]
    keep = [j for j in range(len(cols)) if any(x[j] for _, _, x in rows)]
    cols = [cols[j] for j in keep]
    rows = [(g, y, [x[j] for j in keep]) for g, y, x in rows]
    k, n, n_groups = len(cols), len(rows), len(groups)
    if not k:
        return {"why": "no token counts between the ticks"}
    if n_groups <= k or n <= k + n_groups:  # the cluster-robust meat has rank <= instances: fewer cannot bound k weights
        return {"why": f"{n_groups} windows with 2 or more ticks for {k} weights (model x token type): needs more windows "
                       "than weights"}
    xtx = [[sum(x[i] * x[j] for _, _, x in rows) for j in range(k)] for i in range(k)]
    try:
        weights = _solve(xtx, [sum(x[i] * y for _, y, x in rows) for i in range(k)])
        bread = _inverse(xtx)
    except ZeroDivisionError:
        return {"why": "the token counts of different types or models moved together: their weights cannot be told apart"}
    score = {}
    for g, y, x in rows:
        e = y - sum(a * b for a, b in zip(x, weights))
        s = score.setdefault(g, [0.0] * k)
        for i in range(k):
            s[i] += x[i] * e
    meat = [[sum(s[i] * s[j] for s in score.values()) for j in range(k)] for i in range(k)]
    scale = n_groups / (n_groups - 1) * (n - 1) / (n - k - n_groups)
    cov = [[scale * sum(bread[i][a] * meat[a][b] * bread[b][j] for a in range(k) for b in range(k)) for j in range(k)]
           for i in range(k)]
    return {"columns": cols, "weights": weights, "cov": cov, "instances": n_groups, "points": n, "df": n_groups - 1}


def fieller(num, den, v_nn, v_dd, v_nd, t):
    """Interval of num/den at critical value t (Fieller), or None when unbounded (den not resolved away from zero), when
    den is not positive (an uncached weight at or below zero is no price) or when the whole interval lies below 0. The
    lower end is clipped at 0: a price is not negative."""
    a = den * den - t * t * v_dd
    b = -2 * (num * den - t * t * v_nd)
    c = num * num - t * t * v_nn
    disc = b * b - 4 * a * c
    if a <= 0 or disc < 0 or den <= 0:
        return None
    root = math.sqrt(disc)
    hi = (-b + root) / (2 * a)
    return None if hi < 0 else [max(0.0, (-b - root) / (2 * a)), hi]


# ---------------------------------------------------------------- readers (the domain specifics, one per record format)

def _iso(t):
    return dt.datetime.fromtimestamp(t).isoformat(timespec="minutes")


def copilot_prices(provider, model, confidence, lookback_days, now):
    """The model's prices from the newest Copilot usage record that states them (any session, newest first)."""
    root = Path(os.environ.get("COPILOT_HOME") or cache_life.home() / ".copilot") / "session-state"
    files = sorted((p for p in root.glob("*/events.jsonl") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    best, looked = None, 0
    for path in files:
        if best and path.stat().st_mtime < best["t"]:
            break  # an older file cannot hold a newer record
        with open(path, errors="replace") as fh:
            for line in fh:
                if '"session.usage_record"' not in line or '"tokenDetails"' not in line:
                    continue
                try:
                    e = json.loads(line)
                    t = cache_life._ts(e["timestamp"])
                except (ValueError, KeyError):
                    continue
                looked += 1
                cu = ((e.get("data") or {}).get("usage") or {}).get("copilotUsage") or {}
                mine = [d for d in cu.get("tokenDetails") or [] if d.get("model") == model]
                if mine and (best is None or t > best["t"]):
                    best = {"t": t, "path": str(path), "details": cu["tokenDetails"], "mine": mine, "total": cu.get("totalNanoAiu")}
    if best is None:
        raise PriceError(f"{provider}: no usage record states prices for {model} ({looked} usage records with "
                         f"copilotUsage.tokenDetails in {root}/*/events.jsonl); {_override_hint(provider)}")
    per = {}
    for d in best["mine"]:
        try:
            per[d["tokenType"]] = d["costPerBatch"] / d["batchSize"]
        except (KeyError, TypeError, ZeroDivisionError):
            raise PriceError(f"{provider}: unreadable tokenDetails entry {d} in {best['path']}") from None
    missing = [k for k in ("input", "cache_read") if k not in per]
    if missing or not per["input"] > 0:
        raise PriceError(f"{provider}: the newest record for {model} ({best['path']}, {_iso(best['t'])}) states no "
                         f"{' or '.join(missing) or 'positive input'} price; {_override_hint(provider)}")
    tokens = sum(d.get("tokenCount", 0) * d["costPerBatch"] / d["batchSize"] for d in best["details"])
    remainder = (best["total"] - tokens) if isinstance(best["total"], (int, float)) else None
    if remainder is None:
        raise PriceError(f"{provider}: the newest record for {model} ({best['path']}) has no totalNanoAiu to check for a "
                         f"per-request charge; {_override_hint(provider)}")
    request = remainder / per["input"] if abs(remainder) >= 0.5 else 0.0  # totalNanoAiu is a whole number
    ratio = per["cache_read"] / per["input"]
    write = per.get("cache_write", per["input"]) / per["input"]
    return {"model": model, "cached_input": ratio, "cached_input_range": [ratio, ratio],
            "cache_write": write, "cache_write_range": [write, write], "request": request,
            "from": "records", "source": f"{best['path']} ({_iso(best['t'])})",
            "detail": {"nano_aiu_per_token": per, "request_nano_aiu": remainder,
                       **({} if "cache_write" in per else {"cache_write": "no cache_write price stated: none charged"})}}


def codex_calls(since):
    """Every Codex call since `since` with its model, tokens by type and the rate-limit windows it reported."""
    root = Path(os.environ.get("CODEX_HOME") or cache_life.home() / ".codex") / "sessions"
    calls = []
    for path in sorted(root.glob("**/rollout-*.jsonl")):
        if path.stat().st_mtime < since:
            continue
        model, last = None, None
        with open(path, errors="replace") as fh:
            for line in fh:
                if '"turn_context"' in line:
                    try:
                        model = (json.loads(line).get("payload") or {}).get("model") or model
                    except ValueError:
                        pass
                    continue
                if '"token_count"' not in line:
                    continue
                try:
                    e = json.loads(line)
                    t = cache_life._ts(e["timestamp"])
                except (ValueError, KeyError):
                    continue
                p = e.get("payload") or {}
                info = p.get("info") or {}
                total = json.dumps(info.get("total_token_usage"), sort_keys=True)
                u = info.get("last_token_usage") if total != last else None
                last = total
                limits = {k: w for k, w in (p.get("rate_limits") or {}).items() if isinstance(w, dict)
                          and isinstance(w.get("used_percent"), (int, float)) and w.get("window_minutes") and w.get("resets_at")}
                tok = {}
                if u:
                    inp, cached, write = (u.get(k) or 0 for k in ("input_tokens", "cached_input_tokens", "cache_write_input_tokens"))
                    tok = {"uncached": max(0, inp - cached - write), "cached": cached, "cache_write": write,
                           "output": u.get("output_tokens") or 0}
                calls.append({"t": t, "model": model, "tok": tok, "limits": limits})
    calls.sort(key=lambda c: c["t"])
    return calls, root


def window_points(calls, name):
    """(points for fixed_effects_fit, window minutes) for one rate-limit window: per instance (resets_at within half the
    window, which separates instances: a new one starts only after the last has reset), the first call reporting each
    higher whole percent, with the cumulative tokens of each (model, type) up to it."""
    instances, minutes = [], None
    for c in calls:
        w = c["limits"].get(name)
        if not w:
            continue
        minutes = w["window_minutes"]
        inst = next((i for i in instances if abs(i["resets_at"] - w["resets_at"]) <= minutes * 30), None)
        if inst is None:
            inst = {"resets_at": w["resets_at"], "cum": {}, "top": None}
            instances.append(inst)
        for k, v in c["tok"].items():
            if v:
                key = (c["model"], k)
                inst["cum"][key] = inst["cum"].get(key, 0) + v
        level = w["used_percent"]
        if inst["top"] is None or level > inst["top"]:  # a lower level is a stale snapshot from a concurrent session
            inst["top"] = level
            inst.setdefault("points", []).append((level, dict(inst["cum"])))
    return [(i, level, cum) for i, inst in enumerate(instances) for level, cum in inst.get("points", [])], minutes


def codex_fit(calls, confidence):
    """Per window: the fit and, per model, the cached/uncached (and cache_write/uncached) ratio with its interval."""
    names = sorted({n for c in calls for n in c["limits"]})
    out = {}
    tq = None
    for name in names:
        points, minutes = window_points(calls, name)
        fit = fixed_effects_fit(points)
        entry = {"window_minutes": minutes, "points": len(points), "instances": len({p[0] for p in points}), "models": {}}
        out[name] = entry
        if "why" in fit:
            entry["why"] = fit["why"]
            continue
        entry.update(points=fit["points"], instances=fit["instances"])
        tq = t_quantile((1 + confidence) / 2, fit["df"])
        cols, w, cov = fit["columns"], fit["weights"], fit["cov"]
        idx = {c: i for i, c in enumerate(cols)}
        entry["weights"] = {f"{m}/{k}": [w[i], math.sqrt(max(cov[i][i], 0))] for (m, k), i in idx.items()}
        for model in sorted({m for m, _ in cols}, key=str):
            u = idx.get((model, "uncached"))
            res = {}
            for kind in ("cached", "cache_write"):
                j = idx.get((model, kind))
                if u is None or j is None:
                    continue
                iv = fieller(w[j], w[u], cov[j][j], cov[u][u], cov[j][u], tq)
                res[kind] = {"ratio": w[j] / w[u] if w[u] else None, "range": iv}
            entry["models"][model] = res
    return out


def codex_prices(provider, model, confidence, lookback_days, now):
    since = now - lookback_days * 86400
    calls, root = codex_calls(since)
    fits = codex_fit(calls, confidence)
    mine = sum(1 for c in calls if c["model"] == model and c["tok"])
    writes = sum(c["tok"].get("cache_write", 0) for c in calls if c["model"] == model)
    counts = "; ".join(f"{n} ({f['window_minutes']} min): {f['points']} whole-percent ticks in {f['instances']} windows"
                       + (f" ({f['why']})" if f.get("why") else "") for n, f in fits.items()) or "no rate_limits windows"
    best = None
    for name, f in fits.items():
        got = f["models"].get(model, {}).get("cached")
        if got and got["range"] and (best is None or got["range"][1] - got["range"][0] < best[1]["range"][1] - best[1]["range"][0]):
            best = (name, got)
    if best is None:
        raise PriceError(f"{provider}: the price of a cached input token for {model} is not decided at confidence "
                         f"{confidence:g}: {mine} calls by it in the last {lookback_days:g} days ({root}); {counts}; "
                         f"{_override_hint(provider)}")
    name, got = best
    write = fits[name]["models"][model].get("cache_write")
    if writes and not (write and write["range"]):
        raise PriceError(f"{provider}: {model} wrote {writes} tokens to the cache but their price is not decided at "
                         f"confidence {confidence:g} ({counts}); {_override_hint(provider)}")
    f = fits[name]
    return {"model": model, "cached_input": got["ratio"], "cached_input_range": got["range"],
            "cache_write": write["ratio"] if writes else 1.0, "cache_write_range": write["range"] if writes else [1.0, 1.0],
            "request": 0.0, "from": "records",
            "source": f"{root}/**/rollout-*.jsonl, fitted {_iso(since)} to {_iso(now)} on the {f['window_minutes']}-min window",
            "detail": {"calls": mine, "ticks": f["points"], "windows": f["instances"], "confidence": confidence,
                       "fits": counts, "cache_write": None if writes else "no cache-write tokens in the records: none charged",
                       "weights_pct_per_mtok": {k: v for k, v in f.get("weights", {}).items() if k.startswith(f"{model}/")}}}


READERS = {"copilot-usage-details": copilot_prices, "codex-window-share": codex_prices}


def read(provider, prov, model, confidence, lookback_days, now=None):
    """The prices for one model of a provider, from its records; PriceError naming what is missing."""
    source = prov.get("price_source")
    if not source:
        raise PriceError(f"{provider}: no price_source in the config, so its records are not read for prices; "
                         + _override_hint(provider))
    if source not in READERS:
        raise PriceError(f"{provider}: price_source {source!r} has no reader (known: {', '.join(sorted(READERS))})")
    if not model:
        raise PriceError(f"{provider}: the helper's records name no model, so its prices cannot be looked up; "
                         + _override_hint(provider))
    return READERS[source](provider, model, confidence, lookback_days, now or dt.datetime.now().timestamp())


def models(provider, prov, confidence, lookback_days, now=None):
    """Every model the provider's price records cover (for `cache`): {model: prices or {'error': why}}."""
    now = now or dt.datetime.now().timestamp()
    source = prov.get("price_source")
    names = set()
    if source == "copilot-usage-details":
        sessions, _ = cache_life.read_sessions(prov, now - lookback_days * 86400)
        names = {c["model"] for s in sessions for c in s["calls"] if c["model"]}
    elif source == "codex-window-share":
        names = {c["model"] for c in codex_calls(now - lookback_days * 86400)[0] if c["model"] and c["tok"]}
    out = {}
    for name in sorted(names):
        try:
            out[name] = read(provider, prov, name, confidence, lookback_days, now)
        except PriceError as err:
            out[name] = {"error": str(err)}
    return out
