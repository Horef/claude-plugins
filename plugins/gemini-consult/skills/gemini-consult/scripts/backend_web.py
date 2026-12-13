"""Web backend of gconsult: drive gemini.google.com in a dedicated, real Chrome profile over the Chrome DevTools Protocol.

Why not selenium/webdriver: Google blocks sign-in in automation-launched browsers. We start the real Chrome binary
ourselves (--remote-debugging-port, --user-data-dir), the user signs in once by hand (`gconsult web-login`), and
every later run opens a new tab in that Chrome, types the prompt, waits for the answer and reads it back
(copy button + clipboard, or the response HTML converted to markdown). Selectors and timings live in
web_selectors.json (a UI change is a config fix); see references/design.md for the contract.

Public functions: status(cfg), enable(cfg_path, cfg), login(cfg), ask(req, cfg), shutdown(cfg) (tests).
Environment: GCONSULT_WEB_HEADLESS=1 launches Chrome headless (tests); GCONSULT_HOME holds the profile.
Under the scripted evals (GCONSULT_EVAL=1, set by evals/run.py) a visible launch is refused with an error and every
launch carries --use-mock-keychain --password-store=basic, so no browser window or keychain dialog can ever appear.
Outside the evals those flags are NOT added: they would change how the dedicated profile's cookies are encrypted.
"""
from __future__ import annotations

import datetime
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdp import CDP, CDPError  # noqa: E402
from gc_common import BackendError, BackendUnavailable, Request, Result, eval_mode, home, log as _run_log  # noqa: E402

try:
    from gc_common import BackendTimeout
except ImportError:  # older gc_common
    BackendTimeout = BackendError

SELECTORS_FILE = Path(__file__).resolve().parent / "web_selectors.json"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
MARKER = ".gconsult-logged-in"
WEB_DEFAULTS = {"enabled": False, "url": "https://gemini.google.com/app", "port": 9333, "chrome": None,
                "profile_dir": None, "selectors": None, "min_interval_s": 20, "headless": False}
_LAUNCHED: list[subprocess.Popen] = []


class WebTimeout(BackendTimeout, TimeoutError):
    """Out of time (the CLI maps TimeoutError / BackendTimeout to exit 124)."""


# -- config ----------------------------------------------------------------------------------------------------

def _web_cfg(cfg: dict) -> dict:
    return {**WEB_DEFAULTS, **((cfg or {}).get("web") or {})}


def _headless(w: dict) -> bool:
    return bool(w.get("headless")) or os.environ.get("GCONSULT_WEB_HEADLESS", "") not in ("", "0")


def _profile(w: dict) -> Path:
    return Path(w["profile_dir"]).expanduser() if w.get("profile_dir") else home() / "chrome-profile"


def _eval_flags(w: dict) -> list[str]:
    """Extra Chrome flags for a launch. Outside the evals none. Under them: refuse a visible launch (loudly), and
    keep Chrome away from the OS keychain (a missing keychain would raise a dialog on the owner's screen; O1)."""
    if not eval_mode():
        return []
    if not _headless(w):
        raise BackendError("refusing to launch a visible Chrome under the evals (GCONSULT_EVAL is set): set "
                           "web.headless or use a stub browser")
    return ["--use-mock-keychain", "--password-store=basic"]


def find_chrome(w: dict) -> str | None:
    if w.get("chrome"):
        p = os.path.expanduser(str(w["chrome"]))
        return p if os.access(p, os.X_OK) else None
    if os.access(MAC_CHROME, os.X_OK):
        return MAC_CHROME
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    return None


def load_selectors(w: dict) -> dict:
    """web_selectors.json, with single keys overridden by the file named in web.selectors (if any)."""
    base = json.loads(SELECTORS_FILE.read_text(encoding="utf-8"))
    if w.get("selectors"):
        p = Path(os.path.expanduser(str(w["selectors"])))
        try:
            over = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise BackendError(f"cannot read selectors override {p}: {e}") from e
        for k, v in over.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                base[k].update(v)
            else:
                base[k] = v
    return base


