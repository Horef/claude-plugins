---
name: course-lecture-notes
description: Turn a university lecture or tutorial (slides in DEVONthink) into complete, self-contained teaching notes in Anki-ready concept blocks, linked to the course textbook. Use when he asks for a study guide or study notes for a lecture or tutorial (often one he missed), to learn a lecture, or to send the blocks of a finished guide to Anki. Not for marking up a paper (paper-premark) or drawing one standalone figure (scientific-figures).
---

# Course lecture → teaching notes

Use this skill when Sergiy asks for help learning a lecture or tutorial for one of his university courses (HUJI Masters), especially one he did not attend. It applies to every course project, not just one.

## Goals (his stated preferences)
1. **Complete teaching text, not pointers.** He must be able to learn everything the lecture taught from the notes alone. Explain every slide's content in full prose, with definitions, mechanisms, worked examples and numbers. Links to the textbook or slides are only optional "Deeper:" reading at the end of a block.
2. **Logical, self-contained blocks.** Every block goes into his Anki generator (~/Scripts/GeminiAnkiCards) on its own: Workflow step 7 sends them one by one. Its prompt creates one note per concept, and it requires every note to be understandable without the source. Therefore:
   - Split the notes into Parts (`# Part N – …`) and numbered blocks (`### N.M Title`), with `---` between blocks.
   - Each block covers ONE concept and must make sense when copied alone. Re-state the minimal context, and never write "see block X", "as above" or "in the figure". Describe in prose whatever a figure shows.
   - Restate that context in the block's opening sentence (e.g. "In the ring model, …"), and gloss the symbols of its equations inside the block (Math section): the overview and symbol table at the top of a Part never reach Anki.
   - Never put a heading or a `---` line inside a block: the pipeline ends the block there. Prefer prose or lists over large tables inside blocks, because the generator converts tables into separate cards.
