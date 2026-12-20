#!/usr/bin/env python3
"""Check a front-door README for the parts docs-for-people step 3 requires.

Checks: a title, a first description line under 120 characters, a Prerequisites section, a first-commands section
whose first code block holds one to three commands, a Next section with at least one link, relative links that
exist, and a length limit. Exit 0 when it passes, 1 on a problem, 2 on a usage error. It cannot judge whether a
newcomer understands the page; the reader loop (step 5) does that.

Usage: readme_check.py README.md --max-lines N
"""
import argparse
import re
import sys
from pathlib import Path

FIRST_LINE_MAX = 120  # Standard Readme's short-description limit (references/research.md, section 2)
MAX_COMMANDS = 3      # the skill's rule: the first three commands
HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FIRST_COMMANDS = re.compile(r"first\s+(three|3|steps|commands)|quick\s*start|get(ting)?\s+started", re.I)
PREREQS = re.compile(r"prerequisite|requirement|before you start|you need", re.I)
NEXT = re.compile(r"^(next|what next|next steps|more|learn more|documentation|docs)\b", re.I)


def sections(lines):
    """[(level, title, start, end)] for each heading, end exclusive; headings inside code fences are ignored."""
    heads, fence = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```") or line.lstrip().startswith("~~~"):
            fence = not fence
            continue
        m = None if fence else HEADING.match(line)
        if m:
            heads.append((len(m.group(1)), m.group(2), i))
    out = []
    for k, (lvl, title, start) in enumerate(heads):
        end = next((s for l2, _, s in heads[k + 1:] if l2 <= lvl), len(lines))
        out.append((lvl, title, start, end))
    return out


def first_code_block(lines):
    """Lines of the first fenced code block in lines, or None."""
    inside, body = False, []
    for line in lines:
        if line.lstrip().startswith("```") or line.lstrip().startswith("~~~"):
            if inside:
                return body
            inside = True
            continue
        if inside:
            body.append(line)
    return None


def commands(block):
    """Commands in a shell block: non-empty, non-comment lines; a line ending in a backslash continues the command."""
    out, cont = [], False
    for line in block:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if not cont:
            out.append(s)
        cont = s.endswith("\\")
    return out


def description_line(lines, title_idx):
    """The first non-empty line after the title that is not a heading, a Status line, a badge or an HTML comment."""
    for line in lines[title_idx + 1:]:
        s = line.strip()
        if not s or s.startswith("<!--") or s.lower().startswith("status:") or s.startswith("[![") or s.startswith("!["):
            continue
        if HEADING.match(s):
            return None
        return s
    return None


def check(path: Path, max_lines: int):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    problems = []
    secs = sections(lines)
    titles = [s for s in secs if s[0] == 1]
    if not titles:
        problems.append("no title: the README needs a '# <name>' heading first")
        title_idx = -1
    else:
        title_idx = titles[0][2]
    desc = description_line(lines, title_idx)
    if desc is None:
        problems.append("no description line under the title: say what it does in one line")
    else:
        first = re.split(r"(?<=[.!?])\s+", desc)[0]
        if len(first) > FIRST_LINE_MAX:
            problems.append(f"first description sentence is {len(first)} characters; keep it under {FIRST_LINE_MAX}")
    sub = [s for s in secs if s[0] >= 2]
    if not any(PREREQS.search(t) for _, t, _, _ in sub):
        problems.append("no Prerequisites section (interpreter, accounts, hardware, and how to check each)")
    fc = [s for s in sub if FIRST_COMMANDS.search(s[1])]
    if not fc:
        problems.append("no first-commands section (e.g. '## First three commands')")
    else:
        _, t, a, b = fc[0]
        block = first_code_block(lines[a + 1:b])
        if block is None:
            problems.append(f"section '{t}' has no code block with the commands")
        else:
            n = len(commands(block))
            if n == 0:
                problems.append(f"section '{t}': the code block holds no command")
            elif n > MAX_COMMANDS:
                problems.append(f"section '{t}': {n} commands in the first block; at most {MAX_COMMANDS} "
                                "(move the rest to a guide page, or shorten the tool's first job)")
        pre = [s for s in sub if PREREQS.search(s[1])]
        if pre and pre[0][2] > a:
            problems.append("Prerequisites come after the first commands; put them before")
    nx = [s for s in sub if NEXT.search(s[1])]
    if not nx:
        problems.append("no Next section: link the reader's next needs to guide pages")
    elif not LINK.search("\n".join(lines[nx[0][2]:nx[0][3]])):
        problems.append(f"section '{nx[0][1]}' has no links")
    for target in LINK.findall(text):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
            continue
        rel = target.split("#", 1)[0]
        if rel and not (path.parent / rel).exists():
            problems.append(f"link to a missing file: {target}")
    if len(lines) > max_lines:
        problems.append(f"{len(lines)} lines; the front door should fit one screen (--max-lines {max_lines}). "
                        "Move detail to the guide")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("readme", type=Path)
    ap.add_argument("--max-lines", type=int, required=True,
                    help="length limit; SKILL.md step 3 suggests about 60, one screen")
    a = ap.parse_args(argv)
    if not a.readme.is_file():
        print(f"error: {a.readme} is not a file; pass the README's path", file=sys.stderr)
        return 2
    problems = check(a.readme, a.max_lines)
    for p in problems:
        print(f"{a.readme}: {p}")
    if not problems:
        print(f"{a.readme}: ok (title, short description, prerequisites, at most {MAX_COMMANDS} first commands, "
              "next links, links resolve)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
