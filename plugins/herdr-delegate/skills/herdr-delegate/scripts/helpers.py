#!/usr/bin/env python3
"""Pick a helper template, render templates from a config, track models and quotas (stdlib only).

  helpers.py pick light|standard|deep|second|fusion first usable template for a tier (default order; `argon` is the old name of `second`)
  helpers.py pick kiro-deep,copilot-deep,...    first usable template from your own order (custom names too)
  helpers.py out <provider> [--until YYYY-MM-DD|HOURS] mark a provider out of quota (default: 1st of next month; `6` or `6h`: for 6 hours)
  helpers.py login <provider>                   mark a provider as needing a fresh login (no expiry)
  helpers.py back <provider>                    clear either mark
  helpers.py status                             providers, quota marks, template drift, models no longer offered
  helpers.py prompt <name> [<name> ...]         print any permission prompt a helper's screen is waiting on
  helpers.py wait [--timeout SECONDS]           wait (default 180) for NEWS only: a helper that stopped working, exited, or a message
                                                to you from the person or a live helper; one JSON line {reason: child|message|timeout,
                                                children (noted: hc also sends a note)|from|working, ignored}; exit 0 for news, 1 for timeout. Use it instead of
                                                `hc wait --children any`, which returns at once for every idle child
  helpers.py kill <name> [--keep PID,..] [--keep-match REGEX] [--worktree DIR] [--grace SECONDS] [--dry-run]
                                                clean-up for a helper: list its process tree (descendants, process-group mates) and any process
                                                whose cwd is inside its worktree, `hc kill` it, TERM then KILL what is left (after the grace
                                                period), recheck and report survivors loudly (exit 1); then run `hc rm <name>` yourself.
                                                It also stops the helper's `warm` process, if one runs
  helpers.py cache [provider ...] [--json]      each provider's prompt-cache life, measured from its own local records (Codex rollouts,
                                                Copilot session events, Kiro sessions): warm/cold calls per idle-gap band, the cache life
                                                and the idle time to ping at, decided at warming.confidence; "not measurable" with what was
                                                looked at when the records hold no cache figures (O52); per model, the prices `warm` uses
                                                and where they come from (the records, or the config overriding them; O53)
  helpers.py warm <name> --until <90m|2h|17:30|YYYY-MM-DDTHH:MM>
                                                run in the background while you mean to reuse an idle non-Claude helper: when its idle
                                                time reaches the measured keep-alive time it sends one short keep-alive (hc send --if idle),
                                                only if the pings up to --until cost less than the cold re-read they save (prices read
                                                from the provider's records at each decision, prices.py; providers.<p>.warm overrides them);
                                                stops at --until, when the helper is gone or in use, or on `kill`. Exit 1 (and no warming)
                                                without a measured keep-alive time or decided prices
  helpers.py usage <name>                       the helper's session usage as JSON {provider, amount, unit}; run before hc kill
  helpers.py mark <template>                    record a fresh usage mark (Claude account, Codex, agy) right before an `hc run` that was not just picked

  helpers.py config [--json]                    the effective config (default + your overrides) as JSON, each provider with
                                                kind, config_dir, label, unit, order, cli_found, self, auto, direct; plus default_orders per tier
  helpers.py account list                       the Claude accounts (found by themselves, see below), their quota readings, which is this session's
  helpers.py account add <name> <config_dir> [--label L]   configure one by hand (overrides the auto-discovered one of that dir)
  helpers.py account rm <name>                  remove one; an auto-discovered account stays out (excluded_accounts in your config)
  helpers.py render [--check] [--force]         write ~/.config/herdr-core/templates from the config
  helpers.py set <provider> <tier> [model=X] [effort=Y] [--force]   change a tier's model/effort, then render
  helpers.py custom <provider> model=X effort=Y [--force]   render a one-off <provider>-<model>-<effort> template, print its name
  helpers.py custom [--prune]                   list custom templates, or forget them all
  helpers.py models [provider] [--json]         ask the installed CLIs which models they offer; report gaps, newer ones,
                                                NEW (first seen in the last 14 days) and GONE (no longer offered) models
  helpers.py models [provider] --cached [--json]  the same report from models.json, asking no CLI
  helpers.py run <template> --brief FILE [--cwd DIR] [--out FILE] [--timeout MIN]   direct mode (no Herdr): run one brief
                                                non-interactively through the provider's `headless` command; the last stdout
                                                line is JSON {template, provider, model, effort, exit, out, log, seconds, usage}

Config: helpers.default.json (shipped next to SKILL.md) merged under $XDG_CONFIG_HOME/herdr-delegate/helpers.json
(default ~/.config; only your overrides; an old `argon` tier or tier_order key is read as `second`). Per provider: cli,
command with {model} {effort} {model_id} {settings} {config_dir}, headless (a command like it, plus {prompt}, for `run`),
efforts, tiers, order (default pick order, lowest first; `tier_order` per tier), unit (what `usage` reports), and
optional sources that make a provider plug in: login_check, usage_screen, usage_source, quota_source, models_source.
A provider with kind "claude" and a config_dir is Claude Code under another account (see `account`).
Other Claude accounts are found by themselves (marked "auto": true) when the machine has two or more: from the
claude-accounts readings files (config_dir, label) and from ~/.claude, ~/.claude-*, ~/.claude_* in the home folder
that hold .claude.json, .credentials.json, settings.json or projects/ (plus this session's own dir). `pick`, `status`
and `config` render their templates; no `account add` needed. A one-account machine has none.
A template is usable when its file is in ~/.config/herdr-core/templates, its CLI is on
PATH, and its provider (the name before the first '-') has no quota or login mark in force.
Quota marks expire on their date by themselves; login marks last until `back`, or until
`pick`/`status` find the provider logged in again (Kiro: `kiro-cli whoami`). `pick` also checks before launch
(results cached 5 minutes): a provider with a `login_check` must be logged in, an agy template's model group must have
quota left in `agy -p /usage`, and a provider whose spend today (ledger fed by `usage`) is over its `daily_share` is skipped. `pick`
prints the template name, or nothing and exit code 1 when none is usable (then run the step with the harness's own subagent).
`prompt` reads each screen with `hc read` (after hc reports a helper blocked: the command it waits on and the options)
and exits 0 when at least one is waiting on an approval, 1 when none is, 3 when a helper needs the person (a Claude folder-trust
dialog) or hc says it is blocked and no known prompt matches (the screen is shown: read it yourself).
Rendered templates carry a `generated-by: herdr-delegate` line; render never touches a template without it unless --force.
"""
import datetime as dt
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import cache_life
import prices as price_records

SKILL = Path(__file__).resolve().parent.parent
MARK = "generated-by: herdr-delegate"


def cfg_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def templates_dir():
    return cfg_home() / "herdr-core" / "templates"


def state_file():
    return cfg_home() / "herdr-delegate" / "quota.json"


def user_config_file():
    return cfg_home() / "herdr-delegate" / "helpers.json"


def models_file():
    return cfg_home() / "herdr-delegate" / "models.json"

NAME_OK = re.compile(r"[a-z][a-z0-9]*")  # a provider is the template name before the first '-'


TIER_ALIASES = {"argon": "second"}  # the second-opinion tier was named after one model (renamed 2026-11-19)


def canon_tier(tier):
    return TIER_ALIASES.get(tier, tier)


def canon_template(name):
    """`agy-argon` -> `agy-second`: a template name written with a tier's old name."""
    prefix, sep, tier = name.partition("-")
    return f"{prefix}-{canon_tier(tier)}" if sep else name


def provider_order(prov):
    return prov.get("order", 100)


def tier_names(cfg, group):
    """Template names for a tier (or an opt-in group such as fusion), best first.

    Providers sort by their `order` (a provider's `tier_order` can move it for one tier); a tier entry
    with `opt_in: <group>` is in no tier's default order and is reached only by `pick <group>`.
    """
    rows = []
    for pname, prov in cfg.get("providers", {}).items():
        if not NAME_OK.fullmatch(pname):
            continue
        for tier, entry in prov.get("tiers", {}).items():
            opt = entry.get("opt_in")
            if opt and opt == group:
                rows.append(((provider_order(prov), entry.get("rank", 0), pname), f"{pname}-{tier}"))
            elif not opt and tier == group:
                rows.append(((prov.get("tier_order", {}).get(tier, provider_order(prov)), 0, pname), f"{pname}-{tier}"))
    return [name for _, name in sorted(rows)]


class _Orders:
    """ORDER[tier]: the default pick order for a tier, computed from the effective config."""

    def get(self, tier, default=None):
        return tier_names(effective_config(), canon_tier(tier)) or default

    def __getitem__(self, tier):
        got = self.get(tier)
        if got is None:
            raise KeyError(tier)
        return got


ORDER = _Orders()


def load():
    try:
        return json.loads(state_file().read_text())
    except (OSError, ValueError):
        return {}


def save(state):
    write_json(state_file(), state)


def first_of_next_month(today):
    return (today.replace(day=1) + dt.timedelta(days=32)).replace(day=1)


def is_out(state, provider, today):
    until = state.get(provider)
    if until == "login":
        return True
    if not until:
        return False
    if "T" in until:  # `out --until 6h` stores a local date and time
        return dt.datetime.now() < dt.datetime.fromisoformat(until)
    return today < dt.date.fromisoformat(until)


def parse_until(text, now=None):
    """`2026-12-05` stays a date; `6` or `6h` (hours from now, fractions allowed) becomes a local date and time."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)h?", text)
    if m:
        when = (now or dt.datetime.now()) + dt.timedelta(hours=float(m.group(1)))
        return when.replace(second=0, microsecond=0).isoformat(timespec="minutes")
    return dt.date.fromisoformat(text).isoformat()


CHECK_TTL = 300  # seconds a successful pre-launch check is remembered


def checks_file():
    return cfg_home() / "herdr-delegate" / "checks.json"


def cached_check(key, fn, ttl=CHECK_TTL):
    """fn()'s answer, remembered for `ttl` seconds when it is not None (a failed or unknown reading is asked again)."""
    store = read_json(checks_file(), {})
    entry = store.get(key)
    if isinstance(entry, dict) and time.time() - entry.get("time", 0) < ttl:
        return entry.get("value")
    value = fn()
    if value is not None:
        store[key] = {"time": time.time(), "value": value}
        write_json(checks_file(), store)
    return value


def logged_in(provider):
    """True when the provider's `login_check` command (config) succeeds; a login mark clears itself then."""
    cmd = effective_config().get("providers", {}).get(provider, {}).get("login_check")
    if not cmd or not shutil.which(cmd[0]):
        return False
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and "not logged in" not in (r.stdout + r.stderr).lower()


def refresh_logins(state):
    """Clear login marks of providers that are logged in again (a mark used to last until `back`)."""
    cleared = [p for p, v in list(state.items()) if v == "login" and logged_in(p)]
    for p in cleared:
        state.pop(p)
        print(f"{p}: logged in again, login mark cleared", file=sys.stderr)
    if cleared:
        save(state)
    return cleared


def command_of(name):
    try:
        for line in (templates_dir() / f"{name}.md").read_text().splitlines():
            if line.startswith("command:"):
                text = line.split(":", 1)[1]
                try:
                    words = shlex.split(text)
                except ValueError:
                    words = text.split()
                # Skip leading VAR=value assignments (Fusion's feature flags, a Claude account's CLAUDE_CONFIG_DIR) and a
                # leading `env [-u NAME]...` (the default Claude account unsets CLAUDE_CONFIG_DIR).
                words = [w for w in words if not re.match(r"[A-Za-z_]\w*=", w)]
                if words and words[0] == "env":
                    words = words[1:]
                    while len(words) >= 2 and words[0] == "-u":
                        words = words[2:]
                return words[0] if words else None
    except OSError:
        return None
    return None


# ---------------------------------------------------------------- Claude accounts, quota readings

def home():
    return Path(os.path.expanduser("~"))


def written_dir(path):
    """A config dir as Claude Code sees it: tilde expanded, no trailing slash."""
    text = os.path.expanduser(path)
    return text.rstrip("/") or "/"


def account_key(written):
    """"default" for ~/.claude, else the first 8 hex of sha256 of the dir as written (Claude Code's Keychain suffix)."""
    written = written_dir(written)
    if os.path.realpath(written) == os.path.realpath(home() / ".claude"):
        return "default"
    return hashlib.sha256(written.encode()).hexdigest()[:8]


def session_dir():
    """This session's Claude config dir as written ($CLAUDE_CONFIG_DIR, else ~/.claude)."""
    return os.environ.get("CLAUDE_CONFIG_DIR") or str(home() / ".claude")


def is_self(prov):
    """True for a kind=claude provider whose config dir is the current session's own."""
    if prov.get("kind") != "claude" or not prov.get("config_dir"):
        return False
    return os.path.realpath(written_dir(prov["config_dir"])) == os.path.realpath(written_dir(session_dir()))


def accounts_dir():
    return cfg_home() / "claude-accounts"


def dir_label(written):
    """The default label of a config dir: its basename without a leading .claude- / .claude, "main" for ~/.claude."""
    if account_key(written) == "default":
        return "main"
    base = os.path.basename(written_dir(written))
    for lead in (".claude-", ".claude"):
        if base.startswith(lead) and len(base) > len(lead):
            return base[len(lead):]
    return base.lstrip(".") or "account"


# Markers of a real Claude Code config dir: any one of these inside it (the credentials file and
# `.claude.json` exist only after a login; `settings.json` and `projects/` after any use).
CONFIG_DIR_MARKERS = (".claude.json", ".credentials.json", "settings.json", "projects")


def looks_like_claude_dir(path):
    """True for a directory that holds at least one of CONFIG_DIR_MARKERS."""
    p = Path(written_dir(str(path)))
    try:
        return p.is_dir() and any((p / m).exists() for m in CONFIG_DIR_MARKERS)
    except OSError:
        return False


def discover_claude_dirs():
    """Candidate Claude accounts on this machine as [(config_dir as written, readings label or None)].

    Sources: the claude-accounts readings files (their config_dir and label; a reading proves it is a Claude dir),
    this session's own dir, and ~/.claude plus ~/.claude-* / ~/.claude_* in the home folder that look like Claude
    Code config dirs (looks_like_claude_dir). Dirs that no longer exist are skipped; one entry per real path,
    readings first so their label wins.
    """
    found, seen = [], set()

    def add(written, label=None, require_markers=True):
        written = written_dir(str(written))
        real = os.path.realpath(written)
        if real in seen or not os.path.isdir(real):
            return
        if require_markers and not looks_like_claude_dir(written):
            return
        seen.add(real)
        found.append((written, label))

    try:
        files = sorted(accounts_dir().glob("*.json"))
    except OSError:
        files = []
    for f in files:
        data = read_json(f, None)
        if isinstance(data, dict) and isinstance(data.get("config_dir"), str) and data["config_dir"]:
            label = data.get("label")
            add(data["config_dir"], label if isinstance(label, str) and label.strip() else None, require_markers=False)
    add(session_dir(), require_markers=False)
    try:
        names = sorted(n for n in os.listdir(home()) if n == ".claude" or n.startswith((".claude-", ".claude_")))
    except OSError:
        names = []
    for n in names:
        add(home() / n)
    return found


