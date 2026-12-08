# Changelog: literature-research

Newest first. Each entry cites the observations (O-ids in LEARNINGS.md) or evals that justified it.

## 0.4.4 (2026-12-08)
- literature folders carry dated Status lines (project-foundations' lifecycle check warned on every file lit.py init wrote)

## 0.4.3 (2026-11-15)
- Learning loop footer shortened to the self-contained template (restructure R2, owner-approved 2026-11-15, D12); skill-specific hints kept under '### Observations'.

## 0.4.2 (2026-11-15)
- restructure R7, owner-approved 2026-11-15: the step-tier table is preceded by a one-line, standalone definition of light, standard and deep (no model-router dependence, D12)

## 0.4.1 (2026-11-15)
- Rule ids prefixed SR-; D5 (a fresh agent re-checks the excluded papers) is a step in SKILL.md section 3 and binding, B10 stays guidance, and the Most important 12 names its one guidance item; self-checked, verify-by-author-year and the MCP-only DEVONthink wording now agree with the rules file; a scripted check that every cited rule id is live or retired and that the rules and sources files define the same ids (owner decisions 2026-11-15) (O5)

## 0.4.0 (2026-11-15)
- Restructure R1 (owner-approved 2026-11-15): references/search-rules.md reviewed and made compact, 85 rules to 51, each marked binding (38: SKILL.md, lit.py or a template relies on it) or guidance (13); 503 lines / 59,965 bytes to 135 / 22,097. The reason and sources of each rule, the source keys and how the sources were read moved to the new references/search-rules-sources.md under the same ids (102 lines / 26,205 bytes). Merged duplicates, old ids listed under 'Retired ids': 32 merges (e.g. E3 into E2, F2 and G9 into F1, F8 and F9 into F6, F13 into D3, H1 and C6 into H2, H5 into A6) and two dropped (C10 co-citation chasing: optional and lit.py has no command; D4 piloting a screening form: team calibration). Removed: the 'Where the sources disagree' summary (each disagreement kept with the rule it resolves) and the workflow list (one sentence now). Wording aligned with lit.py: evidence measured/modelled/cited/inferred (E8), verified confirmed/corrected/not-found/indirect/abstract-only (F5, was two other label sets), derived values in the note or an inferred row (E5, was 'separate columns' the ledger does not have). 'Most important 12' moved to the top and says that B10 and D5 are guidance the procedure does not yet do. A fresh checker (Sonnet 5.5) re-read 25 load-bearing source claims in the full texts: all confirmed; corrected MECIR C29 (highly desirable, not mandatory) and the Tri14 section of the tables estimate (3.5). SKILL.md: pointers to both files; 'conditions usually do' cites Tri15, whose abstract says it (was Tri14). No cross-skill pointers. loop.py eval exit 0 before and after. Provisional: no blind judged run of the cases (never run for this unit).

## 0.3.0 (2026-11-15)
- Failed searches are logged (arXiv retried and paced); keys follow the first author after a merge; self-checked ledger label; DEVONthink only through MCP tools (lit.py no longer calls osascript; search --hits); absence, verify-by-author-year and fetch --papers guidance (O2, O3, O4)

## 0.2.1 (2026-11-14)
- lit.py text/quote: the cache file name is cut to the 255-byte file-name limit (hash keeps it unique), and a too-long name beside the PDF falls back to the cache folder; a DEVONthink PDF named after a 250-character sentence no longer fails (O1)

## 0.2.0 (2026-11-08)
- Semantic Scholar key also from the macOS Keychain; calls paced to 1 per 1.1 s across all lit.py processes (keyed limit 1/s); keyed relevance search retries and falls back to bulk on 429 (owner's request 2026-11-08)

## 0.1.1 (2026-11-07)
- Semantic Scholar without a key (owner, 7 Nov): the shared keyless pool flips between 200 and 429 (measured: relevance search 429 on 8 of 8 calls, `/search/bulk` and paper lookups answering). Patient jittered retries (capped 30 s), relevance search gives up after two quick tries and falls back to `/search/bulk` sorted by citations, logged as such (a keyless search went from 223 s to 12 s).
- Full text (pilot to_fetch.md: 15 papers the owner fetched by hand, several free): new routes for bioRxiv/medRxiv (latest version via api.biorxiv.org), eLife (fixed PDF address; doi.org served HTML) and a Europe PMC DOI-to-PMCID lookup feeding the open-access XML route. Re-run on the 15: 4 now arrive without the owner (was 0); the rest are publisher sites that refuse scripts (J Neurosci, APS, OUP, Nature, Elsevier).
- DEVONthink through MCP (owner: every agent has it): SKILL.md uses `search_records` with the bare DOI and `get_imported_record_path`; new `lit.py fetch --file PATH` runs the page-1 identity check on a path found that way (all 15 owner-fetched records passed). Profile names where the owner saves fetched papers.
- evals: 48 offline tests (5 new).

## 0.1.0 (2026-11-06)
- Created at the owner's request (2026-11-04 to 06): literature research and claim verification as a building block (frame, search with a log, chase citations, screen, evidence ledger, fresh checkers, synthesis). Owner choices: sources PubMed, Semantic Scholar, arXiv, OpenAlex, the web, DEVONthink when reachable; paywalled papers from DEVONthink, else listed for the owner; output in docs/literature/<topic>/.
- `references/search-rules.md` distilled from Cochrane ch. 4, PRISMA-S, PRISMA 2020, Garritty 2021, Hirt 2023, Greenhalgh & Peacock 2005, Jergas & Baethge 2015, Greenberg 2009, Tripathy 2014, Pautasso 2013 (Copilot helper, Sonnet 5.5; reviewed). `scripts/lit.py` (Copilot helper; reviewed).
- Piloted on a real question (NMDA at dLGN -> L2/3 synapses, simple_complex_v1): 54 logged queries, 829 candidates, 15 ledger rows, a fresh checker from another model family (GPT-6 Luna) confirmed 6, corrected 1, rejected 1, found 1 indirect. Fixed from the pilot before release: DEVONthink and folder matches need DOI or a 0.9 title match plus a page-1 identity check (four wrong PDFs in the pilot); downloads must be real PDFs (Cloudflare pages were saved as PDFs); a Europe PMC full-text route; keys from DEVONthink names, never "nd"; bulk screening; PubMed boolean-query hint; S2 key message; SKILL.md says checkers confirm the file's identity first. `evals/run.py`: 43 offline tests pass; judged cases written, not yet run blind (provisional).
