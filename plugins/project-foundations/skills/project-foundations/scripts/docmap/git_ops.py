"""Git-facing commands: update, merge-fix, merge-driver, worklog, rotate, worktrees (list, remove, new), next, why."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path, PurePosixPath

from . import ctx, status_block
from .archive import relink
from .ctx import BEGIN_MARK, MONTHS, git_out, git_run, limit_opt, parse_flags, self_cmd, strip_block, tokens, tracked_files
from .docs import doc_entries, generated
from .ids import corrections
from .lang_py import Graph, analyse, find_defs
from .lifecycle import superseded_ids


# ---------------------------------------------------------------- commands
CONFLICT_RE = re.compile(r"^<{7} [^\n]*\n(.*?)(?:^\|{7}[^\n]*\n.*?)?^={7}\n(.*?)^>{7} [^\n]*\n", re.M | re.S)


def conflicted(files) -> list[str]:
    """Tracked text files that still hold git merge-conflict markers."""
    out = []
    for f in files:
        if not f.endswith((".md", ".py", ".toml", ".txt", ".json", ".yml", ".yaml")):
            continue
        try:
            text = (ctx.ROOT / f).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if "<<<<<<< " in text and CONFLICT_RE.search(text):
            out.append(f)
    return out


def heal_generated_conflicts(files) -> tuple[list[str], list[str]]:
    """After merging branches that each ran `update`: resolve conflicts that lie only inside generated content
    (whole generated files such as docs/MAP.md, or the docmap blocks of other files) by taking one side, so the
    regeneration that follows rewrites them. Conflicts in hand-written text are left for a person.
    Returns (healed, left)."""
    whole = {ctx.CFG["map"], ctx.CFG["facts_out"]}
    if isinstance(ctx.CFG.get("runs"), dict) and ctx.CFG["runs"].get("out"):
        whole.add(ctx.CFG["runs"]["out"])
    healed, left = [], []
    for f in conflicted(files):
        text = (ctx.ROOT / f).read_text(encoding="utf-8")
        ours = CONFLICT_RE.sub(lambda m: m.group(1), text)
        theirs = CONFLICT_RE.sub(lambda m: m.group(2), text)
        if f in whole or (BEGIN_MARK.search(ours) and strip_block(ours) == strip_block(theirs)):
            (ctx.ROOT / f).write_text(ours, encoding="utf-8")
            healed.append(f)
        else:
            left.append(f)
    return healed, left


def _regenerate() -> set[str]:
    written = set()
    for _ in range(3):  # new READMEs feed their parents' tables, so repeat until nothing changes
        files = tracked_files()
        changed = False
        for path, text in generated(files)[0].items():
            p = ctx.ROOT / path
            if not p.exists() or p.read_text(encoding="utf-8") != text:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
                written.add(path)
                changed = True
        if not changed:
            break
    return written


def cmd_update(_args):
    healed, left = heal_generated_conflicts(tracked_files())
    block = status_block.current()
    written = _regenerate()
    for path in sorted(written):
        print(f"updated {path}")
    print(f"{len(written)} file(s) updated")
    if ctx.CFG["status"] in written and ctx.CFG["status"] not in healed:
        status_block.report_dropped(block)
    if healed:
        print("resolved merge conflicts in generated content (now regenerated; `git add` them): " + ", ".join(healed))
    if left:
        print("merge conflicts in hand-written text, left for you to resolve: " + ", ".join(left))


def cmd_merge_fix(_args):
    """Resolve conflicts in generated files by taking one side, regenerating, and staging them; leave other conflicts."""
    healed, left = heal_generated_conflicts(tracked_files())
    written = _regenerate()
    unmerged = set(git_out("diff", "--name-only", "--diff-filter=U").splitlines())
    # a hand-written conflict stays unmerged, even when its docmap block was just regenerated: staging it would let
    # `git commit` succeed with the markers inside (O71)
    to_add = sorted((set(healed) | (written & unmerged)) - set(left))
    if to_add:
        subprocess.run(["git", "add", "--", *to_add], cwd=ctx.ROOT, check=False)
        print("resolved, regenerated and staged: " + ", ".join(to_add))
    else:
        print("no generated-file conflicts to resolve")
    if left:
        print("merge conflicts in hand-written text, left untouched and unstaged (resolve, then `git add`): " + ", ".join(left))


def cmd_merge_driver(args):
    """Install (.gitattributes + per-clone git config) or report the optional git merge driver for generated files."""
    targets = [ctx.CFG["map"], ctx.CFG["facts_out"]]
    if isinstance(ctx.CFG.get("runs"), dict) and ctx.CFG["runs"].get("out"):
        targets.append(ctx.CFG["runs"]["out"])
    attrs_path = ctx.ROOT / ".gitattributes"
    if "--install" not in args:
        drv = git_out("config", "--get", "merge.docmap.driver").strip()
        print(f"merge.docmap.driver: {drv or '(not set; per-clone)'}")
        print(f".gitattributes: {'present' if attrs_path.exists() else 'missing'}; pass --install to configure")
        return
    existing = attrs_path.read_text(encoding="utf-8").splitlines() if attrs_path.exists() else []
    added = []
    for t in targets:
        line = f"{t} merge=docmap"
        if line not in existing:
            existing.append(line)
            added.append(line)
    if added or not attrs_path.exists():
        attrs_path.write_text("\n".join(existing).rstrip() + "\n", encoding="utf-8")
    subprocess.run(["git", "config", "merge.docmap.driver", "true"], cwd=ctx.ROOT, check=True)
    print(f".gitattributes: added {len(added)} line(s); set per-clone git config merge.docmap.driver = true")
    print(f"run `python {self_cmd()} update` after merges to regenerate")


def merged_worktrees() -> list[tuple[str, str, str, float]]:
    """Linked worktrees whose branch is already merged into the main worktree's branch: (path, branch, base, idle days).
    Agents add worktrees for parallel work and forget them once the branch is merged (owner, 2026-11-09; again O28).
    Idle days: since the branch last moved (newest reflog entry, else its tip commit)."""
    try:
        out = subprocess.run(["git", "worktree", "list", "--porcelain"], capture_output=True, text=True, cwd=ctx.ROOT)
    except OSError:
        return []
    if out.returncode != 0:
        return []
    trees = [dict(ln.split(" ", 1) if " " in ln else (ln, "") for ln in block.splitlines())
             for block in out.stdout.strip().split("\n\n") if block.strip()]
    if len(trees) < 2 or not trees[0].get("branch"):
        return []
    base = trees[0]["branch"].removeprefix("refs/heads/")
    found = []
    for t in trees[1:]:
        br = t.get("branch", "").removeprefix("refs/heads/")
        if not br or "locked" in t or "prunable" in t or br == base:
            continue
        if subprocess.run(["git", "merge-base", "--is-ancestor", br, base], capture_output=True, cwd=ctx.ROOT).returncode != 0:
            continue
        # O21: skip freshly created worktrees with no commits on their branch (tip still sits at its fork point).
        reflog = subprocess.run(["git", "reflog", "show", "--format=%gs", br], capture_output=True, text=True, cwd=ctx.ROOT)
        entries = [ln.strip() for ln in reflog.stdout.splitlines() if ln.strip()]
        if len(entries) == 1 and entries[0].startswith("branch: Created from"):
            continue
        if not entries:
            b_sha = subprocess.run(["git", "rev-parse", br], capture_output=True, text=True, cwd=ctx.ROOT).stdout.strip()
            m_sha = subprocess.run(["git", "rev-parse", base], capture_output=True, text=True, cwd=ctx.ROOT).stdout.strip()
            if b_sha and b_sha == m_sha:
                continue
        moved = subprocess.run(["git", "reflog", "show", "-1", "--date=unix", "--format=%gd", f"refs/heads/{br}"],
                               capture_output=True, text=True, cwd=ctx.ROOT).stdout
        m = re.search(r"@\{(\d+)\}", moved)
        when = int(m.group(1)) if m else int(subprocess.run(["git", "log", "-1", "--format=%ct", br], capture_output=True,
                                                            text=True, cwd=ctx.ROOT).stdout.strip() or time.time())
        found.append((t["worktree"], br, base, max(0.0, (time.time() - when) / 86400)))
    return found


def entry_month(heading: str):
    h = heading.lower()
    if m := re.search(r"(\d{4})-(\d{2})-\d{2}", h):
        return int(m.group(1)), int(m.group(2))
    if m := re.search(r"\b\d{1,2}(?:\s*[–-]\s*\d{1,2})?\s+(" + "|".join(MONTHS) + r")\s+(\d{4})", h):
        return int(m.group(2)), MONTHS[m.group(1)]
    return None


def split_worklog(text: str):
    parts = re.split(r"(?m)^(?=## )", text)
    head, entries, month = parts[0], [], None
    for e in parts[1:]:
        month = entry_month(e.splitlines()[0]) or month   # undated sections belong to the entry above
        entries.append((month, e))
    return head, entries


def old_worklog_entries():
    import datetime
    today = datetime.date.today()
    _, entries = split_worklog((ctx.ROOT / ctx.CFG["worklog"]).read_text(encoding="utf-8"))
    return [e for e in entries if e[0] and e[0] < (today.year, today.month)]


def cmd_rotate(args):
    """Move old WORKLOG entries to docs/worklog/YYYY-MM.md: earlier months, or with --keep N all but the newest N.
    --dry-run: say which entries would move where and what that saves, and write nothing."""
    import datetime
    today = datetime.date.today()
    usage = "usage: docmap.py rotate [--keep N] [--dry-run]  (N >= 1: keep the newest N entries, move the rest)"
    pos, opts = parse_flags(args, usage, valued=("--keep",), bools=("--dry-run",))
    keep_arg = opts.get("--keep")
    if pos or keep_arg is not None and (not keep_arg.isdigit() or int(keep_arg) < 1):
        sys.exit(usage)
    n_keep = None if keep_arg is None else int(keep_arg)
    p = ctx.ROOT / ctx.CFG["worklog"]
    before = p.read_text(encoding="utf-8")
    head, entries = split_worklog(before)
    if n_keep is None:
        movable = [bool(mo and mo < (today.year, today.month)) for mo, _ in entries]
    else:  # newest first: everything after the first N entries moves, whatever its month
        movable = [bool(mo and i >= n_keep) for i, (mo, _) in enumerate(entries)]
    keep = [e for (mo, e), mv in zip(entries, movable) if not mv]
    old = defaultdict(list)
    for (mo, e), mv in zip(entries, movable):
        if mv:
            old[mo].append(e)
    pointer = f"Earlier months: `{ctx.CFG['worklog_dir']}/YYYY-MM.md`."
    if pointer not in head:
        head = head.rstrip() + f"\n\n{pointer}\n\n"
    after = (head + "".join(keep)).rstrip() + "\n"
    dry = "--dry-run" in opts
    if not old:
        print("nothing to rotate")
    for (y, mth), es in sorted(old.items()):
        f = ctx.ROOT / ctx.CFG["worklog_dir"] / f"{y}-{mth:02d}.md"
        count = f"{len(es)} entr{'y' if len(es) == 1 else 'ies'}"
        if dry:
            print(f"would move {count} to {f.relative_to(ctx.ROOT)}:")
            print("\n".join(f"  {e.splitlines()[0]}" for e in es))
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        prev = f.read_text(encoding="utf-8").split("\n", 2)[2].strip() if f.exists() else ""
        moved = relink("".join(es), Path(ctx.CFG["worklog"]).parent, Path(ctx.CFG["worklog_dir"])).rstrip()
        f.write_text(f"# Work log, {y}-{mth:02d}\n\n" + moved + ("\n\n" + prev if prev else "") + "\n", encoding="utf-8")
        print(f"moved {count} to {f.relative_to(ctx.ROOT)}")
    if dry:
        now, then = tokens(before), tokens(after if old else before)
        print(f"{ctx.CFG['worklog']}: about {now} tokens now, {then} after (saves {now - then}); dry run, nothing written")
        return
    p.write_text(after, encoding="utf-8")


def worklog_budget() -> int:
    """worklog_max_tokens, or by default min(read_max_tokens, read_total_max_tokens // 2)."""
    v = ctx.CFG.get("worklog_max_tokens")
    return v if v is not None else min(ctx.CFG["read_max_tokens"], ctx.CFG["read_total_max_tokens"] // 2)


def rotation_allowed() -> tuple[bool, str]:
    """(True, '') in the main worktree on the default branch (or outside git); else (False, why). Rotating writes two
    files (WORKLOG.md and a month file), so doing it on parallel branches doubles their merge conflicts."""
    gd, common = git_out("rev-parse", "--absolute-git-dir").strip(), git_out("rev-parse", "--git-common-dir").strip()
    if not gd:
        return True, ""
    cp = Path(common) if Path(common).is_absolute() else ctx.ROOT / common
    if Path(gd).resolve() != cp.resolve():
        return False, "a linked worktree"
    br = git_out("symbolic-ref", "--quiet", "--short", "HEAD").strip()
    if not br:
        return False, "detached HEAD"
    remote = git_out("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD").strip()
    default = {remote.split("/", 1)[1]} if "/" in remote else {"main", "master", git_out("config", "init.defaultBranch").strip()} - {""}
    return (True, "") if br in default else (False, f"branch {br}, not the default branch")


def cmd_worklog(args):
    """Insert a dated entry at the top of WORKLOG.md in the date style its newest entry uses (ISO by default); then, on
    the default branch of the main worktree, rotate earlier months and, above worklog_max_tokens, the oldest entries."""
    import datetime
    status, no_rotate = "--status" in args, "--no-rotate" in args
    args = [a for a in args if a not in ("--status", "--no-rotate")]
    if len(args) != 2:
        sys.exit("usage: docmap.py worklog TITLE BODY_FILE|- [--status] [--no-rotate]  (body from a file, or - for stdin)")
    title, src = args
    body = (sys.stdin.read() if src == "-" else Path(src).read_text(encoding="utf-8")).strip()
    if not body:
        sys.exit("worklog: the entry body is empty; say what changed, the commands and results, and what is next")
    today = datetime.date.today()
    p = ctx.ROOT / ctx.CFG["worklog"]
    head, entries = split_worklog(p.read_text(encoding="utf-8") if p.exists() else "# Work log\n\n")
    first = entries[0][1].splitlines()[0] if entries else ""
    long = bool(re.search(r"\b\d{1,2}\s+(" + "|".join(MONTHS) + r")\s+\d{4}", first.lower()))
    date = f"{today.day} {today.strftime('%B')} {today.year}" if long else today.isoformat()
    sep = m.group(1) if (m := re.search(r"\d{4}(\s+[-–—:]\s+)", first)) else " - "
    entry = f"## {date}{sep}{title.strip()}\n\n{body}\n\n"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text((head.rstrip() + "\n\n" + entry + "".join(e for _, e in entries)).rstrip() + "\n", encoding="utf-8")
    print(f"added '## {date}{sep}{title.strip()}' to {ctx.CFG['worklog']}")
    ok, why = (False, "--no-rotate") if no_rotate else rotation_allowed()
    cmd = self_cmd()
    hints = []   # off the default branch: one line naming every rotation that was held back
    if old_worklog_entries():
        if ok:
            cmd_rotate([])
        else:
            hints.append(("has entries from earlier months", f"`python {cmd} rotate`"))
    budget = worklog_budget()
    head, entries = split_worklog(p.read_text(encoding="utf-8"))
    if tokens(head + "".join(e for _, e in entries)) > budget:
        n, total = 0, tokens(head)
        for _, e in entries:
            total += tokens(e)
            if total > budget and n:
                break
            n += 1
        if n < len(entries):
            if ok:
                print(f"{ctx.CFG['worklog']} is over worklog_max_tokens = {budget}: keeping the newest {n} entr{'y' if n == 1 else 'ies'}")
                cmd_rotate(["--keep", str(n)])
            else:
                hints = [(w, c) for w, c in hints if "earlier months" not in w]   # --keep N moves those too
                hints.append((f"is over worklog_max_tokens = {budget}", f"`python {cmd} rotate --keep {n}`"))
    if hints:
        print(f"not rotated ({why}): {ctx.CFG['worklog']} {' and '.join(w for w, _ in hints)}; "
              f"on the default branch run {' then '.join(c for _, c in hints)}")
    if status:
        s = ctx.ROOT / ctx.CFG["status"]
        text = s.read_text(encoding="utf-8") if s.exists() else ""
        new, n = re.subn(r"(Updated\s+)(\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4})",
                         lambda m: m.group(1) + (f"{today.day} {today.strftime('%B')} {today.year}"
                                                 if not m.group(2)[0:4].isdigit() else today.isoformat()), text, count=1)
        if n:
            s.write_text(new, encoding="utf-8")
            print(f"set the 'Updated' date in {ctx.CFG['status']}; overwrite the snapshot lines that changed")
        else:
            print(f"{ctx.CFG['status']} has no 'Updated <date>' line; update it by hand")


def ignored_outputs(path: str) -> list[tuple[str, int]]:
    """(path, bytes) of the git-ignored files and folders in a worktree that are not disposable tool caches
    (`worktree_disposable`): what `git worktree remove` would delete without asking, since ignored files never block it (O67)."""
    from fnmatch import fnmatch
    out = subprocess.run(["git", "status", "--porcelain", "--ignored", "-z"], capture_output=True, text=True, cwd=path)
    if out.returncode != 0:
        sys.exit(f"{path}: git status failed ({out.stderr.strip()}); nothing removed. Check the worktree by hand")
    keep_globs = ctx.CFG["worktree_disposable"]
    found = []
    for entry in out.stdout.split("\0"):
        if not entry.startswith("!! "):
            continue
        rel = entry[3:].rstrip("/")
        if any(fnmatch(part, g) for part in Path(rel).parts for g in keep_globs):
            continue
        full = Path(path) / rel
        if full.is_symlink():
            continue   # a link (worktrees new, or hand-made) holds nothing of its own: removing the worktree deletes the link only
        if full.is_dir():
            size = 0
            for f in full.rglob("*"):
                rp = f.relative_to(path).parts
                if f.is_file() and not f.is_symlink() and not any(fnmatch(x, g) for x in rp for g in keep_globs):
                    size += f.stat().st_size
        else:
            size = full.lstat().st_size if full.exists() or full.is_symlink() else 0
        found.append((rel, size))
    return found


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


WORKTREE_NEW_USAGE = "usage: docmap.py worktrees new NAME [--branch BRANCH] [--base REF] [--path DIR]"
WORKTREE_LINK_USAGE = "usage: docmap.py worktrees link [DIR]  (add the worktree_links symlinks to an existing linked worktree)"


def wt_git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def wt_paths() -> list[Path]:
    """Every worktree's folder, the main checkout first; prunable ones (folder gone) left out."""
    out = git_run("worktree", "list", "--porcelain")
    if out is None or out.returncode != 0:
        return []
    blocks = [b.splitlines() for b in out.stdout.split("\n\n") if b.startswith("worktree ")]
    return [Path(b[0].removeprefix("worktree ")) for b in blocks if not any(ln.startswith("prunable") for ln in b)]


def wt_main_checkout() -> Path:
    """The main worktree: the first entry of `git worktree list`, wherever this command runs."""
    trees = wt_paths()
    if not trees:
        sys.exit("worktrees: git worktree list failed (is this a git repository?)")
    return trees[0]


def wt_configured_links() -> list:
    links = ctx.CFG.get("worktree_links") or []
    if not isinstance(links, list):
        sys.exit("worktree_links must be a list of repo-relative paths, e.g. [\"data\", \"AGENTS.local.md\"]")
    return links


def wt_link_problems(main: Path, links: list) -> list[str]:
    """Why each configured link cannot be made from the main checkout (missing, tracked, not git-ignored, unsafe path)."""
    problems = []
    for link in links:
        p = PurePosixPath(str(link))
        if not str(link) or p.is_absolute() or ".." in p.parts:
            problems.append(f"{link!r}: must be a path inside the repository")
        elif not ((main / str(link)).exists() or (main / str(link)).is_symlink()):
            problems.append(f"{link}: does not exist in the main checkout {main} (create it, or remove it from worktree_links)")
        elif wt_git(main, "ls-files", "--", str(link)).stdout.strip():
            problems.append(f"{link}: is tracked by git; worktree_links is for git-ignored folders and files, a checkout already has tracked ones")
        elif wt_git(main, "check-ignore", "-q", "--", str(link)).returncode != 0:
            problems.append(f"{link}: is not git-ignored, so its link would show up as untracked (add it to .gitignore)")
    return problems


def worktree_new(args: list[str]) -> None:
    pos, opts = parse_flags(args, WORKTREE_NEW_USAGE, valued=("--branch", "--base", "--path"))
    if len(pos) != 1:
        sys.exit(WORKTREE_NEW_USAGE)
    name = pos[0]
    main = wt_main_checkout()
    links = wt_configured_links()
    if "--path" in opts:
        dest = Path(opts["--path"]).expanduser().resolve()   # relative to where the command runs
    else:
        dest = (main / str(ctx.CFG["worktree_path"]).format(repo=main.name, name=name)).resolve()   # relative to the main checkout
    if dest.exists():
        sys.exit(f"worktrees new: {dest} already exists")
    problems = wt_link_problems(main, links)
    if problems:
        sys.exit("worktrees new: nothing created; fix worktree_links first:\n  " + "\n  ".join(problems))
    branch = opts.get("--branch", name)
    exists = wt_git(ctx.ROOT, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0
    if exists and "--base" in opts:
        sys.exit(f"worktrees new: branch {branch} already exists, so --base {opts['--base']} has no effect; drop --base or pick another --branch")
    add = wt_git(ctx.ROOT, "worktree", "add", *([str(dest), branch] if exists else ["-b", branch, str(dest), *([opts["--base"]] if "--base" in opts else [])]))
    if add.returncode != 0:
        sys.exit(f"worktrees new: git worktree add failed: {add.stderr.strip()}")
    linked = []
    for link in links:
        if wt_make_link(main, dest, link):
            linked.append(str(link))
        else:
            print(f"warning: {link} already exists in the new worktree; not linked", file=sys.stderr)
    print(f"{dest}  [branch {branch}{'' if exists else ', new'}]")
    wt_report_links(main, dest, linked, links)


def wt_make_link(main: Path, dest: Path, link) -> bool:
    """Symlink one worktree_links entry of the main checkout into `dest`; False when something is already there."""
    target, source = dest / str(link), main / str(link)
    if target.exists() or target.is_symlink():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(source, target, target_is_directory=source.is_dir())
    return True


def wt_report_links(main: Path, dest: Path, linked: list[str], links: list) -> None:
    if linked:
        print(f"linked from {main}: {', '.join(linked)}")
        shown = wt_git(dest, "status", "--porcelain", "--", *linked).stdout.strip()
        if shown:   # a dir-only pattern (`data/`) does not match a symlink: git lists the link as untracked
            print("warning: git sees these links as untracked (a `.gitignore` pattern ending in `/` does not match a link; "
                  "use `data` instead of `data/`):\n" + shown, file=sys.stderr)
    elif not links:
        print('no worktree_links configured: nothing linked (list the git-ignored folders and files to share, e.g. worktree_links = ["data", "AGENTS.local.md"])')


def worktree_link(args: list[str]) -> None:
    """Add the worktree_links symlinks to an existing linked worktree (DIR, else the current one); nothing is overwritten.
    Exit 1 when a configured link cannot be made: missing in the main checkout or not fit to link."""
    pos, _opts = parse_flags(args, WORKTREE_LINK_USAGE)
    if len(pos) > 1:
        sys.exit(WORKTREE_LINK_USAGE)
    main = wt_main_checkout()
    here = Path(pos[0]).expanduser() if pos else Path(wt_git(ctx.ROOT, "rev-parse", "--show-toplevel").stdout.strip() or ".")
    dest = here.resolve()
    if dest == main.resolve() or dest not in [t.resolve() for t in wt_paths()]:
        sys.exit(f"worktrees link: {dest} is not a linked worktree of {main}; " + ("run it inside one, or " if not pos else "")
                 + "name one that `git worktree list` shows")
    links, linked, failed = wt_configured_links(), [], []
    print(dest)
    for link in links:
        target, source = dest / str(link), main / str(link)
        unsafe = PurePosixPath(str(link)).is_absolute() or ".." in PurePosixPath(str(link)).parts or not str(link)
        if not unsafe and (target.exists() or target.is_symlink()):
            ours = target.is_symlink() and target.resolve() == source.resolve()
            print(f"already there: {link}" + ("" if ours else " (not a link to the main checkout: left as it is)"))
        elif problems := wt_link_problems(main, [link]):
            failed += problems
        else:
            wt_make_link(main, dest, link)
            linked.append(str(link))
    wt_report_links(main, dest, linked, links)
    if failed:
        sys.exit("worktrees link: not linked:\n  " + "\n  ".join(failed))


def worktrees_lacking_links() -> list[tuple[str, list[str]]]:
    """(worktree, links) for the linked worktrees lacking a worktree_links entry that exists in the main checkout: the
    current one, or all of them when run in the main checkout. Merged ones are left to the merged-worktree warning."""
    links = [str(x) for x in (ctx.CFG.get("worktree_links") or []) if x and not PurePosixPath(str(x)).is_absolute()
             and ".." not in PurePosixPath(str(x)).parts]
    trees = wt_paths() if links else []
    if len(trees) < 2:
        return []
    main, here = trees[0], Path(wt_git(ctx.ROOT, "rev-parse", "--show-toplevel").stdout.strip() or ".").resolve()
    merged = {Path(m[0]).resolve() for m in merged_worktrees()}
    out = []
    for tree in trees[1:]:
        if here != main.resolve() and tree.resolve() != here or tree.resolve() in merged and tree.resolve() != here or not tree.is_dir():
            continue
        lack = [x for x in links if (main / x).exists() and not (tree / x).exists() and not (tree / x).is_symlink()]
        if lack:
            out.append((str(tree), lack))
    return out


def cmd_worktrees(args):
    """List linked worktrees whose branch is merged; --remove removes the clean ones and deletes their merged branches.
    A worktree that holds git-ignored files other than tool caches (run outputs, data) is kept unless --force (O67)."""
    if args[:1] == ["new"]:
        return worktree_new(args[1:])
    if args[:1] == ["link"]:
        return worktree_link(args[1:])
    usage = "usage: docmap.py worktrees [--remove [--force]]  |  worktrees new NAME [--branch B] [--base REF] [--path DIR]  |  worktrees link [DIR]"
    _pos, opts = parse_flags(args, usage, bools=("--remove", "--force"))
    if opts.get("--force") and not opts.get("--remove"):
        sys.exit("--force only goes with --remove: " + usage)
    found = merged_worktrees()
    if not found:
        print("no merged worktrees")
        return
    for path, br, base, idle in found:
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=path).stdout.strip()
        outputs = ignored_outputs(path)
        note = "  (uncommitted changes: kept)" if dirty else ""
        print(f"{path}  [{br}, merged into {base}, idle {idle:.1f} day(s)]{note}")
        if outputs:
            total = sum(s for _, s in outputs)
            shown = ", ".join(f"{rel} ({human_size(s)})" for rel, s in sorted(outputs, key=lambda x: -x[1])[:6])
            print(f"  git-ignored files that removing it deletes: {len(outputs)} path(s), {human_size(total)}: {shown}"
                  + (f" (+{len(outputs) - 6})" if len(outputs) > 6 else ""))
        if not opts.get("--remove") or dirty:
            continue
        if outputs and not opts.get("--force"):
            print("  kept: move what you need into the main checkout (or add the names to worktree_disposable if they are "
                  "caches), then rerun; `worktrees --remove --force` deletes them with the worktree")
            continue
        rm = subprocess.run(["git", "worktree", "remove", path], capture_output=True, text=True, cwd=ctx.ROOT)
        if rm.returncode != 0:
            print(f"  not removed: {rm.stderr.strip()}")
            continue
        bd = subprocess.run(["git", "branch", "-d", br], capture_output=True, text=True, cwd=ctx.ROOT)
        print(f"  removed; branch {br} " + ("deleted" if bd.returncode == 0 else f"kept: {bd.stderr.strip()}"))
    if opts.get("--remove"):
        subprocess.run(["git", "worktree", "prune"], cwd=ctx.ROOT)


NUM_PREFIX = re.compile(r"^(\d+)[_.-]")
ISO_DATE_PREFIX = re.compile(r"^\d{4}-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?(?:[_.-]|$)")


def numbered_prefix(name: str) -> tuple[int, str] | None:
    """(int_value, raw_digits) for a leading numeric prefix (44_foo.py), skipping ISO dates."""
    if ISO_DATE_PREFIX.match(name):
        return None
    m = NUM_PREFIX.match(name)
    return (int(m.group(1)), m.group(1)) if m else None


def cmd_next(args):
    """Print the next free numeric prefix in DIR, keeping zero-padding and scanning local branches and worktrees."""
    d = (args[0] if args else ".").rstrip("/") or "."
    names: set[str] = set()
    target = ctx.ROOT / d
    if target.is_dir():
        names.update(p.name for p in target.iterdir() if p.is_file() and not p.name.startswith("."))
    for br in git_out("for-each-ref", "--format=%(refname:short)", "refs/heads/").splitlines():
        if not br.strip():
            continue
        tree_args = ["ls-tree", "--name-only", br.strip()] + ([] if d == "." else ["--", f"{d}/"])
        for p in git_out(*tree_args).splitlines():
            names.add(Path(p).name)
    for ln in git_out("worktree", "list", "--porcelain").splitlines():
        if ln.startswith("worktree "):
            wt_dir = Path(ln[9:].strip()) / d
            if wt_dir.is_dir():
                names.update(p.name for p in wt_dir.iterdir() if p.is_file() and not p.name.startswith("."))
    nums, padded_widths = [], []
    for name in names:
        if parsed := numbered_prefix(name):
            nums.append(parsed[0])
            if parsed[1].startswith("0") and len(parsed[1]) > 1:
                padded_widths.append(len(parsed[1]))
    nxt = max(nums) + 1 if nums else 1
    width = max(padded_widths) if padded_widths else 0
    print(f"{nxt:0{width}d}" if width else str(nxt))


def ledger_entries() -> list[tuple[str, str, int, str, str, str | None, str]]:
    """(label, file, line, title, text, superseded by, corrected by) for every entry of the configured indexes; results are labelled R<n>."""
    gone, fixed = superseded_ids(), corrections()[0]
    out = []
    for ix in ctx.CFG["indexes"]:
        if not (ctx.ROOT / ix["file"]).exists():
            continue
        pat = re.compile(ix["pattern"])
        for ln, head, body in doc_entries(ix["file"]):
            m = pat.match(body.splitlines()[0])
            if not m:
                continue
            title = re.sub(r"\s*\([^()]*\)\s*$", "", (m.group(2) if m.lastindex and m.lastindex >= 2 else head).strip())
            label = f"R{m.group(1)}" if "ids" not in ix and "RESULTS" in ix["file"] else m.group(1)
            out.append((label, ix["file"], ln, title, body, gone.get(m.group(1)), ", ".join(fixed.get(label, {}))))
    return out


def cmd_why(args):
    """Why a symbol, file or line range exists: the commits that touched exactly those lines (git log -L), the decisions and
    results those commits cite, and ledger entries that mention it without being cited."""
    usage = "usage: docmap.py why TARGET [--limit N]  (TARGET: a function, Class.method, path.py:name, a file, or path:START-END)"
    pos, opts = parse_flags(args, usage, valued=("--limit",))
    if len(pos) != 1:
        sys.exit(usage)
    limit, target = limit_opt(opts, 8, usage), pos[0].removeprefix("./")
    path, span, label, symbol = None, None, None, None
    if (m := re.fullmatch(r"(.+?):(\d+)(?:-(\d+))?", target)) and (ctx.ROOT / m.group(1)).is_file():
        path, a = m.group(1), int(m.group(2))
        span = (a, max(a, int(m.group(3) or a)))
        label = f"{path}:{span[0]}-{span[1]}"
    elif (ctx.ROOT / target).is_file():
        path, label = target, f"{target}  (whole file)"
    else:
        g = Graph(analyse(tracked_files()))
        found = find_defs(g, target)
        if not found:
            sys.exit(f"why: {target!r} is not a file, a PATH:START-END range or a Python definition in the repository")
        if len(found) > 1:
            print(f"{len(found)} definitions match {target!r}; qualify it (module.name, Class.method or path.py:name):")
            for d in found[:10]:
                print(f"  {d.key}  {g.mods[d.mod].path}:{d.line}")
            return
        d = found[0]
        path, span, symbol = g.mods[d.mod].path, (d.line, d.end), d.qual.split(".")[-1]
        label = f"{path}:{d.line}-{d.end}  {d.sig}"
    print(label)
    fmt = "--date=short", "--format=%h%x1f%ad%x1f%s%x1f%b%x1e"
    r = git_run("log", "-s", "--no-merges", "-n", str(limit + 1), *fmt, "-L", f"{span[0]},{span[1]}:{path}") if span else None
    if r is None or r.returncode != 0 or not r.stdout.strip():  # a file, an untracked or unreadable span: the file's own history
        r = git_run("log", "-s", "--no-merges", "-n", str(limit + 1), *fmt, "--", path)
    commits = [c.strip("\n").split("\x1f") for c in (r.stdout.split("\x1e") if r is not None and r.returncode == 0 else []) if c.strip()]
    ledger = ledger_entries()
    by_label = {e[0]: e for e in ledger}
    cited = set()
    what = "this span" if span else "this file"
    if commits:
        print(f"Commits touching {what} ({min(len(commits), limit)} shown" + ("; more in git log" if len(commits) > limit else "") + "):")
    else:
        print("No commits found for it (untracked or new?).")
    for short, date, subject, *rest in commits[:limit]:
        print(f"  {date}  {short}  {subject[:100]}")
        for ident in dict.fromkeys(re.findall(r"\b[A-Z]{1,4}-?\d+[a-z]?\b", subject + "\n" + (rest[0] if rest else ""))):
            if ident in by_label:
                cited.add(ident)
                e = by_label[ident]
                print(f"{'':25}{ident}: {e[3][:90]}" + (f" (superseded by {e[5]})" if e[5] else "") + (f" [corrected by {e[6]}]" if e[6] else ""))
    needles = [re.compile(re.escape(path))]
    if symbol and len(symbol) >= 5:   # a short name ("run", "step") would match every decision that uses the word
        needles.append(re.compile(rf"(?<![\w.]){re.escape(symbol)}(?!\w)"))
    more = [e for e in ledger if e[0] not in cited and any(n.search(e[4]) for n in needles)][-5:]
    if more:
        print(f"Ledgers mentioning {symbol + ' / ' if symbol else ''}{path} (not cited in commits):")
        for lab, f, ln, title, _t, by, fixed_by in more:
            print(f"  {lab}" + (f" (superseded by {by})" if by else "") + f": {title[:90]}  [{f}:{ln}]"
                  + (f" [corrected by {fixed_by}]" if fixed_by else ""))
    sh_ = git_run("rev-parse", "--is-shallow-repository")
    if sh_ is not None and sh_.stdout.strip() == "true":
        print("(shallow clone: history is incomplete; `git fetch --unshallow` for all of it)")
