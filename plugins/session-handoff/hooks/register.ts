// session-handoff: lets the model move a chat into a fresh session near the end of its context. It writes a brief and
// calls the `handoff` tool; when the main loop's turn ends and the session is idle, the mod opens a new session in the
// terminal and submits the brief as its first prompt. The new session reads the old chat with `previous_session`.
// Approval: the usual tool prompt (`ask`, the default) or none (`/handoff auto on`). `/handoff help` lists the rest.
import type { EngineInterface, Register } from 'claude-code'

import type { Handoff, HandoffState } from '../types'
import {
  HANDOFF, HANDOFF_SCHEMA, HANDOFF_TOOL, HELP, HISTORY_BYTES, MOD, PREVIOUS, PREVIOUS_DESCRIPTION, PREVIOUS_SCHEMA,
  PREVIOUS_TOOL, READ_CHUNK_BYTES, fillPage, handoffDescription, haystack, heldNotice, isEmptyRow, jsonBytes, lineHit,
  matchesAll, oldChatNotice, openingPrompt, pageBudget, queryWords, refusedNotice, renderRow, shortDate,
  switchedNotice, trimHistory, unsentNotice,
} from './text'
import type { Row } from './text'

type $ = EngineInterface

const previousRef = { plugin: 'session-handoff', key: 'previous' } as const

// ─── Store ─────────────────────────────────────────────────────────────────────
// `handoffs`: the brief history (Handoff[], oldest first, bounded by HISTORY_BYTES); `auto`: approval mode;
// `nudge`: a percent, 'off', or absent for auto. The store is shared by every session, so records name their sessions.

const loadAll = async ($: $) => ((await $.store.get('handoffs')) ?? []) as Handoff[]
const saveAll = async ($: $, list: readonly Handoff[]) => $.store.set('handoffs', trimHistory(list, HISTORY_BYTES) as never)
const change = async ($: $, id: string, patch: Partial<Handoff>) => {
  const list = await loadAll($)
  const next = list.map(h => (h.id === id ? { ...h, ...patch } : h))
  await saveAll($, next)
  return next.find(h => h.id === id)
}
const isAuto = async ($: $) => (await $.store.get('auto')) === true
type Nudge = number | 'off' | 'auto'
const nudgeSetting = async ($: $): Promise<Nudge> => {
  const v = await $.store.get('nudge')
  return typeof v === 'number' || v === 'off' ? v : 'auto'
}

/** The newest record this session handed off from in one of `states`. */
const ownIn = (list: readonly Handoff[], sid: string, states: readonly HandoffState[]) =>
  [...list].reverse().find(h => h.from === sid && states.includes(h.state))

// ─── Session facts ─────────────────────────────────────────────────────────────

const isHelperChat = async ($: $) => {
  const v = ((await $.env.get('MODEL_ROUTER_HELPER')) ?? '').trim()
  return v !== '' && v !== '0' && v.toLowerCase() !== 'false'
}
const inTerminal = async ($: $) => (await $.session.surfaces()).includes('terminal')

// ─── Switching ─────────────────────────────────────────────────────────────────
// A load rejects under a turn, and the turn.complete dispatch is part of the turn; so turn.complete only marks the
// hand-off due, and the switch runs from a timer once the session reports idle (background agents keep it busy, and
// the switch waits for them).

/** Hand-offs, by record id, whose turn has ended: they switch at the next idle moment. */
const due = new Set<string>()
let switching = false
/** Sessions whose wait for background work the person has been told about. */
const toldWaiting = new Set<string>()

const schedule = ($: $) => void $.clock.after(0, () => void trySwitch($))

async function trySwitch($: $) {
  if (switching || due.size === 0) return
  switching = true
  try {
    const sid = await $.session.id()
    const h = ownIn(await loadAll($), sid, ['pending'])
    if (!h || !due.has(h.id)) return
    const status = (await $.session.info()).state?.status
    if (status !== undefined && status !== 'idle') {
      if (!toldWaiting.has(h.id)) {
        toldWaiting.add(h.id)
        $.ui.toast(`${MOD}: waiting for the session to go idle (background work, a dialog) before switching; /handoff cancel drops it.`, { timeoutMs: 8000 })
      }
      return
    }
    due.delete(h.id)
    await switchNow($, h)
  } finally {
    switching = false
  }
}

