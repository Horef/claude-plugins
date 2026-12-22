"""How well a text answers a query: BM25 over title and body, weighted by how much of the query it covers (for `find`)."""
from __future__ import annotations

import math
import re
from typing import NamedTuple

from .ctx import stem


K1, B = 1.2, 0.75     # BM25's usual constants: how fast repeats of a word stop counting, how much length counts against a text
TITLE = 3             # a word in the title (a name, a heading) counts as this many in the body
# words that carry no need of their own in a question
QUERY_STOP = set("a an the and or not of to in on at by for from with into as is are was were be been do does did done have has had it its this that these "
                 "those there here what which who when where why how can could should would will may must i we you they my our your their me us "
                 "any some all each same other than then so if but about already between over per via use used using need want get make way".split())


class Text(NamedTuple):
    title: str
    body: str


def content_words(words: list[str]) -> list[str]:
    """The query's words without the filler; all of them when nothing else is there."""
    kept = [w for w in words if w not in QUERY_STOP]
    return list(dict.fromkeys(kept or words))


def counter(word: str):
    """A function counting `word` in lower-case text: by its stem wherever it stands (`calibrat` in "calibration"), a short
    one only as a whole word (`lr` is not in "already"). `reuse|cache|repeat` counts any of the three: other words for one
    need, which only the one who asks can supply."""
    if "|" in word:
        each = [counter(w) for w in word.split("|") if w]
        return lambda text: sum(c(text) for c in each)
    parts = [stem(p) for p in re.findall(r"[a-z0-9]+", word)] or [word]
    if len(parts) > 1:   # "task-specific", "clip_grad": every spelling of the joint
        rx = re.compile(r"[\s_./-]?".join(map(re.escape, parts)))
        return lambda text: len(rx.findall(text))
    s = parts[0]
    if len(s) <= 3:
        rx = re.compile(rf"(?<![a-z0-9]){re.escape(s)}(?:s|es|ed|ing)?(?![a-z0-9])")
        return lambda text: len(rx.findall(text))
    return lambda text: text.count(s)


def scores(texts: list[Text], words: list[str]) -> list[float]:
    """One score per text, 0 when it holds none of the query's content words. Coverage is the share of the query's
    information (IDF) that a text holds: three of three words beat one word said ten times."""
    if not texts:
        return []
    low = [(t.title.lower(), t.body.lower()) for t in texts]
    size = [TITLE * len(a) + len(b) for a, b in low]
    mean = sum(size) / len(size) or 1.0
    found, idf = [], []
    for w in content_words(words):
        count = counter(w)
        tf = [TITLE * count(a) + count(b) for a, b in low]
        n = sum(x > 0 for x in tf)
        found.append(tf)
        idf.append(math.log(1 + (len(texts) - n + 0.5) / (n + 0.5)))
    total = sum(idf) or 1.0
    out = []
    for i, dl in enumerate(size):
        norm = K1 * (1 - B + B * dl / mean)
        bm25 = sum(g * tf[i] * (K1 + 1) / (tf[i] + norm) for g, tf in zip(idf, found) if tf[i])
        out.append(bm25 * sum(g for g, tf in zip(idf, found) if tf[i]) / total)
    return out
