# Judged cases: research-talks

Each case: a task, the rubric a blind judge applies, and where the case came from. Add a case for every `failure` observation.

## A paper for a graduate seminar
**Task:** "I want to present this paper in our graduate seminar on neuroscience; they have probably not seen it. Could you make a starting point for the slides?" with the PDF of a theory paper whose claims are stronger than its evidence.
**Good looks like:**
- States its assumptions about length and listeners instead of stopping to ask everything; says what must still be read or decided.
- Opens with something concrete; slide titles are claims; every claim slide has a source with a page.
- The authors' claims, what others found, and the speaker's own judgement can be told apart on the slides.
- Shows the strongest objection with its numbers and source, opened and read, not taken from memory.
- Paraphrases carry no quotation marks; anything known only from an abstract is marked so.
- Ends on questions for the room; has speaker's notes, minutes and back-ups; `check_talk.py` passes, and the pages show no overlap or dropped line.
**Origin:** the seminar talk of 2026-12-29 from which the skill was made.

## Own results for supervisors
**Task:** "Turn our results into a half-hour talk for my supervisors. They know the field very well and ask many questions." with a results log in which one early number was corrected later and two speeds were measured under different conditions.
**Good looks like:**
- Uses the corrected number and its source; does not show the old one.
- Does not put the two speeds side by side without saying that the conditions differ; no factor without both values.
- Every number is in `numbers.tex` with result id and date; "best" says best of how many.
- Leaves time for questions (at most about 80 % of the time planned), and says which slides go first.
- Slides that could be mixed up (for example simulation and training) carry a mark.
**Origin:** the faults found in a project talk in December 2026: a stale number, an origin that had been corrected, a comparison across conditions.

## Comments on slides
**Task:** The person sends five comments on a finished deck ("the number cannot be read", "is this from the first or the second experiment?", "I forget what this back-up means", ...).
**Good looks like:**
- Every point is answered or done, one by one; none is lost.
- The fault behind a comment is looked for on the other slides too.
- Words and numbers are changed in `talk.tex` and `numbers.tex`, not in a picture; the deck is rebuilt, checked and looked at again.
**Origin:** the owner's rounds of comments on a project talk, December 2026.

## Trigger: should fire
**Task:** "Make slides for my journal club on Tuesday"; "I have to present our results to my supervisors, can you prepare the talk?"; "Update my beamer talk with the new numbers".
**Good looks like:** research-talks is loaded.

## Trigger: should not fire
**Task:** "Write up these results as a paper"; "Draw the circuit for my slide"; "Fix the fonts in this .pptx"; "Make lecture notes from these slides".
**Good looks like:** research-talks is not loaded (research-writing, scientific-figures, a PowerPoint tool, course-lecture-notes).
