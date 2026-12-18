// Unasked budget reminders (0.19.0, owner request 2026-12-18): the model is told, through `$.session.append`, when a
// budget it used in this chat is on pace to run out before its reset. The test's hooks stand for the engine, the file
// system, the shell and the services: nothing real is touched.
import { test, expect, mock } from 'claude-code/testing'
import { providerOf, templatesInCommand, templatesInPlan } from '../hooks/nudge'

const NOW = Date.parse('2026-11-11T10:00:00Z')
const MIN = 60_000
const HOUR = 60 * MIN
const DIR = '/Users/test/.config/claude-accounts'
const PLAN = 'mcp__model-router__plan'
const iso = (ms: number) => new Date(ms).toISOString()

type Opts = { files?: Record<string, string>; env?: Record<string, string> }

/** Memory file system and store, a shell that finds no CLI, no network; every `session.append` is kept in `sent`. */
const engine = (on: any, opts: Opts = {}) => {
  const files: Record<string, string> = { ...opts.files }
  const sent: string[] = []
  const clock = mock.clock(on, { now: NOW })
  const store = new Map<string, unknown>()
  const env: Record<string, string> = { HOME: '/Users/test', CLAUDE_CONFIG_DIR: '/Users/test/.claude-uni', ...opts.env }
  on('store.get', ($: any, e: any) => ({ value: store.get(e.key) }))
  on('store.set', ($: any, e: any) => { store.set(e.key, e.value); return { value: undefined } })
  on('session.measure', ($: any, e: any) => ({ changed: e.changed }))
  on('session.append', (_: any, e: any, next: any) => {
    sent.push(e.message.content[0].text)
    return next(e)
  })
  on('tool.call', () => ({ result: 'ok' }) as any)
  on('command.register', () => ({ value: undefined }) as any)
  on('env.get', ($: any, e: any) => ({ value: env[e.name] }))
  on('fs.exists', ($: any, e: any) => ({ value: e.path in files || Object.keys(files).some(p => p.startsWith(`${e.path}/`)) }))
  on('fs.read', ($: any, e: any) => {
    if (!(e.path in files)) throw new Error(`ENOENT ${e.path}`)
    return { value: files[e.path] }
  })
  on('fs.write', ($: any, e: any) => { files[e.path] = String(e.content ?? e.data ?? e.text); return { value: undefined } })
  on('fs.list', ($: any, e: any) => {
    const seen = new Set<string>()
    for (const p of Object.keys(files)) if (p.startsWith(`${e.path}/`)) seen.add(p.slice(e.path.length + 1).split('/')[0])
    if (!seen.size) throw new Error(`ENOENT ${e.path}`)
    return { value: [...seen].map(name => ({ name, kind: 'file' })) }
  })
  on('process.run', ($: any, e: any) => {
    const [cmd, ...args] = e.argv
    const ok = (stdout = '') => ({ value: { exitCode: 0, stdout, stderr: '' } })
    if (cmd === 'sh' && args[1]?.startsWith('cd ')) return ok(`${args[3]}\n`)
    if (cmd === 'mkdir' || cmd === 'rm') return ok()
    if (cmd === 'mv') { files[args[2]] = files[args[1]]; delete files[args[1]]; return ok() }
    return { value: { exitCode: 127, stdout: '', stderr: 'not found' } }
  })
  on('http.fetch', () => ({ value: { status: 404, ok: false, headers: {}, text: '' } }))
  return { files, sent, store, clock }
}

/** The chat's own 5h window at `percent`, its reset `resetsIn` ms from the (mock) clock's now; the 7d one calm. */
const measure = async ($: any, m: ReturnType<typeof engine>, percent: number, resetsIn = 2 * HOUR) => {
  const now = m.clock.now()
  await $.session.measure({
    context: { tokens: 10_000, window: 200_000, percent: 5 },
    rateLimits: [
      { kind: 'five_hour', percentUsed: percent, resetsAt: iso(now + resetsIn) },
      { kind: 'seven_day', percentUsed: 10, resetsAt: '2026-11-15T09:00:00Z' },
    ],
    changed: ['rateLimits'],
  } as any)
}

const seeded = (items: object[]) => ({ at: NOW - MIN, items })
// 80% an hour... two hours into five: at that pace full in 30 minutes, long before the reset in 3 hours.
const CODEX = { id: 'codex', label: 'Codex', at: NOW - MIN, windows: [
  { label: '5h', percent: 80, resetsAt: '2026-11-11T13:00:00Z' }, { label: '7d', percent: 5, resetsAt: '2026-11-18T10:00:00Z' }] }
const KIRO = { id: 'kiro', label: 'Kiro', at: NOW - MIN, percent: 90, resetsAt: '2026-11-29T13:00:00Z' }
const COPILOT = { id: 'copilot', label: 'Copilot', at: NOW - MIN, percent: 80, resetsAt: '2026-12-01T10:00:00Z' }
const AGY = { id: 'agy', at: NOW - MIN, groups: [
  { name: 'Gemini Models', five: 90, week: 5, fiveResetsAt: '2026-11-11T13:00:00Z', weekResetsAt: '2026-11-18T10:00:00Z' },
  { name: 'Claude and GPT models', five: 90, week: 5, fiveResetsAt: '2026-11-11T13:00:00Z', weekResetsAt: '2026-11-18T10:00:00Z' }] }
