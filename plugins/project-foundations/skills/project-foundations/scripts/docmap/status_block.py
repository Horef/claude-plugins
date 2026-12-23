"""The generated block of STATUS: goals, work from the plan headers, open questions and variants still to merge.

`update` fills it where STATUS holds the generated markers (removing them opts out), from tracked files only, so every clone
writes the same text: nothing from AGENTS.local.md, git state, the clock or other worktrees.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import ctx
from .ctx import BEGIN_MARK, END, GENERATED_BLOCK, git_run, replace_block
from .variants import accepted_roots, variants
from .work import QUESTION_ID, cut, goal_id, goals, is_plan_path, live_plans, open_questions, parked_plans

QUESTION_CUT = 200   # characters of a question's text in the block


def relinked(text: str, source: str) -> str:
    """Text taken from `source`, its relative Markdown links re-aimed from STATUS's folder."""
    from .archive import relink
    return relink(text, Path(source).parent, Path(ctx.CFG["status"]).parent)


def link_to(path: str) -> str:
    return os.path.relpath(path, Path(ctx.CFG["status"]).parent.as_posix()).replace(os.sep, "/")


def pipes(text: str) -> str:
    """A table cell: a `|` not escaped yet is escaped."""
    return re.sub(r"(?<!\\)\|", r"\\|", text)


def plain_title(title: str) -> str:
    """A plan's title as the text of a link: its own links reduced to their words, brackets turned into parentheses."""
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title).replace("[", "(").replace("]", ")")


def work_rows(files: list[str]) -> list:
    """The plans with a header, by the rank of the first goal each names (none or unknown last), then current before
    proposal, then `Order` (plans without one after those with), then title."""
    rank = {g: i for i, g in enumerate(goals()[0])}
    return sorted((p for p in live_plans(files) if p.header),
                  key=lambda p: (rank.get(p.serves[0], len(rank)) if p.serves else len(rank), p.status == "proposal",
                                 p.order is None, p.order or 0, p.title.casefold(), p.path))


def body(files: list[str]) -> str:
    """The block's Markdown; a part with nothing to say is left out."""
    parts, limit = [], ctx.CFG["plan_field_max"]
    if ranked := goals()[0]:
        parts.append("## Goals\n" + "\n".join(f"- {g}. {relinked(t, ctx.CFG['brief'])}".rstrip(". ") for g, t in ranked.items()))
    if rows := work_rows(files):
        who = any(p.header.get("who") for p in rows)
        table = ["| Work | Serves | Question | State | Next |" + (" Who |" if who else ""), "|---|---|---|---|---|" + ("---|" if who else "")]
        for p in rows:
            cells = [f"[{plain_title(p.title)}]({link_to(p.path)})" + (" (proposal)" if p.status == "proposal" else ""),
                     ", ".join(p.serves) or p.header.get("serves", ""), relinked(p.header.get("question", ""), p.path),
                     cut(relinked(p.header.get("state", ""), p.path), limit), cut(relinked(p.header.get("next", ""), p.path), limit)]
            cells += [p.header.get("who", "")] if who else []
            table.append("| " + " | ".join(map(pipes, cells)) + " |")
        parts.append("## Work\n" + "\n".join(table))
    if parked := parked_plans(files):
        parts.append("## Parked\n" + "\n".join(f"- [{plain_title(p.title)}]({link_to(p.path)}): {cut(relinked(p.reason, p.path), limit) or 'no reason given'}"
                                                for p in parked))
    if questions := open_questions(files)[0]:
        parts.append("## Questions waiting for an answer\n" + "\n".join(
            f"- **{q.id}** ({q.who}, since {q.date}): {cut(relinked(q.text, q.path), QUESTION_CUT)} "
            f"[{Path(q.path).name}]({link_to(q.path)})" + (f" ({q.note})" if q.note else "") for q in questions))
    if found := variants(files):
        accepted = accepted_roots()
        parts.append("## Variants to merge\n" + "\n".join(
            f"- `{v.file}`: variant of `{v.root or v.target}`" + (f": {v.difference}" if v.difference else "")
            + (f" (until {v.until})" if v.until else "") + (f", accepted by {accepted[v.root]}" if v.root in accepted else "")
            for v in sorted(found, key=lambda v: (v.root or v.target, v.file))))
    return "\n\n".join(parts)


def page(files: list[str]) -> tuple[str, str] | None:
    """(STATUS path, its text with the block filled), or None when STATUS does not ask for one."""
    path = ctx.CFG["status"]
    p = ctx.ROOT / path
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8")
    if not BEGIN_MARK.search(text) or END not in text:
        return None
    return path, replace_block(text, body(files))


def inside(text: str) -> list[str]:
    """The non-blank lines between the markers."""
    m = GENERATED_BLOCK.search(text)
    return [ln.rstrip() for ln in m.group(1).splitlines() if ln.strip()] if m else []


def current() -> list[str]:
    p = ctx.ROOT / ctx.CFG["status"]
    return inside(p.read_text(encoding="utf-8")) if p.is_file() else []


def generated_shape(line: str) -> bool:
    """True for a line that only `update` writes: the block's headings and table head, a row that links to a plan, a goal,
    question or variant bullet. An earlier update, from a header not committed yet, can have left it."""
    if line in ("## Goals", "## Work", "## Parked", "## Questions waiting for an answer", "## Variants to merge") \
            or line.startswith("| Work | Serves | Question | State | Next |"):
        return True
    if row := re.match(r"^\| \[[^\]]*\]\(([^)\s]+)\)", line):
        return is_plan_path(os.path.normpath(Path(ctx.CFG["status"]).parent / row.group(1)).replace(os.sep, "/"))
    if parked := re.match(r"^- \[[^\]]*\]\(([^)\s]+)\): ", line):
        return is_plan_path(os.path.normpath(Path(ctx.CFG["status"]).parent / parked.group(1)).replace(os.sep, "/"))
    return bool(re.match(rf"^- (?:\*\*{QUESTION_ID}\*\* \(|{goal_id()}(?:\. |$)|`[^`]+`: variant of `[^`]+`)", line))


def report_dropped(before: list[str]) -> None:
    """After `update`: when the block held text that is neither the committed block nor what was generated now (someone
    typed in it), print the lines that a person typed and that were replaced, and where they belong."""
    after = current()
    r = git_run("show", f"HEAD:./{ctx.CFG['status']}")
    committed = inside(r.stdout) if r is not None and r.returncode == 0 else []
    if before == after or before == committed:
        return
    lost = [ln for ln in before if ln not in after and ln not in committed and not re.fullmatch(r"[\s:|-]+", ln)
            and not generated_shape(ln)]
    if lost:
        print(f"{ctx.CFG['status']}: the generated block held lines that are neither committed nor generated now; update replaced them.\n"
              "If you typed them, move each to its source (State, Next, Question: the plan's header; goals: the brief; a question:\n"
              "an `Ask` line) or write it below the block:\n" + "\n".join(f"-{ln}" for ln in lost))
