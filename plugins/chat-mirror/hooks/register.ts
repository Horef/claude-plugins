// chat-mirror: a tool that shows the model a chat as the person saw it (mirror.ts parses and renders; text.ts holds the
// words), and /mirror, which asks for a recap or a drift check built on it. It reads transcript files and changes nothing.
import type { EngineInterface, Register } from 'claude-code'

import { clock, counts, page, reader, select, VIEWS } from './mirror'
import type { Ask, Item, View } from './mirror'
import { checkPrompt, DESCRIPTION, HELP, MOD, recapPrompt, SCHEMA, TOOL, TOOL_ID } from './text'

type $ = EngineInterface
type Chat = { id: string; path: string; items: readonly Item[]; previous?: string; reasoning: number; unread: number }

/** `$.fs.read` returns at most 4 MiB. */
const CHUNK = 3 * 1024 * 1024
/** A page: at most this many characters, and at most an eighth of the room left in the context (4 characters a token). */
const PAGE = 60_000
const PAGE_FLOOR = 2_000
/** Chats listed by "chain" unless a number is given: each is read whole, and a chat is some megabytes. */
const CHAIN = 10

async function readChat($: $, asked: string): Promise<Chat | { deny: string }> {
  const own = (await $.session.info()).transcriptPath
  if (!own) return { deny: `${MOD}: this session keeps no transcript file, so there is nothing to read.` }
  if (!/^[\w-]+$/.test(asked)) return { deny: `${MOD}: "${asked}" is no session id. Use "current", "previous", "previous:N" or an id.` }
  const folder = own.slice(0, own.lastIndexOf('/') + 1)
  // People and briefs name a chat by the first characters of its id.
  const fits = (await $.fs.list(folder)).map(f => f.name).filter(n => n.startsWith(asked) && n.endsWith('.jsonl')).map(n => n.slice(0, -'.jsonl'.length))
  const id = fits.includes(asked) ? asked : fits[0]
  if (id === undefined) return { deny: `${MOD}: no transcript of session ${asked} in this project (${folder}).` }
  if (id !== asked && fits.length > 1) return { deny: `${MOD}: "${asked}" begins ${fits.length} session ids: ${fits.join(', ')}. Give more of it.` }
  const path = `${folder}${id}.jsonl`
  const { size } = await $.fs.stat(path)
  const r = reader()
  const decode = new TextDecoder()
  let rest = ''
  let previous: string | undefined
  const push = (line: string) => {
    if (previous === undefined && line.startsWith('{"type":"derived-from"')) {
      previous = JSON.parse(line).sessions?.find((s: { type?: string; id?: string }) => s.type === 'claude_code_session')?.id
    }
    r.push(line)
  }
  for (let offset = 0; offset < size; offset += CHUNK) {
    const { base64 } = await $.fs.read(path, { as: 'bytes', offset, length: Math.min(CHUNK, size - offset) })
    const lines = (rest + decode.decode(Uint8Array.from(atob(base64), c => c.charCodeAt(0)), { stream: true })).split('\n')
    rest = lines.pop() ?? ''
    lines.forEach(push)
  }
  // The file's last line can still be being written; it is read once it ends.
  return { id, path, items: r.items(), previous, reasoning: r.lost.reasoning, unread: r.lost.unread }
}

async function find($: $, chat: string): Promise<Chat | { deny: string }> {
  const back = /^previous(?::(\d+))?$/.exec(chat)
  if (!back && chat !== 'current') return readChat($, chat)
  let got = await readChat($, await $.session.id())
  for (let i = 0; back && i < Number(back[1] ?? 1); i++) {
    if ('deny' in got) return got
    if (!got.previous) return { deny: `${MOD}: ${i === 0 ? 'this chat' : `the chat ${i} back (${got.id})`} does not say which chat it continues.` }
    got = await readChat($, got.previous)
  }
  return got
}

/** One line per chat, from this one back: the map for a recap that spans several. */
async function chain($: $, most: number) {
  const rows: string[] = []
  let next: string | undefined = await $.session.id()
  for (let i = 0; next !== undefined && i < most; i++) {
    const got = await readChat($, next)
    if ('deny' in got) { rows.push(`previous:${i}: ${got.deny}`); return rows }
    const c = counts(got.items)
    const at = got.items.map(x => x.at).filter(Boolean)
    rows.push(`${i === 0 ? 'current' : `previous:${i}`} ${got.id.slice(0, 8)}: ${clock(at[0] ?? '', offset())} to ${clock(at.at(-1) ?? '', offset())}, ${c.person ?? 0} messages of the person, ${got.items.length} rows`)
    next = got.previous
  }
  rows.push(next === undefined ? 'The last one continues no other chat.' : `It goes on: the next is ${next.slice(0, 8)}; "chain:${2 * most}" lists more.`)
  return rows
}

