---
name: research-talks
description: "Make the slides of a scientific talk in LaTeX (beamer): a paper for a seminar or journal club, or your own results for a lab meeting, supervisors or a conference. Listeners and the one message first, an outline whose titles are claims, a starter project (clean theme, one numbers file with sources, speaker's pages, handout, contact sheet), data pictures from scripts, a check for stale, unsourced and hand-typed numbers and minutes, and a look at every page before delivery. Use when asked to make, start, update or review a talk, presentation or slides about research, or to turn a paper or results into slides. Not for papers and write-ups (research-writing), single figures (scientific-figures), PowerPoint or Keynote files, or business decks."
---

# Research talks

**The problem it solves.** Slides made one picture at a time look fine and rot fast: a changed word means drawing again, nobody knows where a number came from or whether it is still true, and the maker, who works from code, never sees the page. This skill makes a talk as one LaTeX project: words in `talk.tex`, numbers in one file with their sources, pictures from scripts, one command to build. It covers two kinds of talk: **a paper** presented to others (seminar, journal club) and **your own results** (lab meeting, supervisors, conference).

Not for a write-up (research-writing), a single figure (scientific-figures), or a deck that others must edit in PowerPoint, Keynote or Google Slides: say so and use a tool for that format.

`SKILL` below is this skill's folder. Needs `latexmk` and `lualatex` (TeX Live); picture scripts need matplotlib. Without LaTeX, say so before you start; do not switch the format quietly.

## Steps

### 1. Listeners, message, time
Find out, or state as an assumption and go on: who listens and what they already know; how many minutes, and how many of them are for questions; the occasion and date; what the speaker wants from the room (understanding, a decision, criticism). Then write **one sentence** they should remember in a week. For a paper: read all of it first (paper-premark, where available, gives the map), and its replies and critics too: search for what was published since. For your own results: read the project's status and results, and every correction to a result you will show.

### 2. Outline: titles are claims
One line a slide: the claim as a title, what is shown, the source (page or result id), minutes. Show it to the person before drawing when the talk is large or theirs to shape; for "a starting point", go on and say what you assumed.
- **A paper:** a concrete opening (an animal, a demo) → the question, and the view it attacks → the argument step by step → what the authors claim → is it true: evidence from elsewhere, the strongest objection → what holds and what stretches → questions for the room. Your own judgement is a slide of its own, marked as yours.
- **Own results:** what it is → can you trust it → what it does → beside other tools → what is open. Say on each slide what kind of claim it is, with one mark that looks the same everywhere (`\definemark{Training}{ink2}` before `\begin{document}`, then `mark=Training`).
- **Ten minutes** hold one argument: the opening, the claim, its best evidence, the strongest objection, your judgement, and one question: about 7 slides. Do not squeeze all stages in.
- About one slide a minute or slower: 1 to 3 minutes each. If questions come during the talk, plan 70 to 80 % of the time; if they have a time of their own, plan the talk's time and mark that slide `discussion`. Write down which slides go first if time is short.
- Details that only some will ask for (definitions, methods, tables, more objections) are **back-ups** after the last slide.

### 3. Start the project
```bash
cp -R SKILL/templates/talk DEST && cp SKILL/scripts/check_talk.py DEST/
cd DEST && make && make sheet      # it builds as it is; look at sheet.pdf, then replace the example slides
```
Never into a folder that already holds a talk. The comments in `beamerthemetalk.sty` are the manual: every command, one line each. `\usetheme[dense]{talk}` has smaller text for a few people who read closely; a room gets the default.

### 4. Write the slides
- **One slide, one claim**, visible in five seconds. Short main clauses in words the listeners use; a term is explained once, where it first appears. Sentences that you will say go into `\say{...}`, not on the slide.
- **Draw the thing itself** and let the audience do something early: a vote, a guess, a live example. `\only<2->{...}` builds a drawing in steps. A film is pages of the PDF (`\film`): it needs no player and cannot fail.
- **Numbers:** each result once in `numbers.tex` with value, unit, source (page or result id) and date; on the slide `\num{name}` or `\numu{name}`. A number that is no result ("3 of 3") is `\lit{3}`; labels read better as letters or names (pool X, not pool 1). A value that is not there yet is `\waits`.
- **Beside a number stands what makes it readable:** of how many, on what, under which conditions. Two numbers side by side share these, or the slide says that they do not. "Best" always says best of how many. Never a factor ("4 times faster") without its two values and conditions.
- **Sources:** `\src{...}` on every slide with a claim. Quotation marks only around the source's own words, checked against it. Something you know only from an abstract is marked so in `\say` and in the README's to-do list. An own reconstruction or toy model is called that on the slide.
- **Titles** fit on one line (about 60 letters, fewer with a mark; the build warns).
- **Colour:** decide what `accent` and `contrast` stand for, write it at the top of `talk.tex`, use them for nothing else; never colour alone (a word, letter or line style too).
- **The last slide** stays on the screen during the discussion: questions or the one message, not "Thank you".

