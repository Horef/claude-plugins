// Antigravity (agy) in the band: one segment per model group (Gemini, Claude and GPT, ...) with its own 5h and
// weekly windows and the reset of the one that limits first; windows of different groups are never paired.
// The test's hooks answer `agy -p /usage --output-format json`; the real agy is never run.
import { test, expect, mock } from 'claude-code/testing'

const NOW = Date.parse('2026-10-31T12:00:00Z')
const bucket = (window: string, remaining: number, reset: string) => ({ id: `b-${window}`, window, remaining_fraction: remaining, reset_time: reset })
const GEMINI = { name: 'Gemini Models', buckets: [bucket('5h', 0.79, '2026-10-31T15:00:00Z'), bucket('weekly', 0.99, '2026-11-07T07:00:00Z')] }
const CLAUDE = { name: 'Claude and GPT models', buckets: [bucket('5h', 0.3, '2026-10-31T13:30:00Z'), bucket('weekly', 0.5, '2026-11-05T12:00:00Z')] }
const ARGON = { name: 'Gemini 4 Argon', buckets: [bucket('weekly', 0.64, '2026-11-05T16:00:00Z')] }

const agyEngine = (on: any, groups: object[]) => {
  mock.clock(on, { now: NOW })
  mock.store(on)
  on('session.measure', ($: any, e: any) => ({ changed: e.changed }))
  on('env.get', ($: any, e: any) => ({ value: ({ HOME: '/Users/test', PATH: '/opt/test/bin:/usr/bin' } as any)[e.name] }))
  on('fs.exists', ($: any, e: any) => ({ value: ['/opt/test/bin/agy', '/usr/bin/open'].includes(e.path) }))
  on('process.run', ($: any, e: any) => ({
    value: e.argv.includes('/usage')
      ? { exitCode: 0, stderr: '', stdout: JSON.stringify({ command: { name: 'usage', data: { groups } } }) }
      : { exitCode: 127, stdout: '', stderr: 'not found' },
  }))
  on('http.fetch', () => ({ value: { status: 404, ok: false, headers: {}, text: '' } }))
}

const draw = async ($: any, bodyColumns = 400) => {
  await $.session.measure({ context: { tokens: 10_000, window: 200_000, percent: 5 }, rateLimits: [], changed: ['context'] } as any)
  await $.command.run({ command: 'status-line', args: 'quotas on' } as any)
  const ui = await $.ui.mount({
    plugin: 'session-status-line', surface: 'terminal', component: 'AbovePrompt',
    props: { hasSurvey: false, isWorking: false, maxRows: 10, bodyColumns, scroll: { offset: 0, bodyRows: 9 }, view: {} },
  })
  const texts = await ui.findAll({ type: 'Text' })
  await ui.unmount()
  return texts.map((t: any) => t.text).join('')
}

test('two groups: each shows its own 5h and 7d with the reset of its fuller window', async ($, on) => {
  agyEngine(on, [GEMINI, CLAUDE])
  const line = await draw($)
  console.log('agy groups:', line)
  expect(line).toContain('agy G 5h 21% 7d 1% ⟳3h00m')
  expect(line).toContain('agy C 5h 70% 7d 50% ⟳1h30m')
})

test('one group: only that one is shown', async ($, on) => {
  agyEngine(on, [CLAUDE])
  const line = await draw($)
  expect(line).toContain('agy C 5h 70% 7d 50% ⟳1h30m')
  expect(line).not.toContain('agy G')
})

test('more than two groups: every group has its own segment; an own-model group (Argon) keeps its line', async ($, on) => {
  agyEngine(on, [GEMINI, CLAUDE, { name: 'Mistral Large', buckets: [bucket('weekly', 0.8, '2026-11-02T12:00:00Z')] }, ARGON])
  const line = await draw($)
  console.log('agy many:', line)
  expect(line).toContain('agy G 5h 21% 7d 1% ⟳3h00m')
  expect(line).toContain('agy C 5h 70% 7d 50% ⟳1h30m')
  expect(line).toContain('agy Mistral 7d 20% ⟳2d00h')
  expect(line).toContain('Argon 36% ⟳5d4h')
})

test('a window past its reset counts as unused; a weekly-only group shows its weekly reset', async ($, on) => {
  agyEngine(on, [{ name: 'Claude and GPT models', buckets: [bucket('5h', 0.1, '2026-10-31T11:00:00Z'), bucket('weekly', 0.75, '2026-11-02T12:00:00Z')] }])
  const line = await draw($)
  expect(line).toContain('agy C 5h 0% 7d 25% ⟳2d00h')
})
