// One reading of the outside budgets (Kiro, Copilot, Codex, agy) for the whole machine: every chat of every Claude
// account takes it from one file under ${XDG_CONFIG_HOME:-~/.config}/session-status-line/, and a chat claims the read
// there before it launches the readers. Claude extra usage stays per account. The test's hooks stand for the file
// system, the shell and the services: a memory file system, `ln`, `kill -0`, `mv`, `rm`, `mkdir`, no real process.
import { test, expect, mock } from 'claude-code/testing'

const NOW = Date.parse('2026-12-20T10:00:00Z')
const MIN = 60_000
const TOOL = 'mcp__session-status-line__usage'
const DIR = '/Users/test/.config/session-status-line'
const FILE = `${DIR}/quota-readings.json`
const LOCK = `${DIR}/quota-readings.lock`
const OWN_PID = 4242
const OTHER_PID = 9999
const settle = () => new Promise(r => setTimeout(r, 30))

const bucket = (window: string, remaining: number) => ({ window, remaining_fraction: remaining, reset_time: '2026-12-20T15:00:00Z' })
const GROUPS = [{ name: 'Gemini Models', buckets: [bucket('5h', 0.79), bucket('weekly', 0.99)] }]
const agyItem = (at: number, remaining: number) => ({
  id: 'agy', at, groups: [{ name: 'Gemini Models', five: (1 - remaining) * 100, week: 1, fiveResetsAt: '2026-12-20T15:00:00Z', weekResetsAt: '2026-12-27T07:00:00Z' }],
})
const sharedBody = (at: number, remaining: number) => JSON.stringify({ version: 1, at, items: [agyItem(at, remaining)], errors: {} })
const claimBody = (at: number, pid: number | null) => JSON.stringify({ version: 1, at, pid, token: `other-${at}` })

type Opts = { files?: Record<string, string>; alive?: number[]; failMkdir?: boolean; failMv?: boolean }

const engine = (on: any, opts: Opts = {}) => {
  const files: Record<string, string> = { ...opts.files }
  const alive = new Set([OWN_PID, ...(opts.alive ?? [])])
  const runs: string[][] = []
  const clock = mock.clock(on, { now: NOW })
  const stores: Record<string, Map<string, unknown>> = { a: new Map(), b: new Map() }
  const configDirs: Record<string, string> = { a: '/Users/test/.claude-a', b: '/Users/test/.claude-b' }
  const chat = { id: 'a' }
  on('store.get', ($: any, e: any) => ({ value: stores[chat.id].get(e.key) }))
  on('store.set', ($: any, e: any) => { stores[chat.id].set(e.key, e.value); return { value: undefined } })
  on('session.measure', ($: any, e: any) => ({ changed: e.changed }))
  on('session.id', () => ({ value: 'sess-s' }))
  on('command.register', () => ({ value: undefined }) as any)
  on('env.get', ($: any, e: any) => ({
    value: ({ HOME: '/Users/test', PATH: '/opt/test/bin:/usr/bin', CLAUDE_CONFIG_DIR: configDirs[chat.id] } as any)[e.name],
  }))
  const known = ['/opt/test/bin/agy', '/usr/bin/open']
  on('fs.exists', ($: any, e: any) => ({ value: known.includes(e.path) || e.path in files || Object.keys(files).some(p => p.startsWith(`${e.path}/`)) }))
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
    const no = (stderr: string) => ({ value: { exitCode: 1, stdout: '', stderr } })
    if (e.argv.includes('/usage')) return ok(JSON.stringify({ command: { name: 'usage', data: { groups: GROUPS } } }))
    if (cmd === 'sh' && args[1]?.startsWith('cd ')) return ok(`${args[3]}\n`)
    if (cmd === 'sh' && args[1]?.includes('PPID')) return ok(`${OWN_PID}\n`)
    if (cmd === 'kill') return alive.has(Number(args[1])) ? ok() : no('No such process')
    if (cmd === 'mkdir') return opts.failMkdir ? no('Permission denied') : ok()
    if (cmd === 'ln') {
      if (args[1] in files) return no('File exists')
      files[args[1]] = files[args[0]]
      return ok()
    }
    if (cmd === 'rm') { for (const p of args.filter((a: string) => a !== '-f')) delete files[p]; return ok() }
    if (cmd === 'mv') {
      if (opts.failMv) return no('Permission denied')
      files[args[2]] = files[args[1]]
      delete files[args[1]]
      return ok()
    }
    return { value: { exitCode: 127, stdout: '', stderr: 'not found' } }
  })
  on('http.fetch', () => ({ value: { status: 404, ok: false, headers: {}, text: '' } }))
  const agyRuns = () => runs.filter(a => a.includes('/usage')).length
  return { files, runs, clock, chat, stores, agyRuns }
}

const ask = async ($: any, input: object = {}) => JSON.parse(String(((await $.tool.call({ tool: TOOL, ...input } as any)) as any).result))
const agyOf = (got: any) => got.helpers?.find((h: any) => h.name === 'agy G')
const debug = async ($: any) => String(((await $.command.run({ command: 'status-line', args: 'debug' } as any)) as any).text)
const leftovers = (files: Record<string, string>) => Object.keys(files).filter(p => p.endsWith('.tmp') || p === LOCK)

