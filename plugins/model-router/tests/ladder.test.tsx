// Ladder bounds (0.50.0, owner request 2026-12-13): a lowest and a highest rung and rungs switched off, which every automatic
// move (reruns, auto mode's learned and raised rungs, its tries below, the advice) keeps to; the person's own picks win.
import { expect, test } from 'claude-code/testing'

import { DEFAULT_SETTINGS, LADDER } from '../hooks/tiers'
import {
  allowedLadder,
  atCeiling,
  autoRungs,
  baseRung,
  exploreRungs,
  isAllowedRung,
  ladderBoundsOf,
  ladderOf,
  ladderProblems,
  ladderText,
  learnedRungs,
  mergeSettings,
  newStep,
  nextRung,
  outsideBounds,
  prevRung,
  raisedRungs,
  runsOn,
  suggestions,
  toggleRungOff,
  withLadder,
} from '../hooks/logic'
import type { Effort, HistoryEntry, LadderBounds, Rung } from '../types'

const PLAN = 'mcp__model-router__plan'
const r = (label: string): Rung => {
  const [model, effort] = label.split('/')
  return { model: model!, effort: effort as Effort }
}
const labels = (xs: readonly Rung[]) => xs.map(x => `${x.model}/${x.effort}`)
const bounded = (ladder: LadderBounds) => mergeSettings({ ladder })
const runs = (n: number, weak: number, over: Partial<HistoryEntry> = {}): HistoryEntry[] =>
  Array.from({ length: n }, (_, i) => ({
    key: `r${i}-${over.kind ?? 'eval-run'}-${over.model ?? 'sonnet'}-${over.effort ?? 'medium'}`,
    tier: 'standard',
    where: 'agent',
    model: 'sonnet',
    effort: 'medium',
    kind: 'eval-run',
    cost: 0.1,
    setupHeavy: false,
    rerun: false,
    verdict: i < weak ? 'weak' : 'ok',
    at: `2026-12-${String(1 + (i % 9)).padStart(2, '0')}T10:00:00.000Z`,
    ...over,
  }))

test('defaults: no bounds stored, the allowed ladder is the whole ladder and every move is as before', () => {
  const set = mergeSettings({})
  expect('ladder' in DEFAULT_SETTINGS).toBe(false)
  expect('ladder' in set).toBe(false)
  expect(allowedLadder(set)).toEqual(ladderOf(set))
  expect(allowedLadder(set)).toEqual(LADDER)
  expect(nextRung(r('sonnet/high'), set)).toEqual(r('opus/high'))
  expect(prevRung(r('haiku/low'), set)).toBeUndefined()
  expect(atCeiling(r('fable/high'), set)).toBe(false)
  // An empty or invalid stored value is no bounds at all: nothing written back.
  for (const bad of [{}, { off: [] }, { floor: 'nope', off: ['x', 3] }, 'opus/high', null]) expect('ladder' in mergeSettings({ ladder: bad as never })).toBe(false)
})

test('the allowed ladder: within the lowest and highest rung, without the rungs switched off', () => {
  const set = bounded({ floor: 'sonnet/medium', ceiling: 'opus/xhigh', off: ['opus/high'] })
  expect(labels(allowedLadder(set))).toEqual(['sonnet/medium', 'sonnet/high', 'opus/xhigh'])
  expect(isAllowedRung(r('haiku/high'), set)).toBe(false)
  expect(isAllowedRung(r('fable/high'), set)).toBe(false)
  // A rung off the ladder but between the bounds (sonnet/xhigh) is allowed for auto mode's own history; its model needs a price.
  expect(isAllowedRung(r('sonnet/xhigh'), set)).toBe(true)
  expect(isAllowedRung(r('unknown/high'), set)).toBe(false)
  // Stored values are cleaned: duplicates and bad labels go, valid ones stay.
  expect(ladderBoundsOf({ floor: 'sonnet/medium', off: ['opus/xhigh', 'opus/xhigh', 'opus/huge', 7] })).toEqual({ floor: 'sonnet/medium', off: ['opus/xhigh'] })
})

test('climbing stops at the ceiling and says so; the top of the ladder is no ceiling', () => {
  const set = bounded({ ceiling: 'opus/high' })
  expect(nextRung(r('sonnet/high'), set)).toEqual(r('opus/high'))
  expect(nextRung(r('opus/high'), set)).toBeUndefined()
  expect(atCeiling(r('opus/high'), set)).toBe(true)
  // A step the person put above the ceiling has nothing allowed above it either.
  expect(nextRung(r('opus/xhigh'), set)).toBeUndefined()
  expect(atCeiling(r('fable/high'), mergeSettings({}))).toBe(false)
  expect(atCeiling(r('opus/high'), mergeSettings({}))).toBe(false)
})

