// What the model is shown of a chat: who said what, what is left out, pages, and the chain of chats. The hooks stand for the engine.
import { test, expect, mock } from 'claude-code/testing'

const TOOL = 'mcp__chat-mirror__read_chat'
const DIR = '/home/p/.claude/projects/proj/'
const T = (min: number) => `2026-12-13T10:${String(min).padStart(2, '0')}:00.000Z`
const human = { kind: 'human' }
const user = (min: number, content: unknown, more: object = {}) => ({ type: 'user', uuid: `u${min}`, timestamp: T(min), origin: human, message: { role: 'user', content }, ...more })
const says = (min: number, ...content: object[]) => ({ type: 'assistant', uuid: `a${min}`, timestamp: T(min), message: { role: 'assistant', content } })
const text = (t: string) => ({ type: 'text', text: t })

const CHAT = [
  { type: 'derived-from', sessions: [{ type: 'claude_code_session', id: 'old-1', via: 'clear' }, { type: 'unknown', id: null }] },
  user(0, 'Please fix the tokenizer. Never push without asking.\n<system-reminder>\nsecret house rules\n</system-reminder>'),
  says(1, { type: 'thinking', thinking: '', signature: 'x' }, { type: 'thinking', thinking: 'Reading the lexer first.' }, { type: 'tool_use', id: 't1', name: 'Bash', input: { command: 'npm test', description: 'Run the tests' } }),
  user(2, [{ type: 'tool_result', tool_use_id: 't1', is_error: true, content: 'FAIL 3 tokens, got 2' }]),
  { type: 'attachment', uuid: 'q3', timestamp: T(3), attachment: { type: 'queued_command', prompt: '<pasted_content id="7f">\n<hc from="t9 lexer">done: the comma was dropped</hc>\n</pasted_content id="7f">', origin: human, commandMode: 'prompt', timestamp: T(3) } },
  says(4, text('One moment.')),
  says(5, text('The regex drops the comma — fixed.')),
  user(6, '<task-notification>\n<task-id>b1</task-id>\n<summary>Background command "Wait" completed</summary>\n</task-notification>', { origin: { kind: 'task-notification' } }),
  says(7, text('That was the old watch.')),
  user(8, 'internal', { isMeta: true }),
  user(9, 'Schön, danke! And the docs?'),
  { type: 'user', uuid: 's', isSidechain: true, timestamp: T(9), origin: human, message: { content: 'a subagent prompt' } },
]
const lines = (rows: unknown[]) => rows.map(r => JSON.stringify(r)).join('\n') + '\n'

