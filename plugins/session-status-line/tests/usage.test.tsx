// The usage tool (`mcp__session-status-line__usage`): the line's figures for the model. The test's hooks stand for the
// engine, the file system, the shell and the services: no real file, process or request is touched.
import { test, expect, mock } from 'claude-code/testing'

const NOW = Date.parse('2026-11-11T10:00:00Z')
const MIN = 60_000
const TOOL = 'mcp__session-status-line__usage'
const DIR = '/Users/test/.config/claude-accounts'

type Opts = { files?: Record<string, string>; gh?: () => any }

/** Memory file system, a shell that answers `gh` (counted) and nothing else, no network. */
const engine = (on: any, opts: Opts = {}) => {
  const files: Record<string, string> = { ...opts.files }
  const runs: string[][] = []
  const registered: any[] = []
  const clock = mock.clock(on, { now: NOW })
  const store = new Map<string, unknown>()
  on('store.get', ($: any, e: any) => ({ value: store.get(e.key) }))
  on('store.set', ($: any, e: any) => { store.set(e.key, e.value); return { value: undefined } })
  on('session.measure', ($: any, e: any) => ({ changed: e.changed }))
  on('session.start', ($: any, e: any) => ({ sessionId: 'sess-u', cwd: e.cwd ?? '/proj' }) as any)
  on('session.end', () => ({ sessionId: 'sess-u' }) as any)
  on('session.id', () => ({ value: 'sess-u' }))
  on('command.register', () => ({ value: undefined }) as any)
  on('tool.register', (_: any, e: any) => { registered.push(e); return { value: { tool: TOOL } } })
  on('env.get', ($: any, e: any) => ({ value: ({ HOME: '/Users/test', CLAUDE_CONFIG_DIR: '/Users/test/.claude-uni' } as any)[e.name] }))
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
    runs.push(e.argv)
    const [cmd, ...args] = e.argv
    const ok = (stdout = '') => ({ value: { exitCode: 0, stdout, stderr: '' } })
    if (cmd === 'gh') return { value: opts.gh?.() ?? { exitCode: 1, stdout: '', stderr: 'not logged in' } }
    if (cmd === 'sh' && args[1]?.startsWith('cd ')) return ok(`${args[3]}\n`)
    if (cmd === 'mkdir' || cmd === 'rm') return ok()
    if (cmd === 'mv') { files[args[2]] = files[args[1]]; delete files[args[1]]; return ok() }
    return { value: { exitCode: 127, stdout: '', stderr: 'not found' } }
  })
  on('http.fetch', () => ({ value: { status: 404, ok: false, headers: {}, text: '' } }))
  return { files, runs, registered, store, clock }
}

const measure = ($: any, five = 21, week = 30, extra: any = {}) =>
  $.session.measure({
    context: { tokens: 296_000, window: 1_000_000, percent: 30 },
    rateLimits: [
      { kind: 'five_hour', percentUsed: five, resetsAt: '2026-11-11T14:14:00Z' },
      { kind: 'seven_day', percentUsed: week, resetsAt: '2026-11-15T09:00:00Z' },
    ],
    cost: { usd: 35.3 },
    changed: ['context', 'cost'],
    ...extra,
  } as any)

const ask = async ($: any, input: object = {}) => JSON.parse(String(((await $.tool.call({ tool: TOOL, ...input } as any)) as any).result))
const gh = (runs: string[][]) => runs.filter(a => a[0] === 'gh').length

const OTHER = JSON.stringify({
  version: 1, key: 'abcd1234', config_dir: '/Users/test/.claude-work', label: 'work', at: '2026-11-11T09:30:00Z',
  five_hour: { percent: 80, resets_at: '2026-11-11T13:00:00Z' }, seven_day: { percent: 30, resets_at: '2026-11-15T09:00:00Z' },
})
const seeded = (at: number, items: object[] = [], errors?: object) => ({ at, items, ...(errors ? { errors } : {}) })
const KIRO = { id: 'kiro', label: 'Kiro', at: NOW - 2 * MIN, percent: 42, resetsAt: '2026-11-29T13:00:00Z' }
const COPILOT = { id: 'copilot', label: 'Copilot', at: NOW - 2 * MIN, percent: 80, resetsAt: '2026-12-01T10:00:00Z' }
const CODEX = { id: 'codex', label: 'Codex', at: NOW - 2 * MIN, windows: [
  { label: '5h', percent: 4, resetsAt: '2026-11-11T14:10:00Z' }, { label: '7d', percent: 1, resetsAt: '2026-11-18T10:00:00Z' }] }
