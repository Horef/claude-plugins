"""Shared pieces of gconsult: Request/Result, exceptions, config, run folders, file packing.

Everything here is standard library only. The CLI (gconsult.py) and the backends
(backend_api.py, backend_messenger.py, backend_web.py) import from this module; the
contract is in references/design.md.
"""
from __future__ import annotations

import copy
import datetime
import fnmatch
import glob
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULTS = {
    "default_backend": "messenger",
    "auto_order": ["web", "api"],
    "api": {"model": "gemini-4-hydrogen", "default_key": "free",
            "keys": {"free": {"env": "GEMINI_API_KEY", "keychain_service": "gemini-consult-free"},
                     "paid": {"env": "GEMINI_API_KEY_PAID", "keychain_service": "gemini-consult-paid"}},
            "model_keys": {"gemini-4-neon": "paid", "gemini-4-carbon": "paid", "gemini-pro-latest": "paid",
                           "gemini-3.1-pro": "paid"}, "paid_confirm": False,
            "base_url": "https://generativelanguage.googleapis.com/v1beta"},
    "web": {"enabled": False, "url": "https://gemini.google.com/app", "port": 9333, "chrome": None,
            "profile_dir": None, "selectors": None, "min_interval_s": 20, "keep_running": False, "headless": False},
    "messenger": {"outbox": "~/GeminiConsult", "wait_minutes": 60, "poll_s": 3},
}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
SECRET_PATTERNS = [".env*", "*.pem", "*.key", "id_rsa*", "*credentials*", "*secret*"]
RUN_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")
LANGS = {".py": "python", ".js": "javascript", ".ts": "typescript", ".json": "json", ".md": "markdown",
         ".sh": "bash", ".c": "c", ".h": "c", ".cpp": "cpp", ".java": "java", ".rs": "rust", ".go": "go",
         ".html": "html", ".css": "css", ".yml": "yaml", ".yaml": "yaml", ".toml": "toml", ".sql": "sql",
         ".m": "matlab", ".r": "r", ".tex": "latex", ".mod": "neuron", ".hoc": "neuron", ".xml": "xml"}


class BackendUnavailable(Exception):
    """Not configured / disabled / not logged in / dependency missing: exit 2, auto tries the next."""


class BackendError(Exception):
    """The backend was tried and failed: exit 1."""


class BackendTimeout(BackendError):
    """The backend ran out of time: exit 124."""


class MessengerWaiting(Exception):
    """The messenger bundle is written but no answer yet: exit 3 (collect later)."""

    def __init__(self, bundle: Path):
        super().__init__(f"waiting for an answer in {bundle}")
        self.bundle = bundle


class UsageError(Exception):
    """Bad arguments or input (missing file, refused secret, bad config): exit 1."""


@dataclass
class Request:
    prompt: str
    brief: str
    text_files: list[Path]
    attachments: list[Path]
    model: str | None
    run_dir: Path
    run_id: str
    timeout_s: int


@dataclass
class Result:
    answer: str
    model: str
    backend: str
    usage: dict | None = None
    key: str | None = None  # API key profile used ("free", "paid"), api backend only


@dataclass
class Packed:
    text_files: list[Path] = field(default_factory=list)
    attachments: list[Path] = field(default_factory=list)


# ---- config -------------------------------------------------------------------------------------

def eval_mode() -> bool:
    """True while the scripted evals run (evals/run.py sets GCONSULT_EVAL=1). Under the evals nothing may open a
    visible browser or ask the OS keychain: a prompt there lands on the owner's screen (O1)."""
    return os.environ.get("GCONSULT_EVAL", "") not in ("", "0")


def home() -> Path:
    return Path(os.environ.get("GCONSULT_HOME") or "~/.config/gemini-consult").expanduser()


def config_path() -> Path:
    return home() / "config.json"


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def _read_raw() -> dict:
    p = config_path()
    if not p.exists():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise UsageError(f"cannot read {p}: {e}") from e
    if not isinstance(raw, dict):
        raise UsageError(f"{p} must hold a JSON object")
    return raw


def load_config() -> dict:
    """Defaults deep-merged with $GCONSULT_HOME/config.json; $GCONSULT_OUTBOX replaces the default outbox only
    (tests keep bundles out of the real one)."""
    base = DEFAULTS
    if os.environ.get("GCONSULT_OUTBOX"):
        base = deep_merge(DEFAULTS, {"messenger": {"outbox": os.environ["GCONSULT_OUTBOX"]}})
    return deep_merge(base, _read_raw())


def save_config(updates: dict) -> dict:
    """Deep-merge `updates` into config.json (only what the file already holds plus updates) and return the merged config."""
    raw = deep_merge(_read_raw(), updates)
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)
    return load_config()


# ---- runs and logging -----------------------------------------------------------------------------

def new_run() -> tuple[str, Path]:
    run_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    run_dir = home() / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_id, run_dir