test('a switched-off rung is skipped: sonnet/high climbs to opus/high, and with opus/xhigh off opus/high climbs to fable/high', () => {
  // opus/medium is not on the ladder: switching it off changes nothing.
  expect(nextRung(r('sonnet/high'), bounded({ off: ['opus/medium'] }))).toEqual(r('opus/high'))
  const set = bounded({ off: ['opus/xhigh'] })
  expect(nextRung(r('opus/high'), set)).toEqual(r('fable/high'))
  expect(prevRung(r('fable/high'), set)).toEqual(r('opus/high'))
  // Every rung above switched off: the climb stops there, as at a ceiling.
  const top = bounded({ off: ['opus/xhigh', 'fable/high'] })
  expect(nextRung(r('opus/high'), top)).toBeUndefined()
  expect(atCeiling(r('opus/high'), top)).toBe(true)
})

test('exploration never goes under the floor', () => {
  const set = { ...bounded({ floor: 'sonnet/medium' }), autoRoute: true, autoExplore: true }
  expect(prevRung(r('sonnet/medium'), set)).toBeUndefined()
  expect(prevRung(r('sonnet/high'), set)).toEqual(r('sonnet/medium'))
  const history = runs(10, 0)
  const learned = learnedRungs(history, set)
  expect(learned['eval-run']?.rung).toEqual(r('sonnet/medium'))
  expect(exploreRungs(history, set, learned)['eval-run']).toEqual(learned['eval-run'])
  // Without the floor the same history tries haiku/high now and then.
  const free = { ...mergeSettings({}), autoRoute: true, autoExplore: true }
  expect(exploreRungs(history, free, learnedRungs(history, free))['eval-run']?.rung).toEqual(r('haiku/high'))
})

test('auto mode learns only allowed rungs: a good rung below the floor or switched off is passed over', () => {
  const history = [...runs(6, 0, { model: 'haiku', effort: 'high' }), ...runs(6, 0)]
  expect(learnedRungs(history, mergeSettings({}))['eval-run']?.rung).toEqual(r('haiku/high'))
  expect(learnedRungs(history, bounded({ floor: 'sonnet/medium' }))['eval-run']?.rung).toEqual(r('sonnet/medium'))
  expect(learnedRungs(history, bounded({ off: ['haiku/high', 'sonnet/medium'] }))['eval-run']).toBeUndefined()
})

test('the raise respects the ceiling and skips switched-off rungs', () => {
  const weak = runs(7, 4)
  expect(raisedRungs(weak, mergeSettings({}), 95)['eval-run']?.rung).toEqual(r('sonnet/high'))
  expect(raisedRungs(weak, bounded({ ceiling: 'sonnet/medium' }), 95)).toEqual({})
  expect(raisedRungs(weak, bounded({ off: ['sonnet/high'] }), 95)['eval-run']?.rung).toEqual(r('opus/high'))
  expect(autoRungs(weak, bounded({ off: ['sonnet/high'], ceiling: 'sonnet/high' }))).toEqual({})
})

test('advice proposes only allowed rungs', () => {
  const history = runs(4, 4, { kind: undefined, model: 'sonnet', effort: 'medium' })
  expect(suggestions(history, mergeSettings({})).map(a => a.to)).toEqual([r('sonnet/high')])
  expect(suggestions(history, bounded({ off: ['sonnet/high'] })).map(a => a.to)).toEqual([r('opus/high')])
  expect(suggestions(history, bounded({ ceiling: 'sonnet/medium' }))).toEqual([])
  const over = runs(4, 0, { kind: undefined, verdict: 'overkill' })
  expect(suggestions(over, mergeSettings({})).map(a => a.to)).toEqual([r('haiku/high')])
  expect(suggestions(over, bounded({ floor: 'sonnet/medium' }))).toEqual([])
})

test('your own picks win over the bounds, and a tier default outside them is noted', () => {
  const set = mergeSettings({ ladder: { floor: 'sonnet/high', off: ['opus/xhigh'] }, kinds: { review: r('opus/xhigh') } })
  const step = newStep('s1', 'check it', 'standard', 'agent')
  expect(baseRung(step, set)).toMatchObject({ ...r('sonnet/medium'), source: 'tier' })
  expect(baseRung({ ...step, kind: 'review' }, set)).toMatchObject({ ...r('opus/xhigh'), source: 'kind' })
  expect(runsOn({ ...step, model: 'haiku', effort: 'low' }, set)).toEqual(r('haiku/low'))
  expect(outsideBounds(set.tiers.light, set)).toBe('below')
  expect(outsideBounds(set.tiers.standard, set)).toBe('below')
  expect(outsideBounds(set.tiers.deep, set)).toBeUndefined()
  expect(outsideBounds(r('opus/xhigh'), set)).toBe('off')
  expect(outsideBounds(r('fable/high'), bounded({ ceiling: 'opus/high' }))).toBe('above')
  // A climb from a pick below the floor goes to the floor.
  expect(nextRung(r('haiku/low'), set)).toEqual(r('sonnet/high'))
})

