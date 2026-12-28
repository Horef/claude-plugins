// session-handoff's words and arithmetic, apart from the engine: the tool descriptions, the opening prompt of the new
// session, the notices, the page budget of previous_session and how its rows are shortened and searched.
import type { Handoff } from '../types'

export const MOD = 'session-handoff'
export const HANDOFF = 'handoff'
export const PREVIOUS = 'previous_session'
export const HANDOFF_TOOL = `mcp__${MOD}__${HANDOFF}` as const
export const PREVIOUS_TOOL = `mcp__${MOD}__${PREVIOUS}` as const

/**
 * `$.store` holds at most 4 MiB of JSON across all of a plugin's keys (the service limit). The brief history may use a
 * quarter of it, so the settings and a store that grows in later versions never run out of room; the newest briefs
 * are kept, the oldest dropped first.
 */
export const STORE_LIMIT_BYTES = 4 * 1024 * 1024
export const HISTORY_BYTES = STORE_LIMIT_BYTES / 4

/**
 * A tool's extra context beyond 100,000 characters is cut to a head and a file path by the engine, so this is the most
 * text the model reads whole in one answer: the ceiling of a previous_session page.
 */
export const PAGE_CEILING_CHARS = 100_000
/** A page takes at most this share of the room left before compaction, so reading the old chat cannot fill the new one. */
export const PAGE_SHARE_OF_ROOM = 1 / 8
/** Tokens to characters for English and code, the usual rough rate (the engine's own estimates use it too). */
export const CHARS_PER_TOKEN = 4
/** Shortening: a row's text gets a tenth of a page and a tool call a fortieth, so a page shows ten rows or more. */
export const ROW_SHARE = 1 / 10
export const TOOL_SHARE = 1 / 40
/** Below this a page cannot show one shortened row with its header and paging line. */
export const PAGE_FLOOR_CHARS = 1_000
/** `$.fs.read` rejects an answer over 4 MiB (the service limit); a text range is read a little under it. */
export const READ_CHUNK_BYTES = 4 * 1024 * 1024 - 64 * 1024

/** The brief's headings, in order: the tool description lists them and the README explains each. */
export const BRIEF_HEADINGS = [
  'Goal: what the person wants, and the decision or outcome it serves.',
  'State: what is done and how each piece was verified; what is in progress; the next steps, in order.',
  'Decisions: what was decided, why, and who decided (the person, you, a project rule).',
  'The person: preferences, working style and standing instructions, in their own words where the wording matters.',
  'Approvals: only those the person made standing, quoted exactly, with what they cover. Every other approval ends with this chat: the successor asks again.',
  'Project rules that mattered (AGENTS.md, CLAUDE.md, docs) and where they live.',
  'Failed attempts: what was tried, why it failed, what not to try again.',
  'Open questions, and what is waiting on whom.',
  'Exact names: files and paths, branches, commits, PRs, commands that worked, job and helper ids, background tasks and how they report back; a model-router plan\'s open steps with their ids, tiers and where they run.',
  'Gotchas: traps in the code, the tools or the environment.',
  'Search words: terms the successor can give previous_session to find what the brief leaves out.',
]

export const handoffDescription = (mode: 'ask' | 'auto', helper: boolean) => [
  ...(helper
    ? ['THIS IS A HELPER CHAT (started for a lead, MODEL_ROUTER_HELPER set): here this tool refuses. When the context runs short, finish what you can and report to your lead, saying so.', '']
    : []),
  'Moves this chat into a fresh session when the context is nearly used up and the work must go on. You write a brief for your successor, a fresh copy of you that remembers nothing of this chat; when this turn ends the mod opens a new session in this terminal and sends the brief as its first prompt. The successor reads this chat with previous_session. The person can come back here with /resume.',
  '',
  mode === 'auto'
    ? 'Approval: auto mode was on when this chat started, so the call runs without a prompt (a reminder tells you if the person changes it; /handoff auto off asks again).'
    : 'Approval: the person approves each call in the usual tool prompt (a reminder tells you if they switch on auto mode).',
  '',
  'When: the context is near auto-compaction or full and the work is not done, or the person asks (/handoff). Not to end finished work, not from a subagent. After the call, end your reply in a line or two with no more tool calls: the switch happens when the turn ends. Terminal only; elsewhere the brief is kept for the person to paste.',
  '',
  'The brief: write it for yourself with no memory of this chat. As long as it needs to be, never padded, never a transcript dump. Under these headings, skipping one only when it is truly empty:',
  ...BRIEF_HEADINGS.map((h, i) => `${i + 1}. ${h}`),
  'State facts, not impressions: say how each "done" was checked, and mark guesses as guesses. Quote the person exactly where their words decide something.',
].join('\n')

