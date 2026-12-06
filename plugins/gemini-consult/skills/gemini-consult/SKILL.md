---
name: gemini-consult
description: "Ask a Gemini model for a consult (second opinion, review, explanation, research question) from the terminal with gconsult: one brief plus files in, one markdown answer out. Three backends: messenger (the default: packs prompt and files for a human to carry to any web model and bring the reply back), api (Gemini API key, free or paid) and web (your logged-in gemini.google.com in a dedicated Chrome profile, opt-in, uses the Gemini app quota). Use when asked for a Gemini opinion or consult, when a router or herdr step goes to the second tier, or to hand a question to a web chat model through the person."
---

# Gemini consult

Get a consult from a Gemini model: a second opinion, a review of a design or diff, an explanation, a research question. The answer is text only. `gconsult` sends one brief plus files and writes one markdown answer. It cannot edit files or run tools, so steps that change code go to a helper (herdr-delegate) or a subagent. Backends:

| Backend | Reaches | Cost | Notes |
|---|---|---|---|
| `api` | Gemini API | free key: small models only; paid key: billed per token | key profiles `free`/`paid` |
| `web` | gemini.google.com in a dedicated Chrome profile | the person's Gemini app quota | opt-in (`web-enable`); may break Google's terms, risk on that account; breaks when the page changes |
| `messenger` | any chat model, through the person | free | the default; writes a bundle, the person carries it and drops the reply back; blocks on them |

Design and config: `references/design.md` (D14).

## Steps

1. **Set up (once).** `sh <skill>/scripts/install.sh` puts a small launcher at `~/.local/bin/gconsult`. It runs the newest installed copy of this plugin, so plugin updates need no reinstall (`gconsult --which` shows the copy; `GCONSULT_ROOT=<skill folder>` points it at a checkout for development). `gconsult status` shows what works. API keys go in the macOS Keychain (`security add-generic-password -s gemini-consult-free -a gconsult -w`, and `-s gemini-consult-paid` for the billed key), or in the env vars `GEMINI_API_KEY` / `GEMINI_API_KEY_PAID`. The web backend needs the person to run `gconsult web-enable` (they read the warning and type yes) and `gconsult web-login` (a one-time sign-in). Never run these two for them.
2. **Write the brief** to a file: the question, what you already know or decided, what kind of answer you want (verdict, ranked list, critique) and how long. The model sees only the brief and the files, so name everything it needs.
3. **Ask:** `gconsult ask --brief brief.md --files <paths> [--backend api|web|messenger] [--model M] [--key free|paid]`. The default is `messenger` (config `default_backend`): use `api`, `web` or `auto` (config `auto_order`, web then api, skipping unavailable ones) only when the person asked for that backend, or set it as their default, since those reach their account or bill it. **When the person is away** (asleep, AFK, a night run), messenger cannot work, since nobody carries the bundle. Then use `--backend api` only if they allowed it for unattended runs. Otherwise don't consult through gconsult: hand the question to a helper (herdr-delegate's `second` tier) or wait until they're back. Never start a messenger run that will sit unanswered. stderr lists every file sent. Secret-looking files are refused unless the person allowed `--allow-secrets`. Run it in the background when the wait may be long (web answers take minutes).
4. **Read the result.** The last stdout line is JSON (`exit`, `out`, `backend`, `model`, `key`, `usage`, `run_id`). Read the `out` file. Exit codes: 0 answered, 1 error (`error` says why; a free key on a paid-only model hints `--key paid`: ask the person before you spend on the paid key), 2 no backend available, 3 messenger waiting (`waiting` names the bundle folder), 124 timeout.
5. **Messenger:** tell the person the bundle folder (PROMPT.md is already on their clipboard) and what to do. When they say it's done, run `gconsult collect <run_id>`, or `gconsult paste <run_id>` after they copied the reply.
6. **Weigh the answer** like any second opinion. Check its claims against the code or sources before acting on them, and tell the person what you took from it and what you didn't.
7. **When the web backend fails** ("selectors may need updating", empty response, prompt box not found): say so and use api or messenger. A fix goes in `scripts/web_selectors.json` (or an override file in `web.selectors`). Check it live after changing it (evals run only against a fake page).

## Learning loop

This skill improves itself from use. When a step here misleads you, is missing, needs a workaround, or clearly pays off, record one line (`<kind>`: failure, friction, misled, missing, workaround, win or wish):

- If `~/.config/strange-loop/genome` exists, run this (in claude.ai, on the connected computer):
  `python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note gemini-consult <kind> "<section>: <what happened, what would have helped>" --harness <harness> --context "<context>"`
- Otherwise, only if the person takes part in improving their skills (their standing instructions say so), end your reply with a block headed `Observations for gemini-consult` holding the line `- <YYYY-MM-DD> [<kind>] <section>: <text> (<harness>, <context>)`; if not, add nothing about it, except one line when the skill clearly failed.