def _timings(sel: dict, w: dict) -> dict:
    t = dict(sel.get("timings") or {})
    for k in list(t):
        if w.get(k) is not None:  # web.stable_s, web.poll_ms ... override the file
            t[k] = w[k]
    return t


# -- status / enable / login -------------------------------------------------------------------------------------

def status(cfg: dict) -> dict:
    w = _web_cfg(cfg)
    if not w["enabled"]:
        return {"available": False, "reason": "web backend is disabled: run gconsult web-enable"}
    chrome = find_chrome(w)
    if not chrome:
        return {"available": False, "reason": "Google Chrome not found (set web.chrome in config.json)"}
    if not (_profile(w) / MARKER).exists():
        return {"available": False, "reason": "not logged in: run gconsult web-login"}
    return {"available": True, "reason": f"chrome at {chrome}, profile {_profile(w)}"}


WARNING = """\
WARNING: automating the Gemini web app (gemini.google.com) may break Google's terms of service.
  - The risk falls on the Google account that is logged in: it could be rate-limited, flagged or suspended.
  - Use a dedicated Google account/profile for this (gconsult uses its own Chrome profile), never your main one.
  - Prefer the api or messenger backend for anything important.
"""


def enable(cfg_path, cfg: dict) -> int:
    """Print the warning, require a typed "yes" on stdin, then set web.enabled. Returns the exit code (0 enabled)."""
    from gc_common import save_config
    print(WARNING)
    print('Type "yes" to enable the web backend: ', end="", flush=True)
    if sys.stdin.readline().strip().lower() != "yes":
        print("Not enabled.")
        return 1
    save_config({"web": {"enabled": True}})
    print("Web backend enabled. Next: gconsult web-login")
    return 0


