"""Checks for the pages users read: the README points to STATUS, and the user guide (users module) names real paths and modules and is fully indexed."""
from __future__ import annotations

import posixpath
import re
from urllib.parse import unquote

from . import ctx
from .ctx import git_run, mask_markdown, matches, under


LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?[^)]*\)|^[ ]{0,3}\[[^\]]+\]:\s*<?(\S+?)>?\s*$", re.M)
SPAN = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
PY_MODULE = re.compile(r"\bpython(?:3(?:\.\d+)?)?(?:\.exe)?\s+(?:-[A-Za-z]\s+)*-m\s+([A-Za-z_][\w.]*)")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def link_targets(path: str) -> set[str]:
    """Repo-relative targets of the Markdown links (inline and reference style) in a page; code and comments are not links."""
    text = mask_markdown((ctx.ROOT / path).read_text(encoding="utf-8", errors="replace"), fences=True, inline=True, comments=True)
    out = set()
    for m in LINK.finditer(text):
        target = unquote((m.group(1) or m.group(2)).split("#")[0].split("?")[0])
        if target and not SCHEME.match(target):
            out.add(posixpath.normpath(posixpath.join(posixpath.dirname(path), target)))
    return out


def readme_status_warnings(files: list[str]) -> list[str]:
    """The top-level README must link the status file: it never restates project state, it points to STATUS."""
    status = ctx.CFG["status"]
    if not ctx.CFG["readme_status_link"] or "README.md" not in files or not (ctx.ROOT / status).exists():
        return []
    if posixpath.normpath(status) in link_targets("README.md"):
        return []
    return [f"README.md: does not link {status}; the README never restates project state (what works, what is ported, what is next), "
            f"it points to {status} (readme_status_link = false turns this check off)"]


def path_candidate(span: str) -> str | None:
    """The repo path a backticked span names, or None when the span is not a path (spaces, placeholders, globs, URLs, flags, absolute paths)."""
    if " " in span or any(c in span for c in "<>*?{$") or SCHEME.match(span) or span.startswith(("-", "/", "~")):
        return None
    span = re.sub(r"(?::\d+(?:-\d+)?|#\S*)$", "", span).rstrip("/")   # a line range or an anchor is not part of the path
    if not span or span in (".", ".."):
        return None
    # A bare file name (`summary.json`) is usually a run output or a file the user makes, not a repo path: only paths with a folder count.
    return span if "/" in span else None


def exists_anywhere(path: str, page: str, known: set[str]) -> bool:
    """True when the path exists from the repo root or the page's folder, or when a tracked file or folder ends with it
    (guides and glossaries write package-relative paths: `train/trainer.py` for `src/pkg/train/trainer.py`)."""
    page_rel = posixpath.normpath(posixpath.join(posixpath.dirname(page), path))
    if (ctx.ROOT / path).exists() or (ctx.ROOT / page_rel).exists():
        return True
    if path in known or any(k.endswith("/" + path) for k in known):
        return True
    first = path.split("/")[0]   # `run/stdout.txt`, `F1/F0`: a first folder the repo does not have is an output or a ratio, not a repo path
    return not any(k == first or k.endswith("/" + first) for k in known if "." not in posixpath.basename(k))


def known_paths(files: list[str]) -> set[str]:
    """Every tracked file and every folder above one, repo-relative."""
    out = set(files)
    for f in files:
        d = posixpath.dirname(f)
        while d and d not in out:
            out.add(d)
            d = posixpath.dirname(d)
    return out


def git_ignored(path: str) -> bool:
    """True when git ignores the path. A path beyond a symlink (a worktree whose `data/models` links to the main checkout's,
    O77) makes `git check-ignore` fail with "beyond a symbolic link", so the link itself is asked about: ignored link,
    ignored folder behind it. (A dir-only pattern such as `data/models/` does not match a link: git lists it as untracked.)"""
    parts = posixpath.normpath(path).split("/")
    for i in range(1, len(parts)):
        link = "/".join(parts[:i])
        if (ctx.ROOT / link).is_symlink():
            path = link
            break
    r = git_run("check-ignore", "-q", path)
    return r is not None and r.returncode == 0