const AGY = { id: 'agy', at: NOW - 2 * MIN, groups: [
  { name: 'Gemini Models', five: 0, week: 1, fiveResetsAt: '2026-11-11T14:10:00Z', weekResetsAt: '2026-11-18T10:00:00Z' },
  { name: 'Claude and GPT models', five: 9, week: 3, fiveResetsAt: '2026-11-11T14:10:00Z', weekResetsAt: '2026-11-18T10:00:00Z' },
  { name: 'Gemini 4 Argon', week: 36, weekResetsAt: '2026-11-16T14:00:00Z' }] }
const EXTRA = { id: 'extra', at: NOW - 2 * MIN, spent: 12.5, cap: 100, currency: 'USD' }

test('a chat registers the usage tool: its description says what it returns, how old it can be and when to call it', async ($, on) => {
  const m = engine(on)
  await $.session.start({ cwd: '/proj' } as any)
  await m.clock.advance(10) // let the budget reads the start began settle before the test ends
  const spec = m.registered.at(-1)
  console.log('registered:', JSON.stringify(spec).slice(0, 300))
  const named = spec.tool ?? spec
  expect(named.name).toBe('usage')
  expect(named.description).toContain('5 minutes')
  expect(named.description).toContain('fresh: true')
  expect(named.description).toMatch(/before (starting long|choosing a helper)/)
  expect(named.description.length).toBeLessThan(1200)
  expect(named.inputSchema.properties.fresh.type).toBe('boolean')
})

test('answers with this session, the helpers and the other accounts from the stored readings, and no secrets', async ($, on) => {
  const m = engine(on, { files: { [`${DIR}/abcd1234.json`]: OTHER } })
  m.store.set('quotaReadings', seeded(NOW - 2 * MIN, [KIRO, COPILOT, CODEX, AGY, EXTRA]))
  await measure($, 21, 30)
  await $.command.run({ command: 'status-line', args: 'live off' } as any)
  // The other accounts' files are read when the budgets are (quotas on reads them now).
  await $.command.run({ command: 'status-line', args: 'quotas on' } as any)
  const runsBefore = m.runs.length
  const got = await ask($)
  console.log('usage answer:', JSON.stringify(got))
  expect(got.at).toBe('2026-11-11T10:00:00.000Z')
  expect(got.session).toMatchObject({
    context: { used: 296_000, total: 1_000_000, percent: 30 }, costUsd: 35.3, compactions: 0, warmer: { on: false },
    limits: {
      // 21% used 46 minutes into the 5h window: at that pace it is full in 2h53m, before the reset in 4h14m (the line's ⚠).
      '5h': { percent: 21, resetsAt: '2026-11-11T14:14:00.000Z', resetsIn: 'in 4h14m', runsOutIn: '2h53m' },
      '7d': { percent: 30, resetsAt: '2026-11-15T09:00:00.000Z', resetsIn: 'in 3d23h' },
    },
  })
  expect(got.session.limits['7d'].runsOutIn).toBeUndefined() // a calm pace: no warning
  const byName = (n: string) => got.helpers.find((h: any) => h.name === n)
  expect(got.helpers.map((h: any) => h.name)).toEqual(['Kiro', 'Copilot', 'Codex', 'agy G', 'agy C', 'Argon', 'Claude extra usage'])
  expect(byName('Kiro')).toMatchObject({ percent: 42, resetsIn: 'in 18d3h', readingAge: '2m' })
  expect(byName('Kiro').stale).toBeUndefined()
  // Copilot: 80% used 10 days into its month: at that pace the rest goes in 2.5 days, long before the reset.
  expect(byName('Copilot')).toMatchObject({ percent: 80, runsOutIn: '2d12h' })
  expect(byName('Codex').windows).toMatchObject({ '5h': { percent: 4 }, '7d': { percent: 1, resetsIn: 'in 7d0h' } })
  expect(byName('agy C')).toMatchObject({ group: 'Claude and GPT models', windows: { '5h': { percent: 9 }, '7d': { percent: 3 } } })
  expect(byName('Argon')).toMatchObject({ percent: 36, resetsIn: 'in 5d4h' })
  expect(byName('Claude extra usage')).toMatchObject({ used: 12.5, limit: 100, percent: 13, currency: 'USD' })
  // The other account: label, windows and the pace warning the line shows (80% two hours into five).
  expect(got.accounts).toHaveLength(1)
  expect(got.accounts[0]).toMatchObject({ label: 'work', windows: { '5h': { percent: 80, resetsIn: 'in 3h00m' }, '7d': { percent: 30 } }, runsOutIn: '30m', readingAge: '30m' })
  // A plain call reads nothing.
  expect(m.runs.length).toBe(runsBefore)
  // No token, address, config path, key or hash.
  const text = JSON.stringify(got)
  for (const secret of ['abcd1234', '/Users', '.claude-work', 'config_dir', '@']) expect(text).not.toContain(secret)
})

