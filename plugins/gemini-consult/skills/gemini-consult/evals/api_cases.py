"""Evals for the API backend against a local fake Gemini server (no network, no real key)."""
from __future__ import annotations

import base64
import json
from pathlib import Path

from gc_evalkit import PAID_KEY, TEST_KEY, FakeAPI, api_config, cli, ok_body, write_config

KEY = {"GCONSULT_TEST_KEY": TEST_KEY}
BOTH = {"GCONSULT_TEST_KEY": TEST_KEY, "GCONSULT_TEST_KEY_PAID": PAID_KEY}


def _serve(responses=None, **extra):
    server = FakeAPI(responses)
    write_config(api_config(server, **extra))
    return server


def case_happy_path(tmp: Path):
    s = _serve([(200, ok_body("## Verdict\nship it", tokens=77), {})])
    try:
        r = cli("ask", "--prompt", "Is this fine?", "--backend", "api", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    last = r.last
    assert last["exit"] == 0 and last["backend"] == "api" and last["model"] == "fake-model-1", last
    assert last["usage"] == {"provider": "gemini-api", "amount": 77, "unit": "tokens"}, last
    assert last["run_id"] and Path(last["log"]).is_file() and last["log"].endswith("log.txt")
    assert Path(last["out"]).read_text() == "## Verdict\nship it"
    req = s.requests[0]
    assert req["path"].endswith("/models/gemini-4-hydrogen:generateContent"), req["path"]
    assert req["headers"]["x-goog-api-key"] == TEST_KEY
    assert s.prompt_parts()[0]["text"].startswith("Is this fine?")


def case_out_flag_and_model(tmp: Path):
    s = _serve()
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", "--model", "gemini-x", "--out", str(tmp / "sub" / "a.md"),
                cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    assert (tmp / "sub" / "a.md").read_text() == "the answer"
    assert ":generateContent" in s.requests[0]["path"] and "/models/gemini-x:" in s.requests[0]["path"]


def case_brief_from_stdin(tmp: Path):
    s = _serve()
    try:
        r = cli("ask", "--backend", "api", cwd=tmp, env=KEY, stdin="from stdin")
    finally:
        s.close()
    assert r.code == 0, r.stderr
    assert s.prompt_parts()[0]["text"].startswith("from stdin")


def case_thought_parts_skipped(tmp: Path):
    parts = [{"text": "secret reasoning", "thought": True}, {"text": "Visible "}, {"text": "answer"}]
    s = _serve([(200, ok_body(parts=parts), {})])
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    assert Path(r.last["out"]).read_text() == "Visible answer"


def case_files_inlined_and_attached(tmp: Path):
    (tmp / "notes.py").write_text("print('hi')\n")
    (tmp / "doc.md").write_text("text with ``` fence\n")
    png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    (tmp / "img.png").write_bytes(png)
    s = _serve()
    try:
        r = cli("ask", "--prompt", "review", "--backend", "api", "--files", "notes.py", "doc.md", "img.png",
                cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    parts = s.prompt_parts()
    text = parts[0]["text"]
    assert "## File: notes.py\n```python\nprint('hi')\n```" in text, text
    assert "## File: doc.md\n````markdown\ntext with ``` fence\n````" in text, text
    assert len(parts) == 2, parts
    inline = parts[1]["inline_data"]
    assert inline["mime_type"] == "image/png" and base64.b64decode(inline["data"]) == png
    assert "notes.py" in r.stderr and "img.png" in r.stderr and "characters" in r.stderr


def case_missing_key_exits_2(tmp: Path):
    s = _serve()
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", cwd=tmp)
    finally:
        s.close()
    assert r.code == 2, (r.code, r.stderr)
    assert r.last["exit"] == 2 and "key" in r.last["error"]
    assert not s.requests


def case_http_400_exits_1_with_message(tmp: Path):
    err = {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key."}}
    s = _serve([(400, err, {})])
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 1, r.stderr
    assert "API key not valid" in r.stderr and "API key not valid" in r.last["error"] and r.last["exit"] == 1
    assert len(s.requests) == 1  # 400 is not retried


def case_429_then_success_retries(tmp: Path):
    s = _serve([(429, {"error": {"message": "slow down"}}, {"Retry-After": "0"}), (200, ok_body("second try"), {})])
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    assert len(s.requests) == 2
    assert Path(r.last["out"]).read_text() == "second try"


def case_429_twice_fails(tmp: Path):
    s = _serve([(503, {"error": {"message": "overloaded"}}, {})] * 2)
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 1 and "overloaded" in r.stderr and len(s.requests) == 2, (r.code, r.stderr)


def case_secret_refused_without_flag(tmp: Path):
    (tmp / ".env").write_text("TOKEN=abc\n")
    s = _serve()
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", "--files", ".env", cwd=tmp, env=KEY)
        assert r.code == 1 and ".env" in r.stderr and "--allow-secrets" in r.stderr, (r.code, r.stderr)
        assert not s.requests
        r = cli("ask", "--prompt", "q", "--backend", "api", "--files", ".env", "--allow-secrets", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    assert "TOKEN=abc" in s.prompt_parts()[0]["text"]


def case_secret_found_while_walking_directory(tmp: Path):
    (tmp / "proj").mkdir()
    (tmp / "proj" / "main.py").write_text("x = 1\n")
    (tmp / "proj" / "client_secret.json").write_text("{}")
    (tmp / "proj" / "node_modules").mkdir()
    (tmp / "proj" / "node_modules" / "junk.js").write_text("junk")
    s = _serve()
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", "--files", "proj", cwd=tmp, env=KEY)
        assert r.code == 1 and "client_secret.json" in r.stderr, r.stderr
        r = cli("ask", "--prompt", "q", "--backend", "api", "--files", "proj", "--allow-secrets", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    text = s.prompt_parts()[0]["text"]
    assert "proj/main.py" in text and "junk" not in text


def case_auto_falls_through_to_api(tmp: Path):
    s = _serve()  # config has web.enabled false and the default auto_order web, api
    try:
        r = cli("ask", "--prompt", "q", "--backend", "auto", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    assert r.last["backend"] == "api" and len(s.requests) == 1
    assert "web" in r.stderr  # the skipped backend is reported


def case_auto_with_nothing_available_exits_2(tmp: Path):
    write_config(api_config(None))
    r = cli("ask", "--prompt", "q", "--backend", "auto", cwd=tmp)
    assert r.code == 2 and r.last["exit"] == 2, (r.code, r.stderr)


def case_log_file_written(tmp: Path):
    s = _serve()
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", cwd=tmp, env=KEY)
    finally:
        s.close()
    text = Path(r.last["log"]).read_text()
    assert "backend api" in text and "answered by api" in text


def case_output_format_json(tmp: Path):
    s = _serve([(200, ok_body("json answer", tokens=5), {})])
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", "--output-format", "json", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    obj = json.loads(r.stdout)  # the whole stdout is one JSON object
    assert len(r.stdout.strip().splitlines()) == 1
    assert obj["result"] == "json answer" and obj["exit"] == 0 and obj["backend"] == "api", obj
    assert obj["usage"]["amount"] == 5 and Path(obj["out"]).read_text() == "json answer"


def case_output_format_json_on_failure(tmp: Path):
    s = _serve([(400, {"error": {"message": "bad request body"}}, {})])
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", "--output-format", "json", cwd=tmp, env=KEY)
    finally:
        s.close()
    obj = json.loads(r.stdout)
    assert r.code == 1 and obj["result"] == "" and obj["exit"] == 1 and "bad request body" in obj["error"], obj


def case_status_check(tmp: Path):
    write_config(api_config(None))
    r = cli("status", "--check", cwd=tmp)
    assert r.code == 2 and "no backend available" in r.stdout, (r.code, r.stdout)
    r = cli("status", "--check", cwd=tmp, env=KEY)
    assert r.code == 0 and r.stdout.startswith("available: api"), (r.code, r.stdout)
    assert len(r.stdout.strip().splitlines()) == 1
    st = json.loads(cli("status", cwd=tmp, env=KEY).stdout)
    assert st["api"]["available"] is True and st["web"]["available"] is False and st["messenger"]["available"] is True


def case_install_script_links_cli(tmp: Path):
    import os
    import subprocess

    fake_home = tmp / "fakehome"
    fake_home.mkdir()
    script = Path(__file__).resolve().parents[1] / "scripts" / "install.sh"
    env = {**os.environ, "HOME": str(fake_home), "PATH": "/usr/bin:/bin"}
    r = subprocess.run(["sh", str(script)], env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    link = fake_home / ".local" / "bin" / "gconsult"
    assert link.is_file() and os.access(link, os.X_OK)  # a symlink or a launcher: what matters is that it runs
    assert "not on PATH" in r.stderr
    # callable through the link, imports resolve
    write_config(api_config(None))
    p = subprocess.run([str(link), "status", "--check"], env={**env, "GCONSULT_HOME": os.environ["GCONSULT_HOME"],
                       "GCONSULT_TEST_KEY": TEST_KEY}, capture_output=True, text=True, timeout=30)
    assert p.returncode == 0 and p.stdout.startswith("available: api"), (p.returncode, p.stdout, p.stderr)


def _key_run(s, *args, env=BOTH, tmp):
    r = cli("ask", "--prompt", "q", "--backend", "api", *args, cwd=tmp, env=env)
    return r


def case_key_default_is_free_and_flag_wins(tmp: Path):
    s = _serve()
    try:
        r1 = _key_run(s, tmp=tmp)
        r2 = _key_run(s, "--key", "paid", tmp=tmp)
    finally:
        s.close()
    assert r1.code == 0 and r2.code == 0, (r1.stderr, r2.stderr)
    assert s.requests[0]["headers"]["x-goog-api-key"] == TEST_KEY and r1.last["key"] == "free"
    assert s.requests[1]["headers"]["x-goog-api-key"] == PAID_KEY and r2.last["key"] == "paid"


def case_key_chosen_by_model_keys(tmp: Path):
    s = _serve(api={"model_keys": {"gemini-5": "paid"}})  # exact and prefix matches; default config also maps gemini-4-neon
    try:
        runs = [_key_run(s, "--model", m, tmp=tmp) for m in ("gemini-4-neon", "gemini-5-turbo", "gemini-4-hydrogen")]
        flagged = _key_run(s, "--model", "gemini-4-neon", "--key", "free", tmp=tmp)
    finally:
        s.close()
    assert [r.last["key"] for r in runs] == ["paid", "paid", "free"], [r.last for r in runs]
    assert s.requests[0]["headers"]["x-goog-api-key"] == PAID_KEY
    assert flagged.last["key"] == "free"  # --key beats model_keys


def case_key_missing_for_chosen_profile(tmp: Path):
    s = _serve()
    try:
        r = _key_run(s, "--key", "paid", env=KEY, tmp=tmp)
        bad = _key_run(s, "--key", "nope", env=KEY, tmp=tmp)
    finally:
        s.close()
    assert r.code == 2 and "'paid'" in r.last["error"] and not s.requests, (r.code, r.stderr)
    assert bad.code == 2 and "unknown key profile" in bad.last["error"]


def case_key_file_fallback(tmp: Path):
    home = Path(__import__("os").environ["GCONSULT_HOME"])
    s = _serve()
    home.mkdir(parents=True, exist_ok=True)
    (home / "api_key_free").write_text("file-key\n")
    try:
        r = cli("ask", "--prompt", "q", "--backend", "api", cwd=tmp)
    finally:
        s.close()
    assert r.code == 0, r.stderr
    assert s.requests[0]["headers"]["x-goog-api-key"] == "file-key"


def case_free_tier_error_hints_paid_key(tmp: Path):
    quota = {"error": {"message": "Quota exceeded for metric generate_content_free_tier_requests, limit: 0"}}
    s = _serve([(429, quota, {}), (403, {"error": {"message": "Enable billing to use this model"}}, {})])
    try:
        r = _key_run(s, tmp=tmp)
        r2 = _key_run(s, tmp=tmp)
        paid = _serve_paid_error(tmp)
    finally:
        s.close()
    assert r.code == 1 and "--key paid" in r.stderr and "api.model_keys" in r.last["error"], r.stderr
    assert r2.code == 1 and "--key paid" in r2.stderr
    assert len(s.requests) == 2  # no retry on a permanent free-tier refusal, and no silent switch to the paid key
    assert all(q["headers"]["x-goog-api-key"] == TEST_KEY for q in s.requests)
    assert paid.code == 1 and "--key paid" not in paid.stderr  # the hint is for the free key only


def _serve_paid_error(tmp: Path):
    s = _serve([(400, {"error": {"message": "billing account is closed"}}, {})])
    try:
        return _key_run(s, "--key", "paid", tmp=tmp)
    finally:
        s.close()


def case_default_backend_is_messenger(tmp: Path):
    """Owner, 2026-12-06: the default never touches an account; api and web only when asked for."""
    s = _serve()
    try:
        r = cli("ask", "--prompt", "q", "--no-wait", cwd=tmp, env=KEY)
    finally:
        s.close()
    assert r.code == 3 and not s.requests, (r.code, r.stderr)
    assert "messenger" in r.stderr