def auto_name(written, taken):
    """A provider name for an auto-discovered account: "claude" + its default label's letters and digits (claudeuni)."""
    base = "claude" + re.sub(r"[^a-z0-9]", "", dir_label(written).lower())
    name = base
    if name in taken:
        name = base + account_key(written)[:4]
    n = 2
    while name in taken:
        name = f"{base}{n}"
        n += 1
    return name


def add_auto_accounts(cfg, user):
    """Add the other Claude accounts found on this machine to cfg["providers"] as kind=claude with "auto": true.

    Nothing is added on a one-account machine. With two or more accounts all appear, this session's own marked
    `self` by is_self (so each session sees the same set and the shared templates stay the same). An account
    already configured by hand (`account add`, same real dir) wins; keys listed in the user config's
    `excluded_accounts` (`account rm` of an auto account) are not offered again.
    """
    providers = cfg.setdefault("providers", {})
    excluded = {str(k) for k in user.get("excluded_accounts", [])} if isinstance(user.get("excluded_accounts"), list) else set()
    manual = {os.path.realpath(written_dir(p["config_dir"])) for p in providers.values()
              if isinstance(p, dict) and p.get("kind") == "claude" and p.get("config_dir")}
    cands = [(w, lab) for w, lab in discover_claude_dirs() if account_key(w) not in excluded]
    autos = [(w, lab) for w, lab in cands if os.path.realpath(w) not in manual]
    if not autos or len(manual | {os.path.realpath(w) for w, _ in autos}) < 2:
        return cfg
    for written, label in autos:
        name = auto_name(written, set(providers))
        providers[name] = {"kind": "claude", "config_dir": written, "label": label or dir_label(written), "auto": True}
    return cfg


