# The claims check: does the summary say more than its source?

Status: current (verified 2026-12-23). Run it before a milestone or a write-up, on the claims people will act on. With ten claims it costs one short agent session; the short form costs a few minutes.

Summaries drift upwards: "one run, one start" becomes "holds", "not shown" becomes "shown not", and each copy looks more certain than the last. `check` cannot see this, because it judges form. In the trial of version 7 the new structure alone did not reduce it (claims beyond their source per report, version 7 against the one before: 3.3 against 2.3 at the first try, 3.7 against 4.0 after a correction; three readers each, one repository). So a second pair of eyes compares claim and source.

How well it works: in the first two real uses, both on pages written during an upgrade, 5 of 10 claims in one project and 10 of 10 in the other said more than their source or held only in other words (as those sessions reported; not checked again here). Before that, one small trial: ten claims about one repository, five of them written to say too much, given to a light model. It proposed a weaker wording for all five and rejected none of the other five; one of the five it still called "holds", so the task below was sharpened afterwards.

## How
1. **List at most ten claims**, the strongest first, each with the id of its source. Take them from what people will read or act on: STATUS, the plans' `State` lines, `docs/BELIEFS.md`, the README, the draft report. Copy each claim word for word. A claim with no source goes on the list too, marked "no source".
2. **Give a fresh agent only that list** and the task below: not the conversation, not your opinion. A cheaper model than the one that wrote the claims is fine.
3. **Weaken the wording wherever the source says less**, in every place the claim stands (`docmap.py find "<its words>"`). Never strengthen the source to fit. If the source itself is in doubt, it gets a correcting entry; the claim follows.
4. **Record it** in the WORKLOG entry: how many were checked, how many weakened, which were not checked.

## When usage is low
Check the top three yourself, opening each source, and mark the rest "not checked against the source" beside the claim in what you hand over. Never skip the check silently: a write-up that was not checked says so.

## The task
> You check claims against their sources in this repository. You did not write them. Change nothing.
> For each claim, open the source named beside it (`docmap.py get <ID> <ID> ...` prints several entries; an entry marked as corrected is read together with the one that corrects it) and compare four things:
> 1. **How sure:** does the source say established, plausible or open, and does the claim sound surer?
> 2. **For which cases:** how many, how chosen; does the claim cover more?
> 3. **Direction:** "not shown" is not "shown not"; "no worse" is not "better".
> 4. **Caveats:** which limit in the source would change what a reader does, and is it missing?
>
> Answer in one table: claim, source, verdict (holds / says more / contradicts / source missing), the words of the source that decide it, and a wording the source does carry. A missing limit that would change what a reader does is "says more", never "holds". When the source gives several numbers (a first try and a corrected one, two gradings), say which one the claim picked. Judge the wording, not whether the claim is true. If the source does not settle it, say so.
>
> Claims:
> 1. "<claim, word for word>" (<source id or path>)

A project whose write-up already keeps a ledger of claims takes the list from it.
