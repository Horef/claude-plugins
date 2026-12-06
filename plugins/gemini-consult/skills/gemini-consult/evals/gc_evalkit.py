"""Helpers shared by the *_cases.py modules: run the CLI as a subprocess, a fake Gemini API, config writing."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from run import NotRun

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
CLI = SCRIPTS / "gconsult.py"
TEST_KEY = "test-key-123"
PAID_KEY = "test-key-paid-456"


@dataclass
class Out:
    code: int
    stdout: str
    stderr: str

    @property
    def last(self) -> dict:
        return json.loads(self.stdout.strip().splitlines()[-1])


def write_config(cfg: dict) -> None:
    home = Path(os.environ["GCONSULT_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.json").write_text(json.dumps(cfg), encoding="utf-8")


def api_config(server: "FakeAPI | None" = None, **extra) -> dict:
    """Config that never touches the real keychain, key env var or network."""
    api = {"keys": {"free": {"env": "GCONSULT_TEST_KEY", "keychain_service": "gconsult-test-none-free"},
                    "paid": {"env": "GCONSULT_TEST_KEY_PAID", "keychain_service": "gconsult-test-none-paid"}}}
    if server:
        api["base_url"] = server.base_url
    api.update(extra.pop("api", {}))
    return {"web": {"enabled": False}, "api": api, **extra}


def cli(*args: str, cwd: Path, env: dict | None = None, stdin: str = "", timeout: int = 60) -> Out:
    e = {k: v for k, v in os.environ.items() if "proxy" not in k.lower() and not k.startswith("GCONSULT_TEST_KEY")}
    e.update({"NO_PROXY": "127.0.0.1,localhost", "GCONSULT_NO_NOTIFY": "1", "GCONSULT_RETRY_WAIT": "0.05",
              "GCONSULT_OUTBOX": str(cwd / "default-outbox")})
    for k, v in (env or {}).items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    r = subprocess.run([sys.executable, str(CLI), *args], cwd=cwd, env=e, input=stdin, capture_output=True,
                       text=True, timeout=timeout)
    return Out(r.returncode, r.stdout, r.stderr)


def ok_body(text: str = "the answer", parts: list | None = None, tokens: int = 42) -> dict:
    return {"candidates": [{"content": {"parts": parts or [{"text": text}]}}],
            "usageMetadata": {"totalTokenCount": tokens}, "modelVersion": "fake-model-1"}


class FakeAPI:
    """Local fake generateContent endpoint. `responses`: list of (status, body, headers) used in order; then ok_body()."""

    def __init__(self, responses: list[tuple[int, dict, dict]] | None = None):
        self.requests: list[dict] = []
        self.responses = list(responses or [])
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                outer.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()},
                                       "body": body})
                status, payload, headers = outer.responses.pop(0) if outer.responses else (200, ok_body(), {})
                raw = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *a):
                pass

        try:
            self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        except OSError as e:
            raise NotRun(f"cannot open a local port: {e}") from e
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/v1beta"

    def prompt_parts(self, i: int = 0) -> list[dict]:
        return self.requests[i]["body"]["contents"][0]["parts"]

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