def auto_account_templates(cfg):
    """Make the templates of auto-discovered accounts match the config (pick, status and config call this: there is
    no `account add` step for these); returns the lines to report. Hand-made files are left alone; a generated
    claude-account template whose account is gone (or was `rm`-ed) is removed."""
    names = {f"{n}-{t}" for n, p in cfg.get("providers", {}).items() if p.get("auto") for t in p.get("tiers", {})}
    plan = [p for p in compute(cfg, only=names, orphans=False) if p[0] in ("new", "update")]
    specs = template_specs(cfg)
    if templates_dir().is_dir():
        for path in sorted(templates_dir().glob("*.md")):
            try:
                text = path.read_text()
            except OSError:
                continue
            if path.stem not in specs and is_generated(text) and "CLAUDE_CONFIG_DIR" in text:
                plan.append(("orphan", path.stem))
    if plan:
        apply_plan(cfg, plan)
    return [LABEL_WRITE[k].format(n=n) for k, n in plan]


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def iso_epoch(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def read_account(key):
    """A readings file as {five_hour, seven_day: (percent, resets_at epoch)}, or None when absent or unreadable."""
    data = read_json(accounts_dir() / f"{key}.json", None)
    if not isinstance(data, dict):
        return None
    got = {}
    try:
        for win in ("five_hour", "seven_day"):
            w = data.get(win)
            if isinstance(w, dict) and "percent" in w:
                got[win] = (float(w["percent"]), iso_epoch(w["resets_at"]) if w.get("resets_at") else None)
    except (ValueError, TypeError):
        return None
    return got or None


def effective_percent(window, now):
    """A window's percent, or 0 once its reset time has passed."""
    percent, resets = window
    return 0.0 if resets is not None and resets <= now else percent


LIMITS = {"five_hour": 95.0, "seven_day": 98.0}


def reading_blocked(reading, now):
    """When a reading says 5h >= 95 % or 7d >= 98 % (not yet reset): the reset time as text, else None."""
    for win, limit in LIMITS.items():
        w = reading.get(win)
        if w and effective_percent(w, now) >= limit:
            return dt.datetime.fromtimestamp(w[1], dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if w[1] else "its reset"
    return None


def codex_home():
    return Path(os.environ.get("CODEX_HOME") or home() / ".codex")


def codex_windows(items):
    """[(percent, window seconds, resets epoch)] -> {five_hour, seven_day}: a window of 6 h or less is the 5h one, the longest the other."""
    items = sorted((i for i in items if i[0] is not None), key=lambda i: i[1] or 0)
    got = {}
    if items and (items[0][1] or 0) <= 6 * 3600:
        got["five_hour"] = (float(items[0][0]), items[0][2])
        items = items[1:]
    if items:
        got["seven_day"] = (float(items[-1][0]), items[-1][2])
    return got


def parse_wham(data):
    """{five_hour, seven_day} from the usage endpoint's JSON (rate_limit.primary_window / secondary_window)."""
    rl = (data or {}).get("rate_limit") or {}
    items = []
    for key in ("primary_window", "secondary_window"):
        w = rl.get(key)
        if isinstance(w, dict) and w.get("used_percent") is not None:
            items.append((w["used_percent"], w.get("limit_window_seconds"), w.get("reset_at")))
    got = codex_windows(items)
    if rl.get("limit_reached") is True and "seven_day" not in got:
        got["seven_day"] = (100.0, items[-1][2] if items else None)
    return got


def parse_rollout_line(line):
    """{five_hour, seven_day} from a Codex session-file line carrying rate_limits (resets_at in unix seconds)."""
    try:
        rl = (json.loads(line).get("payload") or {}).get("rate_limits") or {}
    except (ValueError, AttributeError):
        return {}
    items = []
    for key in ("primary", "secondary"):
        w = rl.get(key)
        if isinstance(w, dict) and w.get("used_percent") is not None:
            items.append((w["used_percent"], (w.get("window_minutes") or 0) * 60, w.get("resets_at")))
    return codex_windows(items)


def codex_live():
    try:
        tokens = json.loads((codex_home() / "auth.json").read_text())["tokens"]
        import urllib.request
        req = urllib.request.Request("https://chatgpt.com/backend-api/wham/usage", headers={
            "Authorization": "Bearer " + tokens["access_token"], "ChatGPT-Account-Id": tokens["account_id"],
            "User-Agent": "herdr-delegate"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return parse_wham(json.load(r))
    except Exception:  # noqa: BLE001 - no login, offline or a changed endpoint all mean: use the session files
        return {}


def codex_sessions(limit=6):
    """The newest rate-limit figures in the latest few Codex session files (tail of each)."""
    files = sorted((codex_home() / "sessions").glob("**/rollout-*.jsonl"), reverse=True)[:limit]
    for f in files:
        try:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 1_000_000))
                lines = fh.read().decode("utf-8", "replace").splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            if '"rate_limits"' in line:
                got = parse_rollout_line(line)
                if got:
                    return got
    return {}


# Quota sources a provider names with `quota_source` (kind "claude" implies claude-readings):
# name -> function(provider config) -> {five_hour, seven_day: (percent, resets epoch)} or {}.
QUOTA_SOURCES = {
    "claude-readings": lambda prov: read_account(account_key(prov["config_dir"])) or {},
    "codex": lambda prov: codex_live() or codex_sessions(),
}


def quota_source(prov):
    return prov.get("quota_source") or ("claude-readings" if prov.get("kind") == "claude" and prov.get("config_dir") else None)


def provider_quota(prov):
    fn = QUOTA_SOURCES.get(quota_source(prov) or "")
    return fn(prov) if fn else {}


def spend_file():
    return cfg_home() / "herdr-delegate" / "spend.json"


def record_spend(provider, helper, used, today=None):
    """Ledger of what `usage` printed: spend[day][provider][helper] = amount, so reading one helper twice counts once."""
    day = (today or dt.date.today()).isoformat()
    ledger = read_json(spend_file(), {})
    for old in [d for d in ledger if d < (dt.date.fromisoformat(day) - dt.timedelta(days=35)).isoformat()]:
        del ledger[old]
    ledger.setdefault(day, {}).setdefault(provider, {})[helper] = used["amount"]
    write_json(spend_file(), ledger)


def spend_today(provider, prov, today=None):
    """Today's spend in the provider's unit: helpers add up on a screen-read provider; on an account-wide
    reading (quota rise, agy drop) parallel helpers share one change, so the largest counts."""
    amounts = read_json(spend_file(), {}).get((today or dt.date.today()).isoformat(), {}).get(provider, {}).values()
    amounts = [a for a in amounts if isinstance(a, (int, float))]
    if not amounts:
        return 0.0
    return sum(amounts) if usage_source(prov) == "screen" else max(amounts)


def over_share(provider, prov, today=None):
    share = prov.get("daily_share")
    if not isinstance(share, (int, float)) or isinstance(share, bool):
        return None
    spent = spend_today(provider, prov, today)
    if spent > share:
        unit = f" {prov['unit']}" if prov.get("unit") else ""
        return f"spent {spent:g}{unit} today, over its daily_share of {share:g}"
    return None


def launch_blocker(provider, prov, model_id=None):
    """Why a provider's helper would fail right after launch, from cheap checks (cached 5 minutes), or None.

    A provider with a `login_check` must be logged in; for agy the model's /usage group (every group when
    model_id is None) must have quota left. A check that cannot run says nothing."""
    try:
        if prov.get("login_check") and shutil.which(prov["login_check"][0]):
            if not cached_check(f"login:{provider}", lambda: True if logged_in(provider) else None):
                return f"not logged in ({' '.join(prov['login_check'])} failed); ask the person to log in"
        if usage_source(prov) == "agy-weekly" and no_browser_cmd("agy")[0]:
            groups = cached_check("agy-usage", lambda: agy_groups(timeout=20) or None) or []
            name = agy_group(model_id, [g.get("name", "") for g in groups]) if model_id else None
            return agy_exhausted(groups, name)
    except Exception:  # noqa: BLE001 - a broken check must never stop pick
        return None
    return None


def unusable_reason(provider, cfg=None, now=None):
    """Why a provider cannot take work, from the config and its quota reading (this account, out), or None."""
    try:
        prov = (cfg or effective_config()).get("providers", {}).get(provider)
        if not prov:
            return None
        if is_self(prov):
            return "this account"
        if quota_source(prov):
            until = reading_blocked(provider_quota(prov), (now or now_utc()).timestamp())
            if until:
                return f"out of quota until {until} (its quota reading)"
        return over_share(provider, prov)
    except Exception:  # noqa: BLE001 - a broken reading must never stop pick
        return None
    return None


def usable(name, state, today, check_config=True):
    cli = command_of(name)
    provider = name.split("-")[0]
    return (bool(cli) and shutil.which(cli) is not None and not is_out(state, provider, today)
            and (not check_config or unusable_reason(provider) is None))


# A pending approval box: a question, then a numbered option list and the key help line.
QUESTION = re.compile(r"Do you want to\b|Allow this\b|Do you trust\b|Permission is checked against")  # no trailing space: a narrow screen wraps after "to"
KEYS = re.compile(r"enter (to )?select|esc (to )?cancel", re.I)  # Copilot words the help line both ways
OPTION = re.compile(r"^\s*[❯>]?\s*1\.\s+Yes", re.M)  # the first option of a numbered list (box characters stripped)
# Copilot's approval of a long command shows "N more lines below · pgdn/space to view before approving" and ignores enter and
# the digit keys until the whole command has been paged (O50).
PAGED = re.compile(r"more lines? below[^\n]*(pgdn|page ?down|space)|(pgdn|page ?down|space)[^\n]*before approving", re.I)
# Claude Code's folder-trust dialog (a new git worktree shows it, O46); other CLIs' trust dialogs the lead answers (CLI quirks).
CLAUDE_TRUST = re.compile(r"Yes, I trust this folder|Is this a project you created or one you trust", re.I)
BOX = str.maketrans("", "", "│╭╮╰╯─")


def pending_prompt(screen):
    """The prompt's lines (command, checks, question, options) if the screen is waiting on one."""
    lines = [l.translate(BOX) for l in screen.splitlines()]
    asks = [i for i, l in enumerate(lines) if QUESTION.search(l)]
    paged = [i for i, l in enumerate(lines) if PAGED.search(l)]
    ask = max(asks, default=None)
    if ask is None:
        ask = max(paged, default=None)  # a paged command may not show its question yet
    if ask is None:  # a dialog worded in a way we do not know: a numbered list that starts with Yes and has a No still is one (O48)
        ask = max((i for i, l in enumerate(lines) if OPTION.match(l) and any(re.search(r"\bNo\b", m) for m in lines[i + 1:i + 8])), default=None)
    if ask is None:
        return None
    tail = "\n".join(lines[ask:])
    if not (any(KEYS.search(l) for l in lines[ask:]) or OPTION.search(tail) or paged):
        return None
    start = max(0, ask - 14)
    for i in range(ask, start - 1, -1):  # from the tool header (Copilot: "$ Shell ...") if near
        if lines[i].lstrip().startswith(("$ ", "Approval checks")):
            start = i
    out = [l.strip() for l in lines[start:] if not KEYS.search(l)]
    return [l for l in out if l and not set(l) <= set("▄▀ ")]


def prompt_notes(screen, name):
    """What the lead must do differently for this screen: lines to print after the prompt (O46, O50)."""
    notes = []
    if CLAUDE_TRUST.search(screen):
        notes.append("NEEDS THE PERSON: Claude Code folder-trust dialog. Do not answer it with hc keys (a lead in auto mode is refused for it, O46): "
                     "ask the person to answer it in the Herdr app, or kill the helper and relaunch in a folder its account already trusts.")
    if PAGED.search(screen):
        notes.append(f"paged: enter and the digit keys are ignored until the whole command has been shown. Run `hc keys {name} space` "
                     f"(repeat, `hc read {name} --lines 30` between presses) until 'more lines below' is gone, judge the whole command, then answer (O50).")
    return notes


def hc_blocked(name):
    """True when hc reports the terminal blocked (any reason); False when it does not or hc cannot say."""
    r = subprocess.run(["hc", "get", name, "--json"], capture_output=True, text=True)
    try:
        return status_word(json.loads(r.stdout)) == "blocked"
    except (ValueError, AttributeError):
        return False


def prompts(names):
    """Print each helper's pending prompt. Exit 0: a known prompt is waiting; 1: none; 3: a helper needs the person (Claude trust
    dialog) or hc says blocked and no known prompt matched (never reported as 'no prompt', O48)."""
    found = loud = False
    for name in names:
        r = subprocess.run(["hc", "read", name], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"{name}: hc read failed: {(r.stderr or r.stdout).strip()}")
            continue
        got = pending_prompt(r.stdout)
        notes = prompt_notes(r.stdout, name)
        if got:
            found = True
            print(f"{name}: waiting on approval\n  " + "\n  ".join(got))
        elif CLAUDE_TRUST.search(r.stdout):
            print(f"{name}: waiting on a dialog")
        elif hc_blocked(name):
            loud = True
            print(f"{name}: hc says blocked; no known prompt matched: show the screen (hc read {name} --lines 40) and read it yourself\n  "
                  + "\n  ".join(l for l in r.stdout.splitlines() if l.strip()))
        else:
            print(f"{name}: no prompt")
        for note in notes:
            loud = loud or note.startswith("NEEDS THE PERSON")
            print(f"  -> {note}")
    return 3 if loud else 0 if found else 1


# Clean-up of a helper (O49). `hc kill` ends the terminal's own program and foreground job, nothing detached: a Claude helper's
# `python -` analysis script survived as an orphan (ppid 1, own process group, cwd in the removed worktree) and ran at 100% CPU
# for 2 h. `kill` finds, before hc kill, the helper's tree (descendants by ppid), its process-group mates and every process whose
# cwd is inside the helper's worktree, then ends them. Nothing outside those three sets is ever touched, and never the lead
# itself, its ancestors, another live helper's tree, or what --keep / --keep-match name (a job that must outlive the helper).
def ps_table():
    """{pid: {ppid, pgid, stat, cmd}} of every process (ps columns are the same on macOS and Linux)."""
    r = subprocess.run(["ps", "-axo", "pid=,ppid=,pgid=,stat=,command="], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ps failed: {r.stderr.strip()}")
    table = {}
    for line in r.stdout.splitlines():
        parts = line.split(None, 4)
        if len(parts) >= 4 and parts[0].isdigit():
            table[int(parts[0])] = {"ppid": int(parts[1]), "pgid": int(parts[2]), "stat": parts[3], "cmd": parts[4] if len(parts) > 4 else ""}
    return table


def process_cwds():
    """{pid: real path of its cwd} for every process we may read: /proc on Linux, `lsof -a -d cwd` on macOS."""
    out = {}
    if Path("/proc/self/cwd").exists():
        for d in Path("/proc").iterdir():
            if d.name.isdigit():
                try:
                    out[int(d.name)] = os.path.realpath(os.readlink(d / "cwd"))
                except OSError:
                    pass
        return out
    try:
        r = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fpn"], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise RuntimeError(f"cannot read process working directories (no /proc, and lsof failed: {err}); "
                           "install lsof or pass --dry-run to see what the tree alone holds") from err
    pid = None
    for line in r.stdout.splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("n") and pid is not None:
            out[pid] = os.path.realpath(line[1:])
    return out


def inside(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def descendants(table, roots):
    kids = {}
    for pid, p in table.items():
        kids.setdefault(p["ppid"], []).append(pid)
    seen, todo = set(), [r for r in roots if r in table]
    while todo:
        pid = todo.pop()
        if pid not in seen:
            seen.add(pid)
            todo.extend(kids.get(pid, []))
    return seen


def ancestors(table, pid):
    seen = set()
    while pid in table and pid not in seen and pid > 1:
        seen.add(pid)
        pid = table[pid]["ppid"]
    return seen


def alive(table, pid):
    return pid in table and not table[pid]["stat"].startswith("Z")


def worktree_root(path):
    """The top folder of `path` when it is a linked git worktree (not the main checkout), else None: only such a folder is the
    helper's own, so a process with its cwd there is the helper's (a helper in the main checkout shares it with the lead)."""
    r = subprocess.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir", "--git-common-dir"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    top, git_dir, common = (os.path.realpath(x) for x in r.stdout.split("\n")[:3])
    return top if git_dir != common else None


def find_targets(table, cwds, roots, scope_dirs, protected, keep):
    """{pid: why} to end: the roots' descendants ("tree"), their process-group mates ("group"), processes with a cwd inside a scope
    folder ("cwd"); minus protected pids and `keep` (pids; their descendants stay too)."""
    why = {pid: "tree" for pid in descendants(table, roots)}
    groups = {table[pid]["pgid"] for pid in why} - {table[pid]["pgid"] for pid in protected if pid in table}
    for pid, p in table.items():
        if pid not in why and p["pgid"] in groups:
            why[pid] = "group"
    for pid, cwd in cwds.items():
        if pid not in why and pid in table and any(inside(cwd, d) for d in scope_dirs):
            why[pid] = "cwd"
    skip = set(protected) | descendants(table, keep)
    return {pid: w for pid, w in why.items() if pid not in skip and alive(table, pid)}


def hc_json(*args):
    r = subprocess.run(["hc", *args, "--json"], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"hc {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    return json.loads(r.stdout)


def record_pids(rec):
    return [p for p in (rec.get("pid"), (rec.get("foreground") or {}).get("pid")) if isinstance(p, int)]


def other_helper_pids(target):
    """Shell and foreground pids of every other live hc terminal: their trees are not this helper's."""
    out = []
    for t in hc_json("ls").get("terminals", []):
        if t["address"] != target:
            out += record_pids(hc_json("get", t["address"]))
    return out


def stop_all(pids, table_fn, grace, sleep=time.sleep, kill=os.kill):
    """TERM every pid, wait up to `grace` seconds for them to go, KILL what is left; returns {pid: "TERM"|"KILL"}."""
    how = {}
    for pid in pids:
        try:
            kill(pid, signal.SIGTERM)
            how[pid] = "TERM"
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline and any(alive(table_fn(), p) for p in how):
        sleep(0.2)
    table = table_fn()
    for pid in how:
        if alive(table, pid):
            try:
                kill(pid, signal.SIGKILL)
                how[pid] = "KILL"
            except ProcessLookupError:
                pass
    end = time.monotonic() + 3  # a KILLed process goes within moments; a longer wait would only hide a stuck one
    while time.monotonic() < end and any(alive(table_fn(), p) for p, h in how.items() if h == "KILL"):
        sleep(0.1)
    return how


def kill_cmd(args):
    """helpers.py kill <name> ...: see the module docstring. Exit 0 clean, 1 survivors (or a failed step), 2 usage."""
    opts, dry, rest = {}, False, []
    it = iter(args)
    for a in it:
        if a == "--dry-run":
            dry = True
        elif a in ("--keep", "--keep-match", "--worktree", "--grace"):
            opts[a] = next(it, None)
        else:
            rest.append(a)
    if len(rest) != 1 or None in opts.values():
        print("usage: helpers.py kill <name> [--keep PID,..] [--keep-match REGEX] [--worktree DIR[,DIR]] [--grace SECONDS] [--dry-run]", file=sys.stderr)
        return 2
    name = rest[0]
    try:
        keep = {int(x) for x in opts.get("--keep", "").split(",") if x}
        # The grace is the time a process gets to exit on TERM before KILL: a decision, so it is set in the config
        # (`reap.grace_seconds`, helpers.default.json) and recorded in the report, not hard-coded here.
        grace = float(opts.get("--grace") or effective_config().get("reap", {}).get("grace_seconds", ""))
        keep_re = re.compile(opts["--keep-match"]) if opts.get("--keep-match") else None
    except (ValueError, re.error) as err:
        print(f"kill: bad option value ({err}); --keep takes pids, --grace seconds, --keep-match a regex; without --grace the config "
              "needs `reap.grace_seconds`", file=sys.stderr)
        return 2
    try:
        rec = hc_json("get", name)
        scope = {os.path.realpath(d) for d in opts.get("--worktree", "").split(",") if d}
        if any(d in (os.sep, os.path.realpath(os.path.expanduser("~"))) for d in scope):
            raise RuntimeError(f"--worktree must be the helper's own worktree, not {sorted(scope)}")
        for d in (rec.get("cwd"), (rec.get("foreground") or {}).get("cwd")):
            if d and os.path.isdir(d) and (top := worktree_root(d)):
                scope.add(top)
        table = ps_table()
        me = os.getpid()
        protected = ancestors(table, me) | {me} | descendants(table, other_helper_pids(rec["address"]))
        keep |= {pid for pid, p in table.items() if keep_re and keep_re.search(p["cmd"])}
        targets = find_targets(table, process_cwds(), record_pids(rec), scope, protected, keep)
    except (RuntimeError, OSError, ValueError, KeyError) as err:
        print(f"kill: {err}", file=sys.stderr)
        return 1
    snapshot = {pid: {"why": w, "cmd": table[pid]["cmd"][:160]} for pid, w in targets.items()}
    report = {"helper": name, "grace_seconds": grace, "scanned_worktrees": sorted(scope), "found": snapshot, "kept": sorted(keep & set(table))}
    if not scope:
        report["note"] = "no linked worktree to scan for cwd matches (the helper ran in the main checkout): pass --worktree DIR to scan one"
    if dry:
        print(json.dumps(report))
        return 0
    warmer = stop_warmer(rec.get("address") or name)  # O52: a warmer must not ping a helper that is being removed
    if warmer:
        report["warmer_stopped"] = warmer
    k = subprocess.run(["hc", "kill", name], capture_output=True, text=True)
    if k.returncode != 0:
        print(f"kill: `hc kill {name}` failed ({(k.stderr or k.stdout).strip()}); the processes found are still stopped below", file=sys.stderr)
    try:
        # After hc kill the tree is reparented, so what is left is judged by the snapshot (same pid and command) and found again
        # from it: its descendants, its group mates, and anything with its cwd in the worktree.
        table = ps_table()
        still = {pid for pid, info in snapshot.items() if alive(table, pid) and table[pid]["cmd"][:160] == info["cmd"]}
        victims = set(find_targets(table, process_cwds(), still, scope, protected, keep)) | still
        stopped = stop_all(sorted(victims), ps_table, grace)
        table = ps_table()
        survivors = {pid: table[pid]["cmd"][:160] for pid in find_targets(table, process_cwds(), set(stopped), scope, protected, keep)}
    except (RuntimeError, OSError) as err:
        print(f"kill: {err}", file=sys.stderr)
        return 1
    report.update(stopped={str(pid): how for pid, how in stopped.items()}, survivors={str(pid): cmd for pid, cmd in survivors.items()})
    print(json.dumps(report))
    if survivors:
        print(f"SURVIVORS after killing {name}: {len(survivors)} process(es) still run: "
              + "; ".join(f"{pid} {cmd[:60]}" for pid, cmd in survivors.items()) + ". Stop them yourself or tell the person.", file=sys.stderr)
        return 1
    return 0


# Waiting for helpers (O37). `hc wait --children any` returns at once while any child is idle or done, and a lead with
# 5-6 helpers re-armed it ~20 times in one night. `wait` ends only for news the lead has not been told: a child that
# stopped working (idle, done, blocked, error), exited or was lost since the last report, or a message to the lead
# from the person or from a helper that still exists (a note from a killed helper is skipped; its text still reaches the
# lead's input). Told news is remembered in wait-seen.json beside quota.json, so the next wait ignores it.
# Blocking comes from hc, not from a sleep: `hc events --children-of` wakes it on a child's change, and `hc wait <me>`
# (a plain wait on the lead's own terminal, which stays "working") ends on a message to the lead.
# hc's own notes about a child ("t5 is blocked", exits; on unless `hc run --no-notify`) do not end `hc wait <me>` (checked
# 2026-12-04), so child news still ends the wait; a child whose record has notify: true is reported noted: true.
WAKE_EVENTS = {"status", "turn", "finished", "lost", "removed"}


def wait_seen_file():
    return cfg_home() / "herdr-delegate" / "wait-seen.json"


def hc_ls():
    """Addresses of the live terminals (`hc ls` rows are compact: no parent, status a plain word)."""
    r = subprocess.run(["hc", "ls", "--json"], capture_output=True, text=True)
    try:
        return {t["address"] for t in json.loads(r.stdout).get("terminals", [])}
    except (ValueError, AttributeError, KeyError):
        return set()


def hc_children(me, told):
    """My live children as full records (the first line of `hc events --children-of` is a snapshot of them), plus any child
    in `told` that has left it but still exists, finished (`hc get`)."""
    p = subprocess.Popen(["hc", "events", "--children-of", me, "--json"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        children = json.loads(p.stdout.readline()).get("terminals", [])
    except (ValueError, AttributeError):
        children = []
    finally:
        p.terminate()
    here = {t["address"] for t in children}
    for addr in told:
        if addr not in here:
            r = subprocess.run(["hc", "get", addr, "--json"], capture_output=True, text=True)
            try:
                t = json.loads(r.stdout)
            except ValueError:
                continue
            if t.get("state") == "finished" and t.get("parent") == me:
                children.append(t)
    return children


def status_word(t):
    s = t.get("status")
    return s.get("state") if isinstance(s, dict) else s


def child_key(t):
    """(key, stopped): key identifies one state change of a terminal (finish time, or turn and status time)."""
    if t.get("state") == "finished":
        return f"exit:{t.get('finished_ms')}", True
    return f"{t.get('turn', 0)}:{t.get('status_ms')}", status_word(t) not in (None, "working")


def child_news(children, seen):
    """(news, seen2): the children that stopped or exited since `seen` (address -> key of the last state told).
    A child met for the first time is a baseline, news only if it already finished a turn (turn >= 1) or exited:
    idle at startup (turn 0) is not."""
    news, out = [], {}
    for t in children:
        addr = t["address"]
        key, stopped = child_key(t)
        old = seen.get(addr)
        if stopped and old != key and (old is not None or t.get("state") == "finished" or t.get("turn", 0) >= 1):
            news.append(t)
            out[addr] = key
        else:
            out[addr] = key if old is None else old
    return news, out


def child_view(t):
    view = {"terminal": t["address"], "name": t.get("name"), "status": status_word(t), "turn": t.get("turn", 0)}
    if t.get("state") == "finished":
        view.update(exited=True, exit_code=t.get("exit_code"))
    if t.get("notify"):
        view["noted"] = True  # hc also types a note about this change into the lead's input: the same event, not new news
    return view


def wait_cmd(args):
    timeout = 180.0
    try:
        if args and args[0] == "--timeout":
            timeout = float(args[1])
        elif args:
            raise ValueError
    except (ValueError, IndexError):
        print("usage: helpers.py wait [--timeout SECONDS]", file=sys.stderr)
        return 2
    me = os.environ.get("HC_TERMINAL_ID")
    if not me:
        print("helpers.py wait needs HC_TERMINAL_ID (you are not in an hc terminal): use direct mode instead", file=sys.stderr)
        return 2
    import queue
    import threading
    seen_all = read_json(wait_seen_file(), {})
    deadline = time.monotonic() + timeout
    ignored, procs, q = [], [], queue.Queue()

    def take_news():
        children = hc_children(me, seen_all.get(me, {}))
        news, seen_all[me] = child_news(children, seen_all.get(me, {}))
        write_json(wait_seen_file(), seen_all)
        return children, news

    def report(**fields):
        print(json.dumps({**fields, **({"ignored": ignored} if ignored else {})}))

    def pump_events():
        p = subprocess.Popen(["hc", "events", "--children-of", me, "--json"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        procs.append(p)
        for line in p.stdout:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if "terminals" in obj or obj.get("method") == "missed" or (obj.get("method") == "event" and obj.get("params", {}).get("type") in WAKE_EVENTS):
                q.put(("wake", None))  # the first line is a snapshot: it also covers a change between the check and the subscription

    def pump_messages():
        while True:
            left = deadline - time.monotonic()
            if left < 1:
                return
            p = subprocess.Popen(["hc", "wait", me, "--json", "--timeout", str(int(left))], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            procs.append(p)
            try:
                data = json.loads(p.communicate()[0])
            except ValueError:
                return
            if data.get("reason") != "message":
                return
            parts = (data.get("from") or "").split()
            sender = parts[0] if parts else None
            if sender is None or sender in hc_ls():
                q.put(("message", sender))
                return
            ignored.append(sender)  # a helper that is gone (killed, removed): its note still reaches the lead's input, but is no reason to stop

    try:
        children, news = take_news()
        if news:
            report(reason="child", children=[child_view(t) for t in news])
            return 0
        for target in (pump_events, pump_messages):
            threading.Thread(target=target, daemon=True).start()
        while True:
            try:
                kind, sender = q.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                working = [t["address"] for t in children if t.get("state") != "finished" and not child_key(t)[1]]
                report(reason="timeout", working=working)
                return 1
            if kind == "message":
                report(reason="message", **{"from": sender})
                return 0
            children, news = take_news()
            if news:
                report(reason="child", children=[child_view(t) for t in news])
                return 0
    except FileNotFoundError:
        print("hc is not on PATH", file=sys.stderr)
        return 2
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()


# What a helper used. A provider's `usage_source` says how: "screen" (default when it has a
# `usage_screen` {pattern, unit} in the config), "agy-weekly" or "quota-delta".
# Screen (measured 2026-11-08): Kiro prints a line after every turn, the session figure running;
# Copilot keeps a running total in its status bar and prints a summary on exit. The last match
# on the screen is the current one.
# agy-weekly: agy shows none on screen, but `agy -p /usage --output-format json` gives each model
# group's remaining weekly fraction: `pick` saves a snapshot when it picks an agy template and
# `usage` reports the drop since then, in percentage points of that group's weekly limit
# (measured 2026-11-09). Two agy helpers running at once share a group, so their figures overlap.
# quota-delta (kind "claude" accounts, Codex): the rise of the provider's 7d percent since the
# snapshot `pick` saved.
# Both differences are the account's, not the helper's: anything else running on the account in that
# time is in them, and `usage` says so on stderr (O24).
def usage_of(provider, screen):
    """{provider, amount, unit} from the last usage line on a helper's screen, or None (none shown, or 0)."""
    known = effective_config().get("providers", {}).get(provider, {}).get("usage_screen")
    if not known:
        return None
    pattern = re.compile(known["pattern"])
    found = [next(g for g in m.groups() if g) for m in pattern.finditer(screen)]
    amount = float(found[-1]) if found else 0.0
    return {"provider": provider, "amount": amount, "unit": known["unit"]} if amount > 0 else None


def usage_source(prov):
    return prov.get("usage_source") or ("quota-delta" if quota_source(prov) else "screen")


def quota_snapshot_file():
    return cfg_home() / "herdr-delegate" / "quota-snapshots.json"


def seven_day_percent(prov, now=None):
    got = provider_quota(prov).get("seven_day")
    return round(effective_percent(got, (now or now_utc()).timestamp()), 2) if got else None


def quota_mark(provider, prov):
    """Save the provider's 7d percent before a helper starts (called by pick)."""
    snaps = read_json(quota_snapshot_file(), {})
    now = seven_day_percent(prov)
    if now is None:
        snaps.pop(provider, None)
    else:
        snaps[provider] = {"time": time.time(), "seven_day": now}
    write_json(quota_snapshot_file(), snaps)


def quota_usage(provider, prov):
    """{provider, amount, unit}: the 7d percent-point rise since the snapshot, or None when unknown or not positive."""
    before = read_json(quota_snapshot_file(), {}).get(provider, {}).get("seven_day")
    now = seven_day_percent(prov)
    if before is None or now is None or now - before <= 0:
        return None
    return {"provider": provider, "amount": round(now - before, 2), "unit": prov.get("unit") or "% of 7d"}


def mark_usage(provider, prov):
    """What `pick` records before a helper of this provider starts, so `usage` can report the difference."""
    source = usage_source(prov)
    if source == "agy-weekly":
        agy_mark()
    elif source == "quota-delta":
        quota_mark(provider, prov)


def agy_snapshot_file():
    return cfg_home() / "herdr-delegate" / "agy-usage.json"


BROWSER_OPENERS = ("open", "xdg-open", "x-www-browser", "www-browser", "sensible-browser", "gio", "wslview")


def no_browser_cmd(cmd, path=None):
    """(argv start, env) that run `cmd` by its full path with no browser opener on PATH, or (None, None) if absent.

    When agy cannot refresh its login (offline, DNS down, login expired), `agy -p` starts a browser login with
    `open` even without a terminal: every read opened a Safari window (issue #89, 2026-11-16). Without an opener
    the read just fails; a working login reads as before. PATH keeps every folder except those holding an opener
    (on macOS /usr/bin, whose tools agy calls by full path); the installer's ~/.local/bin is searched too."""
    dirs = [d for d in (path if path is not None else os.environ.get("PATH", "")).split(os.pathsep)
            + [os.path.expanduser("~/.local/bin")] if os.path.isabs(d)]
    exe = next((f"{d}/{cmd}" for d in dirs if os.access(f"{d}/{cmd}", os.X_OK)), None)
    if not exe:
        return None, None
    keep = [d for d in dict.fromkeys(dirs) if not any(os.path.exists(f"{d}/{o}") for o in BROWSER_OPENERS)]
    return [exe], {**os.environ, "PATH": os.pathsep.join(keep)}


def agy_groups(timeout=90):
    """The model groups of agy's /usage (each with its weekly and 5h buckets), or [] when it can't be read."""
    exe, env = no_browser_cmd("agy")
    if not exe:
        return []
    try:
        out = run_text(exe + ["-p", "/usage", "--output-format", "json"], timeout=timeout, env=env)
        groups = json.loads(out)["command"]["data"]["groups"]
    except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return []
    return [g for g in groups if isinstance(g, dict)] if isinstance(groups, list) else []


def agy_exhausted(groups, group_name=None):
    """Text saying which bucket (weekly or 5h) of the group (every group when None) is used up and until when, else None.

    An individual quota that is gone shows as a remaining_fraction of 0 with the reset time of that window."""
    now = time.time()
    for g in groups:
        if group_name and g.get("name") != group_name:
            continue
        for b in g.get("buckets", []):
            try:
                left = float(b["remaining_fraction"])
                reset = iso_epoch(b["reset_time"]) if b.get("reset_time") else None
            except (KeyError, TypeError, ValueError):
                continue
            if left <= 0.005 and (reset is None or reset > now):
                when = dt.datetime.fromtimestamp(reset, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if reset else "its reset"
                return f"{g.get('name')}: {b.get('window', '')} limit used up until {when} (agy /usage)"
    return None


def agy_weekly():
    """{group name: remaining weekly fraction} from agy's /usage, or {} when it can't be read."""
    got = {}
    for g in agy_groups():
        for b in g.get("buckets", []):
            if b.get("window") == "weekly" and "remaining_fraction" in b:
                got[g["name"]] = float(b["remaining_fraction"])
    return got


def agy_group(model_id, groups):
    """The /usage group a model id draws on: a Gemini model named in a group of its own (gemini-4-argon in "Gemini 4
    Argon") uses that one; Claude and GPT share one; other Gemini models share the group that names no single model."""
    m = model_id.lower()
    if m.startswith("gemini"):
        parts = m.split("-")
        codename = parts[2] if len(parts) > 2 else ""
        own = [g for g in groups if len(codename) > 2 and codename in g.lower()]
        if own:
            return own[0]
    want = "claude" if m.startswith(("claude", "gpt")) else "gemini"
    hits = [g for g in groups if want in g.lower()]
    if want == "gemini":
        hits = [g for g in hits if not re.search(r"gemini\s+\d[\d.]*\s+\w", g.lower())]
    return hits[0] if hits else None


def agy_mark():
    """Save the weekly fractions before an agy helper starts (called by pick)."""
    now = agy_weekly()
    if now:
        write_json(agy_snapshot_file(), {"time": time.time(), "weekly": now})


def template_model_id(name):
    """The `--model` of a rendered template's command, or ""."""
    try:
        cmd = (templates_dir() / f"{name}.md").read_text()
    except OSError:
        return ""
    m = re.search(r"--model\s+(\S+)", cmd)
    return m.group(1) if m else ""


# What agy's screen shows (2026-12-01): the bottom status line `auto · Gemini 4 Neon · high`, and a banner line
# `Gemini 4 Neon (High)` for the model the session started on. The status line follows a /model switch.
AGY_STATUS = re.compile(r"·\s*([A-Z][A-Za-z0-9.\- ]*?)\s*·\s*(?:low|medium|high|xhigh|max)\b", re.I)
AGY_BANNER = re.compile(r"^\s*([A-Z][A-Za-z0-9.\- ]*?)\s*\((?:low|medium|high|xhigh|max)\)\s*$", re.I | re.M)


def agy_screen_model(screen):
    """The model id (`gemini-4-neon`, `claude-opus-5-5`) agy's screen shows now, or None when it shows none."""
    hits = AGY_STATUS.findall(screen) or AGY_BANNER.findall(screen)
    return re.sub(r"[\s.]+", "-", hits[-1].strip().lower()) if hits else None


def agy_drops(model_id=None):
    """Drops in the weekly fraction since agy_mark as [{provider, amount, unit}], largest first: the model's /usage
    group, or every group that dropped when model_id is None. Empty when unknown or nothing dropped."""
    before = read_json(agy_snapshot_file(), {}).get("weekly", {})
    now = agy_weekly()
    if model_id is None:
        groups = [g for g in now if g in before]
    else:
        group = agy_group(model_id, list(now)) if model_id else None
        groups = [group] if group in before else []
    drops = [(round((before[g] - now[g]) * 100, 2), g) for g in groups]
    return [{"provider": "agy", "amount": used, "unit": f"% of {g} weekly"} for used, g in sorted(drops, reverse=True) if used > 0]


def agy_usage_list(name, screen=None):
    """agy usage for a helper. With its screen (O39): the group of the model shown there, since a /model switch moves
    the helper to another group; every group that dropped when the screen shows no model. Without a screen: the template's model."""
    if screen is None:
        return agy_drops(template_model_id(name) or "")
    shown = agy_screen_model(screen)
    return agy_drops(shown) if shown else agy_drops(None)


def agy_usage(name, screen=None):
    return (agy_usage_list(name, screen) or [None])[0]


def agy_usage_of(model_id):
    """The drop in the model's /usage group since agy_mark, as {provider, amount, unit}, or None when unknown or not positive."""
    return (agy_drops(model_id) if model_id else [None])[0]


STALE_MARK_GRACE = 600  # seconds between `pick` (which marks) and `hc run` that are still one launch
STALE_MARK_AGE = 3 * 3600  # without the helper's start time, a mark older than this is suspect


def mark_time(provider, prov):
    """When the usage mark for the provider was last recorded (epoch seconds), or None."""
    source = usage_source(prov)
    if source == "agy-weekly":
        return read_json(agy_snapshot_file(), {}).get("time")
    if source == "quota-delta":
        return read_json(quota_snapshot_file(), {}).get(provider, {}).get("time")
    return None


def stale_mark_note(provider, prov, created=None, now=None):
    """O35: a warning when the usage mark is older than the helper's start (or, without that, older than 3 h): the
    figure then also holds earlier rounds on the same account. None when the mark is fresh or there is none."""
    marked = mark_time(provider, prov)
    if not isinstance(marked, (int, float)):
        return None
    now = now or time.time()
    if created:
        late = created - marked
        stale = late > STALE_MARK_GRACE
        since = f"{late / 60:.0f} min before this helper started"
    else:
        stale = now - marked > STALE_MARK_AGE
        since = f"{(now - marked) / 3600:.1f} h ago"
    if not stale:
        return None
    return (f"warning: {provider}'s usage mark was set {since}, so this figure also holds earlier rounds. Run "
            f"`helpers.py mark {provider}-<tier>` right before each `hc run` that was not just picked.")


def usage_cmd(name):
    """Print the helper's usage as JSON, or nothing (exit 1) when it shows none."""
    got = subprocess.run(["hc", "get", "--json", name], capture_output=True, text=True)
    try:
        info = json.loads(got.stdout)
    except ValueError:
        info = {}
    info = info if isinstance(info, dict) else {}
    template = info.get("template") or ""
    helper = info.get("address") or name
    created = info["created_ms"] / 1000 if isinstance(info.get("created_ms"), (int, float)) else None
    provider = (template or name).split("-")[0]
    prov = effective_config().get("providers", {}).get(provider, {})
    source = usage_source(prov)
    if source in ("agy-weekly", "quota-delta"):
        others = []
        if source == "agy-weekly":
            screen = subprocess.run(["hc", "read", name], capture_output=True, text=True)
            drops = agy_usage_list(template or name, screen.stdout if screen.returncode == 0 else "")
            used, others = (drops[0], drops[1:]) if drops else (None, [])
        else:
            used = quota_usage(provider, prov)
        if not used:
            return 1
        print(json.dumps(used))
        record_spend(provider, helper, used)
        stale = stale_mark_note(provider, prov, created)
        if stale:
            print(stale, file=sys.stderr)
        for extra in others:
            print(f"note: the helper's model was not readable from its screen, so every agy group that dropped is listed: "
                  f"{extra['amount']} {extra['unit']}", file=sys.stderr)
        # O24: three parallel helpers on one account each printed the shared rise; summed, 52 % for a real 19 %.
        print(f"note: this is {provider}'s whole change since the last pick, not this helper's alone: other sessions "
              "and parallel helpers on it are included. For helpers that ran in parallel, report the largest figure "
              "once, not the sum.", file=sys.stderr)
        return 0
    screen = subprocess.run(["hc", "read", name], capture_output=True, text=True)
    if screen.returncode != 0:
        print(f"{name}: hc read failed: {(screen.stderr or screen.stdout).strip()}", file=sys.stderr)
        return 1
    used = usage_of(provider, screen.stdout)
    if not used:
        return 1
    print(json.dumps(used))
    record_spend(provider, helper, used)
    return 0


def mark_cmd(name):
    """`mark <template>`: record a fresh usage mark now (what `pick` does), for a launch that was not just picked."""
    provider = canon_template(name).split("-")[0]
    prov = effective_config().get("providers", {}).get(provider)
    if not prov:
        print(f"error: no provider {provider!r} (mark takes a template name such as agy-standard)", file=sys.stderr)
        return 1
    if usage_source(prov) not in ("agy-weekly", "quota-delta"):
        print(f"{provider}: usage is read from the helper's screen; no mark needed")
        return 0
    mark_usage(provider, prov)
    if mark_time(provider, prov) is None or time.time() - mark_time(provider, prov) > 120:
        print(f"{provider}: no quota reading, so no mark was recorded; usage will print nothing", file=sys.stderr)
        return 1
    print(f"{provider}: usage mark recorded now")
    return 0


# ---------------------------------------------------------------- prompt-cache warming (O52)
# Non-Claude helpers have no cache warmer (Claude helpers have session-status-line's). A helper left idle may lose its prompt
# cache and re-read its whole context at full price on its next turn; a keep-alive is itself a billed turn, and each
# provider's cache lives differently. So `cache` measures each provider's cache life from its own records (cache_life.py),
# and `warm` pings an idle helper only when its idle time reaches the measured keep-alive time AND the pings it would take
# to reach --until cost less than the cold re-read they save. The prices come from the provider's own records at each
# decision (prices.py); providers.<p>.warm in the config overrides them. No price is a default in code.
KEEP_ALIVE = "Keep-alive from the lead: reply 'ok' and do nothing else."
_clock = time.time  # replaced by the evals with a fake clock
_sleep = time.sleep


def warming_config(cfg):
    """(confidence, lookback_days) from the config's `warming` block; ValueError naming what is missing."""
    w = cfg.get("warming") or {}
    try:
        conf, days = float(w["confidence"]), float(w["lookback_days"])
    except (KeyError, TypeError, ValueError) as err:
        raise ValueError(f"the config needs warming.confidence and warming.lookback_days ({err}); see helpers.default.json") from err
    if not 0.5 < conf < 1 or days <= 0:
        raise ValueError(f"warming.confidence must be in (0.5, 1) and warming.lookback_days > 0, not {conf}, {days}")
    return conf, days


def cache_measure(prov, cfg):
    conf, days = warming_config(cfg)
    return cache_life.measure(prov, conf, days, now=_clock())


PRICE_FIELDS = ("cached_input_ratio", "cache_write_ratio", "request_charge", "input_price_per_mtok")


def config_prices(provider, prov):
    """Prices stated in providers.<p>.warm, which override the records; None when it states none. Once one is stated all
    are required (ValueError naming the missing or bad ones): cached_input_ratio, the price of a cached input token / an
    uncached one; cache_write_ratio, the price of a token written to the cache / an uncached one (1 where the provider
    charges no write); request_charge, what one request costs on top of its tokens, in price_unit (0 for token-billed
    plans); input_price_per_mtok, the uncached input price per million tokens in price_unit (only when request_charge is
    not 0); source, where the figures come from. Returned in units of one uncached input token, as prices.py does."""
    w = prov.get("warm") or {}
    if not any(w.get(k) not in (None, "") for k in PRICE_FIELDS):
        return None
    missing = [k for k in ("cached_input_ratio", "request_charge", "cache_write_ratio", "source") if w.get(k) in (None, "")]
    if not missing and w["request_charge"] and w.get("input_price_per_mtok") in (None, ""):
        missing.append("input_price_per_mtok")
    if missing:
        raise ValueError(f"{provider}: incomplete price figures in the config: set providers.{provider}.warm."
                         + ", warm.".join(missing) + f" in {user_config_file()}, or remove providers.{provider}.warm to "
                         "read the prices from its records (see references/warming.md)")
    try:
        ratio, write, charge = float(w["cached_input_ratio"]), float(w["cache_write_ratio"]), float(w["request_charge"])
        price = float(w["input_price_per_mtok"]) if charge else None
    except (TypeError, ValueError) as err:
        raise ValueError(f"{provider}: warm price figures must be numbers ({err})") from err
    if not 0 <= ratio < 1 or write <= 0 or charge < 0 or (price is not None and price <= 0):
        raise ValueError(f"{provider}: warm.cached_input_ratio must be in [0, 1), cache_write_ratio > 0, "
                         "request_charge >= 0, input_price_per_mtok > 0")
    return {"cached_input": ratio, "cached_input_range": [ratio, ratio], "cache_write": write, "cache_write_range": [write, write],
            "request": charge / (price / 1e6) if charge else 0.0, "from": "config", "source": w["source"],
            "note": f"providers.{provider}.warm in the config overrides the records",
            **({"detail": {"request_charge": charge, "input_price_per_mtok": price, "price_unit": w.get("price_unit")}} if charge else {})}


def warm_prices(provider, prov, model, conf, days):
    """The prices a warm decision for `model` uses: the config's, when it states them, else the newest the provider's
    records hold (prices.py). Raises ValueError (bad config) or prices.PriceError (the records do not decide them)."""
    override = config_prices(provider, prov)
    if override:
        return dict(override, model=model)
    return price_records.read(provider, prov, model, conf, days, now=_clock())


def price_summary(p):
    """The prices of one decision, for the warm log and `cache`."""
    out = {"model": p.get("model"), "cached_input": round(p["cached_input"], 4),
           "cached_input_range": [round(x, 4) for x in p["cached_input_range"]], "cache_write": round(p["cache_write"], 4),
           "request": round(p["request"], 4), "from": p["from"], "source": p["source"]}
    if p["cache_write_range"][0] != p["cache_write_range"][1]:
        out["cache_write_range"] = [round(x, 4) for x in p["cache_write_range"]]
    return dict(out, **({"note": p["note"]} if p.get("note") else {}))


def ping_economics(context, prices, pings):
    """(cost of `pings` keep-alives, saving of one warm re-read over a cold one), in uncached input tokens of the helper's
    model. A keep-alive re-reads the context at the cached price and pays the per-request part; a cold re-read writes the
    context to the cache again at the cache-write price. Each price is taken at the end of its range least favourable to
    pinging, so a ping is sent only when it pays across the whole range the records support. The keep-alive's own few
    tokens are left out."""
    cached, write = prices["cached_input_range"][1], prices["cache_write_range"][0]
    return pings * (prices["request"] + context * cached), context * (write - cached)


def parse_deadline(text, now=None):
    """--until: `90m`, `2h`, `1h30m`, `45s`; `HH:MM` (today, or tomorrow when already past); or `YYYY-MM-DDTHH:MM`. Epoch."""
    now = _clock() if now is None else now
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?", text)
    if m and any(m.groups()):
        h, mi, s = (float(g or 0) for g in m.groups())
        return now + h * 3600 + mi * 60 + s
    if re.fullmatch(r"\d{1,2}:\d{2}", text):
        base = dt.datetime.fromtimestamp(now)
        hh, mm = map(int, text.split(":"))
        when = base.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if when.timestamp() <= now:
            when += dt.timedelta(days=1)
        return when.timestamp()
    try:
        return dt.datetime.fromisoformat(text).timestamp()
    except ValueError:
        raise ValueError(f"--until {text!r}: give a duration (90m, 2h, 1h30m), a time (17:30) or YYYY-MM-DDTHH:MM") from None


def warmers_dir():
    return cfg_home() / "herdr-delegate" / "warmers"


def warmer_file(address):
    return warmers_dir() / f"{address}.json"


def stop_warmer(address, table_fn=None):
    """Stop the warmer of a helper (by its hc address); return its pid, or None when there was none running."""
    f = warmer_file(address)
    info = read_json(f, None)
    if not isinstance(info, dict):
        return None
    pid = info.get("pid")
    table = (table_fn or ps_table)()
    stopped = None
    if isinstance(pid, int) and alive(table, pid) and " warm " in f" {table[pid]['cmd']} ":
        try:
            os.kill(pid, signal.SIGTERM)
            stopped = pid
        except ProcessLookupError:
            pass
    f.unlink(missing_ok=True)
    return stopped


def hc_record(name):
    r = subprocess.run(["hc", "get", name, "--json"], capture_output=True, text=True)
    try:
        rec = json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        rec = None
    return rec if isinstance(rec, dict) else None


def hc_ping(address, timeout):
    """Send the keep-alive only if the helper is idle, and wait for the turn it starts. (sent, detail)."""
    r = subprocess.run(["hc", "send", "--if", "idle", "--wait", "--timeout", str(max(1, int(timeout))), "--json", address, KEEP_ALIVE],
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or r.stderr).strip()[:300]


def keep_alive_text(m):
    """How a measurement (a provider's or one model's) would warm: its cache life and keep-alive time, or why not."""
    if m.get("life_min") is not None and m.get("horizon_min"):
        return f"cache life {m['life_min']} min, keep-alive at {m['horizon_min']} min idle"
    if m.get("life_min") is None and m.get("horizon_min"):
        within = f"within {m['warm_to_min']} min" if m.get("warm_to_min") else f"from {m['horizon_min']} min on"
        return (f"no cold point; keep-alive {within}, the longest measured-warm gap (a ping at {m['horizon_min']} min idle; "
                "nothing is known beyond it)")
    return f"no cache life: {m['why']}"


def cache_prices(pname, prov, conf, days):
    """{model: prices summary or {error}} for `cache`: the config's (one entry, '*') or each model's from the records."""
    try:
        override = config_prices(pname, prov)
    except ValueError as err:
        return {"*": {"error": str(err)}}
    if override:
        return {"*": price_summary(override)}
    try:
        got = price_records.models(pname, prov, conf, days, now=_clock())
    except price_records.PriceError as err:
        return {"*": {"error": str(err)}}
    return {m: p if "error" in p else price_summary(p) for m, p in got.items()}


def price_text(p):
    if "error" in p:
        return f"prices not decided: {p['error']}"
    lo, hi = p["cached_input_range"]
    rng = "" if lo == hi else f" [{lo:g}, {hi:g}]"
    wr = p.get("cache_write_range")
    return (f"prices per uncached input token: cached input {p['cached_input']:g}{rng}, cache write (a cold re-read) "
            f"{p['cache_write']:g}{f' [{wr[0]:g}, {wr[1]:g}]' if wr else ''}, per request {p['request']:g}; from "
            + (f"the config ({p['source']}), overriding the records" if p["from"] == "config" else p["source"]))


def cache_cmd(args):
    """`cache [provider ...] [--json]`: each provider's measured cache life, with samples per gap band, and the prices
    `warm` would use per model with where they come from."""
    as_json = "--json" in args
    wanted = [a for a in args if a != "--json"]
    cfg = effective_config()
    try:
        conf, days = warming_config(cfg)
    except ValueError as err:
        print(f"cache: {err}", file=sys.stderr)
        return 1
    out = {}
    for pname, prov in sorted(cfg.get("providers", {}).items()):
        if wanted and pname not in wanted:
            continue
        if prov.get("kind") == "claude":
            out[pname] = {"measurable": False, "why": "Claude helpers are kept warm by session-status-line; not measured here"}
            continue
        out[pname] = cache_life.measure(prov, conf, days, now=_clock())
        if out[pname]["measurable"]:
            out[pname]["prices"] = cache_prices(pname, prov, conf, days)
    unknown = [w for w in wanted if w not in out]
    if unknown:
        print(f"cache: no provider named {', '.join(unknown)} (see `helpers.py config`)", file=sys.stderr)
        return 1
    if as_json:
        print(json.dumps(out, default=sorted))
        return 0
    print(f"cache life per provider: from its own records of the last {days:g} days, decided at confidence {conf:g}")
    for pname, m in out.items():
        if not m["measurable"]:
            looked = "; looked at: " + "; ".join(m["looked"]) if m.get("looked") else ""
            print(f"{pname}: not measurable: {m['why']}{looked}")
            continue
        print(f"{pname}: {keep_alive_text(m)}; {m['samples']} samples (calls after a context of >= {m['large_input']:,.0f} "
              f"tokens; a pool needs >= {m['min_samples']} to decide)")
        print("  warm/all by idle gap: " + ", ".join(f"{b['band']} {b['warm']}/{b['n']}" for b in m["bands"]))
        print("  pooled: " + ", ".join(f"{p['lo']}-{p['hi'] if p['hi'] is not None else ''} min {p['warm']}/{p['n']} "
                                     f"{p['verdict'] or 'undecided'}" for p in m["pools"]))
        if m.get("note"):
            print(f"  note: {m['note']}")
        prices = dict(m.get("prices") or {})
        if "*" in prices:
            print(f"  {price_text(prices.pop('*'))}")
        for model, a in (m.get("by_model") or {}).items():
            print(f"  {model}: {keep_alive_text(a)} ({a['samples']} samples); `warm` uses the helper's own model")
            if model in prices:
                print(f"    {price_text(prices.pop(model))}")
        for model, p in prices.items():
            print(f"  {model}: {price_text(p)}")
    return 0


def warm_cmd(args):
    """`warm <name> --until <time|duration>`: keep an idle non-Claude helper's prompt cache warm (see the section comment).
    Exit 1 when it cannot warm (no measured keep-alive time, prices not decided, session not found; a Claude helper; gone
    or busy at start), 0 when it ran and stopped (--until, the helper gone or in use, or pings no longer worth it); every
    decision is a JSON line on stdout with the prices it used and where they came from."""
    rest, until_text = [], None
    it = iter(args)
    for a in it:
        if a == "--until":
            until_text = next(it, None)
        else:
            rest.append(a)
    if len(rest) != 1 or not until_text:
        print("usage: helpers.py warm <name> --until <90m|2h|17:30|YYYY-MM-DDTHH:MM>  (--until is required)", file=sys.stderr)
        return 2

    def fail(msg):
        print(f"warm: {msg}", file=sys.stderr)
        return 1

    try:
        until = parse_deadline(until_text)
    except ValueError as err:
        return fail(str(err))
    name = rest[0]
    rec = hc_record(name)
    if not rec or rec.get("state") != "live":
        return fail(f"no live helper named {name} (hc get)")
    address = rec.get("address") or name
    provider = (rec.get("template") or name).split("-")[0]
    cfg = effective_config()
    prov = cfg.get("providers", {}).get(provider)
    if prov is None:
        return fail(f"{name}: no provider {provider!r} in the config (its template is {rec.get('template')!r})")
    if prov.get("kind") == "claude":
        return fail(f"{name} is a Claude helper: session-status-line keeps it warm; never warmed here")
    try:
        config_prices(provider, prov)  # a bad override fails before anything else
        conf, days = warming_config(cfg)
    except ValueError as err:
        return fail(str(err))
    m = cache_life.measure(prov, conf, days, now=_clock())
    if not m["measurable"] or not m.get("horizon_min") and not m.get("by_model"):
        return fail(f"{provider}: no measured cache life or keep-alive time ({m.get('why')}); "
                    f"run `helpers.py cache {provider}` for the bands")
    if status_word(rec) not in ("idle", "done"):
        return fail(f"{name} is {status_word(rec)}: start warm once it is idle")
    try:
        session = cache_life.helper_session(prov, record_pids(rec), rec.get("cwd"), (rec.get("created_ms") or 0) / 1000)
    except LookupError as err:
        return fail(f"{name}: cannot find its context size in {provider}'s records: {err}")
    model = cache_life.session_model(session)
    if model and m.get("by_model"):  # each model's cache is its own: measure the helper's model alone
        m = cache_life.measure(prov, conf, days, now=_clock(), model=model)
    if not m["measurable"] or not m.get("horizon_min"):
        return fail(f"{provider}{' ' + model if m.get('model') else ''}: no measured cache life or keep-alive time "
                    f"({m.get('why')}); run `helpers.py cache {provider}` for the bands")
    try:
        prices = warm_prices(provider, prov, model, conf, days)
    except (ValueError, price_records.PriceError) as err:
        return fail(str(err))
    horizon = m["horizon_min"] * 60
    # Past the cache life a ping would pay the cold re-read itself; with no cold point, past the longest gap the records
    # show warm nothing is known, so the warmer does not go there either.
    if m["life_min"] is not None:
        limit, past = m["life_min"] * 60, "past the cache life"
    else:
        limit = m["warm_to_min"] * 60 if m.get("warm_to_min") else None
        past = "past the longest measured-warm gap (the cache may be cold)"
    old = read_json(warmer_file(address), None)
    if isinstance(old, dict) and isinstance(old.get("pid"), int) and alive(ps_table(), old["pid"]) and old["pid"] != os.getpid():
        return fail(f"{name} already has a warmer (pid {old['pid']}); `helpers.py kill` or kill {old['pid']} stops it")
    write_json(warmer_file(address), {"pid": os.getpid(), "helper": address, "name": name, "until": until, "started": _clock()})

    def log(event, **kv):
        print(json.dumps({"time": dt.datetime.fromtimestamp(_clock()).isoformat(timespec="seconds"), "helper": name,
                          "event": event, **kv}), flush=True)

    log("start", provider=provider, until=dt.datetime.fromtimestamp(until).isoformat(timespec="minutes"),
        model=m.get("model"), life_min=m["life_min"], keep_alive_min=m["horizon_min"], warm_to_min=m.get("warm_to_min"),
        samples=m["samples"], confidence=conf, lookback_days=days, prices=price_summary(prices))
    signal.signal(signal.SIGTERM, lambda *_: (log("stop", why="stopped (helpers.py kill or a signal)"), sys.exit(0)))
    own_turn = rec.get("turn", 0)
    try:
        while True:
            now = _clock()
            if now >= until:
                log("stop", why="--until reached")
                return 0
            rec = hc_record(address)
            if not rec or rec.get("state") != "live":
                log("stop", why="the helper is gone")
                return 0
            st = status_word(rec)
            if st == "working" or rec.get("turn", 0) != own_turn:
                log("stop", why="the helper is in use again (working, or a turn that was not a keep-alive)")
                return 0
            if st not in ("idle", "done"):
                log("stop", why=f"the helper is {st}: it needs the lead")
                return 1
            idle_since = (rec.get("status_ms") or now * 1000) / 1000
            if limit is not None and now - idle_since >= limit:
                log("stop", why=f"idle {(now - idle_since) / 60:.0f} min, {past}: a ping would pay the cold re-read itself")
                return 0
            due = idle_since + horizon
            if due >= until:
                log("stop", why="no keep-alive is needed before --until")
                return 0
            # Decided before the wait, from the context the records show now (an idle helper's context does not change):
            # the pings needed from the next one up to --until, against the one cold re-read they would save.
            # The prices too are read again: the newest record is the current price list.
            context = cache_life.context_tokens(cache_life.helper_session(prov, record_pids(rec), rec.get("cwd"),
                                                                          (rec.get("created_ms") or 0) / 1000))
            prices = warm_prices(provider, prov, model, conf, days)
            pings = math.ceil((until - max(now, due)) / horizon)
            cost, saving = ping_economics(context, prices, pings)
            if cost >= saving:
                log("stop", why="pings cost more than the cold re-read they save", context=context, pings=pings,
                    cost=round(cost, 1), saving=round(saving, 1), unit="uncached input tokens", prices=price_summary(prices))
                return 0
            if now < due:
                _sleep(due - now)
                continue
            sent, detail = hc_ping(address, until - now)
            after = hc_record(address) or {}
            log("ping", sent=sent, idle_min=round((now - idle_since) / 60, 1), context=context, pings_left=pings,
                cost=round(cost, 1), saving=round(saving, 1), unit="uncached input tokens", prices=price_summary(prices),
                detail=None if sent else detail)
            if not sent:
                log("stop", why="the keep-alive was not sent (the helper is no longer idle)")
                return 0
            own_turn = after.get("turn", own_turn + 1)
    except price_records.PriceError as err:
        log("stop", why=f"the prices are no longer decided: {err}")
        return 1
    except LookupError as err:
        log("stop", why=f"cannot read the helper's context size: {err}")
        return 1
    except ValueError as err:
        log("stop", why=str(err))
        return 1
    finally:
        info = read_json(warmer_file(address), None)
        if isinstance(info, dict) and info.get("pid") == os.getpid():
            warmer_file(address).unlink(missing_ok=True)


# ---------------------------------------------------------------- config and rendering

def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def deep_merge(base, over):
    out = dict(base)
    for key, val in over.items():
        out[key] = deep_merge(base[key], val) if isinstance(val, dict) and isinstance(base.get(key), dict) else val
    return out


def migrate_tier_names(user):
    """Read an old tier name as its new one (`argon` as `second`) in tiers, tier_order and tier_text; the new key wins."""
    def move(table):
        for old, new in TIER_ALIASES.items():
            if isinstance(table, dict) and old in table:
                val = table.pop(old)
                table[new] = deep_merge(val, table[new]) if isinstance(val, dict) and isinstance(table.get(new), dict) else table.get(new, val)
    move(user.get("tier_text"))
    for prov in (user.get("providers") or {}).values():
        if isinstance(prov, dict):
            move(prov.get("tiers"))
            move(prov.get("tier_order"))
    return user


def load_user_config():
    path = user_config_file()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except ValueError as err:
        print(f"warning: {path} is not valid JSON ({err}); ignored", file=sys.stderr)
        return {}
    return migrate_tier_names(data) if isinstance(data, dict) else {}


def with_kind_defaults(cfg):
    """Fill each provider of a kind (e.g. "claude") from cfg["kind_defaults"][kind]; the provider's own keys win."""
    kinds = cfg.get("kind_defaults", {})
    for pname, prov in cfg.get("providers", {}).items():
        if isinstance(prov, dict) and prov.get("kind") in kinds:
            cfg["providers"][pname] = deep_merge(kinds[prov["kind"]], prov)
    return cfg


def merged_config(user):
    cfg = deep_merge(json.loads((SKILL / "helpers.default.json").read_text()), user)
    return with_kind_defaults(add_auto_accounts(cfg, user))


def effective_config():
    return merged_config(load_user_config())


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def fill(pattern, **values):
    for key, val in values.items():
        pattern = pattern.replace("{" + key + "}", val)
    return pattern


def settings_file(pname):
    """Where render writes a provider's per-session settings (agy: the command allowlist)."""
    return cfg_home() / "herdr-delegate" / f"{pname}-settings.json"


# Set on every Claude Code helper this skill starts: model-router (0.45 and later) then knows the chat is a helper
# working to a brief, and loads no plan of the project, saves none and sends no planning rules (a helper in the lead's
# repo used to load the lead's open plan and write into it).
HELPER_MARK = "MODEL_ROUTER_HELPER"


def command_for(pname, prov, model, effort):
    config_dir = shlex.quote(written_dir(prov["config_dir"])) if prov.get("config_dir") else ""
    pattern = prov["command"]
    if prov.get("config_dir") and account_key(prov["config_dir"]) == "default":
        # The default account (~/.claude) is the one Claude Code uses with CLAUDE_CONFIG_DIR UNSET: setting it, even to
        # ~/.claude, makes Claude Code read ~/.claude/.claude.json and another Keychain entry (first-run dialogs, login).
        pattern = pattern.replace("CLAUDE_CONFIG_DIR={config_dir}", "env -u CLAUDE_CONFIG_DIR")
    if prov.get("kind") == "claude" and HELPER_MARK not in pattern:
        pattern = f"{HELPER_MARK}=1 {pattern}"
    return fill(pattern, model=model, effort=effort, model_id=full_model_id(prov, model, effort),
                settings=str(settings_file(pname)), config_dir=config_dir)


def write_settings(cfg):
    """Write each provider's `settings` block to its file (agy reads it via --settings)."""
    for pname, prov in cfg.get("providers", {}).items():
        if "settings" in prov:
            write_json(settings_file(pname), prov["settings"])


def full_model_id(prov, model, effort):
    """The id the CLI is given: for agy the level is part of it (rule `model_id`)."""
    return fill(prov.get("model_id", "{model}"), model=model, effort=effort)


def template_specs(cfg):
    """name -> spec for every tier of every provider, plus the user's custom entries."""
    specs = {}
    texts = cfg.get("tier_text", {})
    for pname, prov in cfg.get("providers", {}).items():
        if not NAME_OK.fullmatch(pname):
            print(f"warning: provider name {pname!r} ignored: use lowercase letters and digits only, starting with a letter", file=sys.stderr)
            continue
        for tier, entry in prov.get("tiers", {}).items():
            name = f"{pname}-{tier}"
            model, effort = entry.get("model", ""), entry.get("effort", "")
            if "command" in entry:
                command = entry["command"]
                fixed = True
            else:
                command = command_for(pname, prov, model, effort)
                fixed = False
            text = f": {texts[tier]}" if tier in texts else ""
            who = f"Claude Code ({prov.get('label', pname)})" if prov.get("kind") == "claude" else f"{prov.get('label', pname)} helper"
            desc = entry.get("description") or f"{who}, {tier} tier ({model} {effort}){text}. {prov.get('note', '')}".strip()
            specs[name] = dict(provider=pname, tier=tier, model=model, effort=effort, command=command,
                               description=desc, custom=False, fixed=fixed)
    for entry in cfg.get("custom", []):
        pname, model, effort = entry.get("provider"), entry.get("model", ""), entry.get("effort", "")
        prov = cfg.get("providers", {}).get(pname)
        name = f"{pname}-{slug(model)}-{effort}"
        if not prov or name in specs or not NAME_OK.fullmatch(pname):
            continue
        command = command_for(pname, prov, model, effort)
        desc = f"{prov.get('label', pname)} helper, custom ({model} {effort}). {prov.get('note', '')}".strip()
        specs[name] = dict(provider=pname, tier=None, model=model, effort=effort, command=command,
                           description=desc, custom=True, fixed=False)
    return specs


def body_text():
    return (SKILL / "templates" / "_body.md").read_text()


def render_text(name, spec):
    return f"---\nname: {name}\ndescription: {spec['description']}\ncommand: {spec['command']}\n{MARK}\n---\n{body_text()}"


def is_generated(text):
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        return False
    for line in lines[1:]:
        if line == "---":
            return False
        if line == MARK:
            return True
    return False


def compute(cfg, force=False, only=None, orphans=None):
    """Plan a render: list of (kind, name). Kinds: new, update, same, handmade, overwrite, orphan, skip."""
    specs = template_specs(cfg)
    if orphans is None:
        orphans = only is None
    out = []
    for name in sorted(specs):
        if only is not None and name not in only:
            continue
        spec = specs[name]
        prov = cfg["providers"][spec["provider"]]
        if not shutil.which(prov.get("cli", "")):
            out.append(("skip", name))
            continue
        path = templates_dir() / f"{name}.md"
        want = render_text(name, spec)
        if not path.exists():
            out.append(("new", name))
            continue
        have = path.read_text()
        if not is_generated(have):
            out.append(("overwrite" if force else "handmade", name))
        else:
            out.append(("same" if have == want else "update", name))
    if orphans and templates_dir().is_dir():
        for path in sorted(templates_dir().glob("*.md")):
            if path.stem not in specs and is_generated(path.read_text()):
                out.append(("orphan", path.stem))
    return out


def apply_plan(cfg, plan):
    specs = template_specs(cfg)
    write_settings(cfg)
    templates_dir().mkdir(parents=True, exist_ok=True)
    for kind, name in plan:
        if kind in ("new", "update", "overwrite"):
            (templates_dir() / f"{name}.md").write_text(render_text(name, specs[name]))
        elif kind == "orphan":
            (templates_dir() / f"{name}.md").unlink()


LABEL_WRITE = dict(new="wrote  {n}", update="wrote  {n} (updated)", overwrite="wrote  {n} (replaced a hand-made file)",
                   same="same   {n}", handmade="kept   {n} (hand-made, no generated-by line; --force replaces it)",
                   orphan="removed {n} (generated, no longer in the config)", skip="skip   {n} (CLI not installed)")
LABEL_CHECK = dict(new="missing  {n}", update="differs  {n}", overwrite="hand-made {n}", same="same     {n}",
                   handmade="hand-made {n} (no generated-by line)", orphan="orphan   {n} (generated, no longer in the config)",
                   skip="skip     {n} (CLI not installed)")
DRIFT = {"new", "update", "handmade", "overwrite", "orphan"}


def render_cmd(args):
    check, force = "--check" in args, "--force" in args
    cfg = effective_config()
    plan = compute(cfg, force=force and not check)
    labels = LABEL_CHECK if check else LABEL_WRITE
    for kind, name in plan:
        print(labels[kind].format(n=name))
    if check:
        drift = [n for k, n in plan if k in DRIFT]
        print(f"{len(drift)} template(s) out of line with the config" if drift else "templates match the config")
        return 1 if drift else 0
    apply_plan(cfg, plan)
    return 0


def drift_summary(cfg):
    return [f"{k} {n}" for k, n in compute(cfg) if k in DRIFT]


def ensure_template(cfg, name):
    """Write the template `name` when the config has it and its file is missing (pick needs the file: after an update
    renamed a tier, or in direct mode where no one ran `render`). A hand-made file is never touched."""
    if name in template_specs(cfg) and not (templates_dir() / f"{name}.md").exists():
        apply_plan(cfg, [p for p in compute(cfg, only={name}) if p[0] == "new"])


# ---------------------------------------------------------------- models

def run_text(cmd, timeout=30, env=None):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} exited {r.returncode}: {(r.stderr or r.stdout).strip()[:200]}")
    return r.stdout


KIRO_ROW = re.compile(r"^\s*\*?\s*([A-Za-z0-9][\w.\-]*)\s+([\d.]+)x credits", re.M)


def parse_kiro(text):
    """`kiro-cli chat --list-models`: rows like `* auto   1.00x credits   description`."""
    return [m.group(1) for m in KIRO_ROW.finditer(text)]


def parse_kiro_credits(text):
    """The credit multiplier per model id, from the same rows (model-router orders helper models by it)."""
    return {m.group(1): float(m.group(2)) for m in KIRO_ROW.finditer(text)}


def parse_agy(text):
    """`agy models`: `<id><TAB><name>` rows after a progress line."""
    ids = []
    for line in text.splitlines():
        if "\t" in line:
            first = line.split("\t")[0].strip()
            if re.fullmatch(r"[\w.\-]+", first):
                ids.append(first)
    return ids


def parse_acp(lines):
    """Copilot ACP: the session/new result lists models.availableModels; keep the enabled ones."""
    for line in lines:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        avail = ((msg.get("result") or {}).get("models") or {}).get("availableModels") if isinstance(msg, dict) else None
        if avail:
            ids = []
            for m in avail:
                enabled = (m.get("_meta") or {}).get("copilotEnablement", "enabled")
                if enabled == "enabled" and m.get("modelId") and m["modelId"] not in ids:
                    ids.append(m["modelId"])
            return ids
    return []


def fetch_acp(cli, timeout=30):
    """Copilot has no list command: ask its ACP server (initialize, then session/new) and read the model list."""
    import select
    import tempfile
    proc = subprocess.Popen([cli, "--acp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    buf = b""
    seen = []
    deadline = time.time() + timeout

    def reply(want):
        nonlocal buf
        while time.time() < deadline:
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text = line.decode("utf-8", "replace")
                seen.append(text)
                try:
                    if json.loads(text).get("id") == want:
                        return text
                except (ValueError, AttributeError):
                    pass
            ready, _, _ = select.select([proc.stdout], [], [], 1)
            if ready:
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    break
                buf += chunk
        raise RuntimeError("copilot --acp gave no answer in time")

    def send(obj):
        proc.stdin.write((json.dumps(obj) + "\n").encode())
        proc.stdin.flush()

    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1, "clientCapabilities": {}}})
        reply(1)
        send({"jsonrpc": "2.0", "id": 2, "method": "session/new", "params": {"cwd": tempfile.gettempdir(), "mcpServers": []}})
        last = reply(2)
        return parse_acp([last])
    finally:
        proc.kill()
        proc.wait()


def fetch_kiro(cli):
    text = run_text([cli, "chat", "--list-models"])
    return parse_kiro(text), parse_kiro_credits(text)


def parse_codex(text):
    """`codex debug models`: JSON {"models": [{"slug", "visibility"}]}; keep the ones listed to users."""
    return [m["slug"] for m in json.loads(text).get("models", []) if m.get("visibility") == "list" and m.get("slug")]


# Model sources a provider names with `models_source`: name -> function(cli) -> ids, or (ids, credits).
FETCHERS = {
    "codex-models": lambda cli: parse_codex(run_text([cli, "debug", "models"], timeout=60)),
    "kiro-list": fetch_kiro,
    "agy-list": lambda cli: parse_agy(run_text([cli, "models"])),
    "copilot-acp": fetch_acp,
}


def family_version(model_id):
    """('claude-opus', (5, 5)) for claude-opus-5.5 and for claude-opus-5-5."""
    fam, ver = [], []
    for tok in model_id.lower().split("-"):
        if re.fullmatch(r"\d{1,5}(\.\d+)*", tok):
            ver += [int(x) for x in tok.split(".")]
        elif not re.fullmatch(r"\d{6,}", tok):
            fam.append(tok)
    return "-".join(fam), tuple(ver)


def base_of(prov, offered_id):
    """Strip the level from an offered id when the provider's ids carry it (agy)."""
    if prov.get("model_id", "{model}").endswith("-{effort}"):
        m = re.fullmatch(r"(.*)-(%s)" % "|".join(map(re.escape, prov.get("efforts", []))), offered_id)
        if m:
            return m.group(1)
    return offered_id


def load_models():
    return read_json(models_file(), {})


def not_offered():
    """Templates whose model the cached model lists say is not offered (a CLI would silently swap it, O7)."""
    try:
        return {name for name, _ in models_report(effective_config(), load_models())[0]}
    except Exception:  # a broken cache must never stop pick
        return set()


def track_models(prov, old, ids, today):
    """(seen, gone, baseline) after a successful listing: {base id: date first seen}, {base id: date it went missing}
    and the ids the first listing found (they got that day's date but are not NEW: no flood on the first run).

    Later, a base id not in `seen` is new; one in `seen` but no longer listed goes to `gone` (and stays in `seen`); a
    gone id offered again leaves `gone` (and the baseline) and counts as new again, with today as its first-seen date."""
    bases = list(dict.fromkeys(base_of(prov, i) for i in ids))
    if not isinstance(old.get("seen"), dict):
        return {b: today for b in bases}, {}, bases
    seen = dict(old["seen"])
    gone = dict(old["gone"]) if isinstance(old.get("gone"), dict) else {}
    baseline = list(old.get("baseline") or [])
    for b in bases:
        if b in gone:
            del gone[b]
            seen[b] = today
            baseline = [x for x in baseline if x != b]
        elif b not in seen:
            seen[b] = today
    for b in seen:
        if b not in bases and b not in gone:
            gone[b] = today
    return seen, gone, baseline


def refresh_models(cfg, providers=None, today=None):
    """Ask the installed CLIs for their models and cache the answer. One CLI failing does not stop the others."""
    today = (today or dt.date.today()).isoformat()
    cache = load_models()
    for pname, prov in cfg.get("providers", {}).items():
        if providers and pname not in providers:
            continue
        if not shutil.which(prov.get("cli", "")):
            continue
        old = cache.get(pname, {})
        fetch = FETCHERS.get(prov.get("models_source", ""))
        if not fetch:
            cache[pname] = dict(old, checked=today, error="no way to list models; relying on the configured ones")
            continue
        try:
            got = fetch(prov["cli"])
            ids, credits = got if isinstance(got, tuple) else (got, None)
            if not ids:
                raise RuntimeError("no models found in the output")
            seen, gone, baseline = track_models(prov, old, ids, today)
            cache[pname] = {"date": today, "checked": today, "models": ids, "seen": seen, "gone": gone, "baseline": baseline}
            if credits:
                cache[pname]["credits"] = credits
        except Exception as err:  # noqa: BLE001 - any failure must leave the other providers alone
            cache[pname] = dict(old, checked=today, error=str(err)[:200])
    write_json(models_file(), cache)
    return cache


def models_stale(entry, today):
    if not entry:
        return True
    if entry.get("error") and entry.get("checked") != today.isoformat():
        return True
    if not entry.get("date"):
        return False  # a provider that cannot be listed: not worth retrying every week
    return (today - dt.date.fromisoformat(entry["date"])).days > 7


def models_report(cfg, cache):
    """(not offered, newer): lists of (template name, configured id[, candidate ids])."""
    missing, newer = [], []
    specs = template_specs(cfg)
    for name, spec in sorted(specs.items()):
        prov = cfg["providers"][spec["provider"]]
        offered = (cache.get(spec["provider"]) or {}).get("models")
        if spec["fixed"] or not offered or not spec["model"]:
            continue
        wanted = full_model_id(prov, spec["model"], spec["effort"])
        if wanted not in offered:
            missing.append((name, wanted))
        fam, ver = family_version(spec["model"])
        found = {}
        for oid in offered:
            base = base_of(prov, oid)
            f2, v2 = family_version(base)
            if f2 == fam and v2 > ver:
                found[base] = v2
        if found:
            newer.append((name, spec["model"], sorted(found, key=lambda b: found[b], reverse=True)))
    return missing, newer


NEW_DAYS = 14


def models_changes(cfg, cache, today):
    """(new, gone) from the cache: [(provider, base id, date)] first seen / gone within the last NEW_DAYS days."""
    out = ([], [])
    for pname in cfg["providers"]:
        entry = cache.get(pname) or {}
        for rows, table in zip(out, (entry.get("seen"), entry.get("gone"))):
            for base, day in sorted((table or {}).items()):
                try:
                    age = (today - dt.date.fromisoformat(day)).days
                except (TypeError, ValueError):
                    continue
                skip = rows is out[0] and (base in (entry.get("gone") or {}) or base in (entry.get("baseline") or []))
                if 0 <= age <= NEW_DAYS and not skip:
                    rows.append((pname, base, day))
    return out


def models_data(cfg, cache, wanted, today):
    """The `models --json` object: providers, not_offered, newer, new, gone."""
    providers = {}
    for pname in cfg["providers"]:
        e = cache.get(pname)
        if e and (not wanted or pname in wanted):
            providers[pname] = {"date": e.get("date"), "checked": e.get("checked"), "count": len(e.get("models") or [])}
            if e.get("error"):
                providers[pname]["error"] = e["error"]
    missing, newer = models_report(cfg, cache)
    new, gone = models_changes(cfg, cache, today)
    return {"providers": providers,
            "not_offered": [{"template": n, "model": w} for n, w in missing],
            "newer": [{"template": n, "model": m, "candidates": c} for n, m, c in newer],
            "new": [{"provider": p, "model": m, "first_seen": d} for p, m, d in new],
            "gone": [{"provider": p, "model": m, "since": d} for p, m, d in gone]}


def models_cmd(args, today=None):
    today = today or dt.date.today()
    cfg = effective_config()
    wanted = [a for a in args if not a.startswith("-")]
    as_json, cached = "--json" in args, "--cached" in args
    cache = load_models() if cached else refresh_models(cfg, wanted or None, today)
    data = models_data(cfg, cache, wanted, today)
    if as_json:
        print(json.dumps(data))
        return 0
    for pname in cfg["providers"]:
        if wanted and pname not in wanted:
            continue
        e = cache.get(pname)
        if not e:
            print(f"{pname:8} " + ("not listed yet (no cache)" if cached else "CLI not installed"))
            continue
        n = len(e.get("models") or [])
        print(f"{pname:8} {n} models ({e.get('date', 'never listed')})" + (f"  ERROR: {e['error']}" if e.get("error") else ""))
    for row in data["not_offered"]:
        name = row["template"]
        print(f"NOT OFFERED  {name}: {row['model']} (provider {name.split('-')[0]}); change it with: helpers.py set")
    for row in data["newer"]:
        print(f"NEWER        {row['template']}: {row['model']} -> {', '.join(row['candidates'])}")
    for row in data["new"]:
        print(f"NEW          {row['provider']}: {row['model']} (first seen {row['first_seen']})")
    for row in data["gone"]:
        print(f"GONE         {row['provider']}: {row['model']} (not offered since {row['since']})")
    if not any(data[k] for k in ("not_offered", "newer", "new", "gone")):
        print("every configured model is offered; nothing newer in the same family")
    return 0


# ---------------------------------------------------------------- set and custom

def parse_kv(args):
    kv, rest = {}, []
    for a in args:
        if "=" in a and not a.startswith("-"):
            k, v = a.split("=", 1)
            kv[k] = v
        else:
            rest.append(a)
    return kv, rest


def validate_choice(cfg, provider, model, effort, force):
    """Error strings for a provider/model/effort choice (model checked against the cached list when known)."""
    prov = cfg.get("providers", {}).get(provider)
    if not prov:
        return [f"unknown provider {provider!r} (have: {', '.join(cfg.get('providers', {}))})"]
    errors = []
    if effort not in prov.get("efforts", []):
        errors.append(f"effort {effort!r} is not one of {prov.get('efforts')} for {provider} (edit 'efforts' in {user_config_file()} if the CLI gained a level)")
    offered = (load_models().get(provider) or {}).get("models")
    wid = full_model_id(prov, model, effort)
    if offered and wid not in offered and not force:
        errors.append(f"{wid!r} is not in {provider}'s model list (cached {load_models()[provider].get('date')}; helpers.py models lists them; --force to use it anyway)")
    return errors


def set_cmd(args):
    kv, rest = parse_kv(args)
    force = "--force" in rest
    rest = [a for a in rest if a != "--force"]
    if len(rest) != 2 or not set(kv) <= {"model", "effort"} or not kv:
        print("usage: helpers.py set <provider> <tier> [model=X] [effort=Y] [--force]", file=sys.stderr)
        return 2
    provider, tier = rest[0], canon_tier(rest[1])
    if provider not in effective_config()["providers"]:
        print(f"error: unknown provider {provider!r} (have: {', '.join(effective_config()['providers'])})", file=sys.stderr)
        return 1
    user = load_user_config()
    entry = user.setdefault("providers", {}).setdefault(provider, {}).setdefault("tiers", {}).setdefault(tier, {})
    entry.update(kv)
    cfg = merged_config(user)
    got = cfg["providers"][provider].get("tiers", {}).get(tier, {})
    if "command" in got:
        errors = [f"{provider}-{tier} has a fixed command (a router); edit its command in {user_config_file()} instead"]
    elif not got.get("model") or not got.get("effort"):
        errors = ["a new tier needs both model= and effort="]
    else:
        errors = validate_choice(cfg, provider, got["model"], got["effort"], force)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    write_json(user_config_file(), user)
    print(f"{provider}-{tier}: {got['model']} {got['effort']} (saved to {user_config_file()})")
    plan = compute(cfg, only={f"{provider}-{tier}"})
    for kind, name in plan:
        print(LABEL_WRITE[kind].format(n=name))
    apply_plan(cfg, plan)
    return 0


def custom_cmd(args):
    kv, rest = parse_kv(args)
    if "--prune" in rest:
        user = load_user_config()
        user["custom"] = []
        write_json(user_config_file(), user)
        cfg = effective_config()
        plan = [p for p in compute(cfg, only=set(), orphans=True) if p[0] == "orphan"]
        for kind, name in plan:
            print(LABEL_WRITE[kind].format(n=name))
        apply_plan(cfg, plan)
        return 0
    cfg = effective_config()
    if not rest and not kv:
        for name, spec in sorted(template_specs(cfg).items()):
            if spec["custom"]:
                print(name)
        return 0
    force = "--force" in rest
    rest = [a for a in rest if a != "--force"]
    if len(rest) != 1 or set(kv) != {"model", "effort"}:
        print("usage: helpers.py custom <provider> model=X effort=Y [--force] | custom --prune | custom", file=sys.stderr)
        return 2
    provider, model, effort = rest[0], kv["model"], kv["effort"]
    errors = validate_choice(cfg, provider, model, effort, force)
    if not errors and not shutil.which(cfg["providers"][provider].get("cli", "")):
        errors = [f"{cfg['providers'][provider].get('cli')} is not installed"]
    name = f"{provider}-{slug(model)}-{effort}"
    if not errors and name in template_specs(dict(cfg, custom=[])):
        errors = [f"{name} is already a tier template; use that name"]
    path = templates_dir() / f"{name}.md"
    if not errors and path.exists() and not is_generated(path.read_text()):
        errors = [f"{path} exists and is hand-made; not replacing it"]
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    user = load_user_config()
    entry = {"provider": provider, "model": model, "effort": effort}
    if entry not in user.setdefault("custom", []):
        user["custom"].append(entry)
        write_json(user_config_file(), user)
    cfg = merged_config(user)
    plan = compute(cfg, only={name})
    apply_plan(cfg, plan)
    print(name)
    return 0


def provider_view(prov):
    """A provider's config plus the derived fields other tools read: kind, config_dir, label, unit, order, cli_found, self,
    auto, direct (a headless command and the CLI installed: `run` works without Herdr)."""
    out = dict(prov)
    found = bool(shutil.which(prov.get("cli", "")))
    out.update(kind=prov.get("kind", "cli"), config_dir=prov.get("config_dir"), label=prov.get("label"),
               unit=prov.get("unit"), order=provider_order(prov),
               cli_found=found, self=is_self(prov), auto=bool(prov.get("auto")), direct=bool(prov.get("headless")) and found)
    return out


def config_cmd():
    """The effective config with derived provider fields and `default_orders` (per tier: installed providers other than this account's own)."""
    cfg = effective_config()
    views = {name: provider_view(prov) for name, prov in cfg.get("providers", {}).items()}
    cfg["providers"] = views
    groups = {t for prov in views.values() for t, e in prov.get("tiers", {}).items() if not e.get("opt_in")}
    cfg["default_orders"] = {
        t: [n for n in tier_names(cfg, t) if views[n.split("-")[0]]["cli_found"] and not views[n.split("-")[0]]["self"]]
        for t in sorted(groups)}
    cfg["session_account"] = {"config_dir": os.path.realpath(written_dir(session_dir())), "key": account_key(session_dir())}
    print(json.dumps(cfg, indent=2, sort_keys=True))
    return 0


# ---------------------------------------------------------------- direct mode (no Herdr)

def headless_argv(pname, prov, entry, model, effort, prompt):
    """(argv, env additions, env names to unset) for one non-interactive run, from the `headless` command template.

    The template is split into words first and the placeholders filled per word afterwards, so the prompt (and any
    path) stays one argument whatever it contains; nothing goes through a shell. Leading VAR=value words are env vars.
    The default Claude account runs with CLAUDE_CONFIG_DIR unset (see command_for)."""
    template = (entry or {}).get("headless") or prov["headless"]
    values = dict(model=model, effort=effort, model_id=full_model_id(prov, model, effort), settings=str(settings_file(pname)),
                  config_dir=written_dir(prov["config_dir"]) if prov.get("config_dir") else "", prompt=prompt)
    words = [re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), w) for w in shlex.split(template)]
    env, unset = {}, []
    while words and re.match(r"[A-Za-z_]\w*=", words[0]):
        key, _, val = words.pop(0).partition("=")
        if key == "CLAUDE_CONFIG_DIR" and prov.get("config_dir") and account_key(prov["config_dir"]) == "default":
            unset.append(key)
        else:
            env[key] = val
    if prov.get("kind") == "claude":
        env.setdefault(HELPER_MARK, "1")
    return words, env, unset


def answer_of(argv, stdout):
    """The CLI's final answer: for `--output-format json` the result text of the JSON (Claude `result`, agy `response`), else stdout."""
    if "--output-format" in argv and argv[argv.index("--output-format") + 1:][:1] == ["json"]:
        for text in (stdout, *reversed([l for l in stdout.splitlines() if l.strip()][-1:])):
            try:
                data = json.loads(text)
            except ValueError:
                continue
            for key in ("result", "response"):
                if isinstance(data, dict) and isinstance(data.get(key), str):
                    return data[key]
    return stdout


def run_usage(pname, prov, model_id, captured):
    """{provider, amount, unit} for a finished direct run, or None (unknown, never 0): the same sources as `usage`."""
    try:
        source = usage_source(prov)
        if source == "agy-weekly":
            return agy_usage_of(model_id)
        if source == "quota-delta":
            return quota_usage(pname, prov)
        return usage_of(pname, captured)
    except Exception:  # noqa: BLE001 - a usage read must never lose the run's result
        return None


def run_cmd(args):
    """`helpers.py run <template> --brief FILE [--cwd DIR] [--out FILE] [--timeout MIN]`: run one brief without Herdr."""
    usage = "usage: helpers.py run <template> --brief <file> [--cwd <dir>] [--out <file>] [--timeout <minutes, default 60>]"
    opts, rest, i = {}, [], 0
    while i < len(args):
        if args[i] in ("--brief", "--cwd", "--out", "--timeout") and i + 1 < len(args):
            opts[args[i][2:]] = args[i + 1]
            i += 2
        else:
            rest.append(args[i])
            i += 1
    try:
        minutes = float(opts.get("timeout", 60))
    except ValueError:
        minutes = 0
    if len(rest) != 1 or "brief" not in opts or minutes <= 0:
        print(usage, file=sys.stderr)
        return 2
    name = canon_template(rest[0])
    cfg = effective_config()
    spec = template_specs(cfg).get(name)
    if not spec:
        print(f"error: no template named {name} in the config (helpers.py config lists the providers and tiers)", file=sys.stderr)
        return 2
    pname, prov = spec["provider"], cfg["providers"][spec["provider"]]
    entry = prov.get("tiers", {}).get(spec["tier"]) if spec["tier"] else None
    if not (entry or {}).get("headless") and (spec["fixed"] or not prov.get("headless")):
        print(f"error: {name} has no headless command (a router tier, or provider {pname} has no `headless` in the config): "
              "it can only run in a Herdr terminal", file=sys.stderr)
        return 2
    brief = Path(opts["brief"]).expanduser()
    try:
        brief_text = brief.read_text()
    except OSError as err:
        print(f"error: cannot read the brief: {err}", file=sys.stderr)
        return 2
    cwd = Path(opts.get("cwd", ".")).expanduser().resolve()
    if not cwd.is_dir():
        print(f"error: --cwd {cwd} is not a directory", file=sys.stderr)
        return 2
    out = Path(opts["out"]).expanduser() if "out" in opts else brief.with_name(brief.stem + ".out.md")
    out, log = out.resolve(), out.resolve().with_name(out.name + ".log")
    preamble = (SKILL / "templates" / "_direct.md").read_text().strip()
    argv, env_add, unset = headless_argv(pname, prov, entry, spec["model"], spec["effort"], f"{preamble}\n\nThe brief:\n\n{brief_text}")
    if not shutil.which(argv[0] if argv else ""):
        print(f"error: {argv[0] if argv else prov.get('cli')} is not installed", file=sys.stderr)
        return 2
    env = {k: v for k, v in os.environ.items() if k not in unset}
    env.update(env_add)
    write_settings({"providers": {pname: prov}})
    try:
        mark_usage(pname, prov)
    except Exception:  # noqa: BLE001 - no usage mark must not stop the run
        pass
    started, timed_out = time.time(), False
    try:
        proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, errors="replace", start_new_session=True)
    except OSError as err:
        print(f"error: cannot start {argv[0]}: {err}", file=sys.stderr)
        return 2
    try:
        stdout, stderr = proc.communicate(timeout=minutes * 60)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        try:
            stdout, stderr = proc.communicate(timeout=15)
        except subprocess.TimeoutExpired:  # a grandchild outside the process group still holds the pipes
            stdout, stderr = "", ""
    code = 124 if timed_out else proc.returncode
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(answer_of(argv, stdout or ""))
    log.write_text(stderr or "")
    result = {"template": name, "provider": pname, "model": spec["model"], "effort": spec["effort"], "exit": code,
              "out": str(out), "log": str(log), "seconds": round(time.time() - started, 1),
              "usage": run_usage(pname, prov, full_model_id(prov, spec["model"], spec["effort"]), (stdout or "") + (stderr or ""))}
    if timed_out:
        result["timeout"] = True
    print(json.dumps(result))
    return code


def reading_text(reading):
    now = now_utc().timestamp()
    parts = [f"{label} {effective_percent(reading[win], now):.0f}%" for win, label in (("five_hour", "5h"), ("seven_day", "7d")) if win in reading]
    return " ".join(parts) or "no reading"


def account_cmd(args):
    usage = "usage: helpers.py account add <name> <config_dir> [--label L] | account rm <name> | account list"
    if not args:
        print(usage, file=sys.stderr)
        return 2
    sub, rest = args[0], args[1:]
    user = load_user_config()
    if sub == "list":
        cfg = effective_config()
        found = False
        for name, prov in cfg["providers"].items():
            if prov.get("kind") != "claude":
                continue
            found = True
            mark = ("  (auto)" if prov.get("auto") else "") + ("  (this account)" if is_self(prov) else "")
            print(f"{name:12} {prov.get('label', ''):10} {prov.get('config_dir')}  key {account_key(prov['config_dir'])}  {reading_text(read_account(account_key(prov['config_dir'])) or {})}{mark}")
        if user.get("excluded_accounts"):
            print(f"excluded from auto-discovery (account rm): {', '.join(map(str, user['excluded_accounts']))}; `account add` brings one back")
        if not found:
            print("no other Claude accounts found; accounts are discovered from ~/.claude, ~/.claude-*, ~/.claude_* and the readings files, or add one with: helpers.py account add <name> <config_dir>")
        return 0
    if sub == "add":
        label = None
        if "--label" in rest:
            i = rest.index("--label")
            if i + 1 >= len(rest):
                print(usage, file=sys.stderr)
                return 2
            label = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
        if len(rest) != 2:
            print(usage, file=sys.stderr)
            return 2
        name, config_dir = rest
        if not NAME_OK.fullmatch(name):
            print(f"error: name {name!r} must be lowercase letters and digits, starting with a letter (no '-': the name before the first '-' is the provider), e.g. claudeuni", file=sys.stderr)
            return 1
        existing = effective_config()["providers"].get(name)
        if existing and existing.get("kind") != "claude":
            print(f"error: {name!r} is already a {existing.get('label', name)} provider; pick another name", file=sys.stderr)
            return 1
        user.setdefault("providers", {})[name] = {"kind": "claude", "config_dir": config_dir.rstrip("/") or "/",
                                                    "label": label or dir_label(config_dir)}
        key = account_key(config_dir)
        if key in map(str, user.get("excluded_accounts", [])):
            user["excluded_accounts"] = [k for k in user["excluded_accounts"] if str(k) != key]
            if not user["excluded_accounts"]:
                del user["excluded_accounts"]
        write_json(user_config_file(), user)
        cfg = merged_config(user)
        names = {f"{name}-{t}" for t in cfg["providers"][name].get("tiers", {})}
        plan = compute(cfg, only=names)
        for kind, n in plan:
            print(LABEL_WRITE[kind].format(n=n))
        apply_plan(cfg, plan)
        for line in auto_account_templates(cfg):  # an auto account of the same dir under another name is now replaced
            print(line)
        if is_self(cfg["providers"][name]):
            print(f"note: {config_dir} is this session's own account; pick skips it here and uses it from the other account")
        return 0
    if sub == "rm" and len(rest) == 1:
        name = rest[0]
        mine = user.get("providers", {}).get(name)
        auto = effective_config()["providers"].get(name)
        if mine and mine.get("kind") == "claude":
            config_dir = mine.get("config_dir")
            del user["providers"][name]
            if not user["providers"]:
                del user["providers"]
        elif auto and auto.get("kind") == "claude" and auto.get("auto"):
            config_dir = auto["config_dir"]
        else:
            print(f"error: {name!r} is not a Claude account in {user_config_file()} or an auto-discovered one", file=sys.stderr)
            return 1
        sticky = ""
        if config_dir and account_key(config_dir) in {account_key(w) for w, _ in discover_claude_dirs()}:
            key = account_key(config_dir)
            if key not in map(str, user.get("excluded_accounts", [])):
                user.setdefault("excluded_accounts", []).append(key)
            sticky = f" (it stays out of auto-discovery: key {key} in excluded_accounts; `account add` brings it back)"
        write_json(user_config_file(), user)
        cfg = merged_config(user)
        plan = [p for p in compute(cfg, only=set(), orphans=True) if p[0] == "orphan" and p[1].startswith(f"{name}-")]
        for kind, n in plan:
            print(LABEL_WRITE[kind].format(n=n))
        apply_plan(cfg, plan)
        print(f"{name} removed{sticky}")
        return 0
    print(usage, file=sys.stderr)
    return 2


def status_warnings(today):
    """Drift and models-no-longer-offered lines for `status`."""
    cfg = effective_config()
    lines = []
    drift = drift_summary(cfg)
    if drift:
        lines.append(f"WARNING: templates out of line with the config ({', '.join(drift)}); run helpers.py render --check")
    cache = load_models()
    stale = [p for p, prov in cfg["providers"].items() if shutil.which(prov.get("cli", "")) and models_stale(cache.get(p), today)]
    if stale:
        cache = refresh_models(cfg, stale, today)
    for name, wid in models_report(cfg, cache)[0]:
        lines.append(f"WARNING: {name} uses {wid}, which {name.split('-')[0]} no longer offers; change it with helpers.py set")
    return lines


def main(argv, today=None):
    today = today or dt.date.today()
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    state = load()
    if cmd in ("pick", "status"):
        refresh_logins(state)
    if cmd in ("pick", "status", "config"):
        for line in auto_account_templates(effective_config()):
            print(f"auto accounts: {line}", file=sys.stderr)
    if cmd == "pick" and args:
        order = ORDER.get(args[0]) or [canon_template(s.strip()) for s in args[0].split(",") if s.strip()]
        absent = not_offered()
        cfg = effective_config()
        for name in order:
            if name in absent:
                print(f"skipped {name}: its model is not offered (last `helpers.py models`)", file=sys.stderr)
                continue
            ensure_template(cfg, name)
            if command_of(name) is None:
                print(f"skipped {name}: no template named {name} (pick takes template names such as kiro-standard,agy-standard)", file=sys.stderr)
                continue
            provider = name.split("-")[0]
            why = unusable_reason(provider, cfg)
            if why:
                print(f"skipped {name}: {why}", file=sys.stderr)
                continue
            if usable(name, state, today, check_config=False):
                prov = cfg.get("providers", {}).get(provider, {})
                why = launch_blocker(provider, prov, template_model_id(name))  # O42: found after launch on 30 Nov
                if why:
                    print(f"skipped {name}: {why}", file=sys.stderr)
                    continue
                mark_usage(provider, prov)
                print(name)
                return 0
        return 1
    if cmd == "out" and args:
        try:
            until = parse_until(args[2]) if len(args) >= 3 and args[1] == "--until" else first_of_next_month(today).isoformat()
        except ValueError:
            print("usage: helpers.py out <provider> [--until YYYY-MM-DD|HOURS]", file=sys.stderr)
            return 2
        state[args[0]] = until
        save(state)
        print(f"{args[0]} out of quota until {until}")
        return 0
    if cmd == "login" and args:
        state[args[0]] = "login"
        save(state)
        print(f"{args[0]} needs a fresh login; `back {args[0]}` once the person has logged in")
        return 0
    if cmd == "back" and args:
        state.pop(args[0], None)
        save(state)
        print(f"{args[0]} back")
        return 0
    if cmd == "prompt" and args:
        return prompts(args)
    if cmd == "kill":
        return kill_cmd(args)
    if cmd == "wait":
        return wait_cmd(args)
    if cmd == "usage" and len(args) == 1:
        return usage_cmd(args[0])
    if cmd == "mark" and len(args) == 1:
        return mark_cmd(args[0])
    if cmd == "cache":
        return cache_cmd(args)
    if cmd == "warm":
        return warm_cmd(args)
    if cmd == "status":
        names = sorted(p.stem for p in templates_dir().glob("*.md")) if templates_dir().is_dir() else []
        for provider in sorted({n.split("-")[0] for n in names} | set(state)):
            mine = [n for n in names if n.split("-")[0] == provider]
            cli = command_of(mine[0]) if mine else None
            where = "installed" if cli and shutil.which(cli) else "not installed"
            quota = "ok"
            prov = effective_config()["providers"].get(provider, {})
            why = unusable_reason(provider)
            if state.get(provider) == "login":
                quota = "needs login"
            elif is_out(state, provider, today):
                quota = f"out until {state[provider]}"
            elif why:
                quota = why
            elif where == "installed" and (blocked := launch_blocker(provider, prov)):
                quota = blocked
            elif quota_source(prov):
                quota = "ok, " + reading_text(provider_quota(prov))
            spent = spend_today(provider, prov)
            share = prov.get("daily_share")
            today_text = (f"  today: {spent:g} {prov.get('unit', '')}".rstrip() + (f" of {share:g}" if isinstance(share, (int, float)) else "")
                          if spent or isinstance(share, (int, float)) else "")
            print(f"{provider:10} {where:14} quota {quota:22} {', '.join(mine)}{today_text}")
        for line in status_warnings(today):
            print(line)
        return 0
    if cmd == "config":
        return config_cmd()
    if cmd == "account":
        return account_cmd(args)
    if cmd == "render":
        return render_cmd(args)
    if cmd == "set":
        return set_cmd(args)
    if cmd == "custom":
        return custom_cmd(args)
    if cmd == "models":
        return models_cmd(args, today)
    if cmd == "run":
        return run_cmd(args)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
