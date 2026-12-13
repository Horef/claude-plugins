# Changelog: paper-premark

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 1.6.0 (2026-12-13)
- Colour palette moves out of SKILL.md into a profile: profile.default.md ships the owner's colours as the default, ~/.config/paper-premark/profile.md overrides it per layer; validate_marks.py reads it (--palette, --profile), names the palette in use and fails loudly on a malformed profile; red limit comes from the profile; scripted cases added (D9) (O5)

## 1.5.1 (2026-11-15)
- Learning loop footer shortened to the self-contained template (restructure R2, owner-approved 2026-11-15, D12); skill-specific hints kept under '### Observations'.

## 1.5.0 (2026-11-15)
- validate_marks.py checks what SKILL.md only stated (audit 2026-11-14 item 16, R8): a string starting or ending mid-word and more than 8 red marks fail; a back-reference start without [Context], a comment tag that does not match the colour and a 0-based skim-safe page warn; SKILL.md points at the script; eval checks added

## 1.4.0 (2026-11-15)
- Description gets a Use-when clause and exclusions (audit E17); step 4: page-spanning strings are a documented default-split with one tried exception, anchor slicing tip; step 2: PyMuPDF fallback; validate_marks.py calls a short doubled page phantom (4+ long lines, was 6) with a fixture (evals/fixtures/awkward.pdf) and checks (O2, O7, O8)

## 1.3.0 (2026-11-14)
- Step 6: mark_record_text calls for one PDF go one at a time (parallel calls collide on DEVONthink's save: 'saving failed'); validate_marks.py ends a passing run with the apply plan saying so (O6)

## 1.2.0 (2026-11-06)
- Workflow step 0: DEVONthink MCP tools check (stop if unavailable) and a harness table for moving files (Claude Code local path vs claude.ai connected folder); owner decision 2026-11-06 (O3)

## 1.1.0 (2026-11-06)
- validate_marks.py checks mark strings against the extract (Workflow 5); calibration history moved to references/calibration-log.md; scripted evals (O1, O4)

## 1.0.0 (2026-10-31)
- Imported as found (copied with `loop.py new --from`).