### 5. Pictures
Data pictures come from scripts: `figures/<name>.py` writes `figures/<name>.pdf` at its size on the slide (`figures/common.py`); no title and no sentences in the picture, those are in `talk.tex`. `num("name")` reads a value from `numbers.tex`; a script that computes results writes its own `<x>_numbers.tex` with `\defnum` lines, read by `\input`. `make figures FIG=name PY=<python with matplotlib>` draws one again. Diagrams with few parts: TikZ in the slide, in mm. For circuits, anatomy, phase portraits use scientific-figures where available and export a PDF. Redraw a paper's figure rather than copy it, with "after Fig. 2"; a copied one needs its credit and licence.
**A small model of the paper's argument** (an hour's work at most) is often the best slide: it gives an example to play with and shows where the argument turns. Keep it in `figures/<model>.py`, with "own model, figures/<model>.py" as the source of its numbers. Compare it with the paper's own numbers first, and say what differs. Curves drawn as an example are computed too: a sketch that contradicts its label is worse than none.

### 6. Check, then look at every page
```bash
make check MINUTES=30              # builds if needed; the talk without the questions; exit 1: something to fix
make sheet                         # sheet.pdf: six pages on one; open it and look at each
```
`check_talk.py` fails on numbers without a source, digits typed by hand, waiting values, slides without minutes or `\say`, too many minutes, long titles and boxes that run over. It lists numbers by source, digits in what you say, and all quotations: **open each source again** and compare; in a project with corrected or superseded results look each id up, since only a person or that project's own tool can see that a newer number exists.
Then look, page by page: is the claim there in five seconds; does anything overlap, hang lower than its neighbour, or break badly ("1 %" over two lines: `~\%`); is the smallest text readable from the back row; does the picture agree with the sentence beside it, and the sentence to remember with every slide. A live demo is run as it will be shown, beside its slide. Fix, rebuild, look again. A script cannot see a bad page.

### 7. Deliver
`make notes` (what to say, and every number's source), `make handout`, `make clean`; fill the README: listeners, minutes, what to leave out for a shorter version, what must be done before the talk. Tell the person: where it is, the assumptions you made, what is not verified, the two or three hardest questions to expect. When they comment on slides, take every point one by one, and look through the other slides for the same fault.

## LaTeX traps met so far
- A macro with arguments cannot be defined inside a slide: put it before `\begin{document}`.
- A coloured or sized word at the start of a table cell drops half a line: `\leavevmode` first (the theme's commands have it).
- `minipage` resets `\raggedright`: use `column*`.
- `\input` inside a table breaks the rule after it: `\tablerows{file}`.
- A macro with an optional `[..]` inside TikZ's own `[..]` breaks it: use a TikZ style, like `arr`.
- `\num{\n}` in a `\foreach` does not work, names are not expanded: a macro with the name as its argument, like `\valuebar`.
- `\vfill` puts a source line at another height on each slide: `\src` is an overlay at a fixed place.
- Links to films or programs in a PDF depend on the viewer: pages for films, a script in a terminal for demos.

## Learning loop

This skill improves itself from use. When a step here misleads you, is missing, needs a workaround, or clearly pays off, record one line (`<kind>`: failure, friction, misled, missing, workaround, win or wish):

- If `~/.config/strange-loop/genome` exists, run this (in claude.ai, on the connected computer):
  `python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note research-talks <kind> "<section>: <what happened, what would have helped>" --harness <harness> --context "<context>"`
- Otherwise, only if the person takes part in improving their skills (their standing instructions say so), end your reply with a block headed `Observations for research-talks` holding the line `- <YYYY-MM-DD> [<kind>] <section>: <text> (<harness>, <context>)`; if not, add nothing about it, except one line when the skill clearly failed.

### Observations

The speaker's comments on slides, and the questions the audience really asked, are the best evidence: note the fault behind a comment, not the slide. Note too what a script should have seen, and each LaTeX trap that cost more than one build.
