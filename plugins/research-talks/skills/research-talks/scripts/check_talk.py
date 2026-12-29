#!/usr/bin/env python3
"""Check a talk made from the template before each version. Standard library only; changes nothing.

    python3 check_talk.py talk.tex [--minutes 30]

Reads the .tex, every \\defnum in the *.tex files beside it, and talk.log.
FAIL (exit 1): a number without a source, or on a slide but in no file; a value that still waits (\\waits); a digit typed in a title or on
a slide outside \\num, \\lit, \\src and \\ref (main part only; a year passes only as in "(1999)", "Palmer, 1999."); a slide of the main part
without minutes or without \\say; more minutes than --minutes, slides marked `discussion` not counted; no log, or an error, an overfull
box or a title that is too long in it.
LIST (a person looks, exit 0): numbers by source, so that each source can be opened again; numbers on no slide; digits typed on
back-up slides and in \\say; quotations, which must be the source's own words; slides without a \\src line. What it cannot see: a number that has a newer value somewhere, a
number drawn inside a picture, a claim stronger than its source, a page that looks wrong.
"""
import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

LENGTH = r"-?[\d.]+\s*(?:mm|cm|pt|ex|em|in)\b"
YEAR = r"(?:(?<=\()|(?<=, )|(?<=al\. ))(?:1[5-9]|20)\d\d[a-z]?(?=[),.;}]|\s*$)"


def group(text, i):
    """End of the {...} that opens at text[i] (index after the closing brace)."""
    depth = 0
    for j in range(i, len(text)):
        if text[j] in "{}" and text[j - 1] != "\\":
            depth += 1 if text[j] == "{" else -1
            if depth == 0:
                return j + 1
    raise SystemExit(f"FAIL  a brace that opens near {text[i:i + 50]!r} is never closed")


def cut(text, names):
    """The text without \\name[..]{..} for every name (one argument), newlines kept so that line numbers hold."""
    pattern = re.compile(r"\\(?:" + "|".join(names) + r")\*?(?:<[^>]*>)?(?:\[[^\]]*\])?\s*(?=\{)")
    out, i = [], 0
    while m := pattern.search(text, i):
        end = group(text, m.end())
        out += [text[i:m.start()], " ", "\n" * text.count("\n", m.start(), end)]
        i = end
    return "".join(out) + text[i:]


def argument(text, name):
    m = re.search(r"\\" + name + r"\s*(?=\{)", text)
    return text[m.end() + 1:group(text, m.end()) - 1] if m else None


def digits_in(t):
    """(line offset, digits) of the numbers left when formulas, lengths, years and colour mixes are taken out."""
    t = re.sub(r"\$[^$]*\$|" + LENGTH + r"|![\d.]+", " ", t)
    t = re.sub(YEAR, " ", t, flags=re.M)
    return [(t.count("\n", 0, m.start()), m[0].rstrip(".,")) for m in re.finditer(r"(?<![\w.\\#])\d[\d.,]*(?!\w)", t)]


def typed(body):
    """(line offset, digits) typed by hand in a slide's body."""
    t = cut(body, ["say", "src", "num", "numu", "rawnum", "lit", "ref", "plot", "pic", "film", "vspace", "hspace", "includegraphics", "tablerows",
                   "slidemark", "definecolor", "color", "input", "valuebar"])
    t = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", lambda m: "\n" * m[0].count("\n") + " ".join(nodes(m[0])), t, flags=re.S)
    t = re.sub(r"\\begin\{(?:column\*|tabular|minipage)\}(?:\[[^\]]*\])?|\\(?:only|uncover|onslide|visible|alt|item)<[^>]*>|\\fontsize\{[\d.]+\}\{[\d.]+\}|"
               r"\\multicolumn\{\d+\}|\\renewcommand\\arraystretch\{[\d.]+\}|\\\\\[[^\]]*\]", " ", t)
    return digits_in(t)