async function switchNow($: $, h: Handoff) {
  let to: string
  try {
    const loaded = await $.session.load({ messages: [] })
    if (loaded.skip !== undefined) throw new Error(loaded.skip)
    to = loaded.id
  } catch (err) {
    const reason = err instanceof Error ? err.message : String(err)
    const kept = (await change($, h.id, { state: 'refused', reason })) ?? { ...h, reason }
    await $.session.append({ message: { type: 'system', content: [{ type: 'text', text: refusedNotice(kept) }] } })
    $.ui.toast(`${MOD}: could not switch (${reason}). /handoff resume tries again.`, { timeoutMs: 10_000 })
    return
  }
  const switched = (await change($, h.id, { state: 'switched', to })) ?? { ...h, to }
  await $.state.set(previousRef, { id: h.from, transcript: h.transcript, at: h.at }, { lasts: 'transcript' })
  // The cache is cold in the new session anyway: register the tools again so the description says the current mode.
  await registerTools($)
  await $.session.append({ message: { type: 'system', content: [{ type: 'text', text: switchedNotice(switched) }] } })
  await sendOpening($, switched)
}

async function sendOpening($: $, h: Handoff, consent?: string) {
  try {
    await $.prompt.submit({ text: openingPrompt(h), ...(consent ? { consent } : {}) })
    if (h.state !== 'switched') await change($, h.id, { state: 'switched', reason: undefined })
    $.ui.toast(`${MOD}: fresh session, continuing ${h.from.slice(0, 8)}. /resume ${h.from} goes back.`, { timeoutMs: 10_000 })
    return true
  } catch (err) {
    const reason = err instanceof Error ? err.message : String(err)
    const kept = (await change($, h.id, { state: 'unsent', reason })) ?? { ...h, reason }
    await $.session.append({ message: { type: 'system', content: [{ type: 'text', text: unsentNotice(kept) }] } })
    $.ui.toast(`${MOD}: the brief was not sent (${reason}). /handoff resume sends it.`, { timeoutMs: 10_000 })
    return false
  }
}

// ─── Tools ─────────────────────────────────────────────────────────────────────

let helper = false

async function registerTools($: $) {
  await $.tool.register({
    name: HANDOFF,
    title: 'Hand off to a fresh session',
    description: handoffDescription((await isAuto($)) ? 'auto' : 'ask', helper),
    inputSchema: HANDOFF_SCHEMA,
    searchHint: 'hand off handoff fresh new session context full compaction brief continue',
    whenToUse: 'The context is nearly full (near auto-compaction) and the work must go on, or the person asks for a hand-off: write a brief and move to a fresh session.',
  })
  await $.tool.register({
    name: PREVIOUS,
    title: 'Read the previous session',
    description: PREVIOUS_DESCRIPTION,
    inputSchema: PREVIOUS_SCHEMA,
    isReadOnly: true,
    searchHint: 'previous session old chat transcript hand-off search history',
    whenToUse: 'This session was handed off from another: search or page through the old chat for details the brief left out.',
  })
}

async function runHandoff($: $, e: { brief?: unknown; agentId?: string }) {
  if (helper) {
    return { deny: `${MOD}: this is a helper chat working to a lead's brief (MODEL_ROUTER_HELPER is set), and helper chats never hand off. Finish what you can, then report to your lead that the context is nearly full.` }
  }
  if (e.agentId) return { deny: `${MOD}: only the main conversation can hand off; a subagent reports back to it instead.` }
  const brief = typeof e.brief === 'string' ? e.brief.trim() : ''
  if (brief === '') return { deny: `${MOD}: the brief is empty. Write it under the headings the tool description lists, then call again.` }
  const sid = await $.session.id()
  const [info, cwd, model, at, auto] = await Promise.all([$.session.info(), $.session.cwd(), $.session.model(), $.clock.now(), isAuto($)])
  const h: Handoff = { id: `${sid}:${at}`, mode: auto ? 'auto' : 'ask', from: sid, brief, cwd, model, transcript: info.transcriptPath, at, state: 'pending' }
  if (jsonBytes(h) > HISTORY_BYTES) {
    return { deny: `${MOD}: the brief is ${jsonBytes(h)} bytes, over the ${HISTORY_BYTES} the mod keeps. Shorten it (leave details for previous_session to find) and call again.` }
  }
  const list = await loadAll($)
  // A second call in one chat replaces the first.
  const replaced = list.map(x => (x.from === sid && (x.state === 'pending' || x.state === 'held' || x.state === 'refused')
    ? { ...x, state: 'cancelled' as const, reason: 'replaced by a newer brief' } : x))
  if (!(await inTerminal($))) {
    const reason = 'Claude Code switches sessions only in the terminal'
    await saveAll($, [...replaced, { ...h, state: 'refused', reason }])
    return { deny: `${MOD}: ${reason}, and this chat is not in one. The brief is saved: tell the person that /handoff last shows it, to paste into a new chat.` }
  }
  await saveAll($, [...replaced, h])
  await $.session.append({ message: { type: 'system', content: [{ type: 'text', text: oldChatNotice(h) }] } })
  return {
    result: `Hand-off armed: when this turn ends a fresh session opens with your brief (${brief.length} characters) as its first prompt. End your reply now in a line or two, with no more tool calls.`,
  }
}

