"""Gemini API backend: one generateContent call over urllib.

ask(req, cfg) sends the prompt (text parts) plus non-text attachments as inline_data and returns a Result;
status(cfg) only checks that an API key can be found. base_url comes from the config so tests can point it
at a local server; GCONSULT_RETRY_WAIT (seconds) overrides the wait before the single 429/503 retry.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from gc_common import (BackendError, BackendTimeout, BackendUnavailable, Request, Result, find_api_key,
                       pick_key_profile)

MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
RETRY_STATUSES = (429, 503)


FREE_TIER_RE = re.compile(r"free.?tier|limit:\s*0|billing", re.I)
PAID_HINT = "this model needs the paid key: --key paid or add it to api.model_keys"


def status(cfg: dict) -> dict:
    default = cfg["api"]["default_key"]
    found = {name: find_api_key(cfg, name) for name in cfg["api"]["keys"]}
    reason = "; ".join(f"{n}: {'key via ' + w if k else 'missing'}" for n, (k, w) in found.items())
    if not found.get(default, (None,))[0]:
        reason = f"default key {default!r}: {found.get(default, (None, 'unknown profile'))[1]}; " + reason
    return {"available": bool(found.get(default, (None,))[0]), "reason": reason}


def _retry_wait(err: urllib.error.HTTPError) -> float:
    if os.environ.get("GCONSULT_RETRY_WAIT"):
        return float(os.environ["GCONSULT_RETRY_WAIT"])
    try:
        return min(30.0, max(0.0, float(err.headers.get("Retry-After", ""))))
    except (TypeError, ValueError):
        return 5.0


def _error_message(err: urllib.error.HTTPError) -> str:
    try:
        body = err.read().decode("utf-8", "replace")
    except OSError:
        return err.reason or ""
    try:
        return json.loads(body)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return body.strip()[:500] or str(err.reason)


def _confirm_paid(api: dict, profile: str, model: str) -> None:
    """With api.paid_confirm, the billed key is used only after a typed yes on an interactive terminal."""
    if profile != "paid" or not api.get("paid_confirm"):
        return
    if not sys.stdin.isatty():
        raise BackendError("the paid key needs confirmation (api.paid_confirm) but there is no terminal; "
                           "set api.paid_confirm to false for headless use")
    print(f"gconsult: model {model} will be billed on the paid key. Type 'yes' to continue: ", end="", file=sys.stderr,
          flush=True)
    if input().strip().lower() != "yes":
        raise BackendError("paid key use declined")


def _build_body(req: Request) -> dict:
    parts: list[dict] = [{"text": req.prompt}]
    total = 0
    for f in req.attachments:
        data = f.read_bytes()
        total += len(data)
        if total > MAX_ATTACHMENT_BYTES:
            raise BackendError(f"attachments exceed {MAX_ATTACHMENT_BYTES // 2**20} MB (inline_data limit)")
        mime = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode("ascii")}})
    return {"contents": [{"role": "user", "parts": parts}]}


def _post(url: str, key: str, body: bytes, timeout: float) -> dict:
    request = urllib.request.Request(url, data=body, method="POST",
                                     headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ask(req: Request, cfg: dict) -> Result:
    api = cfg["api"]
    model = (req.model or api["model"]).removeprefix("models/")
    profile = pick_key_profile(cfg, model)
    key, where = find_api_key(cfg, profile)
    if not key:
        raise BackendUnavailable(f"no Gemini API key: {where}")
    _confirm_paid(api, profile, model)
    url = f"{api['base_url'].rstrip('/')}/models/{urllib.parse.quote(model)}:generateContent"
    body = json.dumps(_build_body(req)).encode("utf-8")
    for attempt in (1, 2):
        try:
            data = _post(url, key, body, req.timeout_s)
            break
        except urllib.error.HTTPError as e:
            msg = _error_message(e)
            free_tier = profile == "free" and e.code in (400, 403, 429) and FREE_TIER_RE.search(msg)
            if e.code in RETRY_STATUSES and attempt == 1 and not free_tier:
                time.sleep(_retry_wait(e))
                continue
            hint = f" (hint: {PAID_HINT})" if free_tier else ""
            raise BackendError(f"Gemini API HTTP {e.code} with key {profile!r}: {msg}{hint}") from e
        except (TimeoutError, socket.timeout) as e:
            raise BackendTimeout(f"Gemini API timed out after {req.timeout_s} s") from e
        except urllib.error.URLError as e:
            if isinstance(e.reason, (TimeoutError, socket.timeout)):
                raise BackendTimeout(f"Gemini API timed out after {req.timeout_s} s") from e
            raise BackendError(f"cannot reach the Gemini API at {url}: {e.reason}") from e
        except ValueError as e:
            raise BackendError(f"Gemini API returned invalid JSON: {e}") from e
    cands = data.get("candidates") or []
    if not cands:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates in the response")
        raise BackendError(f"Gemini API gave no answer: {reason}")
    parts = (cands[0].get("content") or {}).get("parts") or []
    answer = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not answer.strip():
        raise BackendError(f"Gemini API answer is empty (finishReason {cands[0].get('finishReason')})")
    tokens = (data.get("usageMetadata") or {}).get("totalTokenCount")
    usage = {"provider": "gemini-api", "amount": tokens, "unit": "tokens"} if tokens is not None else None
    return Result(answer=answer, model=data.get("modelVersion") or model, backend="api", usage=usage, key=profile)