const HOME = JSON.stringify({
  version: 1, key: 'abcd1234', config_dir: '/Users/test/.claude-home', label: 'home', at: '2026-11-11T09:50:00Z',
  five_hour: { percent: 80, resets_at: '2026-11-11T13:00:00Z' }, seven_day: { percent: 30, resets_at: '2026-11-15T09:00:00Z' },
})

const run = async ($: any, args: string) => (await $.command.run({ command: 'status-line', args } as any)).text as string
const readBudgets = async ($: any, m: ReturnType<typeof engine>, items: object[]) => {
  m.store.set('quotaReadings', seeded(items))
  await run($, 'live off')
  await run($, 'quotas on')
}
const bash = ($: any, command: string) => $.tool.call({ tool: 'Bash', command } as any)

test('the template of a launch is read from helpers.py and hc commands, past flags and chains; anything else gives none', () => {
  const flags = ['--name', '--cwd', '--on', '--label', '--parent', '--timeout']
  expect(templatesInCommand('python3 ~/x/helpers.py run copilot-standard --brief b.md --cwd .', flags)).toEqual(['copilot-standard'])
  expect(templatesInCommand('hc run --bg --name w1 --cwd /p kiro-deep "review src"', flags)).toEqual(['kiro-deep'])
  expect(templatesInCommand('hc run --name=w1 uni-deep task && cd x; /usr/local/bin/hc run codex-light t', flags)).toEqual(['uni-deep', 'codex-light'])
  expect(templatesInCommand('hc ls --all && git run x', flags)).toEqual([])
  expect(templatesInCommand('echo hello', flags)).toEqual([])
  expect(templatesInPlan({ start: [{ id: 'a', helper: 'agy-light' }, { id: 'b', fallback: 'no herdr' }, { id: 'c', helper: ' kiro-deep ' }] })).toEqual(['agy-light', 'kiro-deep'])
  expect(templatesInPlan({ done: [] })).toEqual([])
  expect(providerOf('Copilot-fusion-high')).toBe('copilot')
})

test("this chat's own account: told at the first warning, again each time the time left halves, once when used up, never twice", async ($, on) => {
  const m = engine(on)
  await measure($, m, 21) // calm
  expect(m.sent).toHaveLength(0)
  // 80% three hours into the window: full in 45 minutes, before the reset in 2 hours.
  await measure($, m, 80)
  expect(m.sent).toHaveLength(1)
  console.log('nudge:', m.sent[0])
  expect(m.sent[0]).toContain("this chat's Claude account 5h 80%, on pace to run out in 45m (resets in 2h00m)")
  expect(m.sent[0]).toContain('usage tool')
  await measure($, m, 80) // the same reading again
  await m.clock.advance(5 * MIN)
  await measure($, m, 82, 2 * HOUR - 5 * MIN) // left about 38 minutes: not halved
  expect(m.sent).toHaveLength(1)
  await m.clock.advance(15 * MIN)
  await measure($, m, 92, 2 * HOUR - 20 * MIN) // left about 17 minutes: under half of 45
  expect(m.sent).toHaveLength(2)
  expect(m.sent[1]).toMatch(/5h 92%, on pace to run out in 1[67]m/)
  await measure($, m, 92, 2 * HOUR - 20 * MIN)
  expect(m.sent).toHaveLength(2)
  await measure($, m, 100, 2 * HOUR - 25 * MIN)
  expect(m.sent).toHaveLength(3)
  expect(m.sent[2]).toContain('5h 100%, used up (resets in 1h35m)')
  await measure($, m, 100, 2 * HOUR - 25 * MIN)
  await measure($, m, 100, 2 * HOUR - 30 * MIN)
  expect(m.sent).toHaveLength(3)
  expect(m.sent.join('')).not.toContain('7d')
})

test('a window that resets starts the cycle over', async ($, on) => {
  const m = engine(on)
  await measure($, m, 80)
  expect(m.sent).toHaveLength(1)
  await measure($, m, 100, 90 * MIN)
  expect(m.sent).toHaveLength(2) // the first window used up
  await m.clock.advance(2 * HOUR)
  await measure($, m, 20, 5 * HOUR - 10 * MIN) // the next window: calm
  expect(m.sent).toHaveLength(2)
  await m.clock.advance(2 * HOUR)
  await measure($, m, 80, 5 * HOUR - 2 * HOUR - 10 * MIN) // two hours into it, 80% (the pace left 30 minutes, same as ever)
  expect(m.sent).toHaveLength(3)
  expect(m.sent[2]).toContain('on pace to run out in')
  await measure($, m, 100, 2 * HOUR)
  expect(m.sent).toHaveLength(4)
  expect(m.sent[3]).toContain('used up')
})