/** The session previous_session reads by default: where this one was handed off from. */
async function previousOf($: $) {
  const held = (await $.state.get(previousRef)).value
  if (held) return held
  const sid = await $.session.id()
  const rec = [...(await loadAll($))].reverse().find(h => h.to === sid)
  return rec ? { id: rec.from, transcript: rec.transcript, at: rec.at } : null
}

/** The room left before compaction (or the window's end), in tokens: what a previous_session page is sized from. */
async function roomTokens($: $) {
  const ctx = (await $.session.usage({ breakdown: 'summary' })).context
  const b = ctx.breakdown
  if (b) return (b.isAutoCompactEnabled && b.autoCompactThreshold ? b.autoCompactThreshold : b.rawMaxTokens) - b.totalTokens
  return ctx.window - (ctx.tokens ?? 0)
}

type PreviousArgs = { query?: string; last?: number; from?: number; before?: number; row?: number; id?: string }

async function runPrevious($: $, e: PreviousArgs) {
  const prev = e.id ? null : await previousOf($)
  const id = e.id ?? prev?.id
  if (!id) {
    return { deny: `${MOD}: this session was not handed off from another, so there is no default. Give previous_session an id (a saved session of this project; /resume lists them).` }
  }
  const got = await $.session.messages({ id })
  if ('deny' in got) return { deny: `${MOD}: cannot read session ${id}: ${got.deny}` }
  const rows = (got as readonly Row[]).map((row, i) => ({ n: i + 1, row })).filter(x => !isEmptyRow(x.row))
  const total = got.length
  const budget = pageBudget(await roomTokens($))
  const head = `Session ${id}${prev ? ` (handed off ${shortDate(prev.at)})` : ''}: ${total} rows since its last compaction${total >= 4096 ? ' (the engine returns at most the newest 4096)' : ''}.`

  if (e.row !== undefined) {
    const one = rows.find(x => x.n === e.row)
    if (!one) return { deny: `${MOD}: row ${e.row} is not a row with text in session ${id} (rows 1-${total}).` }
    const whole = renderRow(one.row, one.n)
    const shown = whole.length > budget ? `${whole.slice(0, budget)}… [cut at ${budget} of ${whole.length} chars: the room left in your context]` : whole
    return { result: `${head}\n\n${shown}` }
  }

  const words = queryWords(e.query ?? '')
  const { from, before } = e
  let pool = words.length ? rows.filter(x => matchesAll(haystack(x.row), words)) : rows
  if (from !== undefined) pool = pool.filter(x => x.n >= from)
  if (before !== undefined) pool = pool.filter(x => x.n < before)
  if (e.last !== undefined) pool = pool.slice(-e.last)
  const fromStart = e.from !== undefined || (words.length > 0 && e.before === undefined && e.last === undefined)
  // A query keeps a quarter of the page for the transcript file's hits, which reach before the last compaction.
  const fileShare = words.length ? Math.floor(budget / 4) : 0
  const shown = fillPage(pool, budget - fileShare, fromStart)
  const lines = [head]
  if (words.length) lines.push(`Rows matching "${words.join(' ')}": ${pool.length}.`)
  if (shown.length === 0) lines.push('No rows to show.')
  else {
    const first = shown[0].n
    const lastShown = shown[shown.length - 1].n
    const earlier = pool.filter(x => x.n < first).length
    const later = pool.filter(x => x.n > lastShown).length
    lines.push(`Showing ${shown.length} (rows ${first}-${lastShown}).${earlier ? ` ${earlier} earlier: before: ${first}.` : ''}${later ? ` ${later} later: from: ${lastShown + 1}.` : ''}`, '')
    lines.push(...shown.map(s => s.text))
  }
  if (words.length) lines.push('', await fileHits($, prev?.transcript ?? (await transcriptOf($, id)), words, fileShare))
  return { result: lines.join('\n') }
}

