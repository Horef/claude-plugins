# Reader brief template (docs-for-people step 5)
Status: current (2026-12-20)

Copy this into one file per persona and round (`docs/reviews/readers/round-<N>-<persona>.md`), fill the angle brackets, and give it to a fresh agent together with the docs and nothing else.

````markdown
# Reader brief: <persona name>, round <N>

You are <persona, one or two lines: who they are, what they know, what they have never used>.
Example: a lab member who writes Python analysis scripts, has an account on the lab cluster and has submitted a job once with a colleague's help; has never used this tool.

You want to: <their first job, in their words>.
You have: <what they arrive with: code in a folder, an account, a laptop, nothing installed>.

You have only these documents: <list of files or the pasted text>. You cannot read the code, ask the author or search the web. Do not guess what the author meant; when the text does not say, that is the finding.

Do the job on paper:
1. At each point, write the command you would type next and what you expect to see.
2. Mark where you would stop, get stuck or give up, and why.
3. Then list every question you have, each marked **must** (I cannot go on without it) or **nice** (I could go on, but it would help), with the sentence or heading you were reading when it came up.

Answer in a file that starts with: `Status: review answers (round <N>, <date>)`.
````
