// The hand-off itself: the tool stores the brief, auto mode skips the prompt, the switch waits for the turn's end and
// an idle session, a refused load keeps the brief, helper chats and subagents never hand off, and the commands.
// The test's hooks stand for the engine; no API call.
import { test, expect } from 'claude-code/testing'

import { handoffDescription, openingPrompt } from '../hooks/text'
import { BRIEF, HANDOFF, endTurn, engine, run, start } from './engine'

const texts = (rows: any) => rows.appended().map((r: any) => r.message.content?.[0]?.text ?? '') as string[]
const records = (store: Map<string, unknown>) => (store.get('handoffs') ?? []) as any[]

test('the tool stores the brief, and the switch waits for the turn to end and the session to go idle', async ($, on) => {
  const { clock, store, rows, w } = engine(on)
  await start($)
  expect(w.tools.map(t => t.name)).toEqual(['handoff', 'previous_session'])
  expect(w.tools[0]!.description.length).toBeLessThanOrEqual(4096)
  expect(w.tools[0]!.description).toContain('Approval: the person approves')

  const r = await $.tool.call({ tool: HANDOFF, brief: BRIEF } as never)
  expect(String(r.result)).toContain('End your reply now')
  expect(w.asked).toBe(1) // ask mode: the usual prompt
  expect(records(store)).toHaveLength(1)
  expect(records(store)[0]).toMatchObject({ from: 'old-1', brief: BRIEF, cwd: '/proj', model: 'claude-opus-5-5', state: 'pending', mode: 'ask' })
  expect(texts(rows).at(-1)).toContain('/resume old-1 comes back here')
  expect(texts(rows).at(-1)).toContain(BRIEF)
  expect(w.loads).toHaveLength(0)

  w.status = 'busy' // a background agent still runs
  await endTurn($)
  await clock.settle()
  expect(w.loads).toHaveLength(0)
  expect(w.toasts.at(-1)).toContain('waiting for the session to go idle')

  w.status = 'idle'
  await $.session.state({ status: 'idle' })
  await clock.settle()
  expect(w.loads).toEqual([{ messages: [] }])
  // The kit refuses every load; the brief is kept, the person told why and how to retry.
  expect(records(store)[0]).toMatchObject({ state: 'refused', reason: w.loadSkip })
  expect(texts(rows).at(-1)).toContain(`could not open a fresh session: ${w.loadSkip}`)
  expect(texts(rows).at(-1)).toContain('/handoff resume')
  expect(w.toasts.at(-1)).toContain('could not switch')
  expect(w.prompts).toHaveLength(0)
})

test('auto mode allows the call without the prompt, and says so to the model', async ($, on) => {
  const { store, rows, w } = engine(on)
  await start($)
  expect(w.tools[0]!.description).not.toContain('auto mode was on')
  expect(await run($, 'auto on')).toContain('auto mode on')
  expect(store.get('auto')).toBe(true)
  expect(texts(rows).at(-1)).toContain('switched on auto mode')
  await $.tool.call({ tool: HANDOFF, brief: BRIEF } as never)
  expect(w.asked).toBe(0)
  expect(records(store)[0]).toMatchObject({ state: 'pending', mode: 'auto' })

  await run($, 'auto off')
  await $.tool.call({ tool: HANDOFF, brief: `${BRIEF}\nv2` } as never)
  expect(w.asked).toBe(1)
  // The second brief replaces the first.
  expect(records(store).map(h => h.state)).toEqual(['cancelled', 'pending'])
})

test('a chat that starts with auto mode on is told so in the tool description', async ($, on) => {
  const { w } = engine(on, {}, { auto: true })
  await start($)
  expect(w.tools[0]!.description).toContain('auto mode was on')
})

test('a refused load keeps the brief, says why, and /handoff resume tries again', async ($, on) => {
  const { clock, store, rows, w } = engine(on)
  await start($)
  await $.tool.call({ tool: HANDOFF, brief: BRIEF } as never)
  w.loadSkip = 'a dialog is open'
  await endTurn($)
  await clock.settle()
  expect(records(store)[0]).toMatchObject({ state: 'refused', reason: 'a dialog is open' })
  expect(texts(rows).at(-1)).toContain('could not open a fresh session: a dialog is open')
  expect(texts(rows).at(-1)).toContain('/handoff resume')
  expect(w.toasts.at(-1)).toContain('could not switch')
  expect(w.prompts).toHaveLength(0)
  expect(await run($, 'last')).toContain(BRIEF)

  w.loadSkip = 'still a dialog'
  expect(await run($, 'resume')).toContain('switching')
  await clock.settle()
  expect(w.loads).toHaveLength(2)
  expect(records(store)[0]).toMatchObject({ state: 'refused', reason: 'still a dialog' })
})

test('an interrupted turn holds the hand-off; cancel drops it', async ($, on) => {
  const { clock, store, rows, w } = engine(on)
  await start($)
  await $.tool.call({ tool: HANDOFF, brief: BRIEF } as never)
  await endTurn($, 'aborted')
  await clock.settle()
  expect(w.loads).toHaveLength(0)
  expect(records(store)[0]).toMatchObject({ state: 'held' })
  expect(texts(rows).at(-1)).toContain('turn was interrupted')
  expect(await run($, 'cancel')).toContain('cancelled')
  expect(records(store)[0]!.state).toBe('cancelled')
  await $.session.state({ status: 'idle' })
  await clock.settle()
  expect(w.loads).toHaveLength(0)
})

