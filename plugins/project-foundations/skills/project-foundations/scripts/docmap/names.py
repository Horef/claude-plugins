"""Names (`docs/NAMES.md`): what each thing is called, what it comes from and where it is recorded; check warnings and `get NAME`.

A `Name` cell may hold several names, comma-separated; each is found by itself, in any case."""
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
    {line, name, names, what, parents, outside, recorded}; `name` is the cell, `names` the names in it (split at commas outside
    parentheses and not inside a number). From = other names, comma-separated; quoted text is a thing from outside."""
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
        aliases = [a for x in re.split(r"(?:(?<!\d),|,(?!\d))(?![^()]*\))", name) if (a := plain(x))]
        out.append({"line": n, "name": name, "names": aliases, "what": row.get("what it is", "").strip(), "parents": parents,
                    "outside": outside, "recorded": recorded})
    return out


def key(text: str) -> str:
    """A name as it is compared: without case, spaces collapsed."""
    return " ".join(text.split()).casefold()


def by_name(table: list[dict]) -> dict[str, dict]:
    """{name as compared: its row}, the first row winning; a cell of several names is found whole too."""
    out = {}
    for r in table:
        for name in [*r["names"], r["name"]]:
            out.setdefault(key(name), r)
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
    f, rows, first, twice = ctx.CFG["names"], by_name(table), {}, []
    for r in table:
        for name in {key(x): x for x in r["names"]}.values():
            if (seen := first.setdefault(key(name), r)) is not r:
                twice.append(f"{name} (lines {seen['line']} and {r['line']})")
    unknown = [f"{r['name']} from {p} (line {r['line']})" for r in table for p in r["parents"] if key(p) not in rows]
    cycles, done = [], set()

    def walk(r: dict, path: list[dict]) -> None:
        if any(x is r for x in path):
            ring = path[next(i for i, x in enumerate(path) if x is r):]
            cycles.append(" <- ".join(x["name"] for x in [*ring, r]))
            done.update(x["line"] for x in ring)
            return
        if r["line"] in done:
            return
        for p in r["parents"]:
            if key(p) in rows:
                walk(rows[key(p)], [*path, r])
        done.add(r["line"])

    for r in table:
        walk(r, [])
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
    rows = by_name(table)
    row = rows.get(key(name))
    if not row:
        return None

    def chains(r: dict, seen: set[int]) -> list[list[str]]:
        out = [[f'"{x}" (outside)'] for x in r["outside"]]
        for p in r["parents"]:
            parent = rows.get(key(p))
            if not parent or parent["line"] in seen:
                out.append([p + (" (cycle)" if parent else " (no row)")])
            else:
                out += [[parent["name"], *rest] for rest in chains(parent, seen | {parent["line"]})] or [[parent["name"]]]
        return out

    lines = [f"--- {ctx.CFG['names']}:{row['line']}", f"{row['name']} \u2014 {row['what']}"]
    if row["recorded"]:
        lines.append("  recorded in: " + ", ".join(row["recorded"]))
    lines += ["  comes from: " + " <- ".join([row["name"], *chain]) for chain in chains(row, {row["line"]})]
    children = [r["name"] for r in table if any((x := rows.get(key(p))) and x["line"] == row["line"] for p in r["parents"])]
    if children:
        lines.append("  children: " + ", ".join(children))
    return "\n".join(lines)


def names_containing(part: str) -> str | None:
    """The rows with a name that contains `part`, one line each, for a `get` that names none exactly; None when none does."""
    wanted = key(part)
    hits = [r for r in name_rows() if wanted and any(wanted in key(n) for n in r["names"])]
    if not hits:
        return None
    return "\n".join([f"no name is exactly {part!r}; rows that contain it (`get` one by a whole name):"]
                     + [f"  {ctx.CFG['names']}:{r['line']} {r['name']} \u2014 {r['what'][:100]}" for r in hits])
