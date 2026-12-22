"""Existing code that shares a text's purpose words: public modules, functions and classes, ranked for `find` and `finish`.

A unit is scored by the cosine of IDF-weighted word stems over its path, name, signature and the start of its docstring
(Python, through ast) or its file header and exported names (other languages, by simple patterns). A file that does not
parse or read is left out: `check` already reports it."""
from __future__ import annotations

import ast
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

from . import ctx
from .ctx import CODE_EXT, tracked_files, under
from .lang_py import FUNC, block_comment_summary, is_test_file
from .pack import PACK_STOP, words_of


# words that say nothing about what code is for: extensions, Python's own, and the commonest English ones
STOP = PACK_STOP | set("py sh js ts self cls return none true false str int float bool list dict tuple arg args kwarg kwargs np "
                       "array def class not no if when than which each one per at as it its or an by be".split())
DOC_CHARS = 500   # the start of a docstring or header says what a thing is for; the rest is detail
EXPORTS = {   # names other code can use, per language: enough to find them, not to parse the language
    ".js": r"^(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\*?|class)\s+([A-Za-z_$][\w$]*)|^export\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)",
    ".sh": r"^(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\s*\)",
    ".go": r"^func\s+(?:\([^)]*\)\s*)?([A-Z]\w*)|^type\s+([A-Z]\w*)",
    ".rs": r"^\s*pub\s+(?:async\s+)?(?:fn|struct|enum|trait)\s+(\w+)",
    ".r": r"^([A-Za-z.][\w.]*)\s*(?:<-|=)\s*function\b",
    ".jl": r"^(?:function|struct|mutable struct|macro)\s+([A-Za-z_]\w*)",
    ".ps1": r"^\s*function\s+([\w-]+)",
    ".java": r"^\s*public\s+(?:(?:static|final|abstract)\s+)*(?:class|interface|enum|record)\s+(\w+)",
    ".m": r"^\s*function\s+(?:[^=\n]*=\s*)?(\w+)",
    ".c": r"^(?:struct|class)\s+(\w+)\s*\{|^(?!static\b)[A-Za-z_][\w\s\*:<>,&]*?\b([A-Za-z_]\w*)\s*\([^;]*$",
}
for _ext, _same in ((".ts", ".js"), (".tsx", ".js"), (".jsx", ".js"), (".R", ".r"), (".cpp", ".c"), (".h", ".c")):
    EXPORTS[_ext] = EXPORTS[_same]


class Unit(NamedTuple):
    path: str
    line: int
    name: str
    summary: str
    bag: Counter
    kind: str      # "module", "def" or "class"
    text: str      # signature words and the start of its docstring or header


def terms(text: str) -> list[str]:
    return [w for w in words_of(text) if w not in STOP]


def bag_of(path: str, name: str, text: str) -> Counter:
    """The words of one unit: its path, its name twice (it says the most) and its description."""
    return Counter(terms(f"{path.replace('/', ' ')} {name} {name} {text[:DOC_CHARS]}"))


def first_line(doc: str) -> str:
    return next((ln.strip() for ln in doc.strip().splitlines()), "")


def python_units(path: str, source: str) -> list[Unit]:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    doc = ast.get_docstring(tree) or ""
    stem = Path(path).stem if Path(path).stem != "__init__" else Path(path).parent.name
    out = [Unit(path, 1, stem, first_line(doc), bag_of(path, stem, doc), "module", doc[:DOC_CHARS])]
    for node in tree.body:
        if not isinstance(node, (*FUNC, ast.ClassDef)) or node.name.startswith("_"):
            continue
        doc = ast.get_docstring(node) or ""
        if isinstance(node, ast.ClassDef):
            extra = " ".join([ast.unparse(b) for b in node.bases]
                             + [n.name for n in node.body if isinstance(n, FUNC) and not n.name.startswith("_")])
            kind = "class"
        else:
            a = node.args
            extra = " ".join(x.arg for x in (*a.posonlyargs, *a.args, *a.kwonlyargs))
            kind = "def"
        out.append(Unit(path, node.lineno, node.name, first_line(doc), bag_of(path, node.name, f"{extra} {doc[:DOC_CHARS]}"), kind,
                        f"{extra} {doc[:DOC_CHARS]}"))
    return out