/** Where a saved session's transcript lies: beside this session's own, named by its id. */
async function transcriptOf($: $, id: string) {
  const own = (await $.session.info()).transcriptPath
  if (!own) return ''
  const rec = (await loadAll($)).find(h => h.from === id)
  return rec?.transcript || `${own.slice(0, own.lastIndexOf('/') + 1)}${id}.jsonl`
}

/** Lines of the transcript file holding every word, read in ranges under `$.fs.read`'s limit; listed within `share` characters. */
async function fileHits($: $, path: string, words: readonly string[], share: number) {
  if (!path) return 'Transcript file: none kept for that session, so nothing before its last compaction can be searched.'
  let size: number
  try {
    size = (await $.fs.stat(path)).size
  } catch (err) {
    return `Transcript file ${path}: not readable (${err instanceof Error ? err.message : String(err)}), so nothing before the last compaction was searched.`
  }
  const hits: string[] = []
  let count = 0
  let line = 0
  let carry = ''
  const width = 160
  for (let offset = 0; offset < size; offset += READ_CHUNK_BYTES) {
    const text = carry + (await $.fs.read(path, { offset, length: Math.min(READ_CHUNK_BYTES, size - offset) }))
    const parts = text.split('\n')
    carry = offset + READ_CHUNK_BYTES < size ? (parts.pop() ?? '') : ''
    for (const p of parts) {
      line++
      if (matchesAll(p.toLowerCase(), words)) {
        count++
        hits.push(lineHit(p, line, words, width))
      }
    }
  }
  if (carry && matchesAll(carry.toLowerCase(), words)) { line++; count++; hits.push(lineHit(carry, line, words, width)) }
  const listed: string[] = []
  let used = 0
  for (const h of hits) {
    if (used + h.length + 1 > share) break
    listed.push(h)
    used += h.length + 1
  }
  return [
    `Transcript file ${path}: ${count} matching lines of ${line} (the whole chat, before its last compaction too).${count ? ' Read one whole with your Read tool at that path, offset the line number and limit 1.' : ''}`,
    ...listed,
    ...(listed.length < count ? [`(${count - listed.length} more; a narrower query lists them.)`] : []),
  ].join('\n')
}

// ─── Nudge ─────────────────────────────────────────────────────────────────────
// Once per session, a line of context at the person's next prompt when the context nears its end. Auto: when what is
// left before auto-compaction is within two of the largest per-turn growths seen (the current turn and the hand-off's
// own turn); a percent: once the context passes it.

type Watch = { last?: number; growth: number; isFired: boolean; pending?: string }
const watches = new Map<string, Watch>()

async function watchTurn($: $) {
  const setting = await nudgeSetting($)
  if (setting === 'off' || helper) return
  const sid = await $.session.id()
  const w = watches.get(sid) ?? { growth: 0, isFired: false }
  watches.set(sid, w)
  if (w.isFired) return
  const ctx = (await $.session.usage({ breakdown: 'summary' })).context
  const b = ctx.breakdown
  if (setting === 'auto') {
    if (!b) return
    if (w.last !== undefined && b.totalTokens > w.last) w.growth = Math.max(w.growth, b.totalTokens - w.last)
    w.last = b.totalTokens
    if (!b.isAutoCompactEnabled || !b.autoCompactThreshold || w.growth === 0) return
    const left = b.autoCompactThreshold - b.totalTokens
    if (left > 2 * w.growth) return
    w.pending = `${MOD}: the context holds about ${b.totalTokens} tokens; auto-compaction runs at ${b.autoCompactThreshold}, and recent turns added up to ${w.growth} each. If the work goes on past this, hand off now: write the brief as the handoff tool's description says and call it (the person approves), or tell the person and let them choose. This reminder comes once per session.`
  } else {
    const pct = ctx.percent ?? b?.percentage
    if (pct === undefined || pct < setting) return
    w.pending = `${MOD}: the context is ${pct}% full (the person asked for a reminder at ${setting}%). If the work goes on past this, hand off now: write the brief as the handoff tool's description says and call it (the person approves), or tell the person and let them choose. This reminder comes once per session.`
  }
}

// ─── Command ───────────────────────────────────────────────────────────────────

