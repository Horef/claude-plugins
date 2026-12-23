"""The run index: `runs` merges local run manifests and the remote ledger into docs/RUNS.md; `runs add` and `runs import` write the ledger (docs/runs/remote.jsonl); `results add` appends a drafted RESULTS entry whose run ids are in that index."""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

from . import ctx
from . import beliefs
from .ctx import git_run, self_cmd
from .ids import CORRECTION_FIELD
from .docs import dig
from .lifecycle import PROVENANCE_FIELDS, result_run_warnings, results_entries, results_index, title_parts

USAGE = """usage: runs                      merge local manifests and the remote ledger into the run index
       runs add ID --path WHERE [--commit SHA] [--config PATH] [--note TEXT] [--set key=value ...]
                                 add or update a ledger record (a run that has no local manifest, e.g. on a cluster);
                                 warns when the path is missing (checked on the host of a matching `path_hosts` prefix, else here)
                                 or already belongs to another record
       runs import DIR [--path-prefix PREFIX]
                                 add or update ledger records from every manifest.json under DIR"""


def runs_config() -> dict:
    rc = ctx.CFG.get("runs")
    if not isinstance(rc, dict) or not isinstance(rc.get("columns"), dict) or not rc["columns"]:
        sys.exit('configure [tool.docmap.runs]: manifests = "outputs/**/manifest.json", columns = {run = "run_id", ...} '
                 '(the first column is the run id; optional ledger = "docs/runs/remote.jsonl")')
    return rc


def key_for(rc: dict, name: str) -> str:
    """The record key a field is stored under: the key its column maps to, else the field's own name."""
    return rc["columns"].get(name, name)


def set_dotted(rec: dict, dotted: str, value) -> None:
    *parents, last = dotted.split(".")
    for k in parents:
        if not isinstance(rec.get(k), dict):
            rec[k] = {}
        rec = rec[k]
    rec[last] = value


def merge_into(rec: dict, new: dict) -> None:
    """Deep-merge `new` over `rec`: given values win, nested dicts merge."""
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(rec.get(k), dict):
            merge_into(rec[k], v)
        else:
            rec[k] = v


def record_id(rc: dict, rec: dict) -> str:
    v = dig(rec, key_for(rc, next(iter(rc["columns"]))))
    return "" if v is None else str(v)


def ledger_file(rc: dict) -> Path:
    return ctx.ROOT / rc.get("ledger", "docs/runs/remote.jsonl")


def read_ledger(rc: dict) -> dict[str, dict]:
    """{run id: record} from the ledger; a line that is not a JSON object with an id stops the run, naming the line."""
    p, out = ledger_file(rc), {}
    if not p.exists():
        return out
    for n, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not ln.strip():
            continue
        try:
            rec = json.loads(ln)
        except ValueError:
            rec = None
        if not isinstance(rec, dict) or not record_id(rc, rec):
            sys.exit(f"{p.relative_to(ctx.ROOT)}:{n}: not a JSON object with a run id under '{key_for(rc, next(iter(rc['columns'])))}'")
        out[record_id(rc, rec)] = rec
    return out


def write_ledger(rc: dict, recs: dict[str, dict]) -> None:
    """One JSON object per line, sorted by id, keys sorted: a re-run changes only the lines that changed."""
    p = ledger_file(rc)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(recs[i], sort_keys=True, ensure_ascii=False) + "\n" for i in sorted(recs)), encoding="utf-8")


def commit_exists(sha: str) -> bool:
    r = git_run("cat-file", "-e", f"{sha}^{{commit}}")
    return r is not None and r.returncode == 0


