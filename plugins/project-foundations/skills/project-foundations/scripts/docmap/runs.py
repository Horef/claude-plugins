"""The run index: `runs` merges local run manifests and the remote ledger into docs/RUNS.md; `runs add` and `runs import` write the ledger (docs/runs/remote.jsonl)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import ctx
from .ctx import git_run, self_cmd
from .docs import dig

USAGE = """usage: runs                      merge local manifests and the remote ledger into the run index
       runs add ID --path WHERE [--commit SHA] [--config PATH] [--note TEXT] [--set key=value ...]
                                 add or update a ledger record (a run that has no local manifest, e.g. on a cluster)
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
    row_key = lambda path, ident: path or "#" + ident   # a run without a path is keyed by its id
    rows = {}
    if out.exists():
        for ln in out.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if ln.startswith("|") and len(cells) == len(names) + 1 and cells[0] not in (names[0], "---"):
                rows[row_key(cells[-1], cells[0])] = cells  # keyed by path: run ids repeat across experiments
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