async function runCommand($: $, args: string) {
  const [sub = '', ...rest] = args.trim().split(/\s+/)
  const arg = rest.join(' ')
  const sid = await $.session.id()
  const list = await loadAll($)
  switch (sub.toLowerCase()) {
    case '': {
      if (helper) return `${MOD}: this is a helper chat (MODEL_ROUTER_HELPER is set); helper chats never hand off.`
      if (!(await inTerminal($))) return `${MOD}: Claude Code switches sessions only in the terminal; this chat is not in one.`
      const pending = ownIn(list, sid, ['pending', 'held'])
      if (pending) return `${MOD}: a hand-off is already ${pending.state} here. /handoff resume switches now; /handoff cancel drops it.`
      // With the person's consent from their typed command the call resolves as soon as the prompt is queued.
      try {
        await $.prompt.submit({
          text: `The person asks you to hand this chat off to a fresh session now. Write the brief under the headings the ${HANDOFF_TOOL} tool's description lists (load it with ToolSearch if it is not loaded), call the tool, then end your reply in a line.`,
          consent: 'Typed /handoff',
        })
      } catch (err) {
        return `${MOD}: could not ask the model (${err instanceof Error ? err.message : String(err)}). Ask it yourself: "hand this chat off to a fresh session now".`
      }
      return `${MOD}: asked the model to write its brief and call the hand-off tool.`
    }
    case 'status': return status($, sid, list)
    case 'last': {
      const n = arg ? Number(arg) : undefined
      if (n !== undefined && !(Number.isInteger(n) && n >= 1)) return `${MOD}: /handoff last takes a number from /handoff list, e.g. /handoff last 2.`
      const pick = n !== undefined
        ? [...list].reverse()[n - 1]
        : [...list].reverse().find(h => h.from === sid || h.to === sid) ?? [...list].reverse()[0]
      if (!pick) return `${MOD}: no brief kept${n !== undefined ? ` at number ${n}` : ''}.`
      return `${describe(pick)}\n\n${pick.brief}`
    }
    case 'list': {
      if (list.length === 0) return `${MOD}: no briefs kept yet.`
      return [...list].reverse().map((h, i) => `${i + 1}. ${describe(h)}`).join('\n')
    }
    case 'resume': {
      const unsent = [...list].reverse().find(h => h.to === sid && h.state === 'unsent')
      if (unsent) {
        const isSent = await sendOpening($, unsent, 'Typed /handoff resume')
        return isSent ? `${MOD}: sent the brief from ${unsent.from}.` : `${MOD}: the brief could not be sent: ${unsent.reason}.`
      }
      const h = ownIn(list, sid, ['pending', 'held', 'refused'])
      if (!h) return `${MOD}: nothing to resume in this chat.`
      if (!(await inTerminal($))) return `${MOD}: Claude Code switches sessions only in the terminal; /handoff last shows the brief to paste into a new chat.`
      await change($, h.id, { state: 'pending', reason: undefined })
      due.add(h.id)
      toldWaiting.delete(h.id)
      schedule($)
      return `${MOD}: switching to a fresh session as soon as this one is idle.`
    }
    case 'cancel': {
      const h = ownIn(list, sid, ['pending', 'held', 'refused'])
      if (!h) return `${MOD}: no hand-off pending in this chat.`
      due.delete(h.id)
      await change($, h.id, { state: 'cancelled', reason: 'cancelled by the person' })
      await $.session.append({ message: { type: 'user', content: [{ type: 'text', text: `${MOD}: the person cancelled the hand-off; this chat goes on here.` }] } })
      return `${MOD}: cancelled; this chat stays. /handoff last still shows the brief.`
    }
    case 'auto': {
      if (arg !== 'on' && arg !== 'off') return `${MOD}: auto mode is ${(await isAuto($)) ? 'on' : 'off'}. /handoff auto on | off.`
      await $.store.set('auto', arg === 'on')
      await $.session.append({ message: { type: 'user', content: [{ type: 'text', text: arg === 'on'
        ? `${MOD}: the person switched on auto mode: a handoff call now runs without a permission prompt (whatever the tool description says).`
        : `${MOD}: the person switched off auto mode: each handoff call now asks for their approval (whatever the tool description says).` }] } })
      return arg === 'on'
        ? `${MOD}: auto mode on. The model may hand off without asking you; a rule of yours that asks or denies still holds. /handoff auto off to ask again.`
        : `${MOD}: auto mode off. Each hand-off asks you first.`
    }
    case 'nudge': {
      const v = arg.replace(/%$/, '')
      if (v === 'off') await $.store.set('nudge', 'off')
      else if (v === 'auto') await $.store.delete('nudge')
      else if (/^\d+$/.test(v) && Number(v) >= 1 && Number(v) <= 99) await $.store.set('nudge', Number(v))
      else return `${MOD}: nudge is ${await nudgeSetting($)}. /handoff nudge <1-99> | auto | off.`
      return `${MOD}: nudge ${v === 'off' ? 'off' : v === 'auto' ? 'auto: one reminder shortly before auto-compaction' : `at ${v}%: one reminder per session when the context passes it`}.`
    }
    case 'help': return HELP
    default: return `${MOD}: unknown "${sub}".\n${HELP}`
  }
}