def path_problem(rc: dict, path: str) -> str | None:
    """Why `path` cannot be found, or None when it exists. A path under a `path_hosts` prefix ({prefix, host, timeout}: the
    machine that holds it, and the seconds one `ssh host test -e` may take, which only the cluster's latency tells) is asked
    for on that host; any other path is looked up here, relative paths from the repository root (O74)."""
    hosts = rc.get("path_hosts") or []
    for h in hosts:
        if not (isinstance(h, dict) and h.get("prefix") and h.get("host") and isinstance(h.get("timeout"), (int, float)) and h["timeout"] > 0):
            sys.exit('[tool.docmap.runs] path_hosts: each entry needs prefix, host and timeout (seconds, > 0), '
                     'e.g. {prefix = "/cluster/home/me", host = "cluster", timeout = 20}')
    under_prefix = [h for h in hosts if path == h["prefix"].rstrip("/") or path.startswith(h["prefix"].rstrip("/") + "/")]
    if under_prefix:
        h = max(under_prefix, key=lambda h: len(h["prefix"]))
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={max(1, int(h['timeout']))}", h["host"], "test", "-e", shlex.quote(path)]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=h["timeout"] * 2)
        except (subprocess.TimeoutExpired, OSError) as e:
            return f"could not be checked on {h['host']} ({type(e).__name__}: {e}); the record is written unverified"
        if r.returncode == 0:
            return None
        if r.returncode == 1:
            return f"does not exist on {h['host']}"
        return f"could not be checked on {h['host']} (ssh exit {r.returncode}: {r.stderr.strip()[-200:]}); the record is written unverified"
    p = Path(path).expanduser()
    if (p if p.is_absolute() else ctx.ROOT / p).exists():
        return None
    return ("does not exist here, and no `path_hosts` prefix of the runs config covers it, so it was not looked up on another machine"
            if p.is_absolute() else "does not exist in this repository")


def runs_add(rc: dict, args: list[str]) -> None:
    ident, fields, sets, i = None, {}, [], 0
    flags = {"--path": "path", "--commit": "commit", "--config": "config", "--note": "note"}
    while i < len(args):
        a = args[i]
        if a in flags or a == "--set":
            i += 1
            if i >= len(args):
                sys.exit(USAGE)
            if a == "--set":
                if "=" not in args[i] or not args[i].split("=", 1)[0]:
                    sys.exit(f"--set takes key=value (dotted keys nest), got '{args[i]}'")
                sets.append(args[i].split("=", 1))
            else:
                fields[flags[a]] = args[i]
        elif a.startswith("--") or ident is not None:
            sys.exit(USAGE)
        else:
            ident = a
        i += 1
    if not ident:
        sys.exit(USAGE)
    recs = read_ledger(rc)
    rec = recs.get(ident)
    if rec is None and "path" not in fields:
        sys.exit(f"runs add {ident}: --path (where the outputs live) is required for a new record")
    if "commit" in fields and (fields["commit"].startswith("-") or not commit_exists(fields["commit"])):
        sys.exit(f"runs add {ident}: --commit {fields['commit']} is not a commit in this repository (fetch it, or give the full SHA)")
    if "config" in fields and not (ctx.ROOT / fields["config"]).exists():
        print(f"warning: --config {fields['config']} does not exist in this repository", file=sys.stderr)
    if "path" in fields:
        if problem := path_problem(rc, fields["path"]):
            print(f"warning: --path {fields['path']} {problem}", file=sys.stderr)
        for other, orec in recs.items():
            if other != ident and str(orec.get("path") or "") == fields["path"]:
                print(f"warning: --path {fields['path']} is also the path of {other}; both rows are kept in the run index "
                      f"(a folder that holds several runs is fine, a pasted path is not)", file=sys.stderr)
    new: dict = {}
    set_dotted(new, key_for(rc, next(iter(rc["columns"]))), ident)
    for name, value in fields.items():
        set_dotted(new, "path" if name == "path" else key_for(rc, name), value)
    for k, v in sets:
        set_dotted(new, k, v)
    verb = "updated" if rec is not None else "added"
    rec = rec or {}
    merge_into(rec, new)
    recs[ident] = rec
    write_ledger(rc, recs)
    print(f"{ledger_file(rc).relative_to(ctx.ROOT)}: {verb} {ident} ({len(recs)} run(s)); `python {self_cmd()} runs` refreshes the run index")


