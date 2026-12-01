# Adopting an existing skill

Strange-loop SKILL.md section 8, the adoption steps in full (moved verbatim 2026-12-01, O30).

**An existing skill** (a zip someone uploaded, a folder on a machine, another repository at the owner's request): `loop.py new <name> --description "..." --category ... --from <folder>` copies it in, adds the Learning loop section if missing, starts it at 1.0.0 "as found", and lists every copied file. Run it first with `--dry-run` (lists the files, writes nothing), sort them as below, then for real with `--exclude <glob>` for each expression, so expressions never enter the genome tree. Then:

1. **Take only the genome, not its expressions.** Go through the file list `new --dry-run` printed and sort every file: the instructions, tools and libraries, reusable material (with licences) and worked examples that are general come in; outputs of tasks done with the skill stay out - work made for a particular project, before/after renders, reports about past runs, scripts named or framed after one course or client, anything that writes to a task's output location. A task output that shows something no example covers is distilled into a general example named after what it shows, and verified to produce the same result.
2. Replace the placeholder eval cases with real ones; a skill with scripts gets an `evals/run.py`.
3. Keep the footer as `references/learning-loop-template.md` has it (`check` warns; `new` writes it); skill hints go under `### Observations`.
4. If the skill installs lasting artifacts into projects (files, templates, tools), give each a provenance line and the note command, as section 1 says (project-foundations' AGENTS.md template and `docmap.py` show how).
5. Seed `LEARNINGS.md` with what you noticed while adopting it - as notes, not as edits; the next pass fixes the problems among them like any other (section 6).
6. `loop.py check`.
7. Distribution follows the version: Claude Code updates an installed plugin when its `plugin.json` version changes, and claude.ai with "Sync automatically" re-syncs the marketplace; bump the version with every change so both see it. For a harness that only takes uploads, `loop.py pack <name>` writes `dist/<name>-<version>.zip`.