def header_text(lines: list[str]) -> str:
    """The leading comment of a non-Python file, markers removed, up to DOC_CHARS characters."""
    out, size, block = [], 0, False
    for ln in lines:
        s = ln.strip()
        if s.startswith("#!") or not s and not out:
            continue
        if block or s.startswith("/*"):
            block = "*/" not in s
            s = re.sub(r"^/?\*+!?\s?|\*+/.*$", "", s)
        elif m := re.match(r"^(?:#+|/{2,}|--+|%+|;+)\s?(.*)", s):
            s = m.group(1)
        else:
            break
        out.append(s.strip())
        size += len(s)
        if size > DOC_CHARS:
            break
    return "\n".join(x for x in out if x)


def other_units(path: str, source: str) -> list[Unit]:
    lines = source.splitlines()
    head = header_text(lines)
    summary = block_comment_summary(lines) if lines and lines[0].lstrip().startswith("/*") else first_line(head)
    stem = Path(path).stem
    found = []
    if pattern := EXPORTS.get(Path(path).suffix):
        rx = re.compile(pattern)
        for n, ln in enumerate(lines, 1):
            if (m := rx.match(ln)) and (name := next((g for g in m.groups() if g), None)):
                above = lines[n - 2].strip() if n > 1 else ""
                c = re.match(r"^(?:#+|/{2,}|--+|%+|;+|/\*+|\*+)\s?(.*?)\s*(?:\*+/)?$", above)
                found.append((n, name, c.group(1) if c else ""))
    names = " ".join(name for _n, name, _c in found)
    return [Unit(path, 1, stem, summary, bag_of(path, stem, f"{head[:DOC_CHARS]} {names}"), "module", f"{head[:DOC_CHARS]} {names}"),
            *(Unit(path, n, name, note, bag_of(path, name, note), "def", note) for n, name, note in found)]


def source_units(path: str, source: str) -> list[Unit]:
    return python_units(path, source) if path.endswith(".py") else other_units(path, source)


def code_files(files: list[str]) -> list[str]:
    """The code worth offering for reuse: not archived, and not the project's installed copy of docmap."""
    return [f for f in files if Path(f).suffix in CODE_EXT and not under(f, ctx.CFG["archive_dir"])
            and not (f == "tools/docmap.py" or under(f, "tools/docmap"))]


class Index:
    """The units of a set of code files (default: this repository's tracked ones), ready to be ranked many times."""

    def __init__(self, files: list[str] | None = None, root: Path | None = None):
        root = root or ctx.ROOT
        self.units: list[Unit] = []
        for f in code_files(tracked_files() if files is None else files):
            try:
                source = (root / f).read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            self.units += source_units(f, source)
        df = Counter(w for u in self.units for w in u.bag)
        self.idf = {w: math.log((len(self.units) + 1) / n) for w, n in df.items()}   # +1: a word in every unit still counts
        self.postings: dict[str, list[tuple[int, float]]] = defaultdict(list)
        for i, u in enumerate(self.units):
            for w, weight in self.vector(u.bag).items():
                self.postings[w].append((i, weight))

    def vector(self, bag: Counter) -> dict[str, float]:
        v = {w: (1 + math.log(n)) * self.idf[w] for w, n in bag.items() if w in self.idf}
        z = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / z for w, x in v.items()}

    def rank(self, query, exclude=()) -> list[tuple[float, Unit]]:
        """(score, unit) for every unit sharing a word with `query` (text, or a unit's bag), best first. `exclude` holds
        paths, and (path, name) pairs, to leave out."""
        bag = query if isinstance(query, Counter) else Counter(terms(query))
        score: dict[int, float] = defaultdict(float)
        for w, x in self.vector(bag).items():
            for i, y in self.postings[w]:
                score[i] += x * y
        skip = set(exclude)
        out = [(s, self.units[i]) for i, s in score.items()
               if s > 0 and self.units[i].path not in skip and (self.units[i].path, self.units[i].name) not in skip]
        return sorted(out, key=lambda x: (-x[0], x[1].path, x[1].line))


def rank(query_text: str, exclude=(), files: list[str] | None = None, root: Path | None = None) -> list[tuple[float, str, int, str, str]]:
    """[(score, path, line, name, summary)] of the units that share a word with `query_text`, best first."""
    return [(s, u.path, u.line, u.name, u.summary) for s, u in Index(files, root).rank(query_text, exclude)]


def is_test_unit(u: Unit) -> bool:
    return is_test_file(u.path)