def login(cfg: dict) -> None:
    """One-time manual sign-in in the dedicated profile, then a check over CDP that the prompt box shows.

    Chrome is started WITHOUT the debugging port for the sign-in itself (Google's sign-in is wary of automated
    browsers), closed by gconsult when the person presses Enter, then started again with the port for the check."""
    w = _web_cfg(cfg)
    chrome = find_chrome(w)
    if not chrome:
        raise BackendUnavailable("Google Chrome not found (set web.chrome in config.json)")
    sel = load_selectors(w)
    profile = _profile(w)
    flags = _eval_flags(w)
    profile.mkdir(parents=True, exist_ok=True)
    if _port_up(w["port"]):
        _close_browser(w["port"])
    args = [chrome, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", *flags]
    if _headless(w):
        args += ["--headless=new", "--disable-gpu"]
    plain = subprocess.Popen([*args, w["url"]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    print(f"Chrome opened with the dedicated profile {profile}.")
    print("Sign in to the Google account you want gconsult to use (a dedicated account is recommended),")
    print("make sure the Gemini chat box is visible, then press Enter here (gconsult closes that window).", flush=True)
    sys.stdin.readline()
    if plain.poll() is None:
        plain.terminate()
        try:
            plain.wait(15)
        except subprocess.TimeoutExpired:
            plain.kill()
            plain.wait(5)
    time.sleep(1.0)  # let Chrome release the profile lock
    deadline = time.monotonic() + 120
    _launch(chrome, w, profile, "about:blank", deadline)
    cdp = CDP(_browser_ws(w["port"]))
    try:
        target_id, sid = cdp.create_tab(w["url"])
        pg = Page(cdp, target_id, sid, sel, time.monotonic() + 60)
        pg.send("Page.enable")
        st = pg.state()
        t_end = time.monotonic() + float(_timings(sel, w)["prompt_wait_s"])
        while not st["prompt"] and not st["signin"] and time.monotonic() < t_end:
            time.sleep(0.5)
            st = pg.state()
        if st["signin"] or "accounts.google.com" in st["host"]:
            raise BackendError("the page still shows a sign-in prompt: sign in, then run web-login again")
        if not st["prompt"]:
            raise BackendError("the Gemini prompt box was not found on the page (not signed in, or the "
                               "selectors in web_selectors.json need updating)")
    finally:
        cdp.close()
        if not w.get("keep_running"):
            _close_browser(w["port"])
    (profile / MARKER).write_text(json.dumps({"time": datetime.datetime.now().isoformat(timespec="seconds")}))
    print("Login recorded.")


# -- Chrome process ----------------------------------------------------------------------------------------------

def _origin(url: str) -> str:
    u = urllib.parse.urlparse(url)
    return f"{u.scheme}://{u.netloc}"


def _http_json(port: int, path: str, timeout: float = 2.0):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
        return json.loads(r.read())


def _port_up(port: int) -> bool:
    try:
        return "webSocketDebuggerUrl" in _http_json(port, "/json/version", timeout=1.0)
    except (OSError, ValueError):
        return False


def _browser_ws(port: int) -> str:
    return _http_json(port, "/json/version")["webSocketDebuggerUrl"]


def _launch(chrome: str, w: dict, profile: Path, url: str, deadline: float) -> None:
    args = [chrome, f"--remote-debugging-port={w['port']}", f"--user-data-dir={profile}", "--no-first-run",
            "--no-default-browser-check", *_eval_flags(w)]
    if _headless(w):
        args += ["--headless=new", "--disable-gpu", "--window-size=1280,900"]
    args.append(url)
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    _LAUNCHED.append(proc)
    t_end = min(deadline, time.monotonic() + 60)
    while time.monotonic() < t_end:
        if _port_up(w["port"]):
            return
        if proc.poll() is not None and not _port_up(w["port"]):
            raise BackendError("Chrome exited at start-up without opening the debugging port; if a Chrome window "
                               f"is already using the profile {profile}, close it and retry")
        time.sleep(0.25)
    if time.monotonic() >= deadline:
        raise WebTimeout("timed out starting Chrome")
    raise BackendError(f"Chrome did not open the debugging port {w['port']} within 60 s")


def _close_browser(port: int) -> None:
    """Browser.close on the Chrome behind the port, then wait (up to 10 s) for the port to go away."""
    try:
        c = CDP(_browser_ws(port))
        try:
            c.send("Browser.close", timeout=5)
        except (CDPError, TimeoutError, OSError):
            pass
        c.close()
    except (CDPError, OSError, ValueError, KeyError):
        return
    t_end = time.monotonic() + 10
    while _port_up(port) and time.monotonic() < t_end:
        time.sleep(0.2)


def shutdown(cfg: dict) -> None:
    """Close the Chrome behind web.port (tests; ordinary runs leave Chrome running)."""
    w = _web_cfg(cfg)
    if _port_up(w["port"]):
        try:
            c = CDP(_browser_ws(w["port"]))
            try:
                c.send("Browser.close", timeout=5)
            except (CDPError, TimeoutError, OSError):
                pass
            c.close()
        except (CDPError, OSError):
            pass
    for p in _LAUNCHED:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
    _LAUNCHED.clear()


# -- page driver ---------------------------------------------------------------------------------------------------

PRELUDE = r"""
const S = __SEL__;
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
const q = (root, key) => { for (const s of (S.selectors[key] || [])) { let l = []; try { l = [...root.querySelectorAll(s)]; } catch (e) {} if (l.length) return l; } return []; };
const all = key => q(document, key);
const shown = key => all(key).filter(vis);
const lastResp = () => { const r = all('response'); return r[r.length - 1] || null; };
const respEl = r => r ? (q(r, 'response_text')[0] || r) : null;
const respText = r => { const t = respEl(r); return t ? (t.innerText || t.textContent || '') : ''; };
const signedOut = () => shown('signin').length > 0 || [...document.querySelectorAll('a,button')].some(e => vis(e) && !e.closest('model-response,message-content,.markdown') && (S.signin_text || []).includes((e.innerText || '').trim()));
"""

H2M = r"""
function h2m(root) {
  const SKIP = new Set(['BUTTON','STYLE','SCRIPT','SVG','MAT-ICON','NOSCRIPT','TOOLBAR','SOURCES-CAROUSEL','SOURCE-FOOTNOTE']);
  const BLOCK = new Set(['P','DIV','H1','H2','H3','H4','H5','H6','UL','OL','LI','PRE','TABLE','BLOCKQUOTE','HR','SECTION','ARTICLE','CODE-BLOCK','MESSAGE-CONTENT','THEAD','TBODY','TR']);
  const skip = n => SKIP.has(n.tagName) || n.hasAttribute('hidden') || /code-block-decoration|sr-only|cdk-visually-hidden/.test(n.getAttribute('class') || '');
  const isBlock = n => BLOCK.has(n.tagName);
  function inline(n) { let o = ''; for (const c of n.childNodes) o += inl(c); return o; }
  function inl(n) {
    if (n.nodeType === 3) return n.nodeValue.replace(/\s+/g, ' ');
    if (n.nodeType !== 1 || skip(n)) return '';
    const t = n.tagName;
    if (t === 'BR') return '\n';
    if (t === 'STRONG' || t === 'B') { const s = inline(n).trim(); return s ? '**' + s + '**' : ''; }
    if (t === 'EM' || t === 'I') { const s = inline(n).trim(); return s ? '*' + s + '*' : ''; }
    if (t === 'CODE') { const c = n.textContent; const f = c.includes('`') ? '``' : '`'; return f + c + f; }
    if (t === 'A') { const s = inline(n).trim(); const h = n.getAttribute('href'); return h ? '[' + s + '](' + h + ')' : s; }
    if (t === 'IMG') return '![' + (n.getAttribute('alt') || '') + '](' + (n.getAttribute('src') || '') + ')';
    return inline(n);
  }
  function container(el) {
    const parts = []; let buf = '';
    const flush = () => { const s = buf.replace(/[ \t]+\n/g, '\n').trim(); if (s) parts.push(s); buf = ''; };
    for (const c of el.childNodes) {
      if (c.nodeType === 3 || (c.nodeType === 1 && !isBlock(c))) { buf += inl(c); continue; }
      if (c.nodeType !== 1 || skip(c)) continue;
      flush(); parts.push(...blk(c));
    }
    flush(); return parts;
  }
  function fence(pre, outer) {
    const code = pre.querySelector('code') || pre;
    let lang = ((code.getAttribute('class') || '').match(/language-([\w+#-]+)/) || [])[1] || '';
    if (!lang && outer) { const d = outer.querySelector('.code-block-decoration span'); if (d) { const t = d.textContent.trim().toLowerCase(); if (/^[\w+#-]+$/.test(t)) lang = t; } }
    const text = code.textContent.replace(/\n+$/, '');
    let f = '```'; while (text.includes(f)) f += '`';
    return f + lang + '\n' + text + '\n' + f;
  }
  function list(el, indent) {
    const ordered = el.tagName === 'OL'; const lines = []; let i = 0;
    for (const li of el.children) {
      if (li.tagName !== 'LI') continue;
      const mark = ordered ? (++i) + '. ' : '- ';
      let text = ''; const nested = [];
      for (const c of li.childNodes) {
        if (c.nodeType === 1 && (c.tagName === 'UL' || c.tagName === 'OL')) nested.push(list(c, indent + ' '.repeat(mark.length)));
        else if (c.nodeType === 1 && c.tagName === 'PRE') nested.push(fence(c).split('\n').map(l => indent + ' '.repeat(mark.length) + l).join('\n'));
        else if (c.nodeType === 1 && isBlock(c) && !skip(c)) text += inline(c) + ' ';
        else text += inl(c);
      }
      lines.push(indent + mark + text.replace(/\s+/g, ' ').trim());
      for (const n of nested) lines.push(n);
    }
    return lines.join('\n');
  }
  function table(el) {
    const rows = [...el.querySelectorAll('tr')].map(tr => [...tr.children].filter(c => c.tagName === 'TH' || c.tagName === 'TD').map(c => inline(c).replace(/\s+/g, ' ').trim().replace(/\|/g, '\\|')));
    if (!rows.length) return '';
    const n = Math.max(...rows.map(r => r.length)); const pad = r => { while (r.length < n) r.push(''); return '| ' + r.join(' | ') + ' |'; };
    const out = [pad(rows[0]), '| ' + Array(n).fill('---').join(' | ') + ' |'];
    for (const r of rows.slice(1)) out.push(pad(r));
    return out.join('\n');
  }
  function blk(el) {
    const t = el.tagName;
    if (/^H[1-6]$/.test(t)) return ['#'.repeat(+t[1]) + ' ' + inline(el).replace(/\s+/g, ' ').trim()];
    if (t === 'P') { const s = inline(el).trim(); return s ? [s] : []; }
    if (t === 'UL' || t === 'OL') return [list(el, '')];
    if (t === 'PRE') return [fence(el)];
    if (t === 'CODE-BLOCK') { const pre = el.querySelector('pre'); return pre ? [fence(pre, el)] : container(el); }
    if (t === 'TABLE') return [table(el)];
    if (t === 'BLOCKQUOTE') return [container(el).join('\n\n').split('\n').map(l => '> ' + l).join('\n')];
    if (t === 'HR') return ['---'];
    return container(el);
  }
  return container(root).join('\n\n').replace(/\n{3,}/g, '\n\n').trim();
}
"""

STATE_JS = r"""
const r = lastResp();
const p = shown('prompt')[0];
return {url: location.href, host: location.hostname, ready: document.readyState,
  prompt: !!p, plen: p ? (p.innerText || '').trim().length : 0, signin: signedOut(),
  stop: shown('stop').length > 0, count: all('response').length, text: respText(r),
  alerts: shown('quota').map(e => (e.innerText || '').trim()).filter(Boolean)};
"""

SEND_GETTER = "shown('send').filter(e => !e.disabled && e.getAttribute('aria-disabled') !== 'true')"
COPY_GETTER = ("(() => { const r = lastResp(); let l = r ? q(r, 'copy') : []; "
               "if (!l.length) l = all('copy'); return l.filter(vis); })()")


class Page:
    """One attached tab: JS evaluation with the selector prelude, real clicks, typing."""

    def __init__(self, cdp: CDP, target_id: str, session_id: str, sel: dict, deadline: float):
        self.cdp, self.target_id, self.sid, self.sel, self.deadline = cdp, target_id, session_id, sel, deadline
        self.prelude = PRELUDE.replace("__SEL__", json.dumps(sel))

    def send(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise WebTimeout("timed out")
        return self.cdp.send(method, params, self.sid, timeout=min(timeout, left))

    def js(self, body: str, extra: str = "", by_value: bool = True):
        expr = "(async () => {" + self.prelude + extra + "\n" + body + "\n})()"
        res = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": by_value, "awaitPromise": True})
        if "exceptionDetails" in res:
            d = res["exceptionDetails"]
            raise BackendError("page script failed: " + str((d.get("exception") or {}).get("description") or d.get("text")))
        return res["result"] if not by_value else res["result"].get("value")

    def state(self) -> dict:
        return self.js(STATE_JS)

    def click(self, getter: str, pick: str = "first") -> bool:
        idx = "0" if pick == "first" else "l.length - 1"
        c = self.js(f"const l = {getter}; const e = l.length ? l[{idx}] : null; if (!e) return null; "
                    "e.scrollIntoView({block: 'center', inline: 'center'}); const b = e.getBoundingClientRect(); "
                    "return {x: b.left + b.width / 2, y: b.top + b.height / 2, w: b.width, h: b.height};")
        if not c:
            return False
        if c["w"] > 0 and c["h"] > 0:
            self.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": c["x"], "y": c["y"]})
            for t in ("mousePressed", "mouseReleased"):
                self.send("Input.dispatchMouseEvent", {"type": t, "x": c["x"], "y": c["y"], "button": "left",
                                                       "buttons": 1 if t == "mousePressed" else 0, "clickCount": 1})
        else:
            self.js(f"const l = {getter}; l[{idx}].click(); return true;")
        return True

    def key(self, key: str, code: str, vk: int, text: str = "") -> None:
        for t in ("keyDown", "keyUp"):
            p = {"type": t, "key": key, "code": code, "windowsVirtualKeyCode": vk}
            if text and t == "keyDown":
                p["text"] = text
            self.send("Input.dispatchKeyEvent", p)

    def sleep(self, s: float) -> None:
        time.sleep(max(0.0, min(s, self.deadline - time.monotonic())))


# -- ask ---------------------------------------------------------------------------------------------------------

class _Lock:
    """Cross-process lock (flock) so two runs never type into Chrome at once; waits for it within the deadline."""

    def __init__(self, path: Path, deadline: float):
        self.path, self.deadline = path, deadline

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() >= self.deadline:
                    os.close(self.fd)
                    raise WebTimeout("timed out waiting for another gconsult web run to finish")
                time.sleep(0.5)

    def __exit__(self, *a):
        fcntl.flock(self.fd, fcntl.LOCK_UN)
        os.close(self.fd)


def _wait_interval(stamp: Path, min_s: float, deadline: float, say) -> None:
    try:
        last = float(stamp.read_text().strip())
    except (OSError, ValueError):
        return
    wait = last + float(min_s) - time.time()
    if wait <= 0:
        return
    if time.monotonic() + wait > deadline:
        raise WebTimeout(f"timed out waiting for web.min_interval_s ({min_s}s between runs)")
    say(f"waiting {wait:.0f}s (web.min_interval_s)")
    time.sleep(wait)


def ask(req: Request, cfg: dict) -> Result:
    w = _web_cfg(cfg)
    st = status(cfg)
    if not st["available"]:
        raise BackendUnavailable(st["reason"])
    deadline = time.monotonic() + req.timeout_s
    started = time.monotonic()

    def say(msg: str) -> None:
        print(f"[web] {msg}", file=sys.stderr, flush=True)
        _run_log(req.run_dir, f"[web] {msg}")

    h = home()
    try:
        with _Lock(h / "web.lock", deadline):
            stamp = h / "web-last-run"
            _wait_interval(stamp, w["min_interval_s"], deadline, say)
            try:
                return _ask_locked(req, w, deadline, say)
            finally:
                try:
                    stamp.write_text(str(time.time()))
                except OSError:
                    pass
    except WebTimeout:
        raise
    except TimeoutError as e:
        raise WebTimeout(f"timed out after {time.monotonic() - started:.0f}s: {e}") from e
    except (CDPError, OSError) as e:
        raise BackendError(f"Chrome DevTools connection failed: {e}") from e


def _ask_locked(req: Request, w: dict, deadline: float, say) -> Result:
    sel = load_selectors(w)
    tm = _timings(sel, w)
    stable_s, poll = float(tm["stable_s"]), float(tm["poll_ms"]) / 1000.0
    chrome = find_chrome(w)
    profile = _profile(w)
    launched = False
    if _port_up(w["port"]):
        say(f"reusing Chrome on port {w['port']}")
    else:
        launched = True
        say(f"starting Chrome ({'headless, ' if _headless(w) else ''}profile {profile})")
        profile.mkdir(parents=True, exist_ok=True)
        _launch(chrome, w, profile, "about:blank", deadline)
    cdp = CDP(_browser_ws(w["port"]))
    target_id = None
    try:
        origin = _origin(w["url"])
        try:
            cdp.send("Browser.grantPermissions", {"origin": origin,
                                                  "permissions": ["clipboardReadWrite", "clipboardSanitizedWrite"]})
        except CDPError as e:
            say(f"could not grant clipboard permissions ({e}); will use the HTML fallback")
        target_id, sid = cdp.create_tab(w["url"])
        page = Page(cdp, target_id, sid, sel, deadline)
        page.send("Page.enable")
        try:
            page.send("Emulation.setFocusEmulationEnabled", {"enabled": True})
            page.send("Page.bringToFront")
        except CDPError:
            pass
        say(f"opened a new chat tab at {w['url']}")
        _wait_prompt(page, tm, say, quota_re=_quota_re(sel))
        if req.model:
            picked = _pick_model(page, req.model, say)
        else:
            picked = None
        _type_prompt(page, req.prompt)
        say(f"prompt entered ({len(req.prompt)} chars)")
        if req.attachments:
            _upload(page, [Path(p) for p in req.attachments], tm, say)
        n0 = page.state()["count"]
        _send(page, tm, n0, say)
        say("sent; waiting for the answer")
        _wait_done(page, tm, n0, stable_s, poll, _quota_re(sel), say)
        answer = _extract(page, origin, say)
        if not answer.strip():
            raise BackendError("the response was empty (selectors may need updating in web_selectors.json)")
        say(f"answer received ({len(answer)} chars)")
        return Result(answer=answer.strip() + "\n", model=picked or "gemini-web", backend="web")
    finally:
        if target_id:
            cdp.close_target(target_id)
        cdp.close()
        if launched and not w.get("keep_running"):  # an open debugging port lets any local process drive the session
            say("closing Chrome (web.keep_running is off)")
            _close_browser(w["port"])


def _quota_re(sel: dict):
    pats = sel.get("quota_patterns") or []
    return re.compile("|".join(f"(?:{p})" for p in pats), re.I) if pats else None


def _check_login(st: dict) -> None:
    if "accounts.google.com" in st["host"] or st["signin"]:
        raise BackendUnavailable("not logged in: run gconsult web-login")


def _wait_prompt(page: Page, tm: dict, say, quota_re) -> None:
    t_end = min(page.deadline, time.monotonic() + float(tm["page_load_s"]) + float(tm["prompt_wait_s"]))
    st = {}
    while time.monotonic() < t_end:
        st = page.state()
        _check_login(st)
        if st["prompt"]:
            _check_quota(st, quota_re, final=False)
            return
        page.sleep(0.3)
    if time.monotonic() >= page.deadline:
        raise WebTimeout("timed out waiting for the Gemini page")
    raise BackendError(f"the prompt box was not found at {st.get('url')} (is the page the Gemini chat? "
                       "selectors may need updating in web_selectors.json)")


def _check_quota(st: dict, quota_re, final: bool) -> None:
    if not quota_re:
        return
    for a in st["alerts"]:
        if quota_re.search(a):
            raise BackendError(f"Gemini web limit reached: {a[:300]}")
    if final and len(st["text"]) < 800 and quota_re.search(st["text"]):
        raise BackendError(f"Gemini web limit reached: {st['text'].strip()[:300]}")


def _pick_model(page: Page, want: str, say) -> str | None:
    if not page.sel["selectors"].get("model_picker") or not page.sel["selectors"].get("model_item"):
        say("model selectors absent; skipping model choice")
        return None
    w = json.dumps(want.lower())
    getter = f"shown('model_item').filter(e => (e.innerText || '').toLowerCase().includes({w}))"
    if not page.click("shown('model_picker')"):
        say("model picker not found on the page; skipping model choice")
        return None
    t_end = time.monotonic() + 3
    while time.monotonic() < t_end:
        label = page.js(f"const l = {getter}; return l.length ? (l[0].innerText || '').trim() : null;")
        if label:
            page.click(getter)
            page.sleep(0.4)
            say(f"model chosen: {label.splitlines()[0]}")
            return label.splitlines()[0]
        page.sleep(0.2)
    names = page.js("return shown('model_item').map(e => (e.innerText || '').trim().split('\\n')[0]);")
    say(f"model {want!r} not in the picker (found: {names}); using the page default")
    page.key("Escape", "Escape", 27)
    return None


def _type_prompt(page: Page, text: str) -> None:
    ok = page.js("const e = shown('prompt')[0]; if (!e) return false; e.focus(); "
                 "const s = getSelection(); s.selectAllChildren(e); return true;")
    if not ok:
        raise BackendError("prompt box disappeared before typing")
    for i in range(0, len(text), 50_000):
        page.send("Input.insertText", {"text": text[i:i + 50_000]}, timeout=60)
    n = page.state()["plen"]
    if n == 0 and text.strip():
        raise BackendError("typing into the prompt box had no effect (selector for the prompt may be wrong)")


def _upload(page: Page, files: list[Path], tm: dict, say) -> None:
    paths = [str(p.resolve()) for p in files]
    for p in paths:
        if not os.path.exists(p):
            raise BackendError(f"attachment not found: {p}")
    obj = page.js("return all('file_input')[0] || null;", by_value=False)
    if obj.get("objectId"):
        page.send("DOM.setFileInputFiles", {"files": paths, "objectId": obj["objectId"]})
    else:
        sels = page.sel["selectors"]
        if not (sels.get("upload_button") and sels.get("upload_item")):
            raise BackendError("file input not found on the page and no upload button selectors configured")
        page.send("Page.setInterceptFileChooserDialog", {"enabled": True})
        try:
            if not page.click("shown('upload_button')"):
                raise BackendError("file input not found and no upload button on the page "
                                   "(selectors 'file_input'/'upload_button' need updating)")
            page.sleep(0.5)
            page.click("shown('upload_item')")
            ev = page.cdp.wait_event("Page.fileChooserOpened", page.sid, timeout=5)
            if not ev:
                raise BackendError("file input not found and the upload menu opened no file chooser "
                                   "(selectors 'file_input'/'upload_item' need updating)")
            page.send("DOM.setFileInputFiles", {"files": paths, "backendNodeId": ev["backendNodeId"]})
        finally:
            try:
                page.send("Page.setInterceptFileChooserDialog", {"enabled": False})
            except (CDPError, TimeoutError):
                pass
    say(f"attached {len(paths)} file(s)")
    page.sleep(float(tm["upload_settle_s"]))


def _send(page: Page, tm: dict, n0: int, say) -> None:
    t_end = min(page.deadline, time.monotonic() + float(tm["send_wait_s"]))
    clicked = False
    while time.monotonic() < t_end:
        if page.click(SEND_GETTER):
            clicked = True
            break
        page.sleep(0.3)
    if not clicked:
        say("no enabled send button found; pressing Enter")
        page.js("const e = shown('prompt')[0]; if (e) e.focus(); return true;")
        page.key("Enter", "Enter", 13, "\r")
    # confirm the message left the prompt box; retry once with Enter
    for attempt in (1, 2):
        t_end = min(page.deadline, time.monotonic() + 6)
        while time.monotonic() < t_end:
            st = page.state()
            if st["count"] > n0 or st["stop"] or st["plen"] == 0:
                return
            page.sleep(0.25)
        if attempt == 1:
            say("prompt still in the box after sending; pressing Enter")
            page.js("const e = shown('prompt')[0]; if (e) e.focus(); return true;")
            page.key("Enter", "Enter", 13, "\r")
    raise BackendError("the prompt was not sent (send button / prompt selectors may need updating)")


def _wait_done(page: Page, tm: dict, n0: int, stable_s: float, poll: float, quota_re, say) -> None:
    last_text, last_change = None, time.monotonic()
    while True:
        if time.monotonic() >= page.deadline:
            raise WebTimeout("timed out waiting for the answer")
        st = page.state()
        _check_login(st)
        _check_quota(st, quota_re, final=False)
        now = time.monotonic()
        if st["text"] != last_text:
            last_text, last_change = st["text"], now
        done = (st["count"] > n0 and not st["stop"] and st["text"].strip()
                and now - last_change >= stable_s)
        if done:
            _check_quota(st, quota_re, final=True)
            return
        page.sleep(poll)


def _extract(page: Page, origin: str, say) -> str:
    md = _extract_copy(page, say)
    if md:
        return md
    say("copy button path unavailable; converting the response HTML to markdown")
    md = page.js("const r = lastResp(); const t = respEl(r); return t ? h2m(t) : '';", extra=H2M)
    return md or ""


def _extract_copy(page: Page, say) -> str | None:
    """Click the response's copy button and read the clipboard; None when any step is unavailable."""
    sentinel = f"__gconsult_{os.getpid()}_{time.time_ns()}__"
    try:
        page.js(f"await navigator.clipboard.writeText({json.dumps(sentinel)}); return true;")
    except BackendError as e:
        say(f"clipboard not writable ({str(e)[:120]})")
        return None
    if not page.click(COPY_GETTER, pick="last"):
        say("no copy button found in the last response")
        return None
    t_end = min(page.deadline, time.monotonic() + 3)
    while time.monotonic() < t_end:
        try:
            clip = page.js("try { return await navigator.clipboard.readText(); } catch (e) { return null; }")
        except BackendError:
            clip = None
        if clip and clip != sentinel and clip.strip():
            return clip
        page.sleep(0.25)
    say("clipboard did not change after clicking copy")
    return None