def nodes(picture):
    """The words of \\node ... {words}; in a drawing."""
    for m in re.finditer(r"\\node\b|(?<=\s|\)|\])node\b", picture):
        end = picture.find("{", m.end())
        while end > 0 and (picture[m.end():end].count("[") > picture[m.end():end].count("]") or picture[m.end():end].count("(") > picture[m.end():end].count(")")):
            end = picture.find("{", group(picture, end))
        if end > 0:
            yield picture[end + 1:group(picture, end) - 1]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("tex", type=Path)
    ap.add_argument("--minutes", type=float, help="the time for the talk itself, questions not counted")
    a = ap.parse_args()
    raw = re.sub(r"(?m)(?<!\\)%.*$", "", a.tex.read_text(encoding="utf-8"))
    if "\\begin{document}" not in raw:
        raise SystemExit(f"FAIL  {a.tex} has no \\begin{{document}}: give the main file of the talk")
    start = raw.index("\\begin{document}")
    numbers, bad = {}, []
    for f in sorted(a.tex.parent.glob("*.tex")):
        for name, value, unit, source, date in re.findall(r"(?m)^\s*\\defnum\{(.*?)\}\{(.*?)\}\{(.*?)\}\{(.*?)\}\{(.*?)\}", f.read_text(encoding="utf-8")):
            numbers[name] = (value, unit, source.strip(), date.strip(), f.name)
            if not source.strip():
                bad.append(f"{f.name}: number '{name}' has no source")
            if "\\waits" in value:
                bad.append(f"{f.name}: number '{name}' still waits for its value")
    slides, section = [], ""
    for m in re.finditer(r"\\section\{([^}]*)\}|\\topic\{([^}]*)\}|\\begin\{slide\}(?:\[([^\]]*)\])?\s*(?=\{)", raw[start:]):
        at = start + m.start()
        if m[1] or m[2]:
            section = m[1] or m[2]
            continue
        t_end = group(raw, start + m.end())
        end = raw.find("\\end{slide}", t_end)
        minutes = re.search(r"minutes\s*=\s*([\d.]+)", m[3] or "")
        slides.append(dict(title=raw[start + m.end() + 1:t_end - 1], body=raw[t_end:end], line=raw.count("\n", 0, t_end) + 1, minutes=float(minutes[1]) if minutes else None, discussion=bool(re.search(r"(?:^|,)\s*discussion\s*(?:,|$)", m[3] or "")),
                           backup=bool(re.search(r"back-?up|appendix|extra", section, re.I)), titleline=raw.count("\n", 0, at) + 1))
    if not slides:
        raise SystemExit("FAIL  no \\begin{slide} found: this check reads talks made from the research-talks template")
    loose, spoken = [], []
    used = set(re.findall(r"\\(?:num|numu|rawnum)\{([^#}\\]+)\}", raw)) | {n for n in numbers if f"{{{n}}}" in raw}
    bad += [f"'{n}' is used, but no file defines it" for n in sorted(used - set(numbers))]
    for k, s in enumerate(slides, 1):
        where = f"slide {k} (line {s['titleline']})"
        spoken += [f"{k}: {x}" for _, x in digits_in(cut(argument(s["body"], "say") or "", ["num", "numu", "lit", "ref"]))]
        for off, digits in [(0, x) for _, x in digits_in(cut(s["title"], ["num", "numu", "lit"]))] + typed(s["body"]):
            if s["backup"]:
                loose.append(f"{k}: {digits}")
            else:
                bad.append(f"{where}: {digits} typed by hand at line {s['line'] + off}: \\num{{name}} if it is a result, else \\lit{{{digits}}}")
        if "\\waits" in s["body"]:
            bad.append(f"{where}: something still waits (\\waits)")
        if not s["backup"]:
            if s["minutes"] is None:
                bad.append(f"{where}: no minutes")
            if not (argument(s["body"], "say") or "").strip():
                bad.append(f"{where}: no \\say: what will be said?")
    main_part = [s for s in slides if not s["backup"]]
    total = sum(s["minutes"] or 0 for s in main_part if not s["discussion"])
    questions = sum(s["minutes"] or 0 for s in main_part if s["discussion"])
    if a.minutes and total > a.minutes:
        bad.append(f"{total:g} minutes planned, {a.minutes:g} available")
    log = a.tex.with_suffix(".log")
    if not log.exists():
        bad.append(f"{log.name} is not there: build the talk first, its errors and overfull boxes are read from it")
    else:
        bad += [f"{log.name}: {x[:150]}" for x in re.findall(r"(?m)^(?:!.*|Overfull.*|LaTeX Warning: Reference.*undefined.*|Package beamerthemetalk Warning: .*)$", log.read_text(encoding="utf-8", errors="replace"))]

    by = defaultdict(list)
    for n, (value, unit, source, date, _) in numbers.items():
        by[f"{source}, {date}"].append(f"{n} = {value} {unit}".strip())
    print(f"{len(main_part)} slides, {total:g} minutes and {questions:g} for discussion, {len(slides) - len(main_part)} back-ups, {len(numbers)} numbers from {len(by)} sources")
    print("\nOpen each source again: is the number still right, and still the newest?")
    print(*(f"  {s}: {'; '.join(v)}" for s, v in sorted(by.items())) or ["  none"], sep="\n")
    print("\nOn no slide:", ", ".join(sorted(set(numbers) - used)) or "none")
    print("\nTyped by hand on back-up slides (slide: digits):", "; ".join(loose) or "none")
    print("Said, not checked against the numbers file:", "; ".join(spoken) or "none")
    print("\nQuotations: are these the source's own words? (single words and terms need no source)")
    quotes = [(k, " ".join((a or b).split())) for k, s in enumerate(slides, 1) for a, b in re.findall(r"``(.*?)''|“(.*?)”", s["title"] + s["body"], re.S)]
    print(*(f"  slide {k}: {q}" for k, q in dict.fromkeys(quotes)) if quotes else ["  none"], sep="\n")
    print("\nNo \\src line on slide:", ", ".join(str(k) for k, s in enumerate(slides, 1) if "\\src" not in s["body"]) or "none")
    print(f"\n{len(bad)} to fix")
    print(*(f"FAIL  {b}" for b in bad), sep="\n")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
