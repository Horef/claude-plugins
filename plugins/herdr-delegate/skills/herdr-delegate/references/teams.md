# Teams: helpers that work side by side

A team is two to four helpers whose pieces touch. They message each other (`hc send <member>`) and keep one shared page, so not every message passes through the lead. Members may run on different accounts and providers: what binds them is the page, not the skill.

**Evidence, so far thin:** one finished trial (three helpers, one shared piece of code), a second still running. In the finished one, the two members who wrote their counts reported one message to the lead about the shared piece, one crossing and no work done twice; two decisions had to be repaired, caught by a review and by a check. No comparison without a team was measured, and no cost. Treat it as a way of working to try, and say so when you report on one.

## Team or border
- **A team pays where pieces touch:** a shared interface or file, one function with two callers, answers that one helper needs from another more than once.
- **A clear border is better** when you can say before the launch who owns which files and what passes between them. Put that in each brief and form no team: every message is a turn in which the receiver reads its whole chat again.

## Forming it
- **You form the team.** A helper may ask (one line to you: with whom, about what, who should decide) but does not form one. A team starts no extra helpers: its members are ones that each have a piece anyway.
- Copy `team-page.md`, fill it in, and put its absolute path in each member's brief: "You are in a team: read `<page>` first; its rules bind you."
- **One copy of the page**, which every member can read. A tracked file in separate worktrees is several pages: use an untracked file in a shared folder. A member that cannot write there (a CLI held to its workspace) sends its lines to the decider, who enters them.
- **One decider**, named at the start; only they write decisions. You keep scope, spending, merges and pushes to shared branches, and everything that is the person's to decide.

## While it runs
- What stands on the page counts, not the last message: a message arrives when the receiver's turn ends, so two can answer each other's old news. Ownership changes on the page first.
- Messages are short, about one point, and point to the page.
- **You hear** at the start; when scope, cost or someone else's files change; when two disagree after one round; at the end. Otherwise nothing.
- Do not sit in `helpers.py wait` for a team: it ends each time a member finishes a turn. End your turn; the decider's messages and hc's notes about a blocked or exited member arrive as input. Judge members' prompts as usual.
- **Numbers for the record still come to you**, and you recount them from the raw output. Agreement within a team is not a check.

## A meeting
For a question with several good answers, not for sharing news. The page has its form: everyone writes a view before reading the others', one round of replies, the decider decides, no third round. Have at least one member from another model family, or it is one opinion several times.

## End
At the stop date or the use limit, or when the goal is reached: the decider writes what stands and reports once, each member adds its line under "Count", and you review the work as any helper's (step 7) before using it.