def runs_import(rc: dict, args: list[str]) -> None:
    prefix, pos, i = None, [], 0
    while i < len(args):
        if args[i] == "--path-prefix":
            i += 1
            if i >= len(args):
                sys.exit(USAGE)
            prefix = args[i]
        elif args[i].startswith("--"):
            sys.exit(USAGE)
        else:
            pos.append(args[i])
        i += 1
    if len(pos) != 1 or not Path(pos[0]).is_dir():
        sys.exit(USAGE if len(pos) != 1 else f"runs import: {pos[0]} is not a folder")
    src = Path(pos[0])
    cols, note_key = rc["columns"], key_for(rc, "note")
    recs, added, updated, skipped = read_ledger(rc), 0, 0, 0
    for mf in sorted(src.rglob("manifest.json")):
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            skipped += 1
            continue
        ident = record_id(rc, data) if isinstance(data, dict) else ""
        if not ident:
            skipped += 1
            continue
        rel = mf.parent.relative_to(src).as_posix()
        new: dict = {}
        for key in cols.values():
            v = dig(data, key)
            if v not in (None, ""):
                set_dotted(new, key, v)
        set_dotted(new, "path", (Path(prefix) / rel).as_posix() if prefix is not None else (src / rel).as_posix())
        rec = recs.get(ident)
        if rec is not None and dig(rec, note_key) not in (None, ""):
            set_dotted(new, note_key, dig(rec, note_key))   # a note written by hand is never overwritten
        merge_into(rec if rec is not None else {}, new)
        recs[ident] = rec if rec is not None else new
        added, updated = (added + 1, updated) if rec is None else (added, updated + 1)
    write_ledger(rc, recs)
    print(f"{ledger_file(rc).relative_to(ctx.ROOT)}: {added} added, {updated} updated, {skipped} manifest(s) skipped (unreadable or no run id); "
          f"`python {self_cmd()} runs` refreshes the run index")


def cell(v) -> str:
    v = "" if v is None else str(v)
    return v[:10] if re.fullmatch(r"[0-9a-f]{20,}", v) else v.replace("|", "/")


def cmd_runs(args):
    """Merge every local run manifest and the remote ledger into the committed run index. Rows for runs that exist only on
    another machine (e.g. the cluster) are kept, so the index accumulates across machines. `runs add` / `runs import` write the ledger."""
    rc = runs_config()
    if args[:1] == ["add"]:
        return runs_add(rc, args[1:])
    if args[:1] == ["import"]:
        return runs_import(rc, args[1:])
    if args:
        sys.exit(USAGE)
    cols, out = rc["columns"], ctx.ROOT / rc.get("out", "docs/RUNS.md")
    names = list(cols)
    row_key = lambda path, ident: (path, ident)   # a row is one run at one path: two runs recorded for one folder stay two rows (O70)
    rows = {}
    if out.exists():
        for ln in out.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if ln.startswith("|") and len(cells) == len(names) + 1 and cells[0] not in (names[0], "---"):
                rows[row_key(cells[-1], cells[0])] = cells  # keyed by path and id: run ids repeat across experiments
    ledger = read_ledger(rc)
    rows = {k: r for k, r in rows.items() if r[0] not in ledger}   # the ledger is canonical for its runs: its rows replace the carried-over ones
    ledger_vals = {i: [cell(dig(rec, cols[n])) for n in names] for i, rec in ledger.items()}
    ledger_path = {i: str(rec.get("path") or "") for i, rec in ledger.items()}
    for i in ledger:
        rows[row_key(ledger_path[i], i)] = ledger_vals[i] + [ledger_path[i]]
    for mf in sorted(ctx.ROOT.glob(rc["manifests"])) if rc.get("manifests") else []:
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        vals = [cell(dig(data, cols[n])) for n in names]
        path = mf.parent.relative_to(ctx.ROOT).as_posix()
        for k in [k for k in rows if k[0] == path and k[1] not in ledger]:
            del rows[k]   # the manifest is what the folder holds now: a carried-over row of another run at this path is stale
        if (ident := vals[0]) in ledger:   # the local manifest wins for its columns; the ledger fills the rest and keeps its note
            rows.pop(row_key(ledger_path[ident], ident), None)
            vals = [v or ledger_vals[ident][k] for k, v in enumerate(vals)]
            if "note" in names and ledger_vals[ident][names.index("note")]:
                vals[names.index("note")] = ledger_vals[ident][names.index("note")]
        rows[row_key(path, vals[0])] = vals + [path]
    order = sorted(rows.values(), key=lambda r: r[1] if len(r) > 1 else "", reverse=True)
    text = ["# Run index", "",
            f"Generated by `python {self_cmd()} runs` from run manifests and the remote ledger; newest first. Run outputs are not committed,",
            "so rows from other machines are kept. Cite runs by id in RESULTS.md and WORKLOG.md.", "",
            "| " + " | ".join(names + ["path"]) + " |", "|" + "---|" * (len(names) + 1)]
    text += ["| " + " | ".join(r) + " |" for r in order]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(text) + "\n", encoding="utf-8")
    print(f"{out.relative_to(ctx.ROOT)}: {len(order)} run(s)")