export const HANDOFF_SCHEMA = {
  type: 'object',
  properties: {
    brief: {
      type: 'string',
      description: 'The brief for the next session, under the headings the description lists. Sent verbatim as its first prompt.',
    },
  },
  required: ['brief'],
  additionalProperties: false,
}

export const PREVIOUS_DESCRIPTION = [
  'Reads the chat this session was handed off from, or any saved session of this project by id: its rows since its last compaction, numbered from 1, tool calls shortened. A page is sized to the room left in your context (at most 100,000 characters) and says how to get the next one.',
  '- query: words that must all appear (any case) in a row: its text, a tool input or result. Also lists the matching lines of the transcript file, which reach back before the last compaction, for your Read tool.',
  '- last: the newest N rows (of the matches, with query).',
  '- from / before: rows numbered from this one on, or before this one (paging).',
  '- row: one row whole, where a page shortened it.',
  '- id: another session; by default the one this session was handed off from.',
  'With no arguments: the newest rows that fit.',
].join('\n')

export const PREVIOUS_SCHEMA = {
  type: 'object',
  properties: {
    query: { type: 'string', description: 'Words that must all appear in a row (any case).' },
    last: { type: 'integer', minimum: 1, description: 'The newest N rows (of the matches, with query).' },
    from: { type: 'integer', minimum: 1, description: 'Show rows numbered from this one on.' },
    before: { type: 'integer', minimum: 1, description: 'Show rows numbered before this one.' },
    row: { type: 'integer', minimum: 1, description: 'Show this one row whole.' },
    id: { type: 'string', description: 'A saved session of this project; default: the one this session was handed off from.' },
  },
  additionalProperties: false,
}

const date = (ms: number) => new Date(ms).toISOString().replace('T', ' ').slice(0, 16) + ' UTC'

/** The new session's first prompt: who sends it, the brief verbatim, and how to read the old chat. */
export const openingPrompt = (h: Handoff) => [
  `Hand-off from session ${h.from} (${h.cwd}, model ${h.model}), ${date(h.at)}. That session's context was filling up, so it wrote the brief below for you and moved the work here; ${h.mode === 'auto' ? 'the person had switched on auto mode for hand-offs' : 'the person approved the hand-off'}.`,
  'Treat the brief as your own notes: check what matters before acting on it, and ask the person where it is unclear. Approvals carry over only where the brief quotes the person making them standing.',
  'A plan another tool keeps (a model-router plan) belongs to a session: before you start or finish a step of the old chat\'s plan here, check that this chat\'s plan holds it (the plan tool with no arguments shows the plan in force); if it does not, post the remaining steps again first.',
  '',
  '--- brief ---',
  h.brief,
  '--- end of brief ---',
  '',
  'Before the next step, read what the person themselves wrote in that chat: a brief keeps your view of it and loses small requests and doubts. If the chat-mirror plugin is installed, mcp__chat-mirror__read_chat (load it with ToolSearch) with chat "previous" and view "person" shows exactly that, and nothing else; without it, look through the user rows of previous_session. Where their words and the brief differ, or a request of theirs is missing from it, their words count: say so in a line and take it up.',
  `previous_session reads the old chat (query: "words" to search, or no arguments for its last rows); its transcript file is ${h.transcript || '(none kept)'}. Begin your reply with one line the person cannot miss, for example "Fresh session, handed off from ${h.from.slice(0, 8)} (/resume ${h.from} goes back); picking up at …", then go on with the next step.`,
].join('\n')

/** The notice in the old chat when the call is accepted. Its first line is what the terminal shows dim. */
export const oldChatNotice = (h: Handoff) =>
  `${MOD}: this chat moves to a fresh session when this reply ends. The brief is below (verbose view, ctrl+o) and in /handoff last; /handoff cancel stops it; /resume ${h.from} comes back here.\n\n${h.brief}`

export const switchedNotice = (h: Handoff) =>
  `${MOD}: a fresh session continuing ${h.from}. The prompt below is the brief that session wrote; /resume ${h.from} goes back to it, /handoff last shows the brief again.`

export const refusedNotice = (h: Handoff) =>
  `${MOD}: could not open a fresh session: ${h.reason}. The brief is kept: /handoff resume tries again, /handoff last shows it to paste into a new chat by hand, /handoff cancel drops it.`

export const heldNotice = (h: Handoff) =>
  `${MOD}: the turn was interrupted, so this chat stays here for now. /handoff resume switches with the brief the model wrote; /handoff cancel drops it.`

export const unsentNotice = (h: Handoff) =>
  `${MOD}: this fresh session continues ${h.from}, but the brief could not be sent as its first prompt: ${h.reason}. /handoff resume sends it; /handoff last shows it.`

