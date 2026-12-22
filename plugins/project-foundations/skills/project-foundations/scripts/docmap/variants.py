"""Declared variants: code files whose header says they copy another with a difference, counted per original.

A header doc (module docstring or header comment) may hold a line of the form "Variant of: <repo path or path:name>
(<difference>; until <date or event>)". The original of a chain of such lines is its root; a root with more than one
variant fails `check` until they are merged or an accepted decision says "Accepts variants of: <root>".
"""
from __future__ import annotations

import ast
import datetime
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import ctx
from .ctx import CODE_EXT, DATE, listed, under
from .work import BOLD, id_entries


DECLARED = re.compile(rf"^\s*(?:[-*+]\s+)?{BOLD}Variant of{BOLD}\s*:{BOLD}\s*(.*)$", re.I)
ACCEPTS = re.compile(rf"^\s*(?:[-*+]\s+)?{BOLD}Accepts variants of{BOLD}\s*:{BOLD}\s*(.*)$", re.I)
COMMENT = re.compile(r"^(?:#+|//+!?|--|%+|;+|<#|\*(?!/))\s?")


@dataclass
class Variant:
    file: str
    line: int
    target: str                       # as declared: a path or path:name
    difference: str
    until: str
    root: str = ""                    # "" when the chain cannot be followed
    problem: str = ""

    @property
    def path(self) -> str:
        return self.target.partition(":")[0]


def header_doc(path: str, text: str) -> list[str]:
    """The lines of a file's header: its leading comment block, and for Python its module docstring too."""
    out, block = [], False
    for ln in text.splitlines():
        s = ln.strip()
        if block:
            block = "*/" not in s
            out.append(COMMENT.sub("", s.partition("*/")[0].strip()))
        elif s.startswith("/*"):
            block = "*/" not in s[2:]
            out.append(s[2:].partition("*/")[0].lstrip("*! ").strip())
        elif s.startswith("#!") or not s:
            out.append("")
        elif COMMENT.match(s):
            out.append(COMMENT.sub("", s))
        else:
            break
    if path.endswith(".py"):
        try:
            out += ["", *(ast.get_docstring(ast.parse(text)) or "").splitlines()]
        except (SyntaxError, ValueError):
            pass   # `check` reports a file that does not parse
    return out


def declared_in(path: str) -> list[Variant]:
    try:
        text = (ctx.ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    if "variant of" not in text.lower():
        return []
    lines, out = header_doc(path, text), []
    for i, ln in enumerate(lines):
        if not (m := DECLARED.match(ln)):
            continue
        value = m.group(1)
        for more in lines[i + 1:]:   # the parentheses may wrap
            if not more.strip() or value.count("(") == value.count(")") and "(" in value:
                break
            if "(" not in value and not more.strip().startswith("("):
                break
            value += " " + more.strip()
        words = value.split()
        target = words[0].strip("`'\".,;").removeprefix("./") if words else ""
        if not target or target.startswith("<"):   # a template's placeholder
            continue
        inside = value[value.find("(") + 1:value.rfind(")")] if "(" in value and ")" in value else ""
        parts = re.split(r"\buntil\b", inside, maxsplit=1, flags=re.I)
        line = next((n for n, raw in enumerate(text.splitlines(), 1) if "variant of" in raw.lower() and words[0] in raw), 1)
        out.append(Variant(path, line, target, parts[0].strip(" ;,.:-"), parts[1].strip(" ;,.:") if len(parts) > 1 else "", ""))
    return out


def defines(path: str, name: str) -> bool:
    """True when the file defines `name` (Python: a function, class or Class.method; other languages: the word is there)."""
    try:
        text = (ctx.ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    if not path.endswith(".py"):
        return bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text))
    try:
        nodes = ast.parse(text).body
    except (SyntaxError, ValueError):
        return False
    for part in name.split("."):
        node = next((n for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == part), None)
        if node is None:
            return False
        nodes = node.body
    return True


def variants(files: list[str]) -> list[Variant]:
    """Every declaration in a code file, its root worked out along the chain, or the problem that stops that."""
    found = [v for f in files if Path(f).suffix in CODE_EXT and not under(f, ctx.CFG["archive_dir"]) for v in declared_in(f)]
    by_file, known = defaultdict(list), set(files)
    for v in found:
        by_file[v.file].append(v)
    for v in found:
        cur, seen = v, {v.file}
        while True:
            path, _, name = cur.target.partition(":")
            if path not in known:
                v.problem = f"{path} does not exist"
                break
            if name and not defines(path, name):
                v.problem = f"{path} defines no {name}"
                break
            if path == cur.file:
                if not name:
                    v.problem = "a variant of itself (a cycle)"
                else:
                    v.root = cur.target
                break
            if path in seen:
                v.problem = f"a cycle through {path}"
                break
            seen.add(path)
            following = next((x for x in by_file.get(path, ()) if x.path != path), None)
            if following is None:
                v.root = cur.target
                break
            cur = following
    return found


def accepted_roots() -> dict[str, str]:
    """{root: id of the accepted decision that allows several variants of it}."""
    out = {}
    for e in id_entries():
        if not e.accepted:
            continue
        for ln in e.lines:
            if m := ACCEPTS.match(ln):
                for word in re.split(r"[,;\s]+", re.sub(r"\([^)]*\)", "", m.group(1))):
                    if word := word.strip("`'\".").removeprefix("./"):
                        out[word] = e.id
    return out


# Key phrases for check.py's warning groups (see work.py)
OWNER_TEXT = r"past their until date"
KEPT_TEXT = r"Variant of line\(s\) that cannot"


def findings(files: list[str], every: bool) -> tuple[list[str], list[str]]:
    """(errors, warnings) over the declared variants; silent in a project that declares none."""
    found = variants(files)
    if not found:
        return [], []
    errors, warnings, today = [], [], datetime.date.today().isoformat()
    bad = []
    for v in found:
        why = [v.problem] if v.problem else []
        why += [f"no {what}" for what, value in (("difference", v.difference), ("until", v.until)) if not value]
        if why:
            bad.append(f"{v.file}:{v.line} ({', '.join(why)})")
    if bad:
        warnings.append(f"{len(bad)} Variant of line(s) that cannot be followed or lack something (write `Variant of: <path> "
                        f"(<what differs>; until <date or event>)`): {listed(bad, every)}")
    roots = defaultdict(set)
    for v in found:
        if v.root:
            roots[v.root].add(v.file)
    accepted = accepted_roots()
    for root, copies in sorted(roots.items()):
        if len(copies) > 1 and root not in accepted:
            errors.append(f"{root} has {len(copies)} variants ({', '.join(sorted(copies))}): merge them into one implementation, "
                          f"or record an accepted decision with `Accepts variants of: {root}`")
    due = [f"{v.file} (until {m.group(1)})" for v in found if (m := DATE.search(v.until)) and m.group(1) < today]
    if due:
        warnings.append(f"{len(due)} variant(s) past their until date (merge them with their original, or set a new date): "
                        f"{listed(due, every)}")
    return errors, warnings
