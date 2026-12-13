// The new session's side: previous_session reads, searches and pages the old chat within the room left; the nudge
// reminds the model once, shortly before auto-compaction or at the person's percent. The test's hooks stand for the engine.
import { test, expect } from 'claude-code/testing'

import { BRIEF, START, breakdown, endTurn, engine, run, start } from './engine'

const PREVIOUS = 'mcp__session-handoff__previous_session'
const OLD_TRANSCRIPT = '/home/p/.claude/projects/proj/old-1.jsonl'

const OLD = [
  { role: 'user', text: 'Please fix the tokenizer bug in src/lex.ts', toolUses: [] },
  { role: 'assistant', text: 'Running the tests first.', toolUses: [{ tool_use_id: 'u1', tool: 'Bash', input: { command: 'npm test' }, text: 'FAIL lex.test.ts: expected 3 tokens, got 2' }] },
  { role: 'user', text: '', toolUses: [], toolResults: [{ tool_use_id: 'u1', text: 'FAIL', isError: false }] },
  { role: 'assistant', text: 'The regex drops the trailing comma.', toolUses: [] },
  { role: 'user', text: 'Never push to main without asking me.', toolUses: [] },
]

/** A hand-off from old-1 to new-2 on record, so previous_session has a default (the kit cannot run the load itself). */
const handedOff = async ($: any, on: any) => {
  const record = { id: `old-1:${START}`, mode: 'ask', from: 'old-1', to: 'new-2', brief: BRIEF, cwd: '/proj', model: 'claude-opus-5-5', transcript: OLD_TRANSCRIPT, at: START, state: 'switched' }
  const world = engine(on, {}, { handoffs: [record] })
  world.w.sid = 'new-2'
  world.w.sessions['old-1'] = OLD
  world.w.files[OLD_TRANSCRIPT] = [
    '{"type":"user","text":"earlier: the tokenizer regex was written by hand"}',
    '{"type":"summary","text":"compacted"}',
    '{"type":"user","text":"Please fix the tokenizer bug"}',
  ].join('\n')
  await start($)
  return world
}
const read = async ($: any, input: object) => {
  const r = await $.tool.call({ tool: PREVIOUS, ...input } as never)
  return (r.isError ? r.text : String(r.result)) as string
}

test('with no arguments it shows the newest rows of the chat handed off from, numbered, tool calls shortened', async ($, on) => {
  await handedOff($, on)
  const page = await read($, {})
  expect(page).toContain('Session old-1 (handed off 2026-12-13 10:00 UTC): 5 rows since its last compaction.')
  expect(page).toContain('#1 user: Please fix the tokenizer bug')
  expect(page).toContain('#2 assistant: Running the tests first.\n  → Bash {"command":"npm test"}\n  ← FAIL lex.test.ts')
  expect(page).not.toContain('#3 user')
  expect(page).toContain('#5 user: Never push to main')
})

test('a query matches all its words in text, tool input and results, and lists transcript lines from before compaction', async ($, on) => {
  await handedOff($, on)
  const page = await read($, { query: 'TOKENIZER bug' })
  expect(page).toContain('Rows matching "tokenizer bug": 1.')
  expect(page).toContain('#1 user')
  expect(page).not.toContain('#4')
  const tools = await read($, { query: 'npm got' })
  expect(tools).toContain('#2 assistant')
  const file = await read($, { query: 'regex' })
  expect(file).toContain(`Transcript file ${OLD_TRANSCRIPT}: 1 matching lines of 3`)
  expect(file).toContain('line 1: ')
  expect(file).toContain('the tokenizer regex was written by hand')
})