test('a part with no data is left out', async ($, on) => {
  const m = engine(on)
  m.store.set('quotaReadings', seeded(NOW - MIN, [{ id: 'extra', at: NOW - MIN, spent: 0, cap: 100 }]))
  await $.command.run({ command: 'status-line', args: 'quotas on' } as any)
  const got = await ask($)
  expect(Object.keys(got).sort()).toEqual(['at', 'session'])
  expect(got.session.limits).toBeUndefined() // no rate limits reported yet (not a subscription)
  expect(got.session.context).toBeUndefined()
})

test('the pace warning of the session\'s own limit is the line\'s', async ($, on) => {
  engine(on)
  // 80% used 3h into the 5h window: full in 45 minutes, long before the reset in 2h.
  await measure($, 80, 30, { rateLimits: [
    { kind: 'five_hour', percentUsed: 80, resetsAt: '2026-11-11T12:00:00Z' },
    { kind: 'seven_day', percentUsed: 30, resetsAt: '2026-11-15T09:00:00Z' }] })
  const got = await ask($)
  expect(got.session.limits['5h']).toMatchObject({ percent: 80, runsOutIn: '45m' })
})

const GH_OK = () => ({ exitCode: 0, stderr: '', stdout: JSON.stringify({ quota_snapshots: { premium_interactions: { entitlement: 300, credits_used: 60 } }, quota_reset_date_utc: '2026-12-01T00:00:00Z' }) })

test('fresh reads nothing while the last read attempt is inside the cadence', async ($, on) => {
  const m = engine(on, { gh: GH_OK })
  m.store.set('quotaReadings', seeded(NOW - MIN, [{ ...COPILOT, at: NOW - MIN, percent: 10 }]))
  expect((await ask($, { fresh: true })).helpers[0]).toMatchObject({ percent: 10, readingAge: '1m' })
  expect(gh(m.runs)).toBe(0)
})

test('fresh re-reads what is older than the cadence, once; a plain call reads nothing', async ($, on) => {
  const m = engine(on, { gh: GH_OK })
  m.store.set('quotaReadings', seeded(NOW - 6 * MIN, [{ ...COPILOT, at: NOW - 6 * MIN, percent: 10 }]))
  const plain = await ask($)
  expect(plain.helpers[0]).toMatchObject({ percent: 10, readingAge: '6m' })
  expect(gh(m.runs)).toBe(0) // not asked for fresh: nothing read
  const fresh = await ask($, { fresh: true })
  expect(gh(m.runs)).toBe(1)
  expect(fresh.helpers[0]).toMatchObject({ name: 'Copilot', percent: 20, readingAge: '0s' })
  // A second fresh call right after reads nothing again.
  await ask($, { fresh: true })
  expect(gh(m.runs)).toBe(1)
  // Five minutes on, the reading is old enough to be read again.
  await m.clock.advance(5 * MIN)
  expect((await ask($, { fresh: true })).helpers[0]).toMatchObject({ readingAge: '0s' })
  expect(gh(m.runs)).toBe(2)
})