const world = async ($: any, on: any, files: Record<string, string>, room = 500_000) => {
  mock.session(on)
  const clock = mock.clock(on, { now: Date.parse(T(30)) })
  const prompts: { text: string; consent?: string }[] = []
  on('session.id', () => ({ value: 'now-2' }))
  on('session.info', () => ({ value: { transcriptPath: `${DIR}now-2.jsonl` } }))
  on('session.usage', () => ({ value: { context: { window: 1_000_000, tokens: 1_000_000 - room } } }))
  on('fs.list', () => ({ value: Object.keys(files).map(f => ({ name: f.slice(DIR.length), kind: 'file', size: 0 })) }))
  on('fs.stat', (_: any, e: any) => { if (files[e.path] === undefined) throw new Error('ENOENT'); return { value: { kind: 'file', size: new TextEncoder().encode(files[e.path]).length } } })
  on('fs.read', (_: any, e: any) => {
    const all = new TextEncoder().encode(files[e.path])
    return { value: { base64: btoa(String.fromCharCode(...all.slice(e.offset, e.offset + e.length))) } }
  })
  on('prompt.submit', (_: any, e: any) => { prompts.push(e); return { text: e.text } })
  on('tool.register', (_: any, e: any) => ({ value: { tool: `mcp__chat-mirror__${e.name}` } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('command.register', () => ({ value: undefined }))
  await $.session.start({ cwd: '/proj', surface: 'terminal', isInteractive: true } as never)
  return { prompts, clock }
}
const read = async ($: any, input: object = {}) => {
  const r = await $.tool.call({ tool: TOOL, ...input } as never)
  return String(r.isError ? r.text : r.result)
}
const now = { [`${DIR}now-2.jsonl`]: lines(CHAT) }

test('the person, a helper that typed into the prompt and a notice are told apart; hidden text stays hidden', async ($, on) => {
  await world($, on, now)
  const all = await read($, { view: 'all' })
  expect(all).toContain('PERSON: Please fix the tokenizer. Never push without asking.')
  expect(all).toContain('helper t9 lexer: done: the comma was dropped')
  expect(all).toContain('notice background task: Background command "Wait" completed')
  expect(all).toContain('you (progress): Reading the lexer first.')
  expect(all).toContain('tool Bash FAILED: Run the tests')
  for (const hidden of ['secret house rules', 'internal', 'a subagent prompt', 'FAIL 3 tokens', 'pasted_content']) expect(all).not.toContain(hidden)
  expect(all).toContain('the text of 1 reasoning blocks')
})

test('view person holds the person alone, whole; talk adds the last reply before each message', async ($, on) => {
  await world($, on, now)
  const person = await read($, { view: 'person' })
  expect(person).toContain('View person: 2 rows match')
  expect(person).toContain('Schön, danke! And the docs?')
  expect(person).not.toContain('comma')
  const talk = await read($, { view: 'talk' })
  expect(talk).toContain('YOU: The regex drops the comma — fixed.')
  expect(talk).not.toContain('One moment.')
})

test('a query, a row range and a page narrow the rows; a page names the next row', async ($, on) => {
  await world($, on, now)
  expect(await read($, { view: 'all', query: 'LEXER comma' })).toContain('1 rows match')
  expect(await read($, { view: 'all', from: 2, to: 3 })).toContain('View all: 2 rows match')
})

test('a page that does not hold all names the row to go on from', async ($, on) => {
  const long = [...Array(40)].map((_, i) => ({ ...user(i, `message ${i} ${'x'.repeat(300)}`), uuid: `m${i}` }))
  const files = { [`${DIR}long-3.jsonl`]: lines(long), ...now }
  await world($, on, files, 4_000)
  const first = await read($, { chat: 'long-3', view: 'person' })
  const next = Number(/from: (\d+)/.exec(first)?.[1])
  expect(first).toContain(`message ${next - 2} `)
  expect(first).not.toContain(`message ${next - 1} `)
  expect(await read($, { chat: 'long-3', view: 'person', from: next })).toContain(`message ${next - 1} `)
})

test('previous follows the chain; a chat that continues none, a missing one and a path are refused', async ($, on) => {
  await world($, on, { ...now, [`${DIR}old-1.jsonl`]: lines([user(1, 'the first chat')]) })
  expect(await read($, { chat: 'previous', view: 'person' })).toContain('PERSON: the first chat')
  expect(await read($, { chat: 'previous:2' })).toContain('does not say which chat it continues')
  expect(await read($, { chat: 'gone-9' })).toContain('no transcript of session gone-9')
  expect(await read($, { chat: '../../etc/passwd' })).toContain('is no session id')
})

test('the first characters of an id are enough, unless two chats begin with them', async ($, on) => {
  await world($, on, { ...now, [`${DIR}829104e0-aa.jsonl`]: lines([user(1, 'the long id')]), [`${DIR}829977ff-bb.jsonl`]: lines([user(1, 'another')]) })
  expect(await read($, { chat: '829104e0', view: 'person' })).toContain('PERSON: the long id')
  const two = await read($, { chat: '829', view: 'person' })
  expect(two).toContain('begins 2 session ids')
  expect(two).toContain('829977ff-bb')
})

test('chain lists the chats back to the first, and says when it stops early', async ($, on) => {
  await world($, on, { ...now, [`${DIR}old-1.jsonl`]: lines([user(1, 'the first chat')]) })
  const all = await read($, { chat: 'chain' })
  expect(all).toContain('current now-2')
  expect(all).toContain('2 messages of the person')
  expect(all).toContain('previous:1 old-1')
  expect(all).toContain('continues no other chat')
  expect(await read($, { chat: 'chain:1' })).toContain('the next is old-1')
})

test('/mirror asks for a recap, /mirror check for drift, both with the person\'s words', async ($, on) => {
  const { prompts, clock } = await world($, on, now)
  await $.command.run({ command: 'mirror', args: 'since yesterday' } as never)
  await $.command.run({ command: 'mirror', args: 'check the talk' } as never)
  await $.command.run({ command: 'mirror', args: '' } as never)
  expect(prompts).toHaveLength(0)
  await clock.advance(1)
  expect(prompts[0].text).toContain('recap of: since yesterday')
  expect(prompts[1].text).toContain('drift (the talk)')
  expect(prompts[1].text).toContain('Promises of yours')
  expect(prompts[2].text).toContain('the whole story up to now')
  expect(prompts[2].text).toContain('give what holds now')
})
