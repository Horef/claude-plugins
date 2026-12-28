// The chat as the person saw it, from a transcript file's lines: pure functions, no engine. An item is one thing on the
// person's screen: a message (theirs, a helper's, a notice), a reply, a progress line, a tool call. What the file does not
// hold cannot be shown: the model's full reasoning is stored empty; only the short progress lines of it are kept.

export type Kind = 'person' | 'helper' | 'notice' | 'reply' | 'progress' | 'tool' | 'summary'
export type Item = { n: number; line: number; at: string; kind: Kind; from?: string; text: string; tool?: string; id?: string; isError?: boolean; isLast?: boolean }

/** Messages that start with one of these tags were typed into the prompt by another agent, though the file says a person typed them. */
const AGENT_TAGS = ['hc', 'teammate-message', 'agent-message', 'cross-session-message']
const AGENT = new RegExp(`^<(${AGENT_TAGS.join('|')})(?:\\s+(?:from|name|teammate_id)="([^"]*)")?[^>]*>`)

const block = (tag: string) => new RegExp(`<${tag}\\b[^>]*>[\\s\\S]*?</${tag}>`, 'g')
const HIDDEN = [block('system-reminder'), block('local-command-caveat')]
const PASTE = /<\/?pasted_content\b[^>]*>/g

export const clean = (text: string) => HIDDEN.reduce((t, re) => t.replace(re, ''), text).replace(PASTE, '').replace(/\n{3,}/g, '\n\n').trim()

const textOf = (content: unknown): string => typeof content === 'string' ? content
  : Array.isArray(content) ? content.filter(b => b?.type === 'text').map(b => b.text).join('\n') : ''

/** Who a message in the person's place is from. */
export const sender = (raw: string, origin?: { kind?: string; name?: string }): { kind: Kind; from?: string; text: string } => {
  const text = clean(raw)
  if (origin?.kind === 'task-notification' || text.startsWith('<task-notification>') || text.startsWith('[SYSTEM NOTIFICATION')) {
    const said = /<summary>([\s\S]*?)<\/summary>/.exec(text)?.[1]
    return { kind: 'notice', from: 'background task', text: said ?? text }
  }
  if (origin?.kind === 'plugin') return { kind: 'notice', from: origin.name, text }
  const agent = AGENT.exec(text)
  if (agent) return { kind: 'helper', from: agent[2] || agent[1], text: text.replace(AGENT, '').replace(new RegExp(`</${agent[1]}>\\s*$`), '').trim() }
  return { kind: origin?.kind === 'human' ? 'person' : 'notice', from: origin?.kind === 'human' ? undefined : origin?.kind, text }
}

const toolLine = (input: Record<string, unknown> | undefined) => {
  if (!input) return ''
  for (const key of ['description', 'file_path', 'skill', 'query', 'pattern', 'url', 'command', 'prompt']) {
    const v = input[key]
    if (typeof v === 'string' && v.trim()) return v.trim().split('\n')[0]
  }
  return JSON.stringify(input)
}

/** Reads a transcript line by line; `items()` numbers what a person saw, the last reply before each new message marked. */
export const reader = () => {
  const items: Item[] = []
  const calls = new Map<string, Item>()
  const seen = new Set<string>()
  const lost = { reasoning: 0, unread: 0 }
  let line = 0
  const add = (x: Omit<Item, 'n' | 'line'>) => { const it = { n: items.length + 1, line, ...x }; items.push(it); return it }
  const message = (at: string, raw: string, origin?: { kind?: string; name?: string }) => {
    const m = sender(raw, origin)
    if (m.text) add({ at, ...m })
  }
  return {
    lost, items: () => {
      let reply: Item | undefined
      for (const it of items) {
        if (it.kind === 'reply') { reply = it; it.isLast = false }
        else if (reply && (it.kind === 'person' || it.kind === 'helper' || it.kind === 'notice')) { reply.isLast = true; reply = undefined }
      }
      if (reply) reply.isLast = true
      return items
    },
    push(raw: string) {
      line++
      if (!raw.trim()) return
      let d: any
      try { d = JSON.parse(raw) } catch { lost.unread++; return }
      if (d.isSidechain) return
      const at = d.timestamp ?? ''
      if (d.uuid) { if (seen.has(d.uuid)) return; seen.add(d.uuid) }
      if (d.type === 'user') {
        const c = d.message?.content
        if (Array.isArray(c)) for (const b of c) if (b?.type === 'tool_result') { const call = calls.get(b.tool_use_id); if (call && b.is_error) call.isError = true }
        if (d.isCompactSummary) { add({ at, kind: 'summary', text: textOf(c) }); return }
        if (d.isMeta) return
        const t = textOf(c)
        if (t) message(at, t, d.origin ?? undefined)
      } else if (d.type === 'attachment' && d.attachment?.type === 'queued_command') {
        message(d.attachment.timestamp ?? at, textOf(d.attachment.prompt), d.attachment.origin ?? { kind: d.attachment.commandMode === 'task-notification' ? 'task-notification' : 'human' })
      } else if (d.type === 'assistant') {
        for (const b of d.message?.content ?? []) {
          if (b.type === 'text' && b.text.trim()) add({ at, kind: 'reply', text: b.text.trim() })
          else if (b.type === 'thinking') { if (b.thinking?.trim()) add({ at, kind: 'progress', text: b.thinking.trim() }); else lost.reasoning++ }
          else if (b.type === 'tool_use') calls.set(b.id, add({ at, kind: 'tool', tool: b.name, id: b.id, text: toolLine(b.input) }))
        }
      }
    },
  }
}

