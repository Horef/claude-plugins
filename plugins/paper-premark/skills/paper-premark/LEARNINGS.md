# Learnings: paper-premark

Observations from use, written by the agents that used this skill; the strange-loop skill turns them into changes.
One line each: `- O<n> <date> [<kind>] <section>: <what happened, what would have helped> (<harness>, <context>)`.
Kinds: failure, friction, misled, missing, workaround, win, wish. ` ×N` = seen N times; ` → <version>` = resolved there.

## Open
- O9 2026-12-29 [missing] Workflow 5 validate_marks.py: a string cut between anchors can swallow the running header or page number at a column break (2 of 149 here); the validator passed both, only a manual check caught them. A warning for lines equal to the page's first line or a bare page number would help (claude-code, Hoffman 2015, 27 pages, 150 marks)
- O10 2026-12-29 [missing] Workflow 3 (read the whole paper): text inside figures and image pages is not in the extract (run times in Extended Data Fig. 3, software version on p.25); two comments said 'not given' and had to be corrected by appending. Look at every figure and image page as a picture BEFORE writing comments that say something is missing. (claude-code, Deistler 2025 Jaxley)
- O11 2026-12-29 [friction] Workflow 5 (validate): a string can pass the validator and still not be markable: journal form pages (Nature reporting summary, pp.25-27) are images; extract_record_content returns text for them, PyMuPDF returns none, mark_record_text adds 0. Validate should warn when the exported page has no text in PyMuPDF. (claude-code, Deistler 2025 Jaxley, 103 strings, 102 added)

## Resolved
- O5 2026-10-31 [wish] Colour scheme: the hex palette is the owner's personal choice and sits in the body; scientific-figures keeps personal choices in a profile file (D9). Consider the same here so a second person could use the skill with their own colours. Owner decides. (adoption, read while adopting) → 1.6.0
- O8 2026-11-10 [friction] Step 7: PyMuPDF absent from project env; needed a throwaway venv in scratch. Name a fallback (uv run --with pymupdf / scratch venv). (copilot-cli, simple_complex_v1) → 1.4.0
- O7 2026-11-10 [win] Step 4: slicing mark strings from extract.json between start/end anchors (bioRxiv: cut before glued line numbers) gave 93/93 validator matches first try. (copilot-cli, simple_complex_v1) → 1.4.0
- O2 2026-10-31 [wish] Workflow 4: 'strings cannot span pages' may be out of date: the current mark_record_text schema says a multi-line PDF occurrence yields one count and one annotation per page. Test once on a page break before keeping the split-at-page-break rule. (adoption, compared with the tool schema in Claude Code, not tested on a PDF) → 1.4.0
- O6 2026-11-10 [failure] Workflow step 6: parallel mark_record_text calls on the same PDF -> one failed with 'saving failed' (nothing added; export confirmed); sequential retry fine. Say: apply colour calls one at a time. (copilot-cli, simple_complex_v1) → 1.3.0
- O3 2026-10-31 [friction] Workflow 2: names claude.ai-only steps (export into a connected folder, device_stage_files) with no Claude Code route; there Bash can read the exported file directly. The skill should say which route applies in which harness. (adoption, read while adopting) → 1.2.0
- O4 2026-10-31 [wish] Calibration loop: the calibration history lists papers by name inside SKILL.md and will keep growing; the lessons are already in the rules, so the per-paper log belongs in a references file or the project rubric, keeping SKILL.md short. (adoption, read while adopting; kept as found) → 1.1.0
- O1 2026-10-31 [wish] Workflow 5: every run hand-writes the same small script (parse the extract_record_content file into per-page text, check text.count(s)==1, normalise NBSP, flag soft hyphens and ***). A scripts/validate_marks.py taking the extract JSON and a mark spec would remove that and could carry an evals/run.py that needs no DEVONthink. (adoption, read while adopting from the claude.ai upload; not yet used) → 1.1.0