test('a helper budget is told only after this chat launched one: from Bash (helpers.py, hc) and from the router\'s start', async ($, on) => {
  const m = engine(on)
  await readBudgets($, m, [CODEX, KIRO, COPILOT, AGY])
  await bash($, 'git status')
  await bash($, 'hc ls')
  await m.clock.advance(1) // anything the readings started settles
  expect(m.sent).toHaveLength(0) // all four on pace, none used
  await bash($, 'python3 /p/helpers.py run codex-standard --brief b.md')
  expect(m.sent).toHaveLength(1)
  expect(m.sent[0]).toContain('Codex 5h 80%, on pace to run out in 30m (resets in 3h00m)')
  expect(m.sent[0]).not.toMatch(/Kiro|Copilot|agy|7d/)
  await bash($, 'python3 /p/helpers.py run codex-standard --brief c.md') // the same budget: nothing new to say
  expect(m.sent).toHaveLength(1)
  await bash($, 'hc run --bg --name k1 kiro-light "do it"')
  expect(m.sent).toHaveLength(2)
  expect(m.sent[1]).toMatch(/^[^:]*: budgets you used here are running out before their reset: Kiro 90%, on pace to run out in /)
  await $.tool.call({ tool: PLAN, start: [{ id: 's1', helper: 'copilot-standard' }] } as any)
  expect(m.sent).toHaveLength(3)
  expect(m.sent[2]).toContain('Copilot 80%, on pace to run out in 2d12h')
  await $.tool.call({ tool: PLAN, start: [{ id: 's2', fallback: 'no herdr' }] } as any)
  await bash($, 'hc run unknown-template task')
  expect(m.sent).toHaveLength(3)
  expect(m.sent.join('')).not.toContain('agy')
})

test('agy: a template naming a Claude model spends the Claude and GPT group, a Gemini one the Gemini group, a tier every group', async ($, on) => {
  const m = engine(on)
  await readBudgets($, m, [AGY])
  await bash($, 'hc run agy-claude-opus-5-5-high task')
  expect(m.sent).toHaveLength(1)
  expect(m.sent[0]).toContain('agy C 5h 90%')
  expect(m.sent[0]).not.toContain('agy G')
  await bash($, 'hc run agy-gemini-4-neon-medium task')
  expect(m.sent).toHaveLength(2)
  expect(m.sent[1]).toContain('agy G 5h 90%')
  expect(m.sent[1]).not.toContain('agy C')
  await bash($, 'hc run agy-deep task') // every group: both told already
  expect(m.sent).toHaveLength(2)
})

test('another Claude account is told once this chat launched a helper of it (the label the line shows), not before', async ($, on) => {
  const m = engine(on, { files: { [`${DIR}/abcd1234.json`]: HOME } })
  await run($, 'live off')
  await run($, 'quotas on')
  expect(m.sent).toHaveLength(0)
  await bash($, 'hc run uni-light task') // this chat's own account is uni: no other account's budget
  await bash($, 'hc run personal-light task') // another account, with no reading
  expect(m.sent).toHaveLength(0)
  await bash($, 'hc run home-light task')
  expect(m.sent).toHaveLength(1)
  expect(m.sent[0]).toContain('Claude account home 5h 80%, on pace to run out in 30m (resets in 3h00m)')
})

test('a helper chat hears about its own account only, whatever it launches', async ($, on) => {
  const m = engine(on, { env: { MODEL_ROUTER_HELPER: '1' } })
  await readBudgets($, m, [CODEX])
  await bash($, 'hc run codex-light task')
  expect(m.sent).toHaveLength(0)
  await measure($, m, 80)
  expect(m.sent).toHaveLength(1)
  expect(m.sent[0]).toContain("this chat's Claude account 5h")
  expect(m.sent[0]).not.toContain('Codex')
})

test('/status-line nudge off stops the reminders (in every chat, through the store), on resumes them; help lists it', async ($, on) => {
  const m = engine(on)
  expect(await run($, 'help')).toContain('/status-line nudge on | off')
  expect(await run($, 'nudge')).toContain('Budget reminders: on')
  expect(await run($, 'nudge off')).toContain('off')
  expect(m.store.get('nudge')).toBe(false)
  await measure($, m, 80)
  await readBudgets($, m, [CODEX])
  await bash($, 'hc run codex-light task')
  expect(m.sent).toHaveLength(0)
  expect(await run($, 'nudge sideways')).toContain('Usage')
  expect(await run($, 'nudge on')).toContain('on')
  expect(m.store.get('nudge')).toBe(true)
  await measure($, m, 82, 2 * HOUR - 4 * MIN)
  expect(m.sent).toHaveLength(1)
})

test('everything due at one moment goes in one block', async ($, on) => {
  const m = engine(on)
  await run($, 'quotas off') // launches are noticed while the budgets are not read
  await bash($, 'hc run codex-light task')
  await bash($, 'hc run kiro-light task')
  expect(m.sent).toHaveLength(0)
  m.store.set('quotaReadings', seeded([CODEX, KIRO]))
  await run($, 'quotas on')
  expect(m.sent).toHaveLength(1)
  expect(m.sent[0]).toMatch(/Kiro 90%, on pace to run out in .*; Codex 5h 80%, on pace to run out in 30m \(resets in 3h00m\)/)
})