def log(run_dir: Path, msg: str) -> None:
    """Append a timestamped line to <run_dir>/log.txt; never raises."""
    try:
        with open(run_dir / "log.txt", "a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {msg}\n")
    except OSError:
        pass


# ---- API key ----------------------------------------------------------------------------------------

def pick_key_profile(cfg: dict, model: str | None = None) -> str:
    """`api.use_key` (the --key flag), else the longest model_keys entry equal to or a prefix of the model, else default_key."""
    a = cfg["api"]
    if a.get("use_key"):
        return a["use_key"]
    model = (model or a["model"]).removeprefix("models/")
    hits = [k for k in a.get("model_keys", {}) if model == k or model.startswith(k)]
    return a["model_keys"][max(hits, key=len)] if hits else a["default_key"]


def find_api_key(cfg: dict, profile: str | None = None) -> tuple[str | None, str]:
    """Key of a profile: env var, then macOS Keychain, then $GCONSULT_HOME/api_key_<profile>. Returns (key, where from)."""
    a = cfg["api"]
    profile = profile or a["default_key"]
    if profile not in a["keys"]:
        return None, f"unknown key profile {profile!r} (api.keys has: {', '.join(a['keys'])})"
    spec = a["keys"][profile]
    env = os.environ.get(spec.get("env") or "", "").strip()
    if env:
        return env, f"env {spec['env']}"
    # Under the evals the keychain is never asked: a missing or locked keychain raises an OS dialog (O1); it counts as "no key".
    if spec.get("keychain_service") and sys.platform == "darwin" and shutil.which("security") and not eval_mode():
        try:
            r = subprocess.run(["security", "find-generic-password", "-s", spec["keychain_service"], "-w"],
                               capture_output=True, text=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip(), "keychain"
        except (OSError, subprocess.SubprocessError):
            pass
    f = home() / f"api_key_{profile}"
    if f.is_file() and f.read_text(encoding="utf-8").strip():
        return f.read_text(encoding="utf-8").strip(), f"file {f.name}"
    return None, (f"no {profile!r} key in env {spec.get('env')}, keychain service {spec.get('keychain_service')!r} "
                  f"or {f}")


def api_key(cfg: dict, profile: str | None = None) -> str | None:
    return find_api_key(cfg, profile)[0]


# ---- file packing -------------------------------------------------------------------------------------

def is_secret(path: Path) -> bool:
    name = path.name.lower()
    return any(fnmatch.fnmatchcase(name, pat) for pat in SECRET_PATTERNS)


def is_text(path: Path) -> bool:
    """UTF-8 decodable with no NUL byte in the first 8 KB."""
    data = path.read_bytes()
    if b"\0" in data[:8192]:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def display_path(path: Path) -> str:
    """Path relative to the working directory when inside it, else absolute."""
    p = path.resolve()
    try:
        return p.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def expand_paths(patterns: list[str]) -> list[Path]:
    """Globs expanded, directories walked (skipping SKIP_DIRS), duplicates dropped, order kept."""
    found: list[Path] = []
    for pat in patterns:
        p = Path(pat).expanduser()
        if any(c in pat for c in "*?["):
            hits = [Path(h) for h in sorted(glob.glob(str(p), recursive=True))]
            hits = [h for h in hits if not (h.is_file() and SKIP_DIRS & set(h.parts))]
            if not hits:
                raise UsageError(f"no files match {pat}")
        elif p.exists():
            hits = [p]
        else:
            raise UsageError(f"file not found: {pat}")
        for h in hits:
            if h.is_dir():
                for root, dirs, names in os.walk(h):
                    dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                    found += [Path(root) / n for n in sorted(names)]
            else:
                found.append(h)
    seen, out = set(), []
    for f in found:
        key = f.resolve()
        if key not in seen and f.is_file():
            seen.add(key)
            out.append(f)
    return out


def pack_files(patterns: list[str], allow_secrets: bool = False) -> Packed:
    files = expand_paths(patterns)
    if not allow_secrets:
        bad = [display_path(f) for f in files if is_secret(f)]
        if bad:
            raise UsageError("refusing to send likely secrets (use --allow-secrets): " + ", ".join(bad))
    packed = Packed()
    for f in files:
        (packed.text_files if is_text(f) else packed.attachments).append(f)
    return packed


def fence_for(content: str) -> str:
    longest = max((len(m) for m in re.findall(r"`+", content)), default=0)
    return "`" * max(3, longest + 1)


def build_prompt(brief: str, text_files: list[Path]) -> str:
    parts = [brief.rstrip()]
    for f in text_files:
        content = f.read_text(encoding="utf-8").rstrip("\n")
        fence = fence_for(content)
        parts.append(f"## File: {display_path(f)}\n{fence}{LANGS.get(f.suffix.lower(), '')}\n{content}\n{fence}")
    return "\n\n".join(parts) + "\n"