test('two chats in different accounts launch agy once per cadence', async ($, on) => {
  const m = engine(on)
  await ask($, { fresh: true })
  expect(m.agyRuns()).toBe(1)
  expect(JSON.parse(m.files[FILE])).toMatchObject({ version: 1, at: NOW, items: [{ id: 'agy' }] })
  m.chat.id = 'b' // another account: its own $.store, its own config dir
  const got = await ask($, { fresh: true })
  expect(m.agyRuns()).toBe(1)
  expect(agyOf(got)).toMatchObject({ windows: { '5h': { percent: 21 } }, readingAge: '0s' })
  await m.clock.advance(5 * MIN)
  await ask($, { fresh: true })
  expect(m.agyRuns()).toBe(2)
  m.chat.id = 'a'
  await ask($, { fresh: true })
  expect(m.agyRuns()).toBe(2)
  expect(leftovers(m.files)).toEqual([])
})

test('a held claim makes the second chat wait for the result instead of reading', async ($, on) => {
  const m = engine(on, { alive: [OTHER_PID], files: { [LOCK]: claimBody(NOW - 1000, OTHER_PID) } })
  const answer = ask($, { fresh: true })
  await settle()
  await m.clock.advance(2000)
  await settle()
  expect(m.agyRuns()).toBe(0)
  // The other chat finishes: its reading lands, then its claim goes.
  m.files[FILE] = sharedBody(NOW - 1000, 0.5)
  delete m.files[LOCK]
  await m.clock.advance(2000)
  const got = await answer
  expect(m.agyRuns()).toBe(0)
  expect(agyOf(got)).toMatchObject({ windows: { '5h': { percent: 50 } } })
})

test('a claim older than the readers\' longest timeout plus margin is taken over, though its process lives', async ($, on) => {
  const m = engine(on, { alive: [OTHER_PID], files: { [LOCK]: claimBody(NOW - 100_000, OTHER_PID) } })
  expect(agyOf(await ask($, { fresh: true }))).toBeDefined()
  expect(m.agyRuns()).toBe(1)
  expect(leftovers(m.files)).toEqual([])
})

test('a claim whose process is gone is taken over at once', async ($, on) => {
  const m = engine(on, { files: { [LOCK]: claimBody(NOW - 1000, 31337) } })
  expect(agyOf(await ask($, { fresh: true }))).toBeDefined()
  expect(m.agyRuns()).toBe(1)
  expect(leftovers(m.files)).toEqual([])
})

test('Claude extra usage stays per account while the other budgets are shared', async ($, on) => {
  const m = engine(on)
  const extra = (spent: number) => ({ at: NOW, item: { id: 'extra', at: NOW, spent, cap: 100, currency: 'USD' } })
  m.stores.a.set('extraReading', extra(5))
  m.stores.b.set('extraReading', extra(50))
  const a = await ask($, { fresh: true })
  m.chat.id = 'b'
  const b = await ask($, { fresh: true })
  const used = (got: any) => got.helpers.find((h: any) => h.name === 'Claude extra usage').used
  expect([used(a), used(b)]).toEqual([5, 50])
  expect(m.agyRuns()).toBe(1)
  expect(m.files[FILE]).not.toContain('extra')
})

test('force (quotas on, fresh) reads at once, once, through the claim', async ($, on) => {
  const m = engine(on, { files: { [FILE]: sharedBody(NOW - MIN, 0.9) } })
  await $.command.run({ command: 'status-line', args: 'quotas on' } as any)
  expect(m.agyRuns()).toBe(1) // the reading is a minute old, and force reads anyway
  expect(JSON.parse(m.files[FILE]).at).toBe(NOW)
  expect(leftovers(m.files)).toEqual([])
})

test('a forced read while another chat\'s claim is held joins that read', async ($, on) => {
  const m = engine(on, { alive: [OTHER_PID], files: { [FILE]: sharedBody(NOW - MIN, 0.9), [LOCK]: claimBody(NOW - 1000, OTHER_PID) } })
  const forced = $.command.run({ command: 'status-line', args: 'quotas on' } as any)
  await settle()
  expect(m.agyRuns()).toBe(0)
  m.files[FILE] = sharedBody(NOW - 1000, 0.4)
  delete m.files[LOCK]
  await m.clock.advance(2000)
  await forced
  expect(m.agyRuns()).toBe(0)
  expect(agyOf(await ask($))).toMatchObject({ windows: { '5h': { percent: 60 } } })
})

test('shared files that cannot be used are a recorded miss, and the chat still reads for itself', async ($, on) => {
  const noDir = engine(on, { failMkdir: true })
  const got = await ask($, { fresh: true })
  expect(noDir.agyRuns()).toBe(1)
  expect(agyOf(got)).toBeDefined()
  expect(await debug($)).toContain('shared readings mkdir exit 1: Permission denied; this chat reads on its own this cadence')
})

test('a reading that cannot be written is a miss, the chat keeps it, and the claim is released', async ($, on) => {
  const m = engine(on, { failMv: true })
  const got = await ask($, { fresh: true })
  expect(m.agyRuns()).toBe(1)
  expect(agyOf(got)).toBeDefined()
  expect(await debug($)).toContain(`cannot write ${FILE}`)
  expect(leftovers(m.files)).toEqual([])
})

test('a shared file that is not a readings file is a miss and the chat reads for itself', async ($, on) => {
  const m = engine(on, { files: { [FILE]: '{not json' } })
  expect(agyOf(await ask($, { fresh: true }))).toBeDefined()
  expect(m.agyRuns()).toBe(1)
  expect(await debug($)).toContain('shared readings')
})
