"""Cases for scripts/install.sh and the launcher it installs (owner, 2026-12-06: a link into the checkout broke when
the checkout switched branches; the launcher runs the newest installed plugin copy instead)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]


def _install(home: Path) -> Path:
    env = {**os.environ, "HOME": str(home), "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin"}
    env.pop("CLAUDE_CONFIG_DIR", None)
    r = subprocess.run(["sh", str(SKILL / "scripts" / "install.sh")], env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    exe = home / ".local" / "bin" / "gconsult"
    assert exe.is_file() and not exe.is_symlink(), "install.sh should copy the launcher, not link"
    return exe


def _which(exe: Path, home: Path, **extra) -> str:
    env = {**os.environ, "HOME": str(home), **extra}
    env.pop("CLAUDE_CONFIG_DIR", None)
    env.pop("GCONSULT_ROOT", None) if "GCONSULT_ROOT" not in extra else None
    r = subprocess.run([sys.executable, str(exe), "--which"], env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _fake_copy(home: Path, account: str, version: str) -> Path:
    scripts = home / account / "plugins" / "cache" / "mkt" / "gemini-consult" / version / "skills" / "gemini-consult" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "gconsult.py").write_text("print('fake')\n")
    return scripts / "gconsult.py"


def case_launcher_falls_back_to_install_folder(tmp: Path):
    home = tmp / "h"
    home.mkdir()
    exe = _install(home)
    assert _which(exe, home) == str(SKILL / "scripts" / "gconsult.py")


def case_launcher_picks_highest_installed_version(tmp: Path):
    home = tmp / "h"
    home.mkdir()
    exe = _install(home)
    _fake_copy(home, ".claude", "0.9.0")
    newest = _fake_copy(home, ".claude-uni", "0.10.1")  # 0.10.1 > 0.9.0 numerically, not as text
    _fake_copy(home, ".claude", "0.2.0")
    assert _which(exe, home) == str(newest)


def case_launcher_root_override(tmp: Path):
    home = tmp / "h"
    home.mkdir()
    exe = _install(home)
    _fake_copy(home, ".claude", "9.0.0")
    assert _which(exe, home, GCONSULT_ROOT=str(SKILL)) == str(SKILL / "scripts" / "gconsult.py")


def case_launcher_runs_the_cli(tmp: Path):
    home = tmp / "h"
    home.mkdir()
    exe = _install(home)
    env = {**os.environ, "HOME": str(home), "GCONSULT_HOME": str(tmp / "gh")}
    env.pop("CLAUDE_CONFIG_DIR", None)
    r = subprocess.run([sys.executable, str(exe), "status"], env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0 and '"messenger"' in r.stdout, (r.returncode, r.stdout, r.stderr)