test('a helper chat never hands off, and says why', async ($, on) => {
  const { store, w } = engine(on, { MODEL_ROUTER_HELPER: '1' })
  await start($)
  expect(w.tools[0]!.description).toContain('THIS IS A HELPER CHAT')
  const helper = await $.tool.call({ tool: HANDOFF, brief: BRIEF } as never)
  expect(helper.text).toContain('helper chats never hand off')
  expect(records(store)).toHaveLength(0)
  expect(await run($, '')).toContain('helper chat')
  expect(w.prompts).toHaveLength(0)
})

test('a subagent and an empty brief are refused', async ($, on) => {
  const { store } = engine(on, { MODEL_ROUTER_HELPER: 'false' })
  await start($)
  const sub = await $.tool.call({ tool: HANDOFF, brief: BRIEF, agentId: 'a1' } as never)
  expect(sub.text).toContain('only the main conversation')
  const empty = await $.tool.call({ tool: HANDOFF, brief: '  ' } as never)
  expect(empty.text).toContain('brief is empty')
  expect(records(store)).toHaveLength(0)
})

test('outside the terminal the brief is kept for the person to paste, and nothing switches', async ($, on) => {
  const { clock, store, w } = engine(on)
  w.surfaces = ['desktop']
  await start($)
  const r = await $.tool.call({ tool: HANDOFF, brief: BRIEF } as never)
  expect(r.text).toContain('only in the terminal')
  expect(records(store)[0]).toMatchObject({ state: 'refused', brief: BRIEF })
  await endTurn($)
  await clock.settle()
  expect(w.loads).toHaveLength(0)
  expect(await run($, 'last')).toContain(BRIEF)
})

test('/handoff asks the model, and says so when it cannot; list and help', async ($, on) => {
  const { w } = engine(on)
  await start($)
  // The kit's $.command.run is not a command the person typed, so the consent prompt is refused here; live, it is sent.
  const asked = await run($, '')
  expect(asked).toContain('could not ask the model')
  expect(asked).toContain('Ask it yourself')
  expect(w.prompts).toHaveLength(0)
  expect(await run($, 'list')).toContain('no briefs')
  await $.tool.call({ tool: HANDOFF, brief: BRIEF } as never)
  expect(await run($, 'list')).toMatch(/^1\. .*old-1 {2}pending/)
  expect(await run($, '')).toContain('already pending')
  expect(await run($, 'help')).toContain('/handoff nudge')
  expect(await run($, 'bogus')).toContain('unknown "bogus"')
})

test('the history stays within its share of the store, newest kept', async ($, on) => {
  const { store } = engine(on)
  await start($)
  const big = 'x'.repeat(300_000)
  for (let i = 0; i < 5; i++) await $.tool.call({ tool: HANDOFF, brief: `${i} ${big}` } as never)
  const kept = records(store)
  expect(kept.length).toBeLessThan(5)
  expect(kept.at(-1)!.brief.startsWith('4 ')).toBe(true)
  expect(JSON.stringify(kept).length).toBeLessThanOrEqual(1024 * 1024)
  const huge = await $.tool.call({ tool: HANDOFF, brief: 'y'.repeat(1_100_000) } as never)
  expect(huge.text).toContain('Shorten it')
})

test('command output leaves the mod name to Claude Code; the first reply in the new chat says it was handed off', async ($, on) => {
  engine(on)
  await start($)
  for (const sub of ['status', 'list', 'cancel', 'resume', 'auto', 'nudge', 'bogus']) expect(await run($, sub)).not.toMatch(/^session-handoff:/)
  const h = { from: 'old-1', cwd: '/proj', model: 'm', at: 0, brief: BRIEF, transcript: '/t.jsonl', mode: 'ask' } as never
  expect(openingPrompt(h)).toContain('Begin your reply with one line the person cannot miss')
  expect(openingPrompt(h)).toContain('/resume old-1 goes back')
})

test('the new chat reads the person\'s own words before it goes on, with or without chat-mirror (O6)', async () => {
  const h = { from: 'old-1', cwd: '/proj', model: 'm', at: 0, brief: BRIEF, transcript: '/t.jsonl', mode: 'ask' } as never
  const said = openingPrompt(h)
  expect(said).toContain('view "person"')
  expect(said).toContain('without it, look through the user rows of previous_session')
  expect(said).toContain('their words count')
  expect(said.indexOf('read what the person themselves wrote')).toBeGreaterThan(said.indexOf('--- end of brief ---'))
})

test('the new chat checks that a plan kept per session (model-router) came along before marking its steps (O5)', async () => {
  const h = { from: 'old-1', cwd: '/proj', model: 'm', at: 0, brief: BRIEF, transcript: '/t.jsonl', mode: 'ask' } as never
  expect(openingPrompt(h)).toContain('check that this chat\'s plan holds it')
  expect(openingPrompt(h)).toContain('post the remaining steps again first')
  expect(handoffDescription('ask', false)).toContain('a model-router plan\'s open steps with their ids')
})