test('a failed reader is reported with its error and the age of its last good reading', async ($, on) => {
  const m = engine(on) // gh fails: 'not logged in'
  m.store.set('quotaReadings', seeded(NOW - 2 * 60 * MIN, [{ ...COPILOT, at: NOW - 2 * 60 * MIN }, { ...KIRO, at: NOW - 2 * 60 * MIN }]))
  const got = await ask($, { fresh: true })
  expect(gh(m.runs)).toBe(1)
  const copilot = got.helpers.find((h: any) => h.name === 'Copilot')
  console.log('failed read:', JSON.stringify(copilot))
  expect(copilot).toMatchObject({ percent: 80, readingAge: '2h00m', stale: true })
  expect(copilot.readFailed).toContain('gh exit 1')
  expect(copilot.readFailed).toContain('not logged in')
  // Kiro's reader failed too (no kiro-cli here): its last good figure stays, marked as failed.
  expect(got.helpers.find((h: any) => h.name === 'Kiro').readFailed).toContain('kiro')
  // The next plain call (inside the cadence) still says so: the answer is shared with the other chats through the store.
  expect((await ask($)).helpers.find((h: any) => h.name === 'Copilot').readFailed).toContain('gh exit 1')
})

test('quotas off: no helper or account is read or shown, fresh included; the session\'s own figures stay', async ($, on) => {
  const m = engine(on, { files: { [`${DIR}/abcd1234.json`]: OTHER } })
  m.store.set('quotaReadings', seeded(NOW - 20 * MIN, [KIRO, COPILOT]))
  await measure($)
  await $.command.run({ command: 'status-line', args: 'quotas off' } as any)
  const got = await ask($, { fresh: true })
  expect(gh(m.runs)).toBe(0)
  expect(got.helpers).toBeUndefined()
  expect(got.accounts).toBeUndefined()
  expect(got.outsideBudgets).toContain('off')
  expect(got.session.limits['5h'].percent).toBe(21)
  expect(got.session.costUsd).toBe(35.3)
})

test('the warmer\'s state is in the answer', async ($, on) => {
  const m = engine(on)
  await $.session.start({ cwd: '/proj' } as any)
  expect((await ask($)).session.warmer).toEqual({ on: false })
  await $.command.run({ command: 'status-line', args: 'warm for 8h' } as any)
  const got = await ask($)
  expect(got.session.warmer).toMatchObject({ on: true, warmsSent: 0, until: '2026-11-11T18:00:00.000Z' })
  expect(m.registered.length).toBe(1) // registered once, at the chat's start
})

test('a window at 100% is out: the budget says so and shows no pace warning from another of its windows', async ($, on) => {
  const m = engine(on)
  // 5h: 90% an hour in (at that pace full in 7 minutes); 7d: used up, resets in 1d21h.
  const GEMINI = { id: 'agy', at: NOW - MIN, groups: [{ name: 'Gemini Models', five: 90, week: 100,
    fiveResetsAt: '2026-11-11T14:00:00Z', weekResetsAt: '2026-11-13T07:00:00Z' }] }
  m.store.set('quotaReadings', seeded(NOW - MIN, [GEMINI]))
  await $.command.run({ command: 'status-line', args: 'quotas on' } as any)
  const g = (await ask($)).helpers.find((h: any) => h.name === 'agy G')
  console.log('agy out:', JSON.stringify(g))
  expect(g.windows['7d']).toMatchObject({ percent: 100, resetsIn: 'in 1d21h' })
  expect(g.out).toBe('7d')
  expect(g.runsOutIn).toBeUndefined()
})

test('a session limit at 100% is out, with no pace time', async ($, on) => {
  engine(on)
  await measure($, 100, 30)
  const got = await ask($)
  expect(got.session.limits['5h']).toMatchObject({ percent: 100, out: true })
  expect(got.session.limits['5h'].runsOutIn).toBeUndefined()
  expect(got.session.limits['7d'].out).toBeUndefined()
})