// ─── Views ─────────────────────────────────────────────────────────────────────
export const VIEWS = ['outline', 'person', 'talk', 'all'] as const
export type View = (typeof VIEWS)[number]

const one = (t: string, width: number) => { const s = t.replace(/\s+/g, ' ').trim(); return s.length > width ? `${s.slice(0, width - 1)}…` : s }
export const clock = (at: string, offsetMin: number) => at ? new Date(Date.parse(at) + offsetMin * 60_000).toISOString().slice(5, 16).replace('T', ' ') : '--'
const NAME: Record<Kind, string> = { person: 'PERSON', helper: 'helper', notice: 'notice', reply: 'YOU', progress: 'you (progress)', tool: 'tool', summary: 'COMPACTED HERE; summary' }
const who = (i: Item) => i.kind === 'helper' || i.kind === 'notice' ? `${NAME[i.kind]}${i.from ? ` ${i.from}` : ''}` : i.kind === 'tool' ? `tool ${i.tool}${i.isError ? ' FAILED' : ''}` : NAME[i.kind]

/** Is the item in the view, and in how many characters (Infinity: whole)? 0: not shown. */
const LINE = 150
const width = (i: Item, view: View): number => {
  if (view === 'person') return i.kind === 'person' ? Infinity : 0
  if (view === 'outline') return i.kind === 'person' ? 2 * LINE : (i.kind === 'reply' && i.isLast) || i.kind === 'helper' || i.kind === 'summary' ? LINE : 0
  if (view === 'talk') return i.kind === 'person' || (i.kind === 'reply' && i.isLast) ? Infinity : i.kind === 'helper' || i.kind === 'summary' ? 2 * LINE : 0
  return i.kind === 'tool' || i.kind === 'notice' ? LINE : Infinity
}

export const render = (i: Item, view: View, offsetMin: number) => {
  const w = width(i, view)
  return w === 0 ? '' : `#${i.n} ${clock(i.at, offsetMin)} ${who(i)}: ${w === Infinity ? i.text : one(i.text, w)}`
}

export type Ask = { view: View; query?: string; from?: number; to?: number; since?: string; until?: string }
export const select = (items: readonly Item[], a: Ask, offsetMin: number) => {
  const words = (a.query ?? '').toLowerCase().split(/\s+/).filter(Boolean)
  return items.filter(i => (a.from === undefined || i.n >= a.from) && (a.to === undefined || i.n <= a.to)
    && (!a.since || clock(i.at, offsetMin) >= a.since) && (!a.until || clock(i.at, offsetMin) <= a.until)
    && (words.length === 0 || words.every(w => `${i.from ?? ''} ${i.text}`.toLowerCase().includes(w))) && width(i, a.view) > 0)
}

/** As many rows as fit, from the first; the number of the next one when some are left. */
export const page = (items: readonly Item[], a: Ask, offsetMin: number, budget: number) => {
  const rows: string[] = []
  let used = 0
  for (const i of items) {
    let s = render(i, a.view, offsetMin)
    if (rows.length && used + s.length > budget) return { rows, next: i.n }
    if (s.length > budget) s = `${s.slice(0, budget)}… [cut: ${s.length} characters]`
    rows.push(s)
    used += s.length + 1
  }
  return { rows, next: undefined }
}

export const counts = (items: readonly Item[]) => {
  const c: Partial<Record<Kind, number>> = {}
  for (const i of items) c[i.kind] = (c[i.kind] ?? 0) + 1
  return { ...c, failed: items.filter(i => i.isError).length }
}