async function budget($: $) {
  const c = (await $.session.usage({ breakdown: 'summary' })).context
  const b = c.breakdown
  const room = b ? (b.isAutoCompactEnabled && b.autoCompactThreshold ? b.autoCompactThreshold : b.rawMaxTokens) - b.totalTokens : c.window - (c.tokens ?? 0)
  return Math.max(PAGE_FLOOR, Math.min(PAGE, Math.floor(room / 8) * 4))
}

const offset = () => -new Date().getTimezoneOffset()

async function runRead($: $, e: { chat?: string; view?: View; query?: string; from?: number; to?: number; since?: string; until?: string }) {
  const chat = (e.chat ?? 'current').trim()
  const list = /^chain(?::(\d+))?$/.exec(chat)
  if (list) return { result: (await chain($, Number(list[1] ?? CHAIN))).join('\n') }
  const got = await find($, chat)
  if ('deny' in got) return got
  const view = e.view ?? 'outline'
  if (!VIEWS.includes(view)) return { deny: `${MOD}: view "${view}": one of ${VIEWS.join(', ')}.` }
  const until = e.until && e.until.length === 5 ? `${e.until} 23:59` : e.until
  const ask: Ask = { view, query: e.query, from: e.from, to: e.to, since: e.since, until }
  const pool = select(got.items, ask, offset())
  const { rows, next } = page(pool, ask, offset(), await budget($))
  const c = counts(got.items)
  const head = [
    `Chat ${got.id}: ${got.items.length} rows (${c.person ?? 0} of the person, ${c.helper ?? 0} of helpers, ${c.reply ?? 0} replies, ${c.progress ?? 0} progress lines, ${c.tool ?? 0} tool calls, ${c.failed} failed, ${c.summary ?? 0} compactions).${got.previous ? ` It continues ${got.previous}.` : ''}`,
    `Not kept in the file: the text of ${got.reasoning} reasoning blocks.${got.unread ? ` ${got.unread} lines could not be read.` : ''}`,
    `View ${view}: ${pool.length} rows match; ${rows.length} here${next ? `. MORE: call again with from: ${next}` : ', all of them'}.`,
  ]
  return { result: [...head, '', ...rows, ...(next ? ['', `(${pool.length - rows.length} more rows: from: ${next})`] : [])].join('\n') }
}

async function runCommand($: $, args: string) {
  const [sub = '', ...rest] = args.trim().split(/\s+/)
  if (sub === 'help') return HELP
  if (sub === 'size') {
    const got = await find($, 'current')
    if ('deny' in got) return got.deny
    const chars = (view: View) => page(select(got.items, { view }, 0), { view }, 0, Infinity).rows.reduce((n, r) => n + r.length + 1, 0)
    return `${got.items.length} rows; about ${VIEWS.map(v => `${Math.round(chars(v) / 4000)}k tokens in view ${v}`).join(', ')}.`
  }
  const text = sub === 'check' ? checkPrompt(rest.join(' ')) : recapPrompt(args.trim())
  // A prompt sent from inside the command would wait for the turn the command holds; it goes out once the command has ended.
  $.clock.after(0, () => void $.prompt.submit({ text, consent: `Typed /mirror ${args}`.trim() }).catch((err: unknown) =>
    $.ui.toast(`${MOD}: could not ask the model (${err instanceof Error ? err.message : String(err)}). Ask it yourself: "write me a recap with read_chat".`, { timeoutMs: 8000 })))
  return sub === 'check' ? 'asked the model to check its work against the chat as you saw it.' : 'asked the model for a full, current recap from the chats as you saw them.'
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.tool.register({
      name: TOOL, title: 'Read the chat as the person saw it', description: DESCRIPTION, inputSchema: SCHEMA, isReadOnly: true,
      searchHint: 'chat history transcript recap summary what did the person say earlier messages drift',
      whenToUse: 'Before a summary, recap or hand-off, and when you need the person\'s exact earlier words or your own earlier replies.',
    })
    await $.command.register({ name: 'mirror', description: 'One full, current recap built from the chats as you saw them, or a drift check (help: /mirror help)', argumentHint: '[since …|check] [what]|size|help', immediate: true })
    return next(e)
  })
  on('command.run', { command: 'mirror' }, async ($, e) => ({ text: await runCommand($, e.args ?? '') }))
  on('tool.run', { tool: TOOL_ID }, async ($, e) => runRead($, e as never))
}