def module_problem(name: str) -> str | None:
    """Why `python -m name` would not find a module of this repo, or None (also for names that are not this repo's: stdlib, third party)."""
    parts = name.rstrip(".").split(".")
    ours = False
    for base in (ctx.ROOT, ctx.ROOT / "src"):
        if not ((base / parts[0]).is_dir() or (base / (parts[0] + ".py")).is_file()):
            continue
        ours = True
        rel = base.joinpath(*parts)
        if rel.with_suffix(".py").is_file() or (rel / "__main__.py").is_file() or (rel / "__init__.py").is_file():
            return None
    return f"`python -m {'.'.join(parts)}`: no {'/'.join(parts)}.py, __main__.py or __init__.py in the repo (or under src/)" if ours else None


def named_pages(index: str, guide: str) -> set[str]:
    """Pages the index names in inline code (`quickstart.md`, `howto/x.md`), relative to the guide folder: a table of names counts as an index."""
    text = mask_markdown((ctx.ROOT / index).read_text(encoding="utf-8", errors="replace"), fences=True, comments=True)
    return {posixpath.normpath(posixpath.join(guide, m.group(2).strip())) for m in SPAN.finditer(text) if m.group(2).strip().endswith(".md")}


def guide_warnings(files: list[str]) -> list[str]:
    """User-doc drift in the guide and the top-level README: missing backticked paths (A), missing `python -m` modules (B), and, for a guide folder,
    pages the guide's README does not link (C). guide_dir names a folder (with a README.md index), one Markdown file (a single manual), or README.md
    itself (the README is the guide). Silent when the default folder docs/guide does not exist; a guide_dir the project set that is missing warns."""
    guide = str(ctx.CFG.get("guide_dir") or "").strip().rstrip("/")
    if not guide:
        return []
    guide_path = ctx.ROOT / guide
    if not guide_path.exists():
        return [] if guide == ctx.DEFAULTS["guide_dir"] else [
            f"guide_dir = {guide!r} does not exist: name the user guide's folder (with a README.md index), one Markdown file, or README.md when the README is the guide; "
            f"until then the guide checks (backticked paths, `python -m` modules, index) are off"]
    single = guide_path.is_file()
    if single and not guide.endswith(".md"):
        return [f"guide_dir = {guide!r} is a file but not Markdown; name a folder or a .md file"]
    pages = [f for f in files if f.endswith(".md") and under(f, guide)]
    index = f"{guide}/README.md"
    out, known = [], known_paths(files)
    for page in dict.fromkeys(pages + (["README.md"] if "README.md" in files else [])):
        raw = (ctx.ROOT / page).read_text(encoding="utf-8", errors="replace")
        text = mask_markdown(raw, comments=True)
        for n, ln in enumerate(mask_markdown(raw, fences=True, comments=True).splitlines(), 1):   # A: inline code only; commands in fences hold placeholders
            for span in dict.fromkeys(m.group(2).strip() for m in SPAN.finditer(ln)):
                path = path_candidate(span)
                if path and not exists_anywhere(path, page, known) and not matches(path, ctx.CFG["guide_path_exempt"]) and not git_ignored(path):
                    out.append(f"{page}:{n}: names `{span}`, which does not exist in the repo (git-ignored outputs and `guide_path_exempt` globs are skipped)")
        for m in PY_MODULE.finditer(text):   # B: fenced blocks and inline code alike
            if problem := module_problem(m.group(1)):
                out.append(f"{page}:{text.count(chr(10), 0, m.start()) + 1}: {problem}")
    if single:
        return out
    if index not in files:
        out.append(f"{guide}: no README.md index; every page under it must be linked from {index}")
    else:
        linked = link_targets(index) | named_pages(index, guide)
        out += [f"{index}: does not link {p}; every page under {guide}/ must be reachable from the index" for p in pages if p != index and p not in linked]
    return out
