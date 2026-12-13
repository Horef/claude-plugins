# Changelog: strange-loop

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 2.10.0 (2026-12-13)
- adoption step 1 asks the owner about a file it cannot place; size exception kept (O34)

## 2.9.2 (2026-12-13)
- check --base also audits uncommitted work against 'graders and the graded don't change together': staged changes are checked as the next commit (error), the whole uncommitted tree as a warning, so the pre-commit run catches a case edited with the code it grades (O33) (O33)

## 2.9.1 (2026-12-08)
- installed artifacts: version check against every installed copy, changes tagged auto/do/offer (from project-foundations 6.7.0)

## 2.9.0 (2026-12-02)
- eval takes several units, --all, --changed [--base], --skip and -j N (parallel, summary table); CI runs the other units with -j 4 (about 290 s to 105 s locally)

## 2.8.0 (2026-12-01)
- bump also sets the plugin's version constants (NAME_VERSION = old version in its code, evals and tests left alone) (O32)

## 2.7.0 (2026-11-22)
- GUARD lessons (owner request 2026-11-22; Zhang et al. 2026; Neon's verdicts in evals/reviews/2026-11-22-guard-neon.md): budgets are never met by paraphrasing; a superseded rule is edited or removed in the same commit; a rule that misled in one context is narrowed, not deleted; dropped candidate changes are noted as [+date tried: ...] on their open observation; removal needs a task or case showing nobody needs the rule, a missing win is no evidence

## 2.6.0 (2026-11-17)
- judged cases run twice (judge takes repeated --old/--new, one packet per pair; the new version wins a case only if it wins both); usage reads Codex, Copilot, Kiro and agy logs, keeps a ledger that outlives deleted transcripts (refreshed at session start), follows shell variables across commands and leaves out work in the genome itself (--all counts it); SKILL.md over budget under a size-exception (owner request) (O29)

## 2.5.0 (2026-11-17)
- status shows fixes held per unit and, for one unit, the fixes that did not hold (a resolved lesson that came back); show follows reopens back through earlier fixes with their CHANGELOG entries; new loop.py usage reports which skill files, references, templates and script subcommands Claude Code sessions used and which never; Gather and Forgetting rules use them (owner request, after Yu et al. 2026 SIM and Anthropic's subagent-folding article) (O27, O28)

## 2.4.0 (2026-11-15)
- Restructure R2, owner-approved 2026-11-15 (D12: each skill works on its own): the Learning loop footer is now a short self-contained block (note command when ~/.config/strange-loop/genome exists, otherwise, when the person takes part, an 'Observations for <name>' block; else nothing but one line if the skill clearly failed); template, loop.py new and strange-loop's own footer match; skill-specific hints go in '### Observations'. check warns when a skill's footer differs from the template. Size exception: front matter 'size-exception: <reason>' silences the size warning and status shows the reason (section 6, AGENTS.md). Section 2: plain-error rule moved there from the footers.

## 2.3.0 (2026-11-15)
- Restructure R3, owner-approved 2026-11-15: SKILL.md 28.3 KB -> 24.6 KB, under the 25 KB budget. Moved verbatim to references/: the section 8 Learning loop template (learning-loop-template.md), the section 9 steps and preference order (growing.md), section 11 and the section 5 claude plugin eval bullet (harnesses.md). Headings stay with read-when cues, so section numbers cited elsewhere still resolve; no rule changed, kernel (section 7) untouched.

## 2.2.0 (2026-11-15)
- Tooling from the 2026-11-15 pass. A marketplace above the current directory wins over the configured genome (hook and digest keep the configured one; note for a unit only the configured genome has goes there), and where/new/bump/note print absolute paths, so a fixture run cannot write into the real genome (O24). note --same on a resolved id reopens the lesson as a new open line carrying its count, note also offers close resolved lessons, and show UNIT O<n> looks ids up with the CHANGELOG lines citing them (O26). bump takes repeated --obs (O22). check warns on unit Python files that do not parse at the 3.12 floor or at a lower floor the SKILL.md states (O23), and on descriptions without a Use-when clause (audit item E.17). check --base fails, per commit, on edited judged cases or assertion lines committed with the code they grade (other eval-code edits warn) and on LEARNINGS ids or CHANGELOG versions that disappeared (audit item D.15). judge writes the blind A/B packet with the key aside (O1). status UNIT counts wins per section (O3). new --from takes --dry-run and --exclude so expressions are sorted out before copying (grade 06). SKILL.md: evals-only changes take no bump (grade 03), show in step 1 (grade 02), a check error blocks the commit (grade 01). (O1, O3, O22, O23, O24, O26)

## 2.1.0 (2026-11-15)
- Reading notes ripen like notes from use (owner decision 2026-11-15, the opposite of O25's proposal): loop.py no longer lists reading notes as 'unconfirmed by use, offer to the owner as restructures' in status or the digest; section 6 says problems found by reading are fixed promptly by the same change classes (a restructure still follows restructure rules); sections 2 and 8 step 5 match. Replaces the 1.1.0 rule (O5). Kernel-class change (ripeness) approved by the owner; minor, not major, by the lead's instruction on top of 2.0.0.

## 2.0.0 (2026-11-15)
- Major (procedure/kernel-rule changes, owner approved 2026-11-14; renumbered from the unreleased 1.3.0 and 1.4.0 on 2026-11-15).
- Judged evals scoped to what will be run: a blind judged run is required only for restructure-class changes and description changes; fix and learn changes rely on scripted checks, and judged cases stay as regression material (sections 4 step 6 and 5). Procedure change, structure review 2026-11-14 #5, owner approval 2026-11-14.
- SKILL.md budget in bytes: loop.py check warns above 25,000 bytes (about 500 typical lines) as well as above 500 lines, status shows KB; section 6 and AGENTS.md say so; unit test with a 100-line, 30 KB skill. Evidence: project-foundations is 36.7 KB at 241 lines (structure review 2026-11-14 #4, owner approval 2026-11-14, kernel rule 7 budget).

## 1.2.0 (2026-11-14)
- learn: loop.py note makes recurrence real. Before writing it lists the 2-3 closest open observations of the unit (any kind; content-word Dice similarity, threshold 0.30) and exits 1 unless rerun with --same O<n> (adds ×N plus today's date and a short detail to that line) or --new; --same with an unknown or non-open id is now an error instead of a silent new line. Near-identical same-kind restatements still merge automatically. Evidence: structure review 2026-11-14 (no ×N mark in 143 observations; herdr-delegate O10/O16/O19/O26 filed as four lines). Owner-approved 2026-11-14 as a learn change; thresholds and ripeness rules unchanged.

## 1.1.1 (2026-11-14)
- sync's renumber drops an open line that is the same observation as its resolved copy (a merge that kept both) instead of renumbering it into a new open one; check names the id and the fix. (O21) (O21)

## 1.1.0 (2026-11-06)
- reading notes unconfirmed after three later use notes are offered to the owner as restructures (owner's request 2026-11-06) (O5)

## 1.0.0 (2026-11-02)
- Kernel (owner approved, 2 Nov 2026): an explicit owner request for a change makes a single observation ripe for Learn; cite it in the bump (section 3 table, section 4 triage) (O18)

## 0.12.0 (2026-11-02)
- A git worktree of the configured genome wins when it is the current directory (O16); new --from refuses a bad source before writing and takes a hooks-only mod folder with --mod (O17); section 4 says what to do when the harness refuses to merge the agent's own PR (O19); O20 kept as evidence for evals-first (O16, O17, O19, O20)

## 0.11.0 (2026-10-31)
- The reply-block fallback is opt-in: only when the person takes part in improving their skills (a clone, or their standing instructions say so); otherwise nothing, except one line when the skill clearly failed. 'Invoked directly' now has a defined behaviour (sync, status, offer next steps). README: what happens with only some skills installed, and how others take part by forking. (O15)

## 0.10.0 (2026-10-30)
- Section 1: artifacts remember their origin - every lasting artifact a skill installs into projects carries a provenance line and the note command, and tools compare their version with the genome; section 8 adds it to adoption. (O14)

## 0.9.0 (2026-10-30)
- loop.py new adds a skill (or, with --mod, a hooks-only plugin) with every file the loop and checks expect, or adopts an existing folder with --from (copies it, adds the Learning loop section, lists files for the genome/expression sort); check now requires a general/personal category per marketplace entry, warns when a Learning loop section lacks the note command and when TODO(new) placeholders remain; section 8 rewritten around new, with skill-creator for content; a test keeps the SKILL.md template identical to what new writes. 16 unit tests. (O13)

## 0.8.0 (2026-10-30)
- From the pre-launch end-to-end run: one canonical note command (via ~/.config/strange-loop/genome) in section 2, the section 8 template and this skill's own section, with the rule never to write into installed or synced copies; sync pushes automatically only when every pending commit is observation-only (unit changes wait for checks, D10); the hook prints one line when it synced; the digest warns when ~/.config/strange-loop/genome points somewhere that is not a clone. 13 unit tests. (O12, O2)

## 0.7.0 (2026-10-30)
- Closing the loop: 'sync' commits observation-only changes, pulls with a union merge for LEARNINGS.md (.gitattributes in the genome), renumbers ids two machines both used, and pushes; 'hook' runs sync at session start when ~/.config/strange-loop/auto_sync is on, then the digest (which now reports uncommitted observations); 'absorb FILE|-' imports 'Observations for <unit>' reply blocks. New section 11 describes the round trip. 12 unit tests, including two clones syncing through one remote. (O11)

## 0.6.0 (2026-10-30)
- Slow costs need sensors: section 6 asks every unit whose cost grows with use for a measurement that becomes a check warning past a budget; section 2 makes warnings an agent did not cause into observations; section 10 runs the sensors in audits. (O10)

## 0.5.0 (2026-10-30)
- Setup: claude.ai and Cowork add the genome as a GitHub marketplace with Sync automatically (documented in claude.com/docs/plugins), and Claude Code receives the synced skills, so hand-uploaded zips are no longer needed; strange-loop is still installed locally for its hook. Section 8 step 6: distribution follows the plugin.json version; pack remains for upload-only harnesses. (O9)

## 0.4.0 (2026-10-30)
- Adoption takes the genome, not its expressions: section 1 says things made with a skill belong to the project that asked for them; section 8 step 1 sorts every file before copying it in and distils task outputs into general examples; section 9 says examples become evals only once generalised. New judged case from this failure. (O8)

## 0.3.0 (2026-10-30)
- loop.py link symlinks the genome's skill folders into a local harness's skills folder (live, edits land in the genome; real folders are left alone); README setup is now a per-harness table (Claude Code plugins, local agents via link, claude.ai via pack). 10 unit tests.

## 0.2.0 (2026-10-30)
- loop.py: resolutions '→ rejected: <reason>' and '→ moved: <where>' now parse and are checked (the skill documented them, the parser accepted only versions - found when recording the owner's answer on O6); 'bump --obs last'; 'pack' writes an upload zip for claude.ai. 9 unit tests. (O7)

## 0.1.0 (2026-10-30)
- First version: the notice / fix / reflect procedure, the layer table, change classes, kernel rules, evals guidance, adoption and growth patterns; `loop.py` (note, status, digest, check, eval, bump, absorb, where) with unit tests; a session-start digest hook for Claude Code. Design informed by the research summary in `docs/RESEARCH.md` of the genome.