test('withLadder and toggleRungOff keep the key out once nothing is set; problems are said', () => {
  const set = mergeSettings({})
  const off = toggleRungOff(set, 'opus/xhigh')
  expect(off.ladder).toEqual({ off: ['opus/xhigh'] })
  expect('ladder' in toggleRungOff(off, 'opus/xhigh')).toBe(false)
  expect(withLadder(off, { ...off.ladder, ceiling: 'opus/high' }).ladder).toEqual({ ceiling: 'opus/high', off: ['opus/xhigh'] })
  expect('ladder' in withLadder(off, {})).toBe(false)
  expect(ladderProblems(set)).toEqual([])
  expect(ladderProblems(bounded({ floor: 'opus/high', ceiling: 'sonnet/high' }))).toEqual([
    'the lowest rung opus/high is above the highest sonnet/high, so no rung is allowed and nothing moves by itself',
  ])
  expect(ladderProblems(bounded({ ceiling: 'mystery/high' }))[0]).toContain('has no price')
  expect(ladderText(bounded({ ceiling: 'opus/high', off: ['sonnet/high'] }))).toContain('×sonnet/high')
  expect(ladderText(bounded({ ceiling: 'opus/high', off: ['sonnet/high'] }))).toContain('·opus/xhigh')
})

/** The engine around the router: store, command and pane, nothing else. */
const world = async ($: Parameters<Parameters<typeof test>[1]>[0], on: Parameters<Parameters<typeof test>[1]>[1]) => {
  const store = new Map<string, unknown>([['autoApprove', true], ['welcomeSeen', true]])
  on('command.register', () => ({ value: { command: 'router' } }))
  on('tool.register', () => ({ value: { tool: PLAN } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('store.get', (_, e) => ({ value: store.get((e as { key: string }).key) }))
  on('store.set', (_, e) => {
    store.set((e as { key: string }).key, (e as { value: unknown }).value)
    return { value: undefined }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.model', () => ({ value: 'claude-opus-5-5' }))
  on('session.messages', () => ({ value: [] }))
  on('ui.status', () => ({ value: undefined }))
  on('turn.start', (_, e) => ({ turnId: (e as { turnId: string }).turnId }))
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  const router = async (args: string) => String(((await $.command.run({ command: 'router', args } as never)) as { text: string }).text)

  return { store, router }
}

test('/router ladder shows the ladder and sets the lowest, highest and switched-off rungs', async ($, on) => {
  const { store, router } = await world($, on)
  expect(await router('ladder')).toContain('Lowest: none · highest: none · switched off: none')
  expect(await router('ladder off opus/xhigh')).toContain('×opus/xhigh')
  expect(await router('ladder ceiling opus/high')).toContain('highest: opus/high')
  expect((store.get('settings') as { ladder?: LadderBounds }).ladder).toEqual({ ceiling: 'opus/high', off: ['opus/xhigh'] })
  expect(await router('ladder floor nope/high')).toContain('Not a rung on the ladder: nope/high')
  expect(await router('ladder sideways')).toContain('Usage: /router ladder')
  await router('ladder on opus/xhigh')
  await router('ladder ceiling none')
  expect('ladder' in (store.get('settings') as object)).toBe(false)
})

test('Settings → Learning → Ladder: a row of rungs to press off and on, lowest and highest pickers, the one line of why', async ($, on) => {
  const { store } = await world($, on)
  const pane = await $.ui.mount({
    plugin: 'model-router',
    component: 'Pane',
    requestId: 'model-router',
    props: { title: 'Model router', isFocused: false, bodyColumns: 80, placement: 'dock', scroll: { offset: 0, bodyRows: 200 }, view: {} },
    surface: 'desktop',
  } as never)
  await pane.press({ key: 'settings' } as never)
  await pane.press({ key: 'group:learning' } as never)
  expect(await pane.find({ type: 'Text', text: /^Automatic moves \(reruns, auto mode\) stay inside these; your own picks win\.$/ } as never)).toBeTruthy()
  for (const x of LADDER) expect(await pane.find({ type: 'Button', key: `rung:${x.model}/${x.effort}` } as never)).toBeTruthy()
  await pane.press({ key: 'rung:opus/xhigh' } as never)
  expect((store.get('settings') as { ladder?: LadderBounds }).ladder).toEqual({ off: ['opus/xhigh'] })
  expect(((await pane.find({ type: 'Button', key: 'rung:opus/xhigh' } as never)) as { text: string }).text).toBe('opus/xhigh off')
  expect(await pane.find({ key: 'ladder-floor' } as never)).toBeTruthy()
  expect(await pane.find({ key: 'ladder-ceiling' } as never)).toBeTruthy()
  await pane.press({ key: 'rung:opus/xhigh' } as never)
  expect('ladder' in (store.get('settings') as object)).toBe(false)
  await pane.unmount()
})
