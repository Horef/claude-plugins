// Auto mode's climb (0.49.0, O18): a kind whose runs on a rung come out weak too often to be chance runs one rung higher.
import { expect, test } from 'claude-code/testing'

import { DEFAULT_SETTINGS } from '../hooks/tiers'
import { autoRungs, baseRung, binomialTail, learnedRungs, mergeSettings, newStep, nextRung, raisedRungs, rungSource } from '../hooks/logic'
import type { HistoryEntry } from '../types'

const set = mergeSettings({})
const SONNET = { model: 'sonnet' as const, effort: 'medium' as const }
const runs = (n: number, weak: number, over: Partial<HistoryEntry> = {}): HistoryEntry[] =>
  Array.from({ length: n }, (_, i) => ({
    key: `r${i}-${over.kind ?? 'eval-run'}-${over.model ?? 'sonnet'}`,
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

const near = (a: number, b: number) => expect(Math.abs(a - b)).toBeLessThan(1e-9)

test('binomialTail is the exact chance of at least k weak runs of n at a weak rate p', () => {
  expect(binomialTail(0, 5, 0.1)).toBe(1)
  expect(binomialTail(6, 5, 0.1)).toBe(0)
  near(binomialTail(2, 2, 0.1), 0.01)
  near(binomialTail(1, 10, 0.1), 1 - 0.9 ** 10)
  // O18: eval-run weak 4 of 7 on standard.
  expect(Math.abs(binomialTail(4, 7, 0.1) - 0.002728)).toBeLessThan(1e-5)
  expect(binomialTail(1, 3, 0)).toBe(0)
})

test('a kind weak too often on the rung it ran on starts one rung higher; the evidence needed comes from the counts', () => {
  const up = nextRung(SONNET, set)!
  // The history that O18 reports: 4 of 7 weak on sonnet/medium.
  expect(raisedRungs(runs(7, 4), set, 95)['eval-run']).toEqual({ rung: up, n: 7, raised: { weak: 4 } })
  // Two weak runs of two are already unlikely by chance at 95% (1%), 1 of 10 or 2 of 10 never are.
  expect(raisedRungs(runs(2, 2), set, 95)['eval-run']?.rung).toEqual(up)
  expect(raisedRungs(runs(10, 1), set, 95)).toEqual({})
  expect(raisedRungs(runs(10, 2), set, 95)).toEqual({})
  expect(raisedRungs(runs(1, 1), set, 95)).toEqual({})
  // A higher confidence asks for more: 2 of 2 (1%) is not enough at 99.5%, 4 of 7 (0.27%) is.
  expect(raisedRungs(runs(2, 2), set, 99.5)).toEqual({})
  expect(raisedRungs(runs(7, 4), set, 99.5)['eval-run']).toBeDefined()
  // A kind that tolerates more weak runs (autoOkPercent 70: 30% allowed) needs more of them.
  expect(raisedRungs(runs(7, 4), mergeSettings({ autoOkPercent: 70 }), 95)).toEqual({})
})

test('cut-short runs and runs with no verdict say nothing; a rerun is weak', () => {
  const cut = runs(5, 0, { verdict: 'cut-short' })
  const none = runs(5, 0).map(({ verdict: _v, ...r }) => r as HistoryEntry)
  expect(raisedRungs([...cut, ...none, ...runs(2, 1)], set, 95)).toEqual({})
  const reruns = runs(2, 0).map(r => ({ ...r, rerun: true }))
  expect(raisedRungs(reruns, set, 95)['eval-run']?.raised).toEqual({ weak: 2 })
})

test('the top of the ladder has nothing above it; helper runs and other kinds are not mixed in', () => {
  expect(raisedRungs(runs(5, 5, { model: 'fable', effort: 'high' }), set, 95)).toEqual({})
  expect(raisedRungs(runs(5, 5, { where: 'helper', helper: 'kiro-standard' }), set, 95)).toEqual({})
  expect(raisedRungs([...runs(5, 5, { kind: 'other' }), ...runs(5, 0)], set, 95)['eval-run']).toBeUndefined()
  // Each rung is judged on its own runs: weak on sonnet/medium does not count against opus/high.
  expect(Object.keys(raisedRungs([...runs(5, 5), ...runs(5, 0, { model: 'opus', effort: 'high' })], set, 95))).toEqual(['eval-run'])
})

test('autoRungs: a good rung wins over a raise, and a raise lifts but never lowers', () => {
  const up = nextRung(SONNET, set)!
  const bad = runs(7, 4)
  expect(autoRungs(bad, set)['eval-run']?.rung).toEqual(up)
  // Another rung of the same kind did well in 5 runs: that is learned, as before.
  const good = runs(5, 0, { model: 'opus', effort: 'high', key: 'x' })
  const both = [...bad, ...good.map((g, i) => ({ ...g, key: `g${i}` }))]
  expect(autoRungs(both, set)['eval-run']).toEqual(learnedRungs(both, set)['eval-run'])
  expect(autoRungs(both, set)['eval-run']?.raised).toBeUndefined()
  // A step of the kind starts on the raised rung, says why, and a kind default or tier above it stays.
  const step = { ...newStep('s1', 'run the eval', 'standard', 'agent'), kind: 'eval-run' }
  const learned = autoRungs(bad, set)
  expect(baseRung(step, set, learned)).toMatchObject({ ...up, source: 'auto', n: 7, raised: { weak: 4 } })
  expect(rungSource(step, set, learned)).toBe('auto: raised, 4 of 7 runs weak on the rung below')
  const pinned = mergeSettings({ kinds: { 'eval-run': { model: 'opus', effort: 'high' } } })
  expect(baseRung(step, pinned, learned)).toMatchObject({ model: 'opus', effort: 'high', source: 'kind' })
  expect(baseRung({ ...step, tier: 'deep' }, set, learned)).toMatchObject({ model: 'opus', effort: 'high', source: 'tier' })
  // With auto mode off nothing is passed in, and the tier decides, as before.
  expect(baseRung(step, set, undefined)).toMatchObject({ ...SONNET, source: 'tier' })
})

test('autoConfidence is a setting: 95 by default, whole percents from 50 to 99, else the default', () => {
  expect(DEFAULT_SETTINGS.autoConfidence).toBe(95)
  expect(mergeSettings({ autoConfidence: 99 }).autoConfidence).toBe(99)
  for (const bad of [0, 49, 100, 99.5, 'x' as never]) expect(mergeSettings({ autoConfidence: bad }).autoConfidence).toBe(95)
  // The setting reaches the climb: 2 weak of 3 is a 2.8% chance, enough at 95 and not at 99.
  expect(Object.keys(autoRungs(runs(3, 2), mergeSettings({ autoConfidence: 99 })))).toEqual([])
  expect(Object.keys(autoRungs(runs(3, 2), set))).toEqual(['eval-run'])
})
