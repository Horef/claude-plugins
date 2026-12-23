# Brief
Status: current (verified 2026-12-22)

## Purpose
> The whole repo simply collects plugins I have made for me and others. [project-foundations:] I would like any agent I start from one of such repos understand exactly what we did, why we did that, where we are going, why we are going there. [strange-loop:] The idea is to have a skill improve itself from use and be aware of its own shortcomings, so no human has to constantly monitor its behavior and try to invent improvements by hand. (Sergiy, 2026-12-22)

About project-foundations he said more: "I would like the skill to produce projects which are like an external mind or collective memory of all the agents who have worked on that and such that all can contribute and use", so that an agent also knows "any other thing I, as a human, currently have to keep track of and remind the model of"; and it is "a good scaffolding for running and testing things, building clean and good architectures". The other plugins have a simpler purpose, which their README or SKILL.md states.

## Goals
In order of importance now (confirmed by Sergiy, D16). Plans name the goal they serve (`Serves: G1`); an id is never reused.
- **G1. A project is a shared mind.** Why: it takes over what Sergiy now has to remember and repeat to each agent. We will know by: a fresh agent answers the cold-start questions of a project correctly, and its owner stops having to say "this already exists".
- **G2. Skills improve themselves from use, without getting worse.** Why: nobody has time to maintain them by hand, and changes that agents write for themselves gave no average gain in the studies we read, and some systems gamed their own checks (D3, D4). We will know by: lessons turn into versions that keep their evals passing, and a current version beats an old one in a blind comparison (first tried on 2026-12-23 with two skills: not shown, `docs/plans/do-skills-improve.md`).
- **G3. Work runs on the cheapest model that does it well and does not stop when a limit is near.** Why: usage is the scarce resource across several accounts and subscriptions. We will know by: steps finish on the tier they were planned for, and chats do not stop mid-turn on a limit. Kept up by: observations and releases of the router plugins (D11).
- **G4. Research from question to write-up, each claim tied to its evidence.** Why: much of the recorded use of these skills comes from his own research projects. We will know by: a claim in a figure, note or paper can be followed to its source. Kept up by: observations from his research projects and releases of the research skills.
- **G5. Other people can install one skill and use it.** Why: the marketplace is shared, and the first outside user found it too complex (D13). We will know by: a newcomer gets from the guide to a first working use without asking. Kept up by: the guide pages, updated with each change users see (D13).

Later, not now: merging the router plugins (D11), a second marketplace (D8).

## Non-goals
- Notes about one project: they belong in that project's own docs.
- Skills that need each other to work (D12).

## Users / stakeholders
Sergiy Horef: owner; approves major versions, kernel changes and anything that restructures his own material (D4, D10). His father: user of the mods in the desktop app, contributor through pull requests. Anyone who installs from the marketplace.

## Constraints
The repository is public: no user-specific absolute paths, account addresses, credentials or private project content. Skills must work in harnesses without plugins or hooks (D5).

## Said by the owner
- 2026-12-23 (Sergiy): "Do you think that it might make for a good paper? I would also like to write a paper on the foundations architecture, perhaps"

## Open questions
- Ask GENOME-Q1 (Sergiy, 2026-12-22): does this Purpose hold for the whole repository, and is the order G1 to G5 right? (answered: D16)
