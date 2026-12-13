# gconsult design (contract between the CLI and its backends)

Status: 2026-12-05, first version (D14).

## Files
All code is Python 3.12+ standard library only (no pip installs), under `scripts/`:

| File | What |
|---|---|
| `scripts/gconsult.py` | CLI entry: argument parsing, brief assembly, backend choice, output, last JSON line |
| `scripts/gc_common.py` | `Request`, `Result`, `BackendUnavailable`, `BackendError`, config loading, file packing helpers |
| `scripts/backend_api.py` | Gemini API backend (urllib) |
| `scripts/backend_messenger.py` | human-messenger backend |
| `scripts/backend_web.py` | gemini.google.com over the Chrome DevTools protocol (own minimal websocket client) |
| `scripts/gconsult_launcher.py` | copied by `install.sh` to `~/.local/bin/gconsult`: runs the newest installed plugin copy (`$GCONSULT_ROOT`, then `<config dir>/plugins/cache/*/gemini-consult/<highest version>/...`, then the install folder) |
| `scripts/web_selectors.json` | CSS selectors and timings for the web backend (a UI change is a config fix) |

## Config
`$GCONSULT_HOME` (default `~/.config/gemini-consult/`) holds `config.json` (all keys optional; defaults below) and the web backend's Chrome profile.

```json
{
  "default_backend": "messenger",
  "auto_order": ["web", "api"],
  "api": {"model": "gemini-4-hydrogen", "default_key": "free",
          "keys": {"free": {"env": "GEMINI_API_KEY", "keychain_service": "gemini-consult-free"},
                   "paid": {"env": "GEMINI_API_KEY_PAID", "keychain_service": "gemini-consult-paid"}},
          "model_keys": {"gemini-4-neon": "paid", "gemini-4-carbon": "paid", "gemini-pro-latest": "paid", "gemini-3.1-pro": "paid"}, "paid_confirm": false,
          "base_url": "https://generativelanguage.googleapis.com/v1beta"},
  "web": {"enabled": false, "url": "https://gemini.google.com/app", "port": 9333, "chrome": null, "profile_dir": null, "selectors": null, "min_interval_s": 20, "keep_running": false, "headless": false},
  "messenger": {"outbox": "~/GeminiConsult", "wait_minutes": 60, "poll_s": 3}
}
```
`auto` tries the backends in `auto_order`, skipping any that raises `BackendUnavailable`. `messenger` is never in `auto` unless the user puts it there (it blocks on a human).

API keys are named profiles (`api.keys`). Lookup per profile: env var `env`; macOS Keychain (`security find-generic-password -s <keychain_service> -w`); file `$GCONSULT_HOME/api_key_<profile>`. The profile used is, in order: `ask --key NAME`; `api.model_keys[model]` (exact model name or, failing that, the longest key that is a prefix of the model); `api.default_key`. The JSON line records it as `"key"`. The CLI never retries with another key: if the free key is refused with an error that mentions the free tier, `limit: 0` or billing (HTTP 400/403/429), the backend raises `BackendError` with the hint "this model needs the paid key: --key paid or add it to api.model_keys" (and skips the 429 retry, which cannot help). `paid_confirm: true` makes the `paid` profile ask for a typed "yes" on an interactive terminal and refuse when there is none. `status` is available when the default profile has a key.

Under the scripted evals (`GCONSULT_EVAL=1`, set by `evals/run.py`) the web backend raises instead of launching a visible Chrome, adds `--use-mock-keychain --password-store=basic` to every launch, and the API key lookup skips the Keychain (a missing keychain would raise an OS dialog; O1). Outside the evals none of this applies: the mock keychain would change how the dedicated profile's cookies are encrypted.

