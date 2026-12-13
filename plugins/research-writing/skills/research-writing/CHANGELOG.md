# Changelog: research-writing

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 0.11.1 (2026-12-13)
- check reads '% acronyms-ok: A, B' with commas or spaces; evals call wr.py in-process (71 s to 54 s), one end-to-end subprocess sequence kept (O39, O40)

## 0.11.0 (2026-11-17)
- numbers skips set labels, counts ambiguous digits instead of listing them, scans every ledger paragraph and honours Accepted; reword counts quantity words only near the change, hands over the clause of a long sentence, fills ledger rows, flags singular/plural; \valw[none] and \valp; upgrade adds next to \val (O31, O32, O33, O34, O35, O36, O37)

## 0.10.1 (2026-11-16)
- check lists a derived value inside the entry of the value that changed it (one cause, one entry); sources read: shown in check's change entries, reword tasks and where for claims and facts, note for values in use without a source (O30)

## 0.10.0 (2026-11-16)
- retrofit (wr.py upgrade), number words (\valw) and small counts in the number scan (wr.py numbers), {{name}} values in ledger rows, wr.py reword: per-sentence tasks tagged by model tier (O28, O29)

## 0.9.1 (2026-11-16)
- wr.py follows \input at any depth and treats a figure file as placed in the file that inputs it (O23: 18 false placement notes; after a split figure checks vanished); lettered ids C1a/F2b in the ledger, check and where (O25); own runs, trials, simulations and sweeps count as a source; accepted check results in the ledger's ## Accepted section are listed, not counted, and a stale entry is noted (O26). Status cells count by their first word ('established (2x); plausible (mechanism)') and figure cells by the labels in them ('fig:seed (a)', 'none (text)'), so the lettered rows the ledger now reads raise no false problems; a citation in another figure's caption counts for placement only when the text never cites the figure. Checked on a copy of the pilot (pilot/mel-sections and main): 20/26 problems with 0.9.0, 6 with 0.9.1 (the accepted lengths). From the section-split pilot on cell1542_mel1998 (O24) (O23, O24, O25, O26)

## 0.9.0 (2026-11-16)
- Named values (values/*.json written by the analysis, \val{name} in text, captions, titles and the In short; derived values; a note for bare numbers that equal or round to a value), atomic facts stated once (\fact{Fn}, optional test over values, status holds/fails/open/superseded by Fn), claims resting on facts (flagged when a fact fails, its test turns false or it is superseded), wr.py confirm: changed values and reworded facts list every sentence, fact and claim using them until confirmed; optional section files (init --sections, split, where; each file input once, a claim in one section); notes for unused values and facts. Owner wishes 2026-11-15; prior art: dataref, OpenFastTrace outdated links, nanopublication supersede (O19, O20, O21, O22)

## 0.8.2 (2026-11-15)
- Learning loop footer shortened to the self-contained template (restructure R2, owner-approved 2026-11-15, D12); skill-specific hints kept under '### Observations'.

## 0.8.1 (2026-11-15)
- restructure R7, owner-approved 2026-11-15: the step-tier table is preceded by a one-line, standalone definition of light, standard and deep (no model-router dependence, D12)

## 0.8.0 (2026-11-15)
- Restructure R5, owner-approved 2026-11-15: figure checks F33-F37, F39 point to rules D1-D8 instead of restating them; Most important 15 intro and story.md section 7 item 4 point to each other

## 0.7.0 (2026-11-15)
- wr.py status counts open reader questions by the table's status column (any 'open' word); readers refuses a role it has no description for and takes --role NAME=DESCRIPTION; step 6: an owed reader round when no fresh agent can start (a writer role-playing readers is a smoke test), light pre-pass for clustering questions; PDF delivered as DIR/<name>.pdf noted; D7/F38 allow real 3-D and simple 2-3 part pies (owner decision 2026-11-15) (O17, O18)

## 0.6.0 (2026-11-09)
- \figref and \Figref are robust (work inside captions; the plain macro was fatal there, twice in one write-up); a thing keeps its colour in main and supplementary figures, and wr.py check notes a figure drawn in grey only when others use colour (owner request 2026-11-09). New eval cases. (O15, O16)

## 0.5.0 (2026-11-09)
- Name every outside source where it is used (who, in what preparation, citation in the sentence); wr.py check notes sentences with measured/reported/known/in vivo... and no citation (owner preference 2026-11-09) (O14)

## 0.4.0 (2026-11-07)
- wr.py check: a figure whose ink reaches its own edge (drawing runs past the canvas: rows, labels or markers cut off) is a problem; pdftoppm greyscale, stdlib only, 0.8 mm band, >1% of an edge inked. Owner request 2026-11-07 after cut-off figures in the cell1542 Mel write-up (Fig. 7 lost three rows of panel c); on the two existing write-ups it flags 5 of 20 figures, all confirmed by looking, none clean flagged. Eval case added (mutation-tested).

## 0.3.0 (2026-11-06)
- readers' Status line (O11), ledger condition column and check (O13), figure-number-vs-text and figure-height notes in wr.py check (O2, O5), step 6 mixed model families as a rule (owner's request 2026-11-06; wins O1, O6, O12) (O2, O5, O11, O13)

## 0.2.0 (2026-11-05)
- Prose layer (O7, O8; the owner read the second write-up and found it correct but "inexpressive and inhuman": telegraphic fragments, skeleton notes turned into sentences, vague references, no reader raised them): step 3 says the In short is an abstract in two or three paragraphs with sources named, and that `% DO:` notes and technique names never become sentences; step 4 adds a Voice rule (full sentences, linked by old-before-new and connectives, bold run-in paragraph heads `\lead{}`, subsections); step 6 and `wr.py readers` add an **editor** reader for the prose (default roles now include it).
- Layout (O10): the template ends with Methods, references, then `\supplementary` (new page, Supplementary Information, S-numbered sections, figures and tables; macro in `preamble.tex`); `wr.py check` exempts figures placed after `\supplementary` or `\appendix` from the near-first-citation rule.
- Figures (O9): figures outside the shared encoding's domain get their own colours, not gray.
- `wr.py` resolves DIR, so a relative path works (O4).

## 0.1.0 (2026-11-04)
- Created at the owner's request (2026-11-04): write-ups and paper drafts that read as an argument, not a lab report. Procedure (message and claims ledger, skeleton in argument order, figures first, build/check/look, fresh-reader question loop, delivery), model tiers as suggestions the person overrides (owner request), LaTeX template, `wr.py` (init, build, pages, check, readers, status), `profile.example.md`.
- References distilled from the owner's copies: `writing-rules.md` (Schimel, Mensh & Kording, Gopen & Swan, Rougier et al., Nature summary paragraph, Pinker, Williams & Bizup; by a Sonnet 5.5 helper, reviewed) and `story.md` (GEB, Hoffman & Prakash, the thalamic single-synapse paper, Goetz et al.; by an Opus 5.5 helper, reviewed).
- Piloted on a real write-up from one of the owner's projects: one drafting pass and one reader round (4 readers, 170 questions) before release; step 6 now groups questions by theme and treats a weakest link every reader names as a change to the message (O1, O3). `wr.py check` exempts appendix figures (`fig:S...`) from the page-distance rule and gives the summary box a 300-word allowance (found in the pilot).
- Evals: `evals/run.py` (init, check on a planted-fault fixture, status, build, pages, readers) passes; judged cases written, not yet run blind (provisional).
