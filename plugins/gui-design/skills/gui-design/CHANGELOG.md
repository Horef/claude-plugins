# Changelog: gui-design

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 0.6.5 (2026-12-13)
- evals/run.py: lint runs that only feed cases go through one lint_ui.py --batch (no case assertion changed; O20 follow-up)

## 0.6.4 (2026-12-13)
- lint_ui.py batch mode: several pages or --batch JOBS.json share one browser start (new eval case) (O20)

## 0.6.3 (2026-12-08)
- headless Chrome never asks the OS keychain (--use-mock-keychain, --password-store=basic) (O21)

## 0.6.2 (2026-12-01)
- terminal.md: mod panes in the terminal: semibold for bold, no blank rows between list rows, rows of buttons wrap, what the test harness's element tree can check (O17, O18)

## 0.6.1 (2026-11-15)
- Learning loop footer shortened to the self-contained template (restructure R2, owner-approved 2026-11-15, D12); skill-specific hints kept under '### Observations'.

## 0.6.0 (2026-11-15)
- lint_ui.py checks the rules SKILL.md stated: nested-disclosure, duplicate-text, opt-in --type-scale (off-scale-text), calm-screen note above 3 text colours; documented lint command adds --max-colors 3 (restructure R8, owner-approved 2026-11-15)

## 0.5.0 (2026-11-15)
- Allow local file:// iframe linting, enforce density/calmness lint rules, and resolve picker, overlay, profile, and Streamlit height gaps (O15, O16)

## 0.4.0 (2026-11-04)
- Reflection on the simple_complex_v1 Replay rounds: section 1 asks 'what will vary next?' and builds labels, descriptions and controls from the data (owner request 2026-11-04); section 2 one control per outcome with feedback beside it; section 4 overlay colours chosen against the base layer and apart in lightness; section 5 full wrapping description under a picker, including what sets the enclosing choice apart; section 6 window-filling embedded viewers (st.iframe height=content, no frameElement resizing), shoot them at a fixed height; layout-patterns Zoom and pan. Four eval cases added. Scripted evals pass; judged cases not re-run blind (provisional). (O9, O10, O11, O12, O13, O14)

## 0.3.0 (2026-11-02)
- Navigation controls counted apart from the page (--max-controls judges the page); software WebGL in the headless browser (Plotly 3D now visible); contact sheet without Pillow via the browser; rules: pickers and IDs say what they pick (owner request, 2 Nov), many-page reworks in parallel batches (O8) (O1, O6, O7, O8)

## 0.2.0 (2026-11-01)
- lint_ui.py checks same-origin and srcdoc iframes (Streamlit components) (O5)
- Frame problems carry the frame (`iframe#N (title or src) > selector`), each frame has its own density line and --max-* limits; cross-origin frames give a `frame-skipped` note. The settle wait (browser.py) also watches same-origin frames. New scripts/lint_frames.js, evals/fixtures/host.html.

## 0.1.0 (2026-11-01)
- First release: layer rule, pattern table, visual-calm and wording rules, surfaces, build-lint-shoot-look loop, rework procedure; references distilled from Refactoring UI, Designing Interfaces, About Face, Few, Strategic Writing for UX, NN/g, Pajamas, Distill, Victor and CLIG; worked case of an overloaded replay viewer; `scripts/shot.py` and `scripts/lint_ui.py` (headless Chrome over the DevTools protocol, stdlib only); `profile.example.md`; evals: `run.py` 34 scripted checks, 6 judged cases plus triggers.
