# What makes repo docs work for people: the research behind the rules
Status: draft (2026-12-20). Diataxis and Standard Readme were fetched on 2026-12-20; the other sources are cited from the writer's knowledge and say "not re-fetched". Before relying on a quoted detail, open the source and update its "checked" date.

Read when a rule in SKILL.md steps 3 and 4 is in doubt, or when the person asks why the README is this short.

## 1. Four kinds of documentation (Diataxis)

- **Source:** Daniele Procida, *Diátaxis: a systematic approach to technical documentation authoring*, https://diataxis.fr (grown from his Divio documentation system and talk "What nobody tells you about documentation", PyCon Australia 2017; the talk's date is from memory). The home page quotes adoption at Vonage, Gatsby and Cloudflare's developer docs. Checked: home page fetched 2026-12-20 ("four distinct needs, and four corresponding forms of documentation - tutorials, how-to guides, technical reference and explanation"; documentation "should itself be organised around the structures of those needs"); the axes below are from the site's compass page as the writer knows it, not fetched.
- **Claim used:** documentation answers four different needs on two axes (action vs. cognition, study vs. work): **tutorials** (learning-oriented, a lesson the reader follows to a first success), **how-to guides** (goal-oriented, steps for a competent user with a task), **reference** (information-oriented, dry, complete, structured like the product), **explanation** (understanding-oriented, why and context). Mixing them on one page fails both readers: a tutorial interrupted by reference tables loses the learner; a how-to padded with explanation slows the worker.
- **Used in:** SKILL.md step 4 (the guide split, and sorting an old manual's paragraphs into the four kinds before moving them).

## 2. The README as a front door

- **Standard Readme**, Richard Littauer, https://github.com/RichardLitt/standard-readme (`spec.md`). Required sections include title, short description, install and usage. The short description "must be less than 120 characters", on its own line, matching the package manager's and GitHub's description. The long description quotes perlmodstyle (Kirrily "Skud" Robert): a reader "should be able to refresh their memory without hitting 'page down'", with "a progressively greater amount of knowledge" further down. A table of contents is required only for READMEs of 100 lines or more. Checked: spec.md fetched 2026-12-20.
- **GitHub Docs, "About READMEs"**, https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes: a README says what the project does, why it is useful, how users get started, where they get help, and who maintains it; longer documentation belongs in a wiki or docs. Checked: not re-fetched (2026-12-20).
- **Make a README**, Danny Guo, https://www.makeareadme.com: "too long is better than too short" for content, but long docs move to separate pages; a usage example as early as possible. Checked: not re-fetched (2026-12-20).
- **Write the Docs, "A beginner's guide to writing documentation"** (Eric Holscher), https://www.writethedocs.org/guide/writing/beginners-guide-to-docs/: what a README must answer first (what is it, how do I install it, how do I use it, where do I get help); "people will not use your code if they don't know it exists or cannot figure out how to install it". Checked: not re-fetched (2026-12-20).
- **Used in:** SKILL.md step 3 (the five sections, their order, the 120-character first line, no page-down before the commands).

## 3. What READMEs actually contain, and what readers miss

- **Prana, Treude, Thung, Atapattu, Lo**, "Categorizing the content of GitHub README files", *Empirical Software Engineering* 24 (2019), 1296-1327 (arXiv 1802.06997, 2018). Manual coding of 4,226 README sections from 393 repositories into eight categories (what, why, how, when, who, references, contribution, other). "What" and "how" are common; "why" (purpose, comparison with alternatives) and "when" (status) are frequently missing. Checked: not re-fetched (2026-12-20).
- **Aghajani, Nagy, Vega-Márquez, Linares-Vásquez, Moreno, Bavota, Lanza**, "Software documentation issues unveiled", ICSE 2019. A taxonomy of 162 documentation issue types from 878 artifacts; the most common are incompleteness, outdated content and incorrect instructions, and "how to get started" problems among users. Checked: not re-fetched (2026-12-20).
- **Used in:** the "what it is in two lines" rule (the line-two "for whom, what it does not do" answers the missing "why"); the rule that commands come from a real run (step 2) and are kept in tests (project-foundations users module), against outdated and incorrect instructions.

## 4. READMEs of well-liked tools (patterns, not templates)

Patterns from tools people praise for being easy to start with (as their READMEs looked to the writer; not re-checked 2026-12-20):
- **ripgrep** (BurntSushi/ripgrep): one-paragraph "what it is", a screenshot of real output, a short "quick examples comparing tools", then links to a separate GUIDE.md for the full user guide and FAQ.md. The manual is a link, not a section.
- **fd** (sharkdp/fd): a one-line description, a demo, "Features" as short bullets, "How to use" with five to ten real commands each with a one-line comment.
- **httpie** (httpie/cli): one-line description, install link, two or three example commands up top; full docs on a separate site.
- **uv** (astral-sh/uv): highlights, install as one command, then a few "getting started" commands, then links to the docs site per need (projects, scripts, tools, Python versions).
- **Shared pattern:** the first screen answers what it is and lets the reader type something real; everything else is one link away and named by the reader's need.
- **Used in:** SKILL.md step 3 (the Next section as needs, not as a table of contents) and the one-screen limit.

## 5. Why a writer cannot test their own docs, and why readers can

- **Curse of knowledge:** Steven Pinker, *The Sense of Style* (2014), chapter 3: writers cannot imagine not knowing what they know, and it is the main cause of unclear prose; the remedy is to show drafts to real readers. Original experiment: Camerer, Loewenstein, Weber, "The curse of knowledge in economic settings", *Journal of Political Economy* 97 (1989). Checked: not re-fetched (2026-12-20).
- **Usability testing with few users:** Jakob Nielsen, "Why you only need to test with 5 users", Nielsen Norman Group (2000): a handful of test users find most usability problems, and several small rounds beat one large one. Checked: not re-fetched (2026-12-20).
- **In this genome:** research-writing's fresh-reader loop (its SKILL.md section 6): readers who have only the document, mixed model families, questions grouped by theme with an outcome each, stop after a round with no new must questions or after three rounds.
- **Used in:** SKILL.md step 5 (newcomer personas as readers, a fresh agent per round, several small rounds, a cheap reader for a newcomer because a strong one fills gaps a newcomer cannot).

## Gaps in this file

No source here measures README length against adoption directly; the one-screen limit rests on the "page down" line Standard Readme quotes from perlmodstyle, the tools in section 4 and the owner's own reading (O87). A study that measures it would replace that argument.