RESULTS_USAGE = """usage: results add DRAFT.md|-    append the drafted entry to the RESULTS log (the index file whose name says RESULTS)
                                 under the next free number; the draft is one `## <title>` section (a leading number,
                                 `N.` or `<n>.` is replaced), and every `Run:` id it names must be in the run index,
                                 else nothing is written; a title over results_title_max characters is refused too"""
RESULTS_HEADING = re.compile(r"^(#{2,3})[ \t]+(?:(?:\d+[a-z]?|[Nn]|<[Nn]>|\?|#)\.[ \t]+)?(\S.*)$")   # "## 12. Title", "## N. Title", "## Title"


def cmd_results(args):
    if len(args) != 2 or args[0] != "add":
        sys.exit(RESULTS_USAGE)

    def refuse(why: str):   # first words on stderr, so a refusal in a chain of commands is not read as success (O108)
        sys.exit(f"REFUSED, nothing written: results add: {why}")
    src = args[1]
    draft = (sys.stdin.read() if src == "-" else Path(src).read_text(encoding="utf-8")).strip("\n")
    lines = draft.splitlines()
    if not lines or not (m := RESULTS_HEADING.match(lines[0])):
        refuse("the draft must start with a `## <title>` heading (a number before the title is replaced)")
    path, pattern = results_index()
    p = ctx.ROOT / path
    if not p.exists():
        refuse(f"{path} does not exist; create it first (templates/other-docs.md shows the entry form)")
    before = p.read_text(encoding="utf-8")
    entries = results_entries(path, pattern)
    nums = [int(n.group()) for _l, i, _h, _b in entries if (n := re.match(r"\d+", i))]
    number = max(nums, default=0) + 1
    heading = f"{m.group(1)} {number}. {m.group(2).strip()}"
    if not re.match(pattern, heading):
        refuse(f"the heading `{heading}` does not match this project's RESULTS index pattern {pattern}")
    entry = "\n".join([heading] + lines[1:]).rstrip() + "\n"
    if any(re.match(pattern, ln) for ln in lines[1:]):
        refuse("the draft holds more than one numbered entry; add them one at a time")
    size, limit = len(title_parts(m.group(2))[0]), ctx.CFG["results_title_max"]
    if size > limit:
        refuse(f"the title is {size} characters (results_title_max = {limit}, the date in parentheses not counted); "
               f"keep what was tested and the outcome, and move the numbers into a first `**Finding:**` line")
    if beliefs.beliefs_present() and not beliefs.bears_on(entry):
        refuse(f"no `Bears on:` line, and this project keeps beliefs ({ctx.CFG['beliefs']}): add `- **Bears on:** B3 (weakens)`, "
               "or `- **Bears on:** none (<reason>)`")
    start = before.rstrip("\n").count("\n") + 3   # the entry's heading line once appended after one blank line
    after = before.rstrip("\n") + "\n\n" + entry
    # validate on the real file with the real checks, and put the old text back if a run id is unknown
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(after, encoding="utf-8")
    os.replace(tmp, p)
    problems = [w for w in result_run_warnings() if int(w.split(":")[1]) >= start]
    if problems:
        tmp.write_text(before, encoding="utf-8")
        os.replace(tmp, p)
        refuse("\n" + "\n".join(f"  {w.split(': ', 1)[1]}" for w in problems)
                 + f"\n  register the run first (`python {self_cmd()} runs add ID --path WHERE`, then `runs`), or fix the id in the draft")
    clean = entry.replace("**", "")
    lacking = [name for name, rx in PROVENANCE_FIELDS if not rx.search(clean)]
    print(f"{path}: added '{heading}' (line {start}); `python {self_cmd()} update` refreshes the index")
    if corrected := [ln for ln in clean.splitlines() if CORRECTION_FIELD.match(ln)]:   # the records are marked; people are not (O121)
        print(f"This entry corrects an earlier reading ({corrected[0].strip(' -')[:120]}): tell the person if they were given the old one, "
              "in a chat or a report, and say how many cases the new one rests on.")
    if lacking:
        print(f"warning: entry {number} lacks provenance field(s): {', '.join(lacking)} (check will warn)", file=sys.stderr)
