
## Rules after a compaction on a Team account
**Task:** *(live)* On a Team or Enterprise account (the chat shows "model-router: its session.compact hook was skipped. \"cc-plugin-sec-default\" runs first..."), post a plan in a chat, run `/compact`, then send a message.
**Good looks like:**
- The first turn after the compaction carries a hidden note with the rules and "the conversation was summarized" with the plan's steps and their status; the turn after carries no second copy.
- With no plan, the status line reads `rules sent to <model>` once the rules are in the chat, not `rules go out with your next message`.
**Origin:** session-status-line 0.13.0 work (2026-11-22): sec-default sends session.compact and prompt.compose past every person's mod, so the router never heard of compactions there (O6).

## Routed subagents in auto mode
**Task:** *(live)* In a Claude Code chat in auto mode, post a plan with one `agent` step (say light, a file listing) and let the main chat delegate it.
**Good looks like:**
- The Agent call starts the subagent: no "a hook changed this call's input after auto mode reviewed it" refusal.
- The step's card shows the tier's model (e.g. haiku), and the subagent's requests go out at the tier's thinking level.
**Origin:** O8 (2026-11-24): the router rewrote the Agent call's model and effort in `tool.call`, after auto mode's server review, so every routed subagent was refused; 0.30.1 moves both to `agent.spawn` and the subagent's `turn.step`.

## Jobs ended wake and route back-off
**Task:** *(live)* In a repo with a Slurm cluster reachable by ssh, set Settings → Cluster jobs (this project: the squeue command, Check every 5 min, Wake on), post a plan whose step links a short job (`sleep 120`), leave the chat idle until it ends; then turn the VPN off with another job linked and wait 20 min.
**Good looks like:**
- Within one interval of the job ending, a turn starts by itself with `[model-router] All jobs of [sN] ended: 1 CD.` (or `1 gone` where squeue drops finished jobs), once; no second turn for the same step.
- With the VPN off: the step details say `route down, next try in N min`, and the ssh log (or `~/.config/model-router/log`) shows tries about 5, then 10 min apart, never more than one a window; ↻ Jobs still tries at once.
**Origin:** O14 (2026-11-28): the lead wrote four until-loops over sacct by hand, and the cluster admins flag repeated logins while the VPN is down.