3. **Readable first (owner preference, 2026-11-16).** He reads a guide from start to finish before it becomes cards. The earlier Anki-first style (a "where:" list after every equation, a bold label on every paragraph, equation before idea) read as "very dense mathematical lists"; the reading-first rewrite of 769001 Tutorial 3 "reads much better, simpler and cleaner". Write what you would have liked to have as a student:
   - **Each Part opens with an overview**, between the `# Part N – …` heading and its first block: the question the Part answers and why it matters, the idea or trick, the answer in words (a short list is fine), optionally one picture or analogy that carries through the Part. Then a **"Symbols in this Part"** table (`| Symbol | Meaning |`, only that Part's symbols) and the shared parameters in one line. The Anki pipeline never sends this region.
   - **Each block opens with its takeaway** in one or two plain sentences, so a reader who stops there has the idea. Idea before equation; worked numbers early when they make the point faster.
   - **Flowing prose** connected by "so", "but", "which is why". Bold for key terms where they are introduced and for a few lead-ins where a block has genuinely separate parts ("**Worked example.**"), not on every paragraph.
   - **Add meaning**: motivation, what a quantity means for the subject (e.g. "$a_1$ and $b_1$ are the bump's height and position"), concrete examples, analogies, a pointer to what comes next. Correct and modest; do not pad.
   - **Asides as blockquotes**: students' questions with the answers, slips the lecturer corrected, side remarks (`> **From class.** …`). Keep them all; they are lecture content, just off the main line.
   - Level: he found the pilot "maybe a bit on the higher end", which is acceptable; do not make it harder.
4. **Visually rich.** Visual information helps him a lot: he has asked for more images and plots. Plan figures deliberately (see "Visual plan" below), draw them with the **scientific-figures** skill if installed, and give each a caption that opens with an assertion and says how to read it.
5. **Math in LaTeX** (see the Math section below).
6. **Chat naming.** The chat should be named after the lecture or tutorial (e.g., "Lecture 1 - Intro to sensory systems"). Claude cannot rename chats, so remind him of the name to use.

## Math
DEVONthink renders math with MathJax (enabled in his settings). Tested results:
- `$...$` works inline and `$$...$$` works for display. **Use these.**
- `\\(...\\)` and `\\[...\\]` (double backslash) also work.
- Single-backslash `\[...\]` does NOT render: Markdown strips the backslash.
- Matrices as `\begin{pmatrix} a & b \\ c & d \end{pmatrix}` inside `$$...$$` (the form used in all his notes so far).

Rules:
- Every formula, symbol and variable is written in LaTeX: $\Delta S = k \cdot S$, $E_L$, $Ca^{2+}$. Do not use Unicode math.
- Short expressions inside sentences go inline with `$...$`. Key equations go on their own line as display math with `$$...$$`, with a blank line before and after.
- Write a literal dollar sign as `\$`.
- Under each key displayed equation, add ONE italic gloss line naming its symbols and units, e.g. `*($a_n$, $b_n$: mode amplitudes; $J_0$, $J_1$: connection strengths; time in units of $\tau$.)*`, then say what the equation means. Every symbol in a block's equations is glossed somewhere in that block: the gloss is the card's context in Anki. Intermediate steps of a derivation need no gloss when their symbols were just glossed. (Owner preference, 2026-11-16: the one-line gloss "really helps"; it replaces the older bulleted "where:" lists, which the lint still accepts.)
- Derivations go step by step. Put each step as its own display line, followed by a short reason ("substituting...", "integrating both sides..."). Never jump to the result.
- Give each major formula at least one worked numerical example.
- For math-heavy courses, a block may hold one equation together with its explanation, so that each equation can become its own Anki card. His Anki pipeline converts the LaTeX to Anki's `\( \)` notation itself.
- The batch script (Workflow step 7) reads the Markdown source. When he copies a block by hand, he should copy it from DEVONthink's Markdown source (edit view), not from the rendered preview: copying rendered MathJax produces garbled text.
- The cloud workspace cannot load MathJax (no CDN access), so math rendering cannot be previewed there. Stick to the tested forms above, and in the reply ask him to spot-check one block with a matrix or derivation.

## Visual plan (do this before writing the blocks)
After reading the slides, transcript and book, write a short figure plan: one line per figure with its block, its one-sentence message, and its tool. Aim for:
- **at least one figure per Part**, and for math or dynamics material roughly **one figure per two blocks** (Lecture 3 of 769001 had 13 figures for 26 blocks, and he liked it);
- every figure placed in exactly one block (a figure is never repeated), and the block's prose describes what it shows.

Menu of figures that teach well (pick what the lecture supports):
- **Circuit or mechanism diagram** for every model introduced (who connects to whom, with signs).
- **Causal-loop diagram** for a verbal mechanism (e.g. "inhibition of inhibition acts as self-excitation"; "E inhibits itself through I, with a delay").
- **Graphical solution** of a fixed-point equation (both sides against the variable, intersections marked by stability).
- **Phase portraits as small multiples**: the same axes for 2–3 parameter values, so only the changing parameter differs.
- **Bifurcation diagram**, ideally next to the **eigenvalues against the same parameter**, so the zero crossing lines up with the branch point.
- **Linearised flow with eigen-directions** (decaying blue, growing vermilion) to show what "unstable along a direction" means.
- **Time traces from simulation** that show the key behaviour (winner-take-all from a tiny difference, convergence, oscillation).
- **Generic math behaviour** (e.g. $e^{\mu t}$ for real and complex $\mu$) when the lecture states a rule.
- **Simulated analogies**: if the lecturer uses an everyday analogy (the hotel shower), simulate a minimal model of it.
- **Experimental results on slides**: describe them in prose; redraw a schematic only when the shape of the result is the point (never copy the published figure).
- **Beyond-the-lecture illustrative models** (e.g. adaptation versus noise in rivalry) when the lecture discusses an idea qualitatively. Mark the block "*(beyond the lecture)*" and say so in the caption.

## Workflow
0. **Check DEVONthink's MCP tools first** (`mcp__devonthink__*` in Claude Code, the DEVONthink connector in claude.ai). DEVONthink is used only through them: no AppleScript, no other route. If they are not reachable in this session (e.g. a cloud session without his Mac), say so ("DEVONthink's MCP tools are not available in this session") and stop; do not work around it.

   **Moving a file between you and DEVONthink** (steps 5, 6): in Claude Code on the Mac, write it locally (e.g. `/tmp/<course>/`) and `import_file` it with that path; `export_record` to a local path to read one. In claude.ai the file goes through a connected folder: read `references/devonthink.md` for the commands.

1. **Locate material in DEVONthink** (the University database → HUJI (Masters) → <course folder>, lectures in its "Lectures" subgroup). Use lookup_records by location or get_record_parents on the slides, then get_group_tree to list the lecture or tutorial PDFs. Check the project's memory and docs for the course's reference textbook UUID. Also look up "<Lecture/Tutorial N> - … - Study Guide" in the same group: if one exists, ask whether to update or extend it before writing (step 6 says how to save). If there is only a transcript and no slides PDF, say so, work from the transcript and the book, and later link the book section instead of annotating a PDF.
   - **Do not `project_read` earlier study guides to learn conventions or UUIDs:** they contain inline SVGs and cost ~50k tokens each. Use `project_search` (returns snippets), or `lookup_records` / `get_record_properties` in DEVONthink, for UUIDs, tags and what earlier notes already covered.
2. **Read the lecture fully.** Use extract_record_content on the slides. Look at key image-only slides with extract_record_visuals, which is essential for slides made of equations or figures. Read the transcript, if one is given, and note the lecturer's examples, analogies, slips he corrected, and students' questions with his answers: all of these belong in the notes.
3. **Map to the textbook.** Run get_record_outline on the book (save the large output and parse it with Python to find the chapters and sections, using 0-based page indices). If the outline is empty (some book PDFs have none), use extract_record_content with a keyword `query` (a figure number from the slides is a good anchor) to find the pages, then extract the relevant page range fully with `pages`. Use the book to make explanations complete and correct. Note which lecture topics are lecture-only (not in the book) and explain them from expert knowledge.
4. **Write the visual plan** (above), then **the notes**, in the cloud workspace, using this structure: title line with course, lecture number, date and lecturer; links to slides and main chapter; a "How to use these notes" line (describe the layout: Part overviews with symbol tables, takeaway-first blocks, symbol glosses, asides); a note on overlap with earlier notes (which blocks he can skip); the shared model parameters; a lecture map; then the Parts (each with its overview and symbol table, Goal 3) and blocks; and finally a self-test with answers. Deep links use x-devonthink-item://<UUID>?page=<0-based>. Keep a `{{FIG:name}}` placeholder where each figure goes. For long notes, write two or three part files and join them in the build script.
   - **A paper-discussion class** (the slides are only discussion questions; the content is an assigned paper): Parts that teach the paper, a Part for the class's critique, then a Part answering each question slide; run paper-premark on the paper in parallel when it is installed.
5. **Figures.** Draw them with the scientific-figures skill if it is installed (matplotlib otherwise); `references/figures.md` has the library setup, the tool choice and the house conventions. Rules that hold either way:
   - Put the lecture's model in ONE module (`model.py`: equations, parameters, fixed-point solver) and import it in every figure script and in a small script that computes the worked-example numbers. Then figures and text agree by construction.
   - Write the one-sentence message first, then draw it. Simulate rather than sketch when the figure shows model behaviour (traces, flows, fixed points), so the figure matches the numbers in the text.
   - Use the same colours for the same things across all figures of the note, and say so in the first caption.
   - Render, look at the PNG, fix, and check that each figure agrees with the numbers in the text.
   - Insert each figure as one-line inline SVG with rgb() colours (hex colours become DEVONthink tags on import) and a blank line before the italic caption.
   - The block's prose must still describe what the figure shows: the block stays self-contained and makes sense as text alone, so the card works without the image.
6. **Lint, then save.** First run `python3 scripts/lint_notes.py NOTES.md` (path relative to this skill's folder) on the finished Markdown, before saving and before step 7. It prints one line per problem, `block N.M line L: rule: excerpt`: cross-block references ("see block", "as above", "in the figure", "the middle panel", "the lecture's figure", "the caption"), Unicode math, single-backslash `\[`, a display equation without a symbol gloss (or "where:") after it, a missing `---` between blocks. Exit 1 means problems: fix them in the source (re-state the context, write LaTeX, add the gloss line, add the rule) and rerun until it exits 0. Leave a flagged line only if it is a false positive, and say so in the reply. Then save:
   - DEVONthink: a markdown record named "<Lecture/Tutorial N> - <title> - Study Guide" in the same group as the slides (e.g. the course's Lectures subgroup), tagged `[<course number>, study-guide, lecture-N]` (or `tutorial-N`), matching the earlier guides. Notes with figures are large (0.3–0.7 MB): move the file to the Mac as in step 0 (in claude.ai a `_to_delete/` staging folder in any connected folder, e.g. `~/Scripts/_to_delete/`) and `import_file` it, rather than pasting a huge string. If it already exists, update it: use patch mode for small edits and replace mode for rewrites. In patch mode a pure insertion with zero context (`@@ -N,0 +M,k @@`, needed with `-U0` because lines next to inline SVGs are 20-70k characters) lands one line early: write each insertion as a replacement of the line before it, then check with `export_record` and `cmp`. After import, **reset the tags** (import brings stray auto-tags such as "test", "water", "figure").
   - Add an annotation on the lecture PDF that links to the notes and the main book sections (set_record_annotation). Do not change the PDF's own tags. With no slides PDF (transcript only), link the main book section in the notes' header, record the slides as 'none' in the project's SOURCES file if it keeps one, and skip the annotation.
   - Write a copy to the claude.ai project with project_write (local_path) so future chats can build on it.
7. **Send the blocks to Anki** (owner preference, 2026-10-31: automatic instead of pasting blocks by hand). Use `anki_blocks.py` in his Anki pipeline folder (the project's `anki_pipeline` key in `AGENTS.local.md`, else ~/Scripts/GeminiAnkiCards), run with that folder's own `gemini_api/bin/python`. It sends each `### N.M` block through the generator (auto-apply), never touches the clipboard, remembers finished blocks so a rerun resumes, and puts figures on cards where they help. `references/anki.md` has the flags and the details: read it when a run stops, reports duplicates or needs a flag.
   - It needs Anki open (AnkiConnect) and the course's deck name: the project's `anki_deck` key in `AGENTS.local.md`, else ask him once and record it there.
   - `anki_blocks.py NOTE.md "DECK" --list` shows the blocks, what is done and the figure counts. If he already processed some blocks by hand, start after the last one with `--from N.M`.
   - Run one block first with `--only N.M`, read the new cards back through AnkiConnect (`findNotes "deck:DECK" added:1`, then `notesInfo`) and check that they are sensible and the LaTeX survived (for a block with a figure, also check that the image shows on the card); then run the rest in the background (about a minute per block).
   - The command line is only `NOTE DECK` plus its flags (no `--auto-apply` or `--quiet`: it adds them itself).
   - It stops at the first failed block; rerun the same command to continue. If the same block stops twice (long blocks sometimes hit a Gemini MAX_TOKENS error), split it at a concept boundary in the notes, re-lint and rerun. Never pass `--force` unless he asks: it creates duplicates. Cards Anki refuses as duplicates are skipped with a warning: report them to him.
   - Do not send blocks that still contain a `{{FIG:name}}` placeholder (figures could not be drawn); save the notes and say so in the reply.
8. **Reply briefly:** what was created and where, the number of blocks and figures, how many blocks went to Anki and how many cards they made (and any block that failed), which content is beyond the lecture, anything he should spot-check, the suggested chat name, and what comes next in the course schedule.

## Learning loop

This skill improves itself from use. When a step here misleads you, is missing, needs a workaround, or clearly pays off, record one line (`<kind>`: failure, friction, misled, missing, workaround, win or wish):

- If `~/.config/strange-loop/genome` exists, run this (in claude.ai, on the connected computer):
  `python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note course-lecture-notes <kind> "<section>: <what happened, what would have helped>" --harness <harness> --context "<context>"`
- Otherwise, only if the person takes part in improving their skills (their standing instructions say so), end your reply with a block headed `Observations for course-lecture-notes` holding the line `- <YYYY-MM-DD> [<kind>] <section>: <text> (<harness>, <context>)`; if not, add nothing about it, except one line when the skill clearly failed.

### Observations

Note too when a DEVONthink tool behaves differently than described, or the owner corrects the notes (record what he changed and why: the strongest evidence). Figure lessons go to scientific-figures instead. The goals above are the owner's stated preferences and change only when he says so.
