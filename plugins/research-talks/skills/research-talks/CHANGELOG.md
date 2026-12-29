# Changelog: research-talks

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 0.1.0 (2026-12-29)
- New skill, asked for by the owner: slides of a talk about a paper or about own results, in LaTeX. Made from two talks of the same week: a project talk (its log of what was awkward and what worked, and the owner's rounds of comments) and a seminar talk on a paper.
- `templates/talk`: a starter project that builds as it is (theme, one numbers file with sources, speaker's pages, handout, contact sheet, picture scripts). `scripts/check_talk.py`: typed, unsourced and waiting numbers, minutes, notes, log.
- Trial before release: a fresh agent made a 7-slide journal-club talk with nothing but the skill. It named 22 faults; the ones in the checker (digits after a brace, results that look like years, titles, a missing log) are now eval cases, the others are fixed in the theme, the Makefile and the steps.
