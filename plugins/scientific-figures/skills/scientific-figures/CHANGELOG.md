# Changelog: scientific-figures

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 7.8.0 (2026-12-25)
- Lessons of two lecture guides (requested by the owner, 2026-12-25, all open observations). New: N.nuclei (box-and-arrow circuits of brain areas in several states), An.coronal_section, C.hue_meanings (one hue, one meaning checked over all figures of a document), P.text, source_tag on Canvas and matplotlib. Lint: a halo no longer excuses text on a data curve; curves cut off by the axis limits and text across an axis line are reported; no false alarms for hidden ticks, lists of abbreviations and event lines named by their tick. C.render splits more than 6 figures over several sheets (callers: it then returns a list). Papers: a fresh reader and a source tag are required. Fixed: callout_column leaders crossing the label above; the ROC example's label sat on a curve. SKILL.md stays under 25 KB: rendering lookup, optional dependencies and how to change the library moved to or already in lib/README.md. A sagittal outline (other half of O25) is not made (O18, O19, O20, O21, O22, O23, O24, O25, O26, O27, O28, O29)

## 7.7.0 (2026-12-23)
- the figure carries its message, key numbers and the data's gaps without the caption; P.figure(outlines=True) typesets maths and writes text as shapes for files that go out; the linter reports a root that would fall apart (requested by the owner, 2026-12-23, after the skills pilot) (O17)

## 7.6.1 (2026-12-13)
- phase map default contrast 2.0 (owner's choice from the comparison)

## 7.6.0 (2026-12-13)
- raster and spike_train draw one path per colour group (SVG 4-5x smaller); cyclic colour map sf_phase (OKLab, WCAG contrast >= 3 on white); P.nolint on a text exempts everything crossing it (O15, O16)

## 7.5.2 (2026-12-01)
- a figure drawn from a model checks its numbers show the message first (a toy saturating at a noise ceiling taught nothing) (O14)

## 7.5.1 (2026-11-15)
- Learning loop footer shortened to the self-contained template (restructure R2, owner-approved 2026-11-15, D12); skill-specific hints kept under '### Observations'.

## 7.5.0 (2026-11-15)
- P.lint and Canvas.lint check what SKILL.md only stated (audit 2026-11-14 item 16, R8): ALL CAPS text, bars on an axis cut above 0, rainbow colormaps, rotated text other than a y-axis title, lines that differ only in hue (unless labelled in that hue); lint_cases.py cases added first; mutual_inhibition example gets a dotted decaying eigenline (second channel); the list of lint reports moves to lib/README.md 'What the linter checks'

## 7.4.0 (2026-11-15)
- Restructure R3, owner-approved 2026-11-15 (audit C9): SKILL.md 29.9 KB -> 24.6 KB, under the 25 KB budget. Section 7's quick-reference code block and the worked examples by kind moved verbatim into lib/README.md ('Quick reference', 'Examples'); its 'examples are general' rule merged into the README's identical rule (adds 'keep it free of output paths'); setup step 2's Playwright/Chrome lookup order merged into the README's Setup and Chrome fallback, which already held it. Section 7 keeps a read-when cue. No house style or preference changed.

## 7.3.0 (2026-11-15)
- portrait second-channel nullclines and outside labels; streamline/contour lint; paper sizing; panel_label; stimulus_arrow and label_curves fixes; Use when description (O12, O13)

## 7.2.0 (2026-11-07)
- Lint flags filled patches drawn over text (matplotlib and Canvas), with known-answer eval cases (O2)

## 7.1.0 (2026-11-07)
- Setup names the interpreter: the profile's python line or the project's AGENTS.local.md (python_figures, else python), else find one with matplotlib/numpy/scipy/Pillow and ask before a venv (O10, O11: two projects on the Mac had no system python3 with them); profile.example gains a python line. Fix: geom.plane(ticks=False) crashed; False now means no ticks and anything but None/False/a pair raises a clear ValueError (O11, verified). (O10, O11)

## 7.0.3 (2026-11-06)
- eval: missing optional module (morphio) is NOT RUN for those figures, rest judged; saddle_portrait: decaying direction dotted, growing dashed (second channel) (O5, O9)

## 7.0.2 (2026-10-31)
- Learning loop: the reply-block fallback is opt-in (only when the person takes part in improving their skills), so people who installed this skill without strange-loop see no observation blocks.

## 7.0.1 (2026-10-30)
- Learning loop: record lessons with the note command (routes to the genome clone) instead of editing LEARNINGS.md in a possibly installed copy, where notes are lost on update; found by the pre-launch end-to-end run.

## 7.0.0 (2026-10-30)
- Generalised for anyone: the description, intro and audience rule no longer assume one person; a figure profile (~/.config/scientific-figures/profile.md, template profile.example.md) names the audience, output targets and preferences and overrides the defaults; the DEVONthink and Anki rules moved to references/devonthink.md, loaded when the target is a DEVONthink note; SKILL.md section 6 keeps the general delivery rules (inline SVG in Markdown, captions, size, licences, papers, math). Library docstrings made general. Owner's request; two new judged cases (no profile, DEVONthink profile); evals pass (31 figures). (O3)

## 6.3.0 (2026-10-30)
- Restructure: lib/benchmark becomes lib/examples - 22 general worked examples named after what they show (e.g. saddle_portrait, lateral_inhibition_relay, sensory_basics), each exposing draw() or build() and writing nothing, plus one examples/build_all.py (build, lint, optional --out and --render). Removed as task outputs, not genome: before/after renders, the three DEVONthink report builders, the per-round builders (all kept in git history and on the owner's Mac). Verified: all 31 figures byte-identical to the old scripts' output, except the 11 renamed ones (sensory-*, mutual-inhibition-*), whose only differences are the name-derived ids; evals build, lint and render all 31. SKILL.md lists the examples by kind and says what may become one. Owner's review. (O8)

## 6.2.2 (2026-10-30)
- Fix: C.render, T.svg_to_png and T.svg_to_pdf create the output folder (headless Chrome, used on the Mac and in CI, does not); lecture1.py renders to $SF_WORK or the temp folder instead of a claude.ai path. Found by the first CI run of the figure evals. (O7)

## 6.2.1 (2026-10-30)
- Fix: Playwright discovery asks node (NODE_PATH, global installs) and honours $SF_PLAYWRIGHT, so rendering works in containers whose Playwright is not in the three known folders; verified by evals/run.py (lecture1.py renders) and a rendered check sheet. (O6)

## 6.2.0 (2026-10-30)
- The sciencefig library lives in lib/ next to SKILL.md (with LICENSES.md), so it travels with the skill: setup is now a sys.path line instead of the archive round trip through the Mac, and improvements return as commits to the genome. evals/run.py builds, lints and renders all 31 benchmark figures in a temporary copy and lists which differ from the committed renders. Owner approved the move (2026-10-30). (O1, O4)

## 6.1.0 (2026-10-30)
- Adopted into the strange-loop framework: "Learning loop" section, `LEARNINGS.md` (seeded from reading the skill, to be confirmed by use), `evals/cases.md` (three judged figure cases and trigger cases) and `evals/run.py` (runs the library's benchmark builders when the library is reachable, reports "not run" otherwise). No drawing rule changed.

## 6.0.0 (2026-10-30)
- Version as uploaded by the owner (imported into the genome unchanged).
