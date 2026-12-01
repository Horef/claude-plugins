// Headless runs (`claude -p`, the SDK) draw no band: nothing to keep fresh, so session.start starts no minute
// tick and no budget reads there. And the budget readers run side by side: one slow reader (agy waits up to
// 60 s) does not hold up the others. The test's hooks stand for the engine; no real command or request runs.
import { test, expect, mock } from 'claude-code/testing'

const START = Date.parse('2026-11-30T12:00:00Z')
const MIN = 60_000
const settle = () => new Promise(r => setTimeout(r, 30))

const engine = (on: any, opts: { run?: (argv: string[]) => any } = {}) => {
  const clock = mock.clock(on, { now: START })
  mock.store(on)
  const calls = { run: [] as string[][], fetch: [] as string[], model: 0 }
  on('session.measure', ($: any, e: any) => ({ changed: e.changed }))
  on('session.model', () => { calls.model++; return { value: 'claude-opus-5-5' } as any })
  on('session.start', ($: any, e: any) => ({ sessionId: 'sess-h', cwd: e.cwd ?? '/proj' }) as any)
  on('session.id', () => ({ value: 'sess-h' }))
  on('ui.toast', () => ({ value: undefined }))
  on('command.register', () => ({ value: undefined }) as any)
  const envs: Record<string, string> = { HOME: '/Users/test', PATH: '/opt/test/bin:/usr/bin' }
  on('env.get', ($: any, e: any) => ({ value: envs[e.name] }))
  // agy is installed; nothing else is.
  const files = new Set(['/opt/test/bin/agy', '/usr/bin/open'])
  on('fs.exists', ($: any, e: any) => ({ value: files.has(e.path) }))
  on('process.run', async ($: any, e: any) => {
    calls.run.push(e.argv)
    return { value: opts.run ? await opts.run(e.argv) : { exitCode: 127, stdout: '', stderr: 'not found' } }
  })
  on('http.fetch', ($: any, e: any) => { calls.fetch.push(e.url); return { value: { status: 404, ok: false, headers: {}, text: '' } } })
  return { clock, calls }
}

test('a headless session starts no minute tick and reads no budgets', async ($, on) => {
  const { clock, calls } = engine(on)
  await $.session.start({ cwd: '/proj', isInteractive: false } as any)
  await settle()
  const models = calls.model
  await clock.advance(5 * MIN)
  await settle()
  expect(calls.run).toEqual([])
  expect(calls.fetch).toEqual([])
  expect(calls.model).toBe(models) // the tick would have read the model each minute
})

test('an interactive session starts both', async ($, on) => {
  const { clock, calls } = engine(on)
  await $.session.start({ cwd: '/proj', isInteractive: true } as any)
  await settle()
  expect(calls.run.length).toBeGreaterThan(0) // the budget reads
  const models = calls.model
  await clock.advance(5 * MIN)
  await settle()
  expect(calls.model).toBeGreaterThan(models)
})

test('a slow reader does not hold up the others, and one that fails keeps the rest', async ($, on) => {
  let release: () => void = () => {}
  const held = new Promise<void>(r => { release = r })
  const { calls } = engine(on, {
    run: async argv => {
      if (argv[0] === 'gh') { await held; throw new Error('gh hung, then died') } // Copilot: slow, then fails
      if (argv[0] === '/usr/bin/env') { // agy, run by full path
        return { exitCode: 0, stderr: '', stdout: JSON.stringify({ command: { name: 'usage', data: { groups: [
          { name: 'Gemini Models', buckets: [{ id: 'g5', window: '5h', remaining_fraction: 0.5, reset_time: '2026-11-30T15:00:00Z' }] },
        ] } } }) }
      }
      return { exitCode: 127, stdout: '', stderr: 'not found' }
    },
  })
  await $.session.start({ cwd: '/proj', isInteractive: true } as any)
  await settle()
  // Copilot (gh) is read before agy; one after another, agy would not even have started yet.
  expect(calls.run.some(a => a[0] === 'gh')).toBe(true)
  expect(calls.run.some(a => a.includes('/usage'))).toBe(true)
  release()
  await settle()
  const dbg = await $.command.run({ command: 'status-line', args: 'debug' } as any)
  expect((dbg as any).text).toContain('agy ') // the agy reading is kept although Copilot's read threw
})