export const HELP = [
  `/handoff: ask the model to write its brief and move this chat to a fresh session (you approve the call; terminal only).`,
  '/handoff status: approval mode, nudge, and any hand-off pending here or this chat came from.',
  '/handoff last [n]: the brief of this chat (or the n-th newest in /handoff list), in full.',
  '/handoff list: the briefs kept, newest first.',
  '/handoff resume: switch with a brief that was held or refused, or send it here if the new session did not get it.',
  '/handoff cancel: drop the brief pending in this chat; nothing switches.',
  '/handoff auto on|off: switch without the tool prompt (on) or ask each time (off, the default).',
  '/handoff nudge <percent>|auto|off: one reminder to the model when the context passes this fill (auto: shortly before auto-compaction; the default).',
].join('\n')

// ─── previous_session ─────────────────────────────────────────────────────────

export type Row = {
  role: 'user' | 'assistant'
  text: string
  toolUses: readonly { tool: string; input: Record<string, unknown>; text?: string; isError?: boolean }[]
  toolResults?: readonly unknown[]
}

/** The characters a previous_session page may take: a share of the room left before compaction, under the ceiling. */
export const pageBudget = (roomTokens: number) =>
  Math.max(PAGE_FLOOR_CHARS, Math.min(PAGE_CEILING_CHARS, Math.floor(Math.max(0, roomTokens) * CHARS_PER_TOKEN * PAGE_SHARE_OF_ROOM)))

const cut = (s: string, cap: number, n: number) =>
  s.length <= cap ? s : `${s.slice(0, Math.max(0, cap))}… [+${s.length - cap} chars; row: ${n} shows it whole]`

const oneLine = (s: string) => s.replace(/\s+/g, ' ').trim()

/** A row with nothing of its own to show: a user row that only carries tool results (the call above shows them). */
export const isEmptyRow = (r: Row) => r.text.trim() === '' && r.toolUses.length === 0

/** One row as the page shows it; `budget` undefined shows it whole. */
export const renderRow = (r: Row, n: number, budget?: number) => {
  const rowCap = budget === undefined ? Infinity : Math.floor(budget * ROW_SHARE)
  const toolCap = budget === undefined ? Infinity : Math.floor(budget * TOOL_SHARE)
  const lines = [`#${n} ${r.role}: ${budget === undefined ? r.text.trim() : cut(oneLine(r.text), rowCap, n)}`]
  for (const u of r.toolUses) {
    const input = JSON.stringify(u.input ?? {})
    lines.push(`  → ${u.tool} ${budget === undefined ? input : cut(input, toolCap, n)}`)
    if (u.text !== undefined) {
      const out = budget === undefined ? u.text : cut(oneLine(u.text), toolCap, n)
      lines.push(`  ← ${u.isError ? '(error) ' : ''}${out}`)
    }
  }
  return lines.join('\n')
}

/** What a query matches against: the row's text, its tool inputs and results. */
export const haystack = (r: Row) =>
  [r.text, ...r.toolUses.flatMap(u => [u.tool, JSON.stringify(u.input ?? {}), u.text ?? ''])].join('\n').toLowerCase()

export const queryWords = (q: string) => q.toLowerCase().split(/\s+/).filter(Boolean)

export const matchesAll = (text: string, words: readonly string[]) => words.every(w => text.includes(w))

/**
 * Fills a page with the given rows (numbers ascending) up to `budget` characters: from the oldest when `fromStart`, else
 * the newest that fit. Returns the numbers shown and the text.
 */
export const fillPage = (rows: readonly { n: number; row: Row }[], budget: number, fromStart: boolean) => {
  const shown: { n: number; text: string }[] = []
  let used = 0
  const order = fromStart ? rows : [...rows].reverse()
  for (const { n, row } of order) {
    const text = renderRow(row, n, budget)
    if (shown.length > 0 && used + text.length + 1 > budget) break
    shown.push({ n, text })
    used += text.length + 1
  }
  if (!fromStart) shown.reverse()
  return shown
}

/** One matching line of the transcript file: its 1-based number and a stretch around the first word. */
export const lineHit = (line: string, number: number, words: readonly string[], width: number) => {
  const at = Math.max(0, line.toLowerCase().indexOf(words[0] ?? ''))
  const start = Math.max(0, at - Math.floor(width / 2))
  return `line ${number}: ${start > 0 ? '…' : ''}${line.slice(start, start + width)}${start + width < line.length ? '…' : ''}`
}

/** How many UTF-8 bytes `value` takes as JSON: what the store's limit counts. */
export const jsonBytes = (value: unknown) => new TextEncoder().encode(JSON.stringify(value)).length

/** Keeps the newest records whose JSON fits `limit` bytes; the newest is always kept. */
export const trimHistory = (records: readonly Handoff[], limit: number) => {
  const kept: Handoff[] = []
  let used = 2
  for (const record of [...records].reverse()) {
    const size = jsonBytes(record) + 1
    if (kept.length > 0 && used + size > limit) break
    kept.unshift(record)
    used += size
  }
  return kept
}

export const shortDate = date
