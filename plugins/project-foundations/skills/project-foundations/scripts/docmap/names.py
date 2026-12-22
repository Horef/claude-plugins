"""Names (`docs/NAMES.md`): what each thing is called, what it comes from and where it is recorded; check warnings and `get NAME`."""
from __future__ import annotations

import re

from . import ctx
from .ctx import listed, mask_markdown
from .ids import entry_label, ledger_refs, ledger_schemes
from .lifecycle import results_entries


def names_present() -> bool:
    return bool(ctx.CFG["names"]) and (ctx.ROOT / ctx.CFG["names"]).is_file()


def plain(cell: str) -> str:
    return cell.strip().strip("*`").strip()


def name_rows() -> list[dict]:
    """The rows of the first table whose first column is `Name` and that has a `From` column, in file order:
    {line, name, what, parents, outside, recorded}. From = other names, comma-separated; quoted text is a thing from outside."""
    from .check import table_cells
    if not names_present():
        return []
    text = mask_markdown((ctx.ROOT / ctx.CFG["names"]).read_text(encoding="utf-8"), fences=True, comments=True)
    out, header, inside = [], None, False
    for n, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        if not s.startswith("|"):
            if header:
                break
            inside = False
            continue
        cells = table_cells(s)
        if not header:
            columns = [plain(c).lower() for c in cells]
            if not inside and columns[:1] == ["name"] and "from" in columns:
                header = columns
            inside = True
            continue
        if re.fullmatch(r"[\s:|-]+", s):
            continue
        row = dict(zip(header, cells))
        if not (name := plain(row.get("name", ""))):
            continue
        parents, outside = [], []
        for item in re.findall(r'"[^"]*"|\u201c[^\u201d]*\u201d|[^,"\u201c]+', row.get("from", "")):
            if item[:1] in "\"\u201c":
                outside.append(item[1:-1])
            elif (p := plain(item)) and p not in ("-", "\u2013", "\u2014"):
                parents.append(p)
        recorded = [x.strip() for x in re.split(r"[,;](?![^()]*\))", row.get("recorded in", "")) if x.strip()]
        out.append({"line": n, "name": name, "what": row.get("what it is", "").strip(), "parents": parents,
                    "outside": outside, "recorded": recorded})
    return out


def missing_record(item: str, known: set[str], schemes) -> str | None:
    """The path or ledger id in one `Recorded in` item that does not exist; None when it exists or the item is free text."""
    link = re.fullmatch(r"\[[^\]]*\]\(([^)]+)\)", item)
    value = plain(link.group(1) if link else item)
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", value):
        return None
    refs = ledger_refs(value, schemes)
    if refs and refs[0][0] == 0 and refs[0][1] == len(value):
        gone = [refs[0][2] + n for n in refs[0][3] if refs[0][2] + n not in known]
        return ", ".join(gone) or None
    path = re.sub(r"(?::\d+(?:-\d+)?|::.*|#.*)$", "", value)
    if " " in path or not ("/" in path or re.search(r"\.[A-Za-z][A-Za-z0-9]{0,4}$", path)):
        return None
    base = (ctx.ROOT / ctx.CFG["names"]).parent
    return None if (ctx.ROOT / path).exists() or (base / path).exists() else path


def ledger_labels() -> set[str]:
    return {entry_label(ix, ident) for ix in ctx.CFG["indexes"] for _l, ident, _h, _b in results_entries(ix["file"], ix["pattern"])}


def name_warnings(every: bool) -> list[str]:
    """One line per kind: a name used twice, an unknown parent, a cycle, a `Recorded in` that does not exist."""
    table = name_rows()
    if not table:
        return []
    f, by_name, twice = ctx.CFG["names"], {}, []
    for r in table:
        key = r["name"].casefold()
        if key in by_name:
            twice.append(f"{r['name']} (lines {by_name[key]['line']} and {r['line']})")
        else:
            by_name[key] = r
    unknown = [f"{r['name']} from {p} (line {r['line']})" for r in table for p in r["parents"] if p.casefold() not in by_name]
    cycles, done = [], set()

    def walk(key: str, path: list[str]) -> None:
        if key in path:
            ring = path[path.index(key):]
            cycles.append(" <- ".join(by_name[k]["name"] for k in [*ring, key]))
            done.update(ring)
            return
        if key in done:
            return
        for p in by_name[key]["parents"]:
            if p.casefold() in by_name:
                walk(p.casefold(), [*path, key])
        done.add(key)

    for key in by_name:
        walk(key, [])
    known, schemes = ledger_labels(), ledger_schemes()
    gone = [f"{r['name']}: {m} (line {r['line']})" for r in table for item in r["recorded"]
            if (m := missing_record(item, known, schemes))]
    out = []
    if twice:
        out.append(f"{f}: {len(twice)} name(s) used twice, one name means one thing (rename one): {listed(twice, every)}")
    if unknown:
        out.append(f"{f}: {len(unknown)} parent(s) in From that no row names (add its row, or quote a thing from outside): {listed(unknown, every)}")
    if cycles:
        out.append(f"{f}: {len(cycles)} cycle(s) in From (a name cannot come from itself): {listed(cycles, every)}")
    if gone:
        out.append(f"{f}: {len(gone)} `Recorded in` path(s) or id(s) that do not exist (fix the reference): {listed(gone, every)}")
    return out


def describe_name(name: str) -> str | None:
    """What `get NAME` prints: the row, the chain(s) of what it comes from and what comes from it; None when no row has the name."""
    table = name_rows()
    by_name = {r["name"].casefold(): r for r in reversed(table)}
    row = by_name.get(" ".join(name.split()).casefold())
    if not row:
        return None

    def chains(r: dict, seen: set[str]) -> list[list[str]]:
        out = [[f'"{x}" (outside)'] for x in r["outside"]]
        for p in r["parents"]:
            key = p.casefold()
            if key not in by_name or key in seen:
                out.append([p + (" (cycle)" if key in seen else " (no row)")])
            else:
                out += [[by_name[key]["name"], *rest] for rest in chains(by_name[key], seen | {key})] or [[by_name[key]["name"]]]
        return out

    lines = [f"--- {ctx.CFG['names']}:{row['line']}", f"{row['name']} \u2014 {row['what']}"]
    if row["recorded"]:
        lines.append("  recorded in: " + ", ".join(row["recorded"]))
    lines += ["  comes from: " + " <- ".join([row["name"], *chain]) for chain in chains(row, {row["name"].casefold()})]
    children = [r["name"] for r in table if row["name"].casefold() in (p.casefold() for p in r["parents"])]
    if children:
        lines.append("  children: " + ", ".join(children))
    return "\n".join(lines)
