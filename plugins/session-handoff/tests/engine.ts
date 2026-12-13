// The stand-in engine the tests share: the store, the session, the load and prompts, recorded.
// A load always ends in { skip }: the test kit lets no hook bind a session, so what follows a bound load is checked live.
import { mock } from 'claude-code/testing'

export const HANDOFF = 'mcp__session-handoff__handoff'
export const START = Date.parse('2026-12-13T10:00:00Z')
export const BRIEF = '1. Goal: ship the parser.\n2. State: tests pass (ran claude plugin test).\n11. Search words: parser, tokenizer'

/** A summary breakdown at `total` tokens, auto-compaction at 160,000 of a 200,000 window. */
export const breakdown = (total: number, extra: object = {}) =>
  ({ totalTokens: total, maxTokens: 200_000, rawMaxTokens: 200_000, percentage: Math.round(total / 2000), isAutoCompactEnabled: true, autoCompactThreshold: 160_000, ...extra })

export type World = {
  sid: string
  status: 'idle' | 'busy' | 'waiting'
  surfaces: string[]
  loads: unknown[]
  /** Why the load is refused: the test kit cannot bind a session (`{ id }` is core's alone), so every load ends in `{ skip }`. */
  loadSkip: string
  /** The engine's own verdict on a hand-off call, beneath the mod's `tool.check` hook. */
  verdict: 'ask' | 'allow' | 'deny'
  prompts: { text: string; consent?: string; context?: readonly string[] }[]
  toasts: string[]
  tools: { name: string; description: string }[]
  asked: number
  /** What `$.session.usage({ breakdown })` answers: the context and its breakdown. */
  usage: { context: Record<string, unknown> }
  /** Saved sessions' rows by id, and files by path. */
  sessions: Record<string, unknown[]>
  files: Record<string, string>
}

export const engine = (on: any, env: Record<string, string> = {}, entries: Record<string, unknown> = {}) => {
  const clock = mock.clock(on, { now: START })
  const store = new Map<string, unknown>(Object.entries(entries))
  on('store.get', (_: any, e: any) => ({ value: store.get(e.key) }))
  on('store.set', (_: any, e: any) => { store.set(e.key, e.value); return { value: undefined } })
  on('store.delete', (_: any, e: any) => { store.delete(e.key); return { value: undefined } })
  on('store.keys', () => ({ value: [...store.keys()] }))
  mock.env(on, env)
  const rows = mock.session(on)
  const w: World = { sid: 'old-1', status: 'idle', surfaces: ['terminal'], loads: [], loadSkip: 'no session to bind in the test kit', verdict: 'ask', prompts: [], toasts: [], tools: [], asked: 0,
    usage: { context: { tokens: 50_000, window: 200_000, percent: 25, breakdown: breakdown(50_000) } }, sessions: {}, files: {} }
  on('session.id', () => ({ value: w.sid }))
  on('session.info', () => ({ value: { transcriptPath: `/home/p/.claude/projects/proj/${w.sid}.jsonl`, state: { status: w.status } } }))
  on('session.cwd', () => ({ value: '/proj' }))
  on('session.model', () => ({ value: 'claude-opus-5-5' }))
  on('session.surfaces', () => ({ value: w.surfaces }))
  on('session.load', (_: any, e: any) => { w.loads.push(e); return { skip: w.loadSkip } })
  on('tool.check', () => ({ decision: w.verdict, reason: 'the stand-in engine' }))
  on('session.usage', () => ({ value: w.usage }))
  on('session.messages', (_: any, e: any) => ({ value: w.sessions[e.id] ?? { deny: `no saved session ${e.id}` } }))
  on('fs.stat', (_: any, e: any) => {
    if (w.files[e.path] === undefined) throw new Error(`ENOENT: ${e.path}`)
    return { value: { kind: 'file', size: new TextEncoder().encode(w.files[e.path]).length, mtimeMs: 0, isLink: false } }
  })
  on('fs.read', (_: any, e: any) => {
    const bytes = new TextEncoder().encode(w.files[e.path])
    return { value: new TextDecoder().decode(bytes.slice(e.offset ?? 0, (e.offset ?? 0) + (e.length ?? bytes.length))) }
  })
  on('prompt.submit', (_: any, e: any) => { w.prompts.push(e); return { text: e.text } })
  on('ui.toast', (_: any, e: any) => { w.toasts.push(e.text); return { value: undefined } })
  on('tool.register', (_: any, e: any) => { w.tools.push(e); return { value: { tool: `mcp__session-handoff__${e.name}` } } })
  on('command.register', () => ({ value: undefined }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('turn.complete', (_: any, e: any) => ({ text: e.answer ?? '' }))
  on('session.state', (_: any, e: any) => ({ status: e.status }))
  on('classic.PermissionRequest', () => { w.asked++; return { decision: { behavior: 'allow' } } })
  return { clock, store, rows, w }
}

export const start = ($: any) => $.session.start({ cwd: '/proj', surface: 'terminal', isInteractive: true })
export const endTurn = ($: any, reason = 'answer', agentId?: string) =>
  $.turn.complete({ reason, turnId: 't1', answer: 'ok', durationMs: 10, isAborted: reason === 'aborted', ...(agentId ? { agentId } : {}) })
export const run = async ($: any, args: string) => (await $.command.run({ command: 'handoff', args })).text as string