## Request and Result (gc_common.py)
```python
@dataclass
class Request:
    prompt: str              # the full text to send: brief + inlined text files (see Packing)
    brief: str               # the brief alone
    text_files: list[Path]   # files inlined into prompt
    attachments: list[Path]  # non-text files (images, PDFs) to upload/attach
    model: str | None        # backend-specific model name or None for the config default
    run_dir: Path            # per-run folder: $GCONSULT_HOME/runs/<run_id>/ (log.txt goes here)
    run_id: str              # YYYYMMDD-HHMMSS-<4 hex>
    timeout_s: int

@dataclass
class Result:
    answer: str              # markdown
    model: str               # what actually answered, as best known
    backend: str
    usage: dict | None = None  # {"provider": "gemini-api", "amount": <tokens>, "unit": "tokens"} when known
    key: str | None = None     # API key profile used (api backend only)

class BackendUnavailable(Exception): ...  # not configured / disabled / not logged in / dependency missing -> exit 2, auto tries next
class BackendError(Exception): ...        # it was tried and failed -> exit 1
```
Each backend module exposes `ask(req: Request, cfg: dict) -> Result` and `status(cfg: dict) -> dict` (`{"available": bool, "reason": str}`, cheap, no network for api). `cfg` is the whole merged config.

## Packing
`--files` paths (globs expanded, directories walked, skipping `.git`, `node_modules`, `__pycache__`, `.venv`). A file is text when it decodes as UTF-8 and has no NUL byte in the first 8 KB. Text files are inlined after the brief as:

````
## File: relative/path.py
```python
<content>
```
````
(fence long enough not to clash with backticks in the content). Others are attachments. Refused unless `--allow-secrets`: names matching `.env*`, `*.pem`, `*.key`, `id_rsa*`, `*credentials*`, `*secret*`. Before sending, stderr lists every file and the total characters.

## CLI
```
gconsult ask (--brief FILE | --prompt TEXT | stdin) [--files P ...] [--backend auto|api|web|messenger]
             [--model M] [--key NAME] [--out FILE] [--output-format text|json] [--timeout MIN] [--allow-secrets] [--to DIR] [--no-wait]
gconsult collect RUN_ID [--out FILE]        # messenger: read the dropped answer
gconsult paste RUN_ID                       # messenger: write the clipboard (pbpaste) as the answer
gconsult status [--check]                   # each backend's status(), JSON; --check: one line, exit 0 if a backend in auto_order is available else 2
gconsult web-enable                         # warning + typed "yes"; sets web.enabled
gconsult web-login                          # opens the dedicated Chrome profile for a one-time Google login
```
Output: the answer goes to `--out` (default `<run_dir>/answer.md`); the **last stdout line** is JSON, herdr direct mode's format: `{"exit": 0, "out": "<answer path>", "log": "<run_dir>/log.txt", "seconds": 12.3, "usage": null|{...}, "backend": "api", "model": "...", "run_id": "...", "key": "free"|null}`; failures add `"error"`. With `--output-format json` that object plus `"result"` (the answer, `""` on failure) is the only stdout. `scripts/install.sh` installs the launcher as `~/.local/bin/gconsult`. Exit codes: 0 answered, 1 backend error, 2 no backend available, 3 messenger waiting (`--no-wait`, or the wait timed out: collect later; the JSON line has `"waiting": "<bundle folder>"`), 124 timeout.

## Messenger
Writes `<outbox or --to>/<run_id>/`: `PROMPT.md` (= `Request.prompt`), `files/` (copies of attachments and text files, relative paths kept), `bundle.zip` (PROMPT.md + files/), `README.txt` (what to do: paste PROMPT.md into any chat model, attach `files/` if it wants them, save the reply as `answer.md` in this folder, or copy it and run `gconsult paste <run_id>`). Also copies PROMPT.md to the clipboard (`pbcopy` when present), and sends a macOS notification (`osascript`, when present). Then waits for `answer.md` or `answer.txt` (non-empty, size unchanged across two polls) up to `wait_minutes`, unless `--no-wait`.