const describe = (h: Handoff) =>
  `${shortDate(h.at)}  ${h.from}${h.to ? ` → ${h.to}` : ''}  ${h.state}${h.reason ? ` (${h.reason})` : ''}  ${h.cwd}  ${h.brief.split('\n').find(l => l.trim())?.slice(0, 80) ?? ''}`

async function status($: $, sid: string, list: readonly Handoff[]) {
  const nudge = await nudgeSetting($)
  const mine = ownIn(list, sid, ['pending', 'held', 'refused'])
  const prev = await previousOf($)
  return [
    `${MOD}: approval ${(await isAuto($)) ? 'auto (no prompt)' : 'ask (the usual tool prompt)'}; nudge ${nudge === 'auto' ? 'auto (shortly before auto-compaction)' : nudge === 'off' ? 'off' : `at ${nudge}%`}.`,
    helper ? 'This is a helper chat: it never hands off.' : (await inTerminal($)) ? 'In the terminal: hand-offs can switch here.' : 'Not in the terminal: a brief is kept, but no switch happens here.',
    mine ? `Here: a hand-off is ${mine.state}${mine.reason ? ` (${mine.reason})` : ''}. /handoff resume, /handoff cancel.` : 'Here: no hand-off pending.',
    prev ? `This chat continues ${prev.id} (${shortDate(prev.at)}); previous_session reads it, /resume ${prev.id} goes back.` : '',
    `Briefs kept: ${list.length} (/handoff list).`,
  ].filter(Boolean).join('\n')
}

// ─── Hooks ─────────────────────────────────────────────────────────────────────

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    helper = await isHelperChat($)
    await registerTools($)
    await $.command.register({ name: 'handoff', description: 'Move this chat to a fresh session with a brief the model writes (help: /handoff help)', argumentHint: '[status|last|list|resume|cancel|auto on|off|nudge <pct>|help]', immediate: true })
    return next(e)
  })

  on('command.run', { command: 'handoff' }, async ($, e) => ({ text: await runCommand($, e.args ?? '') }))

  // Auto mode: allow the model's own call where nothing but the default prompt stands; a rule of the person's
  // (`rule` set), a deny, a subagent's call and a query keep the verdict beneath.
  on('tool.check', { tool: HANDOFF_TOOL }, async ($, e, next) => {
    const v = await next(e)
    if (v.decision === 'ask' && !v.rule && !e.agentId && e.tool_use_id && (await isAuto($))) {
      return { decision: 'allow', reason: `${MOD} auto mode (/handoff auto off to ask)` }
    }
    return v
  })

  on('tool.run', { tool: HANDOFF_TOOL }, async ($, e) => runHandoff($, e as never))
  on('tool.run', { tool: PREVIOUS_TOOL }, async ($, e) => runPrevious($, e as never))

  on('turn.complete', async ($, e, next) => {
    if (!e.agentId) {
      const sid = await $.session.id()
      const h = ownIn(await loadAll($), sid, ['pending'])
      if (h && e.reason === 'aborted') {
        const held = await change($, h.id, { state: 'held', reason: 'the turn was interrupted' })
        await $.session.append({ message: { type: 'system', content: [{ type: 'text', text: heldNotice(held ?? h) }] } })
        $.ui.toast(`${MOD}: turn interrupted; the hand-off is held. /handoff resume or /handoff cancel.`, { timeoutMs: 8000 })
      } else if (h) {
        due.add(h.id)
        schedule($)
      } else {
        await watchTurn($)
      }
    }
    return next(e)
  })

  on('session.state', async ($, e, next) => {
    if (e.status === 'idle' && due.size > 0) schedule($)
    return next(e)
  })

  on('prompt.submit', async ($, e, next) => {
    if (e.command || e.origin.kind === 'plugin') return next(e)
    const w = watches.get(await $.session.id())
    if (!w?.pending || w.isFired) return next(e)
    const line = w.pending
    w.isFired = true
    w.pending = undefined
    return next({ ...e, context: [...(e.context ?? []), line] })
  })
}