test('a page is sized to the room left, and says how to page back; row shows one whole', async ($, on) => {
  const { w } = await handedOff($, on)
  w.sessions['old-1'] = Array.from({ length: 60 }, (_, i) => ({ role: i % 2 ? 'assistant' : 'user', text: `row ${i + 1} ${'z'.repeat(200)}`, toolUses: [] }))
  w.usage = { context: { tokens: 158_000, window: 200_000, percent: 79, breakdown: breakdown(158_000) } } // 2,000 tokens left
  const page = await read($, {})
  const shown = page.match(/^#\d+ /gm) ?? []
  expect(shown.length).toBeGreaterThan(0)
  expect(shown.length).toBeLessThan(10)
  expect(page).toContain('#60 assistant')
  const back = page.match(/before: (\d+)\./)
  expect(back).toBeTruthy()
  const earlier = await read($, { before: Number(back![1]) })
  expect(earlier).toContain(`#${Number(back![1]) - 1} `)
  expect(earlier).not.toContain('#60 ')

  const long = 'q'.repeat(20_000) // over a tenth of the page the room allows
  w.sessions['old-1'] = [{ role: 'assistant', text: long, toolUses: [] }]
  w.usage = { context: { tokens: 10_000, window: 200_000, breakdown: breakdown(10_000) } }
  const cutPage = await read($, {})
  expect(cutPage).toContain('row: 1 shows it whole')
  expect(await read($, { row: 1 })).toContain(long)
})

test('with no hand-off behind it, an id is required; an unknown id is refused', async ($, on) => {
  engine(on)
  await start($)
  expect(await read($, {})).toContain('Give previous_session an id')
  expect(await read($, { id: 'nope' })).toContain('cannot read session nope')
})

const prompt = async ($: any, w: any) => {
  await $.prompt.submit({ text: 'go on', origin: { kind: 'composer' } } as never)
  return (w.prompts.at(-1)!.context ?? []) as string[]
}

test('auto nudge: once, at the person\'s next prompt, when the room left is within two of the largest turns', async ($, on) => {
  const { w } = engine(on)
  await start($)
  for (const total of [100_000, 110_000]) {
    w.usage = { context: { tokens: total, window: 200_000, breakdown: breakdown(total) } }
    await endTurn($)
  }
  expect(await prompt($, w)).toEqual([]) // 50,000 left, turns of 10,000
  w.usage = { context: { tokens: 130_000, window: 200_000, breakdown: breakdown(130_000) } }
  await endTurn($)
  const ctx = await prompt($, w)
  expect(ctx).toHaveLength(1)
  expect(ctx[0]).toContain('auto-compaction runs at 160000')
  expect(ctx[0]).toContain('hand off now')
  w.usage = { context: { tokens: 150_000, window: 200_000, breakdown: breakdown(150_000) } }
  await endTurn($)
  expect(await prompt($, w)).toEqual([])
})

test('auto nudge stays quiet without auto-compaction; a percent fires; off and helper chats never', async ($, on) => {
  const { w, store } = engine(on)
  await start($)
  for (const total of [100_000, 150_000, 155_000]) {
    w.usage = { context: { tokens: total, window: 200_000, breakdown: breakdown(total, { isAutoCompactEnabled: false, autoCompactThreshold: undefined }) } }
    await endTurn($)
  }
  expect(await prompt($, w)).toEqual([])
  expect(await run($, 'nudge 70%')).toContain('at 70%')
  expect(store.get('nudge')).toBe(70)
  w.usage = { context: { tokens: 155_000, window: 200_000, percent: 78 } }
  await endTurn($)
  expect((await prompt($, w))[0]).toContain('78% full')
  expect(await run($, 'nudge auto')).toContain('auto')
  expect(store.has('nudge')).toBe(false)
  expect(await run($, 'nudge 0')).toContain('/handoff nudge <1-99>')
})

test('nudge off sends nothing', async ($, on) => {
  const { w } = engine(on, {}, { nudge: 'off' })
  await start($)
  for (const total of [100_000, 150_000]) {
    w.usage = { context: { tokens: total, window: 200_000, percent: 99, breakdown: breakdown(total) } }
    await endTurn($)
  }
  expect(await prompt($, w)).toEqual([])
})

test('a helper chat is never nudged', async ($, on) => {
  const { w } = engine(on, { MODEL_ROUTER_HELPER: '1' })
  await start($)
  for (const total of [100_000, 150_000]) {
    w.usage = { context: { tokens: total, window: 200_000, breakdown: breakdown(total) } }
    await endTurn($)
  }
  expect(await prompt($, w)).toEqual([])
})
