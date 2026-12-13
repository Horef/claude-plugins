#!/usr/bin/env python3
"""Check mark strings against the DEVONthink text before any mark_record_text call (paper-premark, Workflow 5).

Usage: python validate_marks.py EXTRACT.json MARKS.json [--quiet] [--profile PATH]
       python validate_marks.py --palette [--profile PATH]

EXTRACT.json is the file extract_record_content saves for large results: a JSON list of {"link", "text"}
(the page index, 0-based, is the `?page=N` in `link`). A dict holding such a list is accepted too. Several
entries for one page are joined with a newline, so a page that was extracted twice shows up as duplicates.

MARKS.json is the mark spec, a JSON list (YAML is read too when PyYAML is installed) of objects:
  page     0-based page index (optional; without it the string is searched on every page)
  string   the exact text to mark, with "\\n" at line breaks
  colour   red | green | yellow | blue | ref | skim (also accepted as `kind`; only used for the summary)
  comment  the comment to attach (optional; a blue mark without one is a warning)

Each mark is checked as DEVONthink will match it: NBSP is normalised to a space in text and string, then
text.count(string) must be exactly 1 on its page and on the whole document. FAIL when the string is empty,
contains a soft hyphen (U+00AD) or `***` (DEVONthink's redaction of URLs and e-mail addresses), does not
occur, occurs more than once, or sits on a page whose text shows every line twice (phantom text layer).
Also FAIL: a string that starts or ends in the middle of a word (the highlight would cut it), and more marks of a layer than its
profile limit (red 8 in the default; the one hard limit). Warnings (no effect on the exit code): blue without comment, unknown colour, a mark that starts
with a back-reference ("Thus", "These", "We find that", ...) and has no `[Context]` comment, a comment whose tag does
not match the colour ([RED ...], [GREEN ...], [BLUE ...], [YELLOW ...], [REF] ..., [SKIM-SAFE ...]), a skim-safe
comment whose `(p.N)` is not a 1-based page at or after the mark's own page.

Prints one row per mark and a summary; when every mark would match, also the apply plan (one
mark_record_text call per colour, one at a time). Exit 0 when every mark would match, 1 when any would fail,
2 on unreadable input.

Colours come from the palette profile, not from this file. The shipped default is profile.default.md next to SKILL.md
(the owner's palette); ~/.config/paper-premark/profile.md, or the file named by --profile, replaces the layers it
lists (layer lines `- <layer>: <#RRGGBB>, <highlight|underline>[, limit <N>]`, see profile.default.md). The first
output line says which one is in use. A `limit` (the default profile gives red 8) is a hard maximum per layer and
fails the run when exceeded. A malformed profile, an unknown layer, a bad hex or markup, a hex shared by two layers,
or a --profile file that does not exist exits 2 with the line at fault; only the absence of the default
~/.config location falls back, and only to the shipped default, which is named in the first line. --palette prints
the palette in use (layer, hex, markup, limit) and exits.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

NBSP = "\u00a0"
SHY = "\u00ad"
COLOURS = {"red", "green", "yellow", "blue", "ref", "skim"}
LAYERS = ("red", "green", "yellow", "blue", "ref", "skim")  # fixed: the marking rules in SKILL.md refer to them
MARKUPS = {"highlight", "underline"}
SHIPPED_PROFILE = Path(__file__).resolve().parents[1] / "profile.default.md"
USER_PROFILE = Path("~/.config/paper-premark/profile.md")
LAYER_LINE = re.compile(r"^\s*-\s*([A-Za-z]+)\s*:\s*(.*)$")
HEX = re.compile(r"#[0-9A-Fa-f]{6}$")
TAGS = {"red": "[RED", "green": "[GREEN", "yellow": "[YELLOW", "blue": "[BLUE", "ref": "[REF]", "skim": "[SKIM-SAFE"}
BACKREF = re.compile(r"(we (find|found|show|see|observe)|thus|these|this|those|such|hence|therefore|they|in all cases)\b", re.I)
SKIM_PAGE = re.compile(r"\(p\.(\d+)\)")


class ProfileError(ValueError):
    pass


def parse_profile(path: Path, label: str) -> dict[str, dict]:
    """Read `- <layer>: <#RRGGBB>, <highlight|underline>[, limit <N>]` lines; other lines are prose and are ignored."""
    layers: dict[str, dict] = {}
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        m = LAYER_LINE.match(re.sub(r"\s#(\s.*)?$", "", raw))
        if not m:
            continue
        name, rest = m.group(1).lower(), m.group(2)
        where = f"{label} line {n}"
        if name not in LAYERS:
            raise ProfileError(f"{where}: unknown layer {name!r} (layers: {', '.join(LAYERS)})")
        if name in layers:
            raise ProfileError(f"{where}: layer {name!r} given twice")
        parts = [x.strip() for x in rest.split(",") if x.strip()]
        if len(parts) < 2 or not HEX.match(parts[0]):
            raise ProfileError(f"{where}: expected '- {name}: #RRGGBB, highlight|underline[, limit N]', got {rest.strip()!r}")
        if parts[1].lower() not in MARKUPS:
            raise ProfileError(f"{where}: markup must be highlight or underline, got {parts[1]!r}")
        limit = None
        for extra in parts[2:]:
            lm = re.fullmatch(r"limit\s+(\d+)", extra, re.I)
            if not lm or int(lm.group(1)) < 1:
                raise ProfileError(f"{where}: cannot read {extra!r} (expected 'limit N', N at least 1)")
            limit = int(lm.group(1))
        layers[name] = {"hex": parts[0].upper(), "markup": parts[1].lower(), "limit": limit}
    return layers


def load_palette(profile: Path | None = None) -> tuple[dict[str, dict], str]:
    """The palette in use and one line saying where it came from. Raises ProfileError, FileNotFoundError, OSError."""
    palette = parse_profile(SHIPPED_PROFILE, "shipped profile.default.md")
    missing = [x for x in LAYERS if x not in palette]
    if missing:
        raise ProfileError(f"shipped profile.default.md lacks the layers: {', '.join(missing)}")
    source = "shipped default (profile.default.md)"
    user = profile if profile is not None else USER_PROFILE.expanduser()
    if profile is not None or user.is_file():
        if not user.is_file():
            raise FileNotFoundError(f"profile {profile} does not exist; fix the path or drop --profile to use the shipped default")
        label = str(profile) if profile is not None else str(USER_PROFILE)
        mine = parse_profile(user, label)
        if not mine:
            raise ProfileError(f"{label}: no layer lines found (copy profile.default.md and edit it, or delete the file to use the shipped default)")
        palette.update(mine)
        kept = [x for x in LAYERS if x not in mine]
        source = f"{label}" + (f" (layers kept from the shipped default: {', '.join(kept)})" if kept else "")
        seen: dict[str, str] = {}
        for name in LAYERS:
            h = palette[name]["hex"]
            if h in seen:
                raise ProfileError(f"{label}: layers {seen[h]!r} and {name!r} share {h}; a mark could not be told apart")
            seen[h] = name
    else:
        source += f"; no {USER_PROFILE}"
    return palette, source


def show_palette(palette: dict[str, dict], source: str) -> None:
    print(f"palette: {source}")
    for name in LAYERS:
        d = palette[name]
        print(f"  {name:<7} {d['hex']}  {d['markup']:<9}" + (f"  limit {d['limit']}" if d["limit"] else ""))


def load_pages(path: Path) -> dict[int, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        if not lists:
            raise ValueError("extract is a dict without a list of {link, text}")
        data = lists[0]
    pages: dict[int, str] = {}
    for i, item in enumerate(data):
        link, text = item.get("link", ""), item.get("text", "")
        m = re.search(r"[?&]page=(\d+)", link)
        if not m:
            raise ValueError(f"entry {i} has no ?page=N in its link: {link!r}")
        page = int(m.group(1))
        pages[page] = pages[page] + "\n" + text if page in pages else text
    return {p: t.replace(NBSP, " ") for p, t in pages.items()}


def load_marks(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yml", ".yaml"}:
        import yaml  # optional dependency, only for YAML specs
        data = yaml.safe_load(raw)
    else:
        data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("mark spec must be a list of objects")
    for i, m in enumerate(data):
        if not isinstance(m, dict) or "string" not in m:
            raise ValueError(f"mark {i} needs a 'string'")
    return data


def phantom_pages(pages: dict[int, str]) -> set[int]:
    """Pages where most lines occur at least twice: the interleaved duplicate text layer."""
    bad = set()
    for p, text in pages.items():
        lines = [ln.strip() for ln in text.split("\n") if len(ln.strip()) > 12]
        if len(lines) >= 4:  # a short supplement page doubled has only a handful of long lines
            c = Counter(lines)
            if sum(1 for ln in lines if c[ln] > 1) / len(lines) > 0.6:
                bad.add(p)
    return bad


def word_cut(text: str, s: str) -> str:
    """'starts mid-word' / 'ends mid-word' when the single occurrence of s in text touches a letter on that side."""
    i = text.find(s)
    if i < 0:
        return ""
    cuts = []
    if s[0].isalpha() and i > 0 and text[i - 1].isalpha():
        cuts.append("starts mid-word")
    j = i + len(s)
    if s[-1].isalpha() and j < len(text) and text[j].isalpha():
        cuts.append("ends mid-word")
    return " and ".join(cuts)


def comment_warnings(i: int, m: dict, colour: str, s: str) -> list[str]:
    comment = str(m.get("comment") or "").strip()
    page = m.get("page")
    out = []
    if colour in {"red", "green", "yellow", "blue"} and BACKREF.match(s.strip()) and not comment.startswith("[Context]"):
        out.append(f"mark {i}: starts with a back-reference ({s.strip().split(chr(10))[0][:24]!r}); mark its referent too "
                   "or start the comment with [Context] and restate it")
    if comment and colour in TAGS and not comment.upper().startswith(TAGS[colour]):
        out.append(f"mark {i}: {colour} comment should start with {TAGS[colour]}{'' if colour == 'ref' else ' ...'}")
    if colour == "skim" and page is not None:
        for n in map(int, SKIM_PAGE.findall(comment)):
            if n < page + 1:
                out.append(f"mark {i}: comment says p.{n} but the mark is on page index {page} = PDF page {page + 1} "
                           "(comment pages are 1-based)")
    return out


def check(pages: dict[int, str], marks: list[dict], limits: dict[str, int]) -> tuple[list[tuple], list[str]]:
    """limits: layer name -> hard maximum number of marks of that layer (from the palette profile)."""
    phantom = phantom_pages(pages)
    rows, warnings = [], []
    counts: Counter = Counter()
    for i, m in enumerate(marks, 1):
        s = str(m["string"]).replace(NBSP, " ")
        page = m.get("page")
        colour = str(m.get("colour", m.get("kind", ""))).lower()
        problems = []
        counts[colour] += 1
        if colour and colour not in COLOURS:
            warnings.append(f"mark {i}: unknown colour {colour!r}")
        if colour == "blue" and not str(m.get("comment") or "").strip():
            warnings.append(f"mark {i}: blue mark without a 'what to do' comment")
        if not s.strip():
            problems.append("empty string")
        if SHY in s:
            problems.append("soft hyphen (split around it)")
        if "***" in s:
            problems.append("*** redaction (end before it or start after it)")
        warnings.extend(comment_warnings(i, m, colour, s))
        if not problems:
            if page is not None and page not in pages:
                problems.append(f"page {page} not in the extract")
            else:
                scope = [page] if page is not None else sorted(pages)
                on_page = sum(pages[p].count(s) for p in scope)
                total = sum(t.count(s) for t in pages.values())
                elsewhere = sorted(p for p, t in pages.items() if p not in scope and s in t)
                if on_page == 0:
                    hint = f"; found on page {', '.join(map(str, elsewhere))}" if elsewhere else ""
                    if any(SHY in pages[p] for p in scope):
                        hint += "; page text has soft hyphens"
                    problems.append("not found" + hint)
                elif on_page > 1:
                    problems.append(f"occurs {on_page}x on the page")
                elif total > 1:
                    problems.append(f"occurs {total}x in the document (also page {', '.join(map(str, elsewhere))})")
                else:
                    cut = word_cut(next(pages[p] for p in scope if s in pages[p]), s)
                    if cut:
                        problems.append(cut + " (extend or trim to whole words)")
                if page is not None and page in phantom:
                    problems.append("phantom text layer on this page (every line twice)")
        rows.append((i, "-" if page is None else page, colour or "-", "; ".join(problems), s))
    for layer, limit in limits.items():
        if counts[layer] > limit:
            warnings.append(f"{counts[layer]} {layer} marks (limit {limit}, the profile's hard limit: this fails)")
    return rows, warnings


def preview(s: str, n: int = 48) -> str:
    s = s.replace("\n", "\\n")
    return s if len(s) <= n else s[: n - 1] + "…"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate mark strings against a DEVONthink extract.")
    ap.add_argument("extract", type=Path, nargs="?")
    ap.add_argument("marks", type=Path, nargs="?")
    ap.add_argument("--profile", type=Path, help="palette profile to use instead of ~/.config/paper-premark/profile.md")
    ap.add_argument("--palette", action="store_true", help="print the palette in use and where it came from, then exit")
    ap.add_argument("--quiet", action="store_true", help="print only failing rows and the summary")
    args = ap.parse_args(argv)
    try:
        palette, source = load_palette(args.profile)
    except (ProfileError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if args.palette:
        show_palette(palette, source)
        return 0
    if not (args.extract and args.marks):
        ap.error("EXTRACT.json and MARKS.json are required (or use --palette)")
    limits = {n: d["limit"] for n, d in palette.items() if d["limit"]}
    try:
        pages = load_pages(args.extract)
        marks = load_marks(args.marks)
    except Exception as e:  # unreadable input is a distinct exit code
        print(f"error: {e}", file=sys.stderr)
        return 2
    rows, warnings = check(pages, marks, limits)
    failed = [r for r in rows if r[3]]
    over_limit = any(sum(1 for r in rows if r[2] == n) > lim for n, lim in limits.items())
    print(f"palette: {source}")
    print(f"{'#':>3} {'page':>4} {'colour':<7} {'result':<6} string")
    for i, page, colour, problem, s in rows:
        if problem or not args.quiet:
            print(f"{i:>3} {page!s:>4} {colour:<7} {'FAIL' if problem else 'ok':<6} {preview(s)}" + (f"  <- {problem}" if problem else ""))
    for w in warnings:
        print(f"warning: {w}")
    print(f"{len(rows) - len(failed)}/{len(rows)} marks would match; {len(failed)} would fail; {len(pages)} pages in the extract")
    if rows and not failed and not over_limit:
        per = Counter(colour for _, _, colour, _, _ in rows)
        print(f"apply: {len(per)} mark_record_text calls ({', '.join(f'{"no colour" if c == "-" else c} {n}' for c, n in per.items())}), one at a time: "
              "wait for each result before the next (parallel calls on one PDF fail with 'saving failed')")
    return 1 if failed or over_limit else 0


if __name__ == "__main__":
    sys.exit(main())
