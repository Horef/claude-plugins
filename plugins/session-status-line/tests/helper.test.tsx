// "Helper chats" (0.16.0, owner request 2026-12-01): a chat started by herdr-delegate for a lead (MODEL_ROUTER_HELPER
// set) keeps its warmer on until the helper is closed, by default, so a helper kept for a follow-up round stays
// cached; it never rests as an "Every chat" warmer does. The test's hooks stand for the engine; no API call.
import { test, expect, mock } from 'claude-code/testing'

const START = Date.parse('2026-11-22T08:00:00Z')
const MIN = 60_000
const usage = (read: number, wrote: number, extra: object = {}) =>
  ({ input_tokens: 12, output_tokens: 3, cache_read_input_tokens: read, cache_creation_input_tokens: wrote, ...extra })
const OK = { isAnswered: true, text: 'ok', usage: usage(480_000, 20) }

const engine = (on: any, env: Record<string, string> = {}, store = new Map<string, unknown>()) => {
  const clock = mock.clock(on, { now: START })
  const forks: string[] = []
  const compacts: string[] = []
  const cc = { idleCompaction: false as boolean | undefined } // Claude Code's own setting, as the person set it
  on('store.get', ($: any, e: any) => ({ value: store.get(e.key) }))
  on('store.set', ($: any, e: any) => { store.set(e.key, e.value); return { value: undefined } })
  on('settings.read', () => ({ value: cc.idleCompaction === undefined ? {} : { idleCompaction: cc.idleCompaction } }) as any)
  on('session.measure', ($: any, e: any) => ({ changed: e.changed }))
  on('session.start', ($: any, e: any) => ({ sessionId: 'sess-i', cwd: e.cwd ?? '/proj' }) as any)
  on('session.end', () => ({ sessionId: 'sess-i' }) as any)
  on('session.id', () => ({ value: 'sess-i' }))
  on('session.compact', ($: any, e: any) => {
    compacts.push(e.trigger ?? 'plugin')
    return { messages: [{ role: 'user', text: 'summary', toolUses: [] }] } as any
  })
  on('command.register', () => ({ value: undefined }) as any)
  on('env.get', ($: any, e: any) => ({ value: env[e.name] }))
  on('ui.toast', () => ({ value: undefined }))
  on('classic.SessionStart', () => ({}))
  on('turn.step', async function* (_$: any, e: any) {
    return { turnId: e.turnId, index: e.index, answer: '', toolUses: [], stopReason: 'end_turn',
      usage: usage(200_000, 5_000, { ephemeral_1h_input_tokens: 5_000, ephemeral_5m_input_tokens: 0 }) } as any
  })
  on('model.fork', ($: any, e: any) => { forks.push(e.prompt); return { value: OK } })
  return { clock, forks, compacts, store, cc }
}

const measure = ($: any, tokens: number) =>
  $.session.measure({ context: { tokens, window: 1_000_000, percent: Math.round(tokens / 10_000) }, rateLimits: [], changed: ['context'] } as any)
const request = async ($: any) => {
  const st = $.turn.step({ turnId: 'turn-1', index: 0, model: 'claude-opus-5-5', messageCount: 4 } as any)
  for await (const _ of st) { /* no chunks */ }
}
const run = async ($: any, args: string) => (await $.command.run({ command: 'status-line', args } as any)).text as string
const mount = ($: any) => $.ui.mount({
  plugin: 'session-status-line', surface: 'terminal', component: 'AbovePrompt',
  props: { hasSurvey: false, isWorking: false, maxRows: 12, bodyColumns: 220, scroll: { offset: 0, bodyRows: 11 }, view: {} },
})
const bandText = async ($: any) => {
  const ui = await mount($)
  const text = ((await ui.findAll({ type: 'Text' })) as any[]).map(t => t.text).join('')
  await ui.unmount()
  return text
}

const HELPER = { MODEL_ROUTER_HELPER: '1' }

test('a helper chat warms by default and does not rest after 12 hours', async ($, on) => {
  const { clock, forks } = engine(on, HELPER)
  await $.session.start({ cwd: '/proj' } as any)
  await request($)
  await clock.advance(51 * MIN)
  expect(forks.length).toBe(1)
  await clock.advance(16 * 60 * MIN)
  expect(forks.length).toBeGreaterThanOrEqual(19)
  const status = await run($, 'warm status')
  expect(status).toContain('until it is closed')
  expect(status).not.toContain('resting')
})

test('an ordinary chat is not switched on by the helper option', async ($, on) => {
  const { clock, forks } = engine(on)
  await $.session.start({ cwd: '/proj' } as any)
  await request($)
  await clock.advance(120 * MIN)
  expect(forks.length).toBe(0)
  expect(await run($, 'warm status')).toContain('Warmer off.')
})

test('warm helpers off switches off what the option switched on, and on brings it back', async ($, on) => {
  const { clock, forks, store } = engine(on, HELPER)
  await $.session.start({ cwd: '/proj' } as any)
  await request($)
  await run($, 'warm helpers off')
  expect(store.get('warmHelperChats')).toBe(false)
  await clock.advance(120 * MIN)
  expect(forks.length).toBe(0)
  await run($, 'warm helpers on')
  await request($)
  await clock.advance(51 * MIN)
  expect(forks.length).toBe(1)
})

test('switching the warmer off in a helper chat keeps it off there', async ($, on) => {
  const { clock, forks } = engine(on, HELPER)
  await $.session.start({ cwd: '/proj' } as any)
  await request($)
  await run($, 'warm off')
  await clock.advance(5 * MIN) // the minute ticks re-read the options
  await request($)
  await clock.advance(120 * MIN)
  expect(forks.length).toBe(0)
})

test("the options row's third row shows Helper chats and sets it", async ($, on) => {
  const { store } = engine(on, HELPER)
  await $.session.start({ cwd: '/proj' } as any)
  let ui = await mount($)
  await ui.press({ key: 'warmInfo' })
  await ui.unmount()
  ui = await mount($)
  const text = ((await ui.findAll({ type: 'Text' })) as any[]).map(t => t.text).join('')
  expect(text).toContain('Helper chats')
  await ui.press({ key: 'w-help-off' })
  await ui.unmount()
  expect(store.get('warmHelperChats')).toBe(false)
})
