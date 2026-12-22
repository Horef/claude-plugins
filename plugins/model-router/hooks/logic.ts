// Pure helpers for model-router: prices, the escalation ladder, history statistics, text formatting.
import type { Effort, HelperChoice, LadderBounds, HelperConfig, HelperPick, HelperRuns, HelperState, HelperTotals, HelperUsage, HistoryEntry, Model, ModelNews, ModelNote, ModelsCache, ModelTag, ModelsReport, PlanNode, Proposal, Price, Rung, Settings, Step, StepDraft, StepKnown, StepLinks, Tier, Usage, Verdict, Where } from '../types'
import { TAGS, findNote, normId } from './notes'
import { asDeps, asGate, cleanLinks, stepMetaText } from './plans'
import { DEFAULT_SETTINGS, EFFORTS, FUSION, LADDER, LEARN, MODELS, NEW_MODEL_RUNGS, PRESETS, PRICES, SETUP_HEAVY, TIER_ORDER } from './tiers'

// Pure helpers: no engine, no state. The hooks module owns everything that touches `$`.

export const VERSION = '0.52.1'
export const PANE = 'model-router'
export const PLAN_TOOL = 'mcp__model-router__plan'
export const STEP_TAG = /^\s*\[([^\]]+)\]/
export const SKILL_TAG = 'skill:'

export const EMPTY_USAGE: Usage = { input: 0, cacheWrite: 0, cacheRead: 0, output: 0 }

export const STATUS_GLYPH: Record<Step['status'], string> = { planned: '○', running: '◐', done: '●' }

// --- Models, prices, the ladder ---------------------------------------------

/** Every model the router knows: the defaults, then those seen in usage or added in Settings. */
export const knownModels = (set?: Pick<Settings, 'models'>): Model[] => [...new Set([...MODELS, ...(set?.models ?? [])])]

// What a model id looks like; anything else ("<synthetic>", an empty string) is not a model.
const MODEL_ID = /^[a-z0-9][a-z0-9._:/-]{0,79}$/i

/** The family alias a model id belongs to ("claude-haiku-5-5" is haiku); an unknown family is kept under its id. */
export const modelOf = (id: string | undefined, set?: Pick<Settings, 'models'>): Model | undefined => {
  if (!id) return undefined
  const known = knownModels(set).find(m => id.includes(m))
  if (known) return known

  return MODEL_ID.test(id) ? id : undefined
}

/** A model's price: the one set in Settings, else the default table; undefined when it has none. */
export const priceOf = (model: Model, set?: Pick<Settings, 'prices'>): Price | undefined => set?.prices?.[model] ?? PRICES[model]

/** Dollars for some tokens on a model, or undefined when the model has no price. No model: Opus's price, as before. */
export const costOf = (u: Usage, model: Model | undefined, set?: Pick<Settings, 'prices'>): number | undefined => {
  const p = priceOf(model ?? 'opus', set)
  if (!p) return undefined

  return (u.input * p.input + u.cacheWrite * p.cacheWrite + u.cacheRead * p.cacheRead + u.output * p.output) / 1e6
}

/** "2 15" (input, output; cache write 1.25x and read 0.1x input) or "2 2.5 0.2 15", in dollars per million tokens. */
export const parsePrice = (v: string): Price | undefined => {
  const n = v
    .split(/[\s,/;]+/)
    .filter(Boolean)
    .map(x => Number(x.replace(/^\$/, '')))
  if (!n.every(x => Number.isFinite(x) && x >= 0)) return undefined
  if (n.length === 2) return { input: n[0]!, cacheWrite: n[0]! * 1.25, cacheRead: n[0]! * 0.1, output: n[1]! }
  if (n.length === 4) return { input: n[0]!, cacheWrite: n[1]!, cacheRead: n[2]!, output: n[3]! }

  return undefined
}

/** The known models that have a price, cheapest first (by output price, then input). */
export const modelOrder = (set?: Pick<Settings, 'models' | 'prices'>): Model[] =>
  knownModels(set)
    .filter(m => priceOf(m, set))
    .sort((a, b) => priceOf(a, set)!.output - priceOf(b, set)!.output || priceOf(a, set)!.input - priceOf(b, set)!.input)

type Ladder = Pick<Settings, 'models' | 'prices'> & { ladder?: LadderBounds }

// The default ladder's thinking levels per model, so with only the defaults known the ladder is LADDER.
const DEFAULT_RUNGS = LADDER.reduce<Record<string, Effort[]>>((by, r) => ({ ...by, [r.model]: [...(by[r.model] ?? []), r.effort] }), {})

/** The default rungs of the known priced models, by price: each default model keeps its rungs, a new model gets medium and high. */
const baseLadder = (set?: Pick<Settings, 'models' | 'prices'>): Rung[] =>
  modelOrder(set).flatMap(model => (DEFAULT_RUNGS[model] ?? NEW_MODEL_RUNGS).map(effort => ({ model, effort })))

/**
 * The escalation ladder from the known models, by price: the default rungs, plus the rungs the person added (`ladder.add`,
 * 0.51.0) for a known priced model, de-duplicated and in rank order (by model price, then thinking level), so opus/medium sits
 * between sonnet/high and opus/high. An added rung whose model has no price or is not known is not on the ladder (ladderProblems says so).
 */
export const ladderOf = (set?: Ladder): Rung[] => {
  const base = baseLadder(set)
  const added = addedLabels(set)
    .map(parseRung)
    .filter((r): r is Rung => !!r && rank(r, set) !== undefined)

  return added.length ? [...base, ...added].sort((a, b) => rank(a, set)! - rank(b, set)!) : base
}

/** The rungs the person added that are not default rungs, as labels (a model with no price keeps its added rungs here, off the ladder). */
export const addedLabels = (set?: Ladder): string[] => {
  const base = new Set(baseLadder(set).map(rungLabel))

  return (set?.ladder?.add ?? []).filter(l => !base.has(l))
}

/** Every model/effort of the known priced models that is not on the ladder yet, cheapest first: what the pane's add picker offers. */
export const addableRungs = (set?: Ladder): Rung[] => {
  const have = new Set(ladderOf(set).map(rungLabel))

  return modelOrder(set).flatMap(model => EFFORTS.map(effort => ({ model, effort }))).filter(r => !have.has(rungLabel(r)))
}

export const addUsage = (a: Usage, b: Usage): Usage => ({
  input: a.input + b.input,
  cacheWrite: a.cacheWrite + b.cacheWrite,
  cacheRead: a.cacheRead + b.cacheRead,
  output: a.output + b.output,
})

export const isSetupHeavy = (u: Usage) =>
  u.output < SETUP_HEAVY.maxOutput && u.input + u.cacheWrite + u.cacheRead > SETUP_HEAVY.minRead


/** Where a rung sits: by its model's price, then its thinking level; undefined for a model with no price. */
const rank = (r: Rung, set?: Ladder) => {
  const at = modelOrder(set).indexOf(r.model)

  return at < 0 ? undefined : at * 10 + EFFORTS.indexOf(r.effort)
}

/** A rung label as stored ("opus/xhigh"): a model name, a slash and one of the thinking levels; anything else is undefined. */
export const parseRung = (v: unknown): Rung | undefined => {
  if (typeof v !== 'string') return undefined
  const m = /^([A-Za-z0-9][\w.-]{0,79})\/([a-z]+)$/.exec(v.trim())

  return m && EFFORTS.includes(m[2] as Effort) ? { model: m[1]!, effort: m[2] as Effort } : undefined
}

/** Stored ladder bounds, cleaned: valid rung labels only, each switched-off and each added rung once; undefined when nothing is set. */
export const ladderBoundsOf = (v: unknown): LadderBounds | undefined => {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return undefined
  const b = v as Record<string, unknown>
  const label = (x: unknown) => {
    const r = parseRung(x)

    return r ? rungLabel(r) : undefined
  }
  const floor = label(b.floor)
  const ceiling = label(b.ceiling)
  const labelsOf = (v: unknown) => (Array.isArray(v) ? [...new Set(v.map(label).filter((x): x is string => !!x))] : [])
  const off = labelsOf(b.off)
  const add = labelsOf(b.add)
  const out: LadderBounds = { ...(floor ? { floor } : {}), ...(ceiling ? { ceiling } : {}), ...(off.length ? { off } : {}), ...(add.length ? { add } : {}) }

  return Object.keys(out).length ? out : undefined
}

/** Why the bounds cannot all apply, in the person's words: a bound whose model has no price, or a floor above the ceiling. */
export const ladderProblems = (set: Ladder): string[] => {
  const b = set.ladder
  if (!b) return []
  const out: string[] = []
  for (const [name, v] of [['lowest', b.floor], ['highest', b.ceiling]] as const) {
    const r = v ? parseRung(v) : undefined
    if (r && rank(r, set) === undefined) out.push(`the ${name} rung ${v} has no price, so it is not on the ladder and does not apply: give ${r.model} a price or pick another`)
  }
  for (const l of addedLabels(set)) {
    const r = parseRung(l)
    if (r && rank(r, set) === undefined) out.push(`the added rung ${l} is not on the ladder: ${r.model} is not a known model with a price, so it does not apply: give ${r.model} a price or remove the rung`)
  }
  const lo = b.floor ? parseRung(b.floor) : undefined
  const hi = b.ceiling ? parseRung(b.ceiling) : undefined
  if (lo && hi && rank(lo, set) !== undefined && rank(hi, set) !== undefined && rank(lo, set)! > rank(hi, set)!) {
    out.push(`the lowest rung ${b.floor} is above the highest ${b.ceiling}, so no rung is allowed and nothing moves by itself`)
  }
  if (b.ceiling || b.floor || b.off?.length) {
    if (allowedLadder(set).length === 0 && !out.some(x => x.includes('no rung is allowed'))) out.push('every rung of the ladder is switched off or outside the bounds, so nothing moves by itself')
  }

  return out
}

/**
 * Whether automatic moves may use a rung: it has a price, is not switched off and lies within the floor and ceiling (by rank, so
 * a rung off the ladder between them counts too). With no bounds set every priced rung is allowed, as before 0.50.0. A bound
 * whose model has no price cannot be placed and does not apply (ladderProblems says so in the pane and in /router ladder).
 */
export const isAllowedRung = (r: Rung, set?: Ladder) => {
  const at = rank(r, set)
  if (at === undefined) return false
  const b = set?.ladder
  if (!b) return true
  if (b.off?.includes(rungLabel(r))) return false
  const bound = (v: string | undefined) => {
    const x = v ? parseRung(v) : undefined

    return x ? rank(x, set) : undefined
  }
  const lo = bound(b.floor)
  const hi = bound(b.ceiling)

  return (lo === undefined || at >= lo) && (hi === undefined || at <= hi)
}

/** The ladder automatic moves use (reruns, auto mode's rungs, its tries below, advice): `ladderOf` within the person's bounds. */
export const allowedLadder = (set?: Ladder): Rung[] => ladderOf(set).filter(r => isAllowedRung(r, set))

/** The ladder without the person's bounds (what is above or below a rung on the whole ladder); the rungs they added are part of it. */
const unbounded = (set?: Ladder): Ladder | undefined =>
  set ? { models: set.models, prices: set.prices, ...(set.ladder?.add ? { ladder: { add: set.ladder.add } } : {}) } : undefined

/** The rung above where a step runs now on the allowed ladder, or undefined at the top, at the ceiling (or on a model with no price). */
export const nextRung = (r: Rung, set?: Ladder) => {
  const at = rank(r, set)

  return at === undefined ? undefined : allowedLadder(set).find(x => rank(x, set)! > at)
}

/** The rung below on the allowed ladder, for a tier or kind that runs above what it needs; undefined at the floor. */
export const prevRung = (r: Rung, set?: Ladder) => {
  const at = rank(r, set)

  return at === undefined ? undefined : [...allowedLadder(set)].reverse().find(x => rank(x, set)! < at)
}

/** A rung with nothing allowed above it although the whole ladder goes higher: the person's ceiling (or switched-off rungs) stop the climb there. */
export const atCeiling = (r: Rung, set?: Ladder) => !nextRung(r, set) && !!nextRung(r, unbounded(set))

/** A person's tier default outside the bounds (their pick wins; the pane notes it): 'below' the floor, 'above' the ceiling, 'off'. */
export const outsideBounds = (r: Rung, set: Ladder): 'below' | 'above' | 'off' | undefined => {
  const b = set.ladder
  const at = rank(r, set)
  if (!b || at === undefined) return undefined
  if (b.off?.includes(rungLabel(r))) return 'off'
  const lo = b.floor ? parseRung(b.floor) : undefined
  const hi = b.ceiling ? parseRung(b.ceiling) : undefined
  if (lo && rank(lo, set) !== undefined && at < rank(lo, set)!) return 'below'
  if (hi && rank(hi, set) !== undefined && at > rank(hi, set)!) return 'above'

  return undefined
}

export const rungLabel = (r: Rung) => `${r.model}/${r.effort}`

/** The settings with new ladder bounds (cleaned by ladderBoundsOf), the `ladder` key left out when none is set. */
export const withLadder = (s: Settings, b: LadderBounds): Settings => {
  const { ladder: _old, ...rest } = s
  void _old
  const ladder = ladderBoundsOf(b)

  return ladder ? { ...rest, ladder } : rest
}

/** A rung switched off if on, back on if off (pane: press a rung; /router ladder off|on). */
export const toggleRungOff = (s: Settings, label: string): Settings => {
  const off = s.ladder?.off ?? []

  return withLadder(s, { ...s.ladder, off: off.includes(label) ? off.filter(x => x !== label) : [...off, label] })
}

/** A rung added to the ladder (pane: the add picker; /router ladder add); one already on the ladder is left as it is. */
export const addRung = (s: Settings, label: string): Settings =>
  ladderOf(s).some(r => rungLabel(r) === label) ? s : withLadder(s, { ...s.ladder, add: [...(s.ladder?.add ?? []), label] })

/** An added rung taken off again (it leaves `add`, and `off` too since nothing is left to switch off); a default rung stays: it only switches off. */
export const removeRung = (s: Settings, label: string): Settings =>
  withLadder(s, { ...s.ladder, add: (s.ladder?.add ?? []).filter(x => x !== label), off: (s.ladder?.off ?? []).filter(x => x !== label) })

/** The ladder in one line for /router ladder: each rung, marked when switched off (×) or outside the lowest and highest (·), with the bounds and the rungs added. */
export const ladderText = (set: Settings) => {
  const b = set.ladder
  const rungs = ladderOf(set).map(r => {
    const l = rungLabel(r)

    return b?.off?.includes(l) ? `×${l}` : isAllowedRung(r, set) ? l : `·${l}`
  })

  return [
    `Ladder: ${rungs.join('  ')}`,
    `Lowest: ${b?.floor ?? 'none'} · highest: ${b?.ceiling ?? 'none'} · switched off: ${b?.off?.join(', ') || 'none'} · added: ${addedLabels(set).join(', ') || 'none'}`,
    'Automatic moves (reruns, auto mode) stay inside these; your own picks win. (× switched off, · outside lowest/highest)',
    ...ladderProblems(set).map(p => `Note: ${p}.`),
  ].join('\n')
}

/** Per kind, the rung auto mode runs it on, and from how many runs that was learned. */
export type Learned = Record<string, { rung: Rung; n: number; explore?: Rung; raised?: { weak: number } }>

/** Where a step's rung comes from before the user's own picks: auto mode's learned rung, the kind's default, or the tier. */
export const baseRung = (s: Step, set: Settings, learned?: Learned): Rung & { source: 'tier' | 'kind' | 'auto'; n?: number; explore?: Rung; raised?: { weak: number } } => {
  const auto = s.kind ? learned?.[s.kind] : undefined
  const own = s.kind ? set.kinds?.[s.kind] : undefined
  const fallback: Rung & { source: 'tier' | 'kind' } = own
    ? { model: own.model, effort: own.effort, source: 'kind' }
    : { model: set.tiers[s.tier].model, effort: set.tiers[s.tier].effort, source: 'tier' }
  // A raise only lifts: a kind default or tier already at or above the raised rung stays (a person's pick or a deep step is not lowered).
  const at = auto?.raised ? rank(fallback, set) : undefined
  const floor = auto?.raised ? rank(auto.rung, set) : undefined
  if (auto && !(auto.raised && at !== undefined && floor !== undefined && at >= floor)) {
    return { ...auto.rung, source: 'auto', n: auto.n, ...(auto.explore ? { explore: auto.explore } : {}), ...(auto.raised ? { raised: auto.raised } : {}) }
  }

  return fallback
}

/** The rung a step runs on: the user's picks on the step win, then auto mode, the kind's default, the tier. */
export const runsOn = (s: Step, set: Settings, learned?: Learned): Rung => {
  const base = baseRung(s, set, learned)

  return { model: s.model ?? base.model, effort: s.effort ?? base.effort }
}

/** A kind label as stored: lower case letters, digits and hyphens, short (it ends up in a shell command, see genomeNote). */
export const normKind = (v: unknown) => {
  if (typeof v !== 'string') return undefined
  const k = v
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, '-')
    .replace(/^[-.]+|-+$/g, '')
    .slice(0, 40)

  return k || undefined
}

// --- Plan ---------------------------------------------------------------------

export const newStep = (id: string, title: string, tier: Tier, where: Step['where']): Step => ({
  id,
  title,
  tier,
  where,
  status: 'planned',
  usage: EMPTY_USAGE,
  cost: 0,
  mainCost: 0,
  reruns: 0,
})

export const isTier = (v: unknown): v is Tier => TIER_ORDER.includes(v as Tier)

// --- Default helper orders: built from helpers.py's config, else the hard-coded strings ---------
//
// The one piece of state in this file: the orders and labels the config gives, kept here so the many pure callers that take
// only `set` need no new argument. The hooks module sets it whenever helpers.py's config is (re)read.

type HelperEnv = {
  /** Per tier, the templates tried by default: providers by `order`, with an installed CLI, not this account. */
  on: Partial<Record<Tier, string[]>>
  /** Per tier, every template the config offers (for putting one back). */
  all: Partial<Record<Tier, string[]>>
  self: ReadonlySet<string>
  units: Record<string, string>
  labels: Record<string, string>
  /** The config lists providers and none has its CLI installed. */
  noCli: boolean
}

let helperEnv: HelperEnv | undefined

/** How helpers run in this chat: through Herdr (hc in a Herdr terminal), directly (helpers.py run, no Herdr), or not at all. */
export type HelperMode = 'herdr' | 'direct' | 'none'

// The mode the config was set with: helpers are live only while it is not 'none'.
let modeNow: HelperMode = 'none'

/** The order a provider has when the config states none (helpers.py's own defaults). */
const ORDER_OF: Record<string, number> = { kiro: 10, copilot: 20, codex: 30, agy: 40 }
const orderOf = (name: string, p: HelperConfig['providers'][string]) => p.order ?? ORDER_OF[name] ?? (p.kind === 'claude' ? 50 : 100)

/** A provider's name as shown: its config label, "Claude <label>" for another Claude account, else the name capitalised. */
export const providerLabel = (provider: string) => helperEnv?.labels[provider] ?? cap(provider)

/** Whether a provider is the session's own account (it cannot be its own helper). */
export const isSelfProvider = (provider: string) => helperEnv?.self.has(provider) ?? false

/** What the router knows of the config's providers; undefined (no helpers.py, no hc, or a config that failed) means there are no helpers at all. */
export const setHelperConfig = (cfg: HelperConfig | undefined, mode: HelperMode = 'herdr') => {
  modeNow = cfg ? mode : 'none'
  if (!cfg) {
    helperEnv = undefined

    return
  }
  const names = Object.keys(cfg.providers).sort((a, b) => orderOf(a, cfg.providers[a]!) - orderOf(b, cfg.providers[b]!) || a.localeCompare(b))
  const on: HelperEnv['on'] = {}
  const all: HelperEnv['all'] = {}
  for (const t of TIER_ORDER) {
    const has = names.filter(n => cfg.providers[n]!.tiers?.[t])
    all[t] = has.map(n => `${n}-${t}`)
    on[t] = has.filter(n => cfg.providers[n]!.cli_found !== false && !cfg.providers[n]!.self).map(n => `${n}-${t}`)
  }
  const entries = Object.entries(cfg.providers)
  const labelOf = (p: HelperConfig['providers'][string]) => (p.kind === 'claude' && p.label && !/claude/i.test(p.label) ? `Claude ${p.label}` : p.label)
  helperEnv = {
    on,
    all,
    self: new Set(entries.filter(([, p]) => p.self).map(([n]) => n)),
    units: Object.fromEntries(entries.flatMap(([n, p]) => (p.unit ? [[n, p.unit]] : []))),
    labels: Object.fromEntries(entries.flatMap(([n, p]) => (labelOf(p) ? [[n, labelOf(p)!]] : []))),
    noCli: entries.length > 0 && entries.every(([, p]) => p.cli_found === false),
  }
}

/** True when helpers.py's config is known and none of its providers has an installed CLI. */
export const noHelperCli = () => helperEnv?.noCli ?? false

/** Whether any helper can run on this machine: helpers.py's config is known (so herdr-delegate and hc are there) and a provider's CLI is installed. */
export const helpersAvailable = () => !!helperEnv && !helperEnv.noCli

/** Whether helpers are switched on and can run; the plan tool, the rules and the pane offer helper steps only then. */
export const helpersLive = (set: Settings) => set.helpers.enabled && helpersAvailable() && modeNow !== 'none'

/** The mode helpers run in now ('none' while no config is set). */
export const helperMode = (): HelperMode => (helperEnv ? modeNow : 'none')

/** Whether a provider of the config can run a helper without Herdr: a headless command (`direct`) and its CLI installed, not this account. */
export const directAvailable = (cfg: HelperConfig | undefined) =>
  !!cfg && Object.values(cfg.providers).some(p => p.direct === true && p.cli_found !== false && !p.self)

/**
 * The mode helpers run in: Herdr when hc runs and this chat is in a Herdr terminal; else direct when the setting allows it and a
 * provider can run headless; else none. The setting 'herdr' never falls back to direct; 'direct' never uses Herdr.
 */
export const helperModeOf = (run: Settings['helpers']['run'], f: { hc: boolean; terminal: boolean; direct: boolean }): HelperMode => {
  const herdr = f.hc && f.terminal
  if (run === 'herdr') return herdr ? 'herdr' : 'none'
  if (run === 'direct') return f.direct ? 'direct' : 'none'

  return herdr ? 'herdr' : f.direct ? 'direct' : 'none'
}

/** One health check of the helpers, in the order they depend on each other. */
export type Check = { id: string; state: 'ok' | 'fail' | 'skip'; text: string; fix?: string; /** Skipped because an earlier check failed. */ blocked?: true; /** Not done yet, and nothing to do: it happens by itself. */ pending?: true }

/** What the health checks read: the settings, what was read of helpers.py, and whether the chat has the helper rules. */
export type HealthInput = {
  set: Settings
  st: Pick<HelperState, 'status' | 'message' | 'marketplace' | 'config' | 'hc' | 'terminal'>
  /** The chat holds the rules, and what they say of helpers is current. */
  rules: boolean
}

/**
 * The helper health checks, in order: switched on, helpers.py found, Python runs it, a helper CLI installed, hc found, a Herdr
 * terminal, direct mode, rules delivered. A check after a failed prerequisite is skipped; each failure has a one-line fix.
 */
export const healthChecks = ({ set, st, rules }: HealthInput): Check[] => {
  const out: Check[] = []
  let blocked = false
  const add = (id: string, ok: boolean, okText: string, failText: string, fix: string) => {
    if (blocked) {
      out.push({ id, state: 'skip', text: okText, blocked: true })
      return false
    }
    out.push(ok ? { id, state: 'ok', text: okText } : { id, state: 'fail', text: failText, fix })

    return ok
  }
  const skip = (id: string, text: string) => out.push({ id, state: 'skip', text })
  if (!add('enabled', set.helpers.enabled, 'Helpers switched on', 'Helpers are switched off', 'Settings → Other subscriptions: choose Long steps or All steps.')) blocked = true
  const read = st.status !== 'unknown'
  if (!add('script', !read || st.status !== 'missing', "herdr-delegate's helpers.py found", "herdr-delegate's helpers.py not found", `Install the herdr-delegate plugin: /plugin install herdr-delegate@${st.marketplace ?? 'horef-claude-plugins'}, then Look again.`)) blocked = true
  const cfg = st.config
  if (!add('python', !read || st.status !== 'error', 'Python runs helpers.py (config read)', `helpers.py did not answer: ${st.message ?? 'no config'}`, 'Check that python3 runs, and update herdr-delegate (0.6.0 or later).')) blocked = true
  const providers = Object.values(cfg?.providers ?? {})
  const cli = !cfg || providers.length === 0 || providers.some(p => p.cli_found !== false && !p.self)
  if (!add('cli', cli, 'A helper CLI is installed', 'No helper CLI is installed', 'Install at least one: Kiro, Copilot, Codex, Antigravity, or another Claude account.')) blocked = true
  const run = set.helpers.run
  const direct = directAvailable(cfg)
  const hc = st.hc === true
  const terminal = st.terminal === true
  const mode = helperModeOf(run, { hc, terminal, direct })
  // In auto mode a missing Herdr is no failure while direct mode runs helpers instead; with neither, the fixes name both ways.
  const instead = run === 'auto' && mode === 'direct'
  const orDirect = run === 'auto' ? ', or update herdr-delegate to 0.15+ for direct mode.' : ', or use direct mode.'
  if (run === 'direct') {
    skip('hc', "Herdr's hc: not used in direct mode")
    skip('terminal', 'Herdr terminal: not used in direct mode')
  } else if (!hc && instead) {
    skip('hc', "Herdr's hc not found: direct mode runs helpers instead")
    skip('terminal', 'Not inside a Herdr terminal: direct mode runs helpers instead')
  } else if (add('hc', hc, "Herdr's hc found", "Herdr's hc not found on your PATH", `Install Herdr and put hc on your PATH${orDirect}`)) {
    if (!terminal && instead) skip('terminal', 'Not inside a Herdr terminal: direct mode runs helpers instead')
    else add('terminal', terminal, 'This chat is inside a Herdr terminal', 'This chat is not inside a Herdr terminal', `Start Claude from a Herdr terminal${orDirect}`)
  } else if (blocked) out.push({ id: 'terminal', state: 'skip', text: 'This chat is inside a Herdr terminal', blocked: true })
  else skip('terminal', 'Herdr terminal: needs hc')
  if (run === 'herdr') skip('direct', 'Direct mode: off (Settings → Other subscriptions → Run helpers)')
  else if (mode === 'herdr') skip('direct', 'Direct mode: not needed inside Herdr')
  else add('direct', direct, 'Direct mode available', 'Direct mode not available', 'Update herdr-delegate to 0.15 or later and install a helper CLI it can run headless, or start Claude from a Herdr terminal.')
  if (mode === 'none') skip('rules', 'Helper rules: none while helpers cannot run')
  else if (blocked || rules) add('rules', rules, 'Helper rules delivered to this chat', '', '')
  else out.push({ id: 'rules', state: 'skip', text: 'Helper rules go to the chat with your next message', pending: true })

  return out
}

/** The default order of a tier's helper templates: only what is installed, so none when no config is known. */
export const defaultHelperList = (tier: Tier): string[] => helperEnv?.on[tier] ?? []

/**
 * Whether a tier's stored order is the shipped default (never changed by the user), so the config's default applies.
 * The hard-coded strings in DEFAULT_SETTINGS only serve as this "never changed" marker; they are never shown as helpers.
 */
const isDefaultOrder = (set: Settings, tier: Tier) => set.helpers.tiers[tier] === DEFAULT_SETTINGS.helpers.tiers[tier]

/** A tier's helper templates as in force: the stored order if the user set one, else the default; none while no helper can run. */
export const helperEffective = (set: Settings, tier: Tier): string[] =>
  !helpersAvailable() ? [] : isDefaultOrder(set, tier) ? defaultHelperList(tier) : parseList(set.helpers.tiers[tier])

/** Whether a tier's order differs from the default (for the pane's dot). */
export const orderIsCustom = (set: Settings, tier: Tier) => !isDefaultOrder(set, tier) && helperEffective(set, tier).join(',') !== defaultHelperList(tier).join(',')

/** A template with " (this account)" after it when its provider is the session's own account. */
export const templateLabel = (template: string, shortName = template) => `${shortName}${isSelfProvider(template.split('-')[0]!) ? ' (this account)' : ''}`

/** A tier's helper templates in the order they are tried, e.g. "kiro-deep → copilot-deep". */
export const helperOrder = (set: Settings, tier: Tier) => helperList(set, tier).map(t => templateLabel(t)).join(' → ')

/** A tier's helper templates in order, with Copilot Fusion added when its setting covers the tier. */
export const helperList = (set: Settings, tier: Tier): string[] => {
  const list = helperEffective(set, tier)
  if (!helpersAvailable()) return list
  const f = FUSION[tier]
  const on = set.helpers.fusion === 'both' || (set.helpers.fusion === 'deep' && tier === 'deep')
  if (!f || !on || list.includes(f.template)) return list
  const at = list.indexOf(f.before)
  // A default order without Copilot means its CLI is not installed: Fusion would have nothing to run on.
  if (at < 0) return isDefaultOrder(set, tier) ? list : [...list, f.template]

  return [...list.slice(0, at), f.template, ...list.slice(at)]
}

export const parseList = (v: string) =>
  v
    .split(',')
    .map(x => x.trim())
    .filter(Boolean)

/** A tier's helpers as in force, in order, without Copilot Fusion (its own setting adds that). */
export const helperItems = (set: Settings, tier: Tier) => helperEffective(set, tier)

/** The templates of a tier the config offers that are switched off now, offered back in the pane. */
export const helpersOff = (set: Settings, tier: Tier) => {
  const on = helperItems(set, tier)

  return helpersAvailable() ? (helperEnv?.all[tier] ?? []).filter(x => !on.includes(x)) : []
}

/** The stored string after moving the helper at `index` one place (-1 up, 1 down); unchanged at an end. */
export const moveHelper = (list: readonly string[], index: number, by: -1 | 1) => {
  const to = index + by
  if (index < 0 || index >= list.length || to < 0 || to >= list.length) return list.join(',')
  const next = [...list]
  ;[next[index], next[to]] = [next[to]!, next[index]!]

  return next.join(',')
}

/** One string for every tier's helper order. */
export const helperSignature = (set: Settings) => !helpersAvailable() ? '' : TIER_ORDER.map(t => `${t}: ${helperList(set, t).join(',')}`).join('; ')

/** Everything the helper rule depends on (live or not, mode, use, orders, script), to tell whether what the chat was told is still current. */
export const helperRuleSig = (set: Settings) =>
  !helpersLive(set) ? 'off' : [helperMode(), set.helpers.use, set.helpers.skill, set.helpers.script, helperSignature(set)].join('|')

/** A whole number within [lo, hi], else undefined (a stored value that is missing or unusable). */
const wholeIn = (v: unknown, lo: number, hi: number) => (typeof v === 'number' && Number.isInteger(v) && v >= lo && v <= hi ? v : undefined)

/** A path to helpers.py as stored or typed: it must end in helpers.py (the router runs it with python, so no other file is taken). */
export const asScriptPath = (v: unknown) => {
  const t = typeof v === 'string' ? v.trim() : ''

  return /^[^\n\r]*[\\/]helpers\.py$/.test(t) ? t : undefined
}

/** Per-kind helper choices as stored; anything that is not a provider, model and level of plain words is dropped. */
const helperChoices = (v: unknown): Record<string, HelperChoice> => {
  const word = (x: unknown): x is string => typeof x === 'string' && /^[A-Za-z0-9][\w.-]{0,79}$/.test(x)
  if (!v || typeof v !== 'object') return {}

  return Object.fromEntries(
    Object.entries(v as Record<string, Partial<HelperChoice>>).flatMap(([kind, c]) =>
      word(c?.provider) && word(c?.model) && word(c?.effort) ? [[kind, { provider: c.provider, model: c.model, effort: c.effort }]] : [],
    ),
  )
}

/** Stored per-kind strengths: a kind name of plain words, each tag one of the vocabulary once, in the vocabulary's order. Anything else is left out. */
const kindTagsOf = (v: unknown): Record<string, ModelTag[]> => {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return {}

  return Object.fromEntries(
    Object.entries(v)
      .filter(([k, tags]) => normKind(k) === k && Array.isArray(tags))
      .slice(0, 100)
      .map(([k, tags]) => [k, TAGS.filter(t => (tags as unknown[]).includes(t))]),
  )
}

/** `{ [key]: obj }` when obj has entries, else nothing: for optional settings maps kept out of the file while empty. */
const nonEmpty = <K extends string, V>(key: K, obj: Record<string, V>): Partial<Record<K, Record<string, V>>> =>
  Object.keys(obj).length ? ({ [key]: obj } as Record<K, Record<string, V>>) : {}

/** Settings as stored, which may be missing parts that older versions did not have, filled from the defaults. */
export const mergeSettings = (stored: (Partial<Settings> & { compact?: boolean }) | undefined): Settings => ({
  tiers: { ...DEFAULT_SETTINGS.tiers, ...(stored?.tiers ?? {}) },
  skills: { ...(stored?.skills ?? {}) },
  openPane: stored?.openPane ?? DEFAULT_SETTINGS.openPane,
  // 0.25 and earlier stored `compact` (Minimal view): its full view (false) opens every step, Minimal keeps them closed.
  expandAll: typeof stored?.expandAll === 'boolean' ? stored.expandAll : stored?.compact === false,
  openGroups: Array.isArray(stored?.openGroups) ? [...new Set(stored.openGroups.filter((x): x is string => typeof x === 'string'))] : [],
  helpers: {
    ...DEFAULT_SETTINGS.helpers,
    ...(stored?.helpers ?? {}),
    tiers: { ...DEFAULT_SETTINGS.helpers.tiers, ...(stored?.helpers?.tiers ?? {}) },
    script: asScriptPath(stored?.helpers?.script) ?? DEFAULT_SETTINGS.helpers.script,
    kinds: helperChoices(stored?.helpers?.kinds),
    run: stored?.helpers?.run === 'herdr' || stored?.helpers?.run === 'direct' ? stored.helpers.run : 'auto',
  },
  hereEffort: { ...DEFAULT_SETTINGS.hereEffort, ...(stored?.hereEffort ?? {}) },
  kinds: { ...(stored?.kinds && typeof stored.kinds === 'object' ? stored.kinds : {}) },
  kindTags: kindTagsOf(stored?.kindTags),
  autoRoute: stored?.autoRoute === true,
  autoMinRuns: wholeIn(stored?.autoMinRuns, 1, 1000) ?? DEFAULT_SETTINGS.autoMinRuns,
  autoOkPercent: wholeIn(stored?.autoOkPercent, 1, 100) ?? DEFAULT_SETTINGS.autoOkPercent,
  autoConfidence: wholeIn(stored?.autoConfidence, 50, 99) ?? DEFAULT_SETTINGS.autoConfidence,
  autoExplore: stored?.autoExplore === true,
  // Kept out while none is set, so settings without bounds read and write back as before 0.50.
  ...((b => (b ? { ladder: b } : {}))(ladderBoundsOf(stored?.ladder))),
  models: Array.isArray(stored?.models) ? stored.models.filter(m => typeof m === 'string' && !MODELS.includes(m)) : [],
  prices: { ...(stored?.prices && typeof stored.prices === 'object' ? stored.prices : {}) },
  log: stored?.log !== false,
  herdrView: stored?.herdrView !== false,
  updateCheck: stored?.updateCheck !== false,
  jobCheck: {
    command: typeof stored?.jobCheck?.command === 'string' ? stored.jobCheck.command : DEFAULT_SETTINGS.jobCheck!.command,
    intervalSec: wholeIn(stored?.jobCheck?.intervalSec, 0, 86_400) ?? DEFAULT_SETTINGS.jobCheck!.intervalSec,
    timeoutMs: wholeIn(stored?.jobCheck?.timeoutMs, 1000, 120_000) ?? DEFAULT_SETTINGS.jobCheck!.timeoutMs,
  },
  jobWake: stored?.jobWake !== false,
  // Kept out while empty, so settings written before 0.45 read back the same.
  ...nonEmpty('jobPending', Object.fromEntries(
    Object.entries(stored?.jobPending && typeof stored.jobPending === 'object' ? stored.jobPending : {}).flatMap(([k, v]) =>
      v && typeof v === 'object' && typeof v.command === 'string' && v.command.trim() ? [[k, { command: v.command.trim(), ...(typeof v.at === 'string' ? { at: v.at } : {}) }]] : [],
    ),
  )),
  ...nonEmpty('jobApprovedBy', Object.fromEntries(
    Object.entries(stored?.jobApprovedBy && typeof stored.jobApprovedBy === 'object' ? stored.jobApprovedBy : {}).filter(([, v]) => typeof v === 'string' && v.trim()),
  )),
  jobCheckByProject:
    stored?.jobCheckByProject && typeof stored.jobCheckByProject === 'object'
      ? Object.fromEntries(
          Object.entries(stored.jobCheckByProject).flatMap(([k, v]) => {
            if (!v || typeof v !== 'object') return []
            const patch: Partial<{ command: string; intervalSec: number; timeoutMs: number }> = {}
            if (typeof v.command === 'string') patch.command = v.command
            const intv = wholeIn(v.intervalSec, 0, 86_400)
            if (intv !== undefined) patch.intervalSec = intv
            const to = wholeIn(v.timeoutMs, 1000, 120_000)
            if (to !== undefined) patch.timeoutMs = to

            return Object.keys(patch).length ? [[k, patch]] : []
          }),
        )
      : {},
})

// --- The pane's plain words, presets and views ----------------------------------------

/** Where a step runs, in the person's words (the plan tool and the rules keep agent / here / helper). */
export const whereLabel = (w: Where, tight = false) => (w === 'here' ? 'this chat' : w === 'agent' ? 'Claude agent' : tight ? 'other sub' : 'other subscription')

/** The Spend preset the tiers match (model and effort of all three), or 'custom'. */
export const presetOf = (set: Settings) =>
  PRESETS.find(p => TIER_ORDER.every(t => set.tiers[t].model === p.tiers[t].model && set.tiers[t].effort === p.tiers[t].effort))?.id ?? 'custom'

/** The settings with a preset's models and efforts on the three tiers (scope notes kept); unchanged for an unknown id. */
export const applyPreset = (set: Settings, id: string): Settings => {
  const p = PRESETS.find(x => x.id === id)
  if (!p) return set

  return { ...set, tiers: Object.fromEntries(TIER_ORDER.map(t => [t, { ...set.tiers[t], ...p.tiers[t] }])) as Settings['tiers'] }
}

/** "light Haiku low · standard Sonnet medium · deep Opus high": the Models per level group's summary. */
export const tiersSummary = (set: Settings) => TIER_ORDER.map(t => `${t} ${cap(set.tiers[t].model)} ${set.tiers[t].effort}`).join(' · ')

/** Whether a step's details are open: its own toggle in this chat, else Expand all / Collapse all, else the stored default. */
export const stepOpen = (view: { all?: boolean; toggled: Record<string, boolean> }, set: Settings, id: string) => view.toggled[id] ?? view.all ?? set.expandAll

// --- What the agent knows of each step ----------------------------------------------

/** What a step stands at now, as the agent would be told it. */
export const knownOf = (s: Step, set: Settings, learned?: Learned): StepKnown => ({ where: s.where, tier: s.tier, ...runsOn(s, set, learned) })

const WHERE_LABEL: Record<Step['where'], string> = { agent: 'subagent', here: 'here', helper: 'helper' }

/** The fields of a step that differ from what the agent was last told. Model and effort count only for a subagent step. */
export const knownChanges = (was: StepKnown, now: StepKnown): string[] => {
  const out: string[] = []
  if (was.where !== now.where) out.push(`runs ${WHERE_LABEL[was.where]} → ${WHERE_LABEL[now.where]}`)
  if (was.tier !== now.tier) out.push(`tier ${was.tier} → ${now.tier}`)
  if (now.where === 'agent') {
    if (was.model !== now.model) out.push(`model ${was.model} → ${now.model}`)
    if (was.effort !== now.effort) out.push(`thinking ${was.effort} → ${now.effort}`)
  }

  return out
}

/** The note for one step whose settings the user changed since the agent was last told. */
export const stepChangeNote = (s: Step, was: StepKnown, now: StepKnown) => {
  const changes = knownChanges(was, now)
  if (changes.length === 0) return undefined
  const rung = now.where === 'agent' ? ` It now runs on ${rungLabel(now)}.` : ''

  return `The user changed step [${s.id}] "${s.title}" in the pane: ${changes.join('; ')}.${rung} Use the new values from now on.`
}

// A here step's tier cannot change this chat's model or thinking; it rates the step and is
// the default if the step is sent to a subagent. It matters here only when it asks for more
// than this chat's model, which is judged by price.

/** The tier's model when a here step is rated above this chat's model, else undefined. */
export const hereNeeds = (s: Step, set: Settings, mainModel: Model | undefined): Model | undefined => {
  if (s.where !== 'here' || !mainModel) return undefined
  const want = set.tiers[s.tier].model
  const order = modelOrder(set)
  const [a, b] = [order.indexOf(want), order.indexOf(mainModel)]
  return a >= 0 && b >= 0 && a > b ? want : undefined
}

/** How a subagent step's rung came about, when it is not simply its tier's: auto mode, or its kind's default. */
export const rungSource = (s: Step, set: Settings, learned?: Learned) => {
  // A try one rung below is pinned on the step once it starts; it is still auto mode's pick, not the user's.
  if (s.explored && s.model === s.explored.model && s.effort === s.explored.effort) {
    const was = s.kind ? learned?.[s.kind]?.rung : undefined
    return `auto: trying one rung below ${was ? rungLabel(was) : 'the learned rung'}`
  }
  if (s.model && s.effort) return undefined
  const base = baseRung(s, set, learned)
  if (base.source === 'auto' && base.raised) return `auto: raised, ${base.raised.weak} of ${base.n} runs weak on the rung below`
  if (base.source === 'auto') return base.explore ? `auto: trying one rung below ${rungLabel(base.explore)} (${base.n} runs here so far)` : `auto: learned, ${base.n} runs`
  if (base.source === 'kind') return `${s.kind} default`

  return undefined
}

const placeOf = (s: Step, set: Settings, mainModel?: Model, learned?: Learned) => {
  if (s.where === 'here') {
    const want = hereNeeds(s, set, mainModel)
    return want ? `here (rated for ${want}, this chat runs ${mainModel}: consider a subagent)` : 'here'
  }
  if (s.where === 'helper') {
    if (s.helper) return `helper (${helperName(s)})`
    const pick = s.helperPick

    return pick?.template ? `helper (launch ${pick.template}: ${pick.model} ${pick.effort}, ${pickSource(pick)}; else ${helperOrder(set, s.tier)})` : `helper (${helperOrder(set, s.tier)})`
  }
  const why = rungSource(s, set, learned)

  return `${rungLabel(runsOn(s, set, learned))}${why ? ` (${why})` : ''}`
}

/** The plan as the agent reads it: one line a step, parts indented under their group. */
export const planText = (list: readonly Step[], set: Settings, mainModel?: Model, learned?: Learned) =>
  list
    .map(s => {
      const indent = '  '.repeat(depthOf(list, s))
      const meta = stepMetaText(list, s)
      if (s.group) {
        const r = rollupOf(list, s)

        return `${indent}[${s.id}] ${s.title}: ${s.tier} (rates the group), ${r.done} of ${r.total} parts done, ${s.status}${meta}`
      }
      const parallel = s.count && s.count > 1 ? `, ×${s.count} in parallel` : ''
      const kind = s.kind ? `, kind ${s.kind}` : ''
      const status = s.count && s.count > 1 && s.status === 'running' && (s.runs ?? 0) > 0 ? `running (${s.runs} of ${s.count} finished)` : s.status
      const verdict = s.verdict ? ` (verdict ${s.verdict})` : ''

      return `${indent}[${s.id}] ${s.title}: ${s.tier}, ${placeOf(s, set, mainModel, learned)}${parallel}${kind}, ${status}${verdict}${meta}`
    })
    .join('\n')

// --- Parts: steps inside steps ------------------------------------------------------

/** The steps that are parts of step `id`, at any depth. */
export const descendantsOf = (list: readonly Step[], id: string): Step[] =>
  list.filter(s => s.parent === id).flatMap(c => [c, ...descendantsOf(list, c.id)])

/** How many levels below the top a step sits. */
export const depthOf = (list: readonly Step[], s: Step) => {
  let depth = 0
  for (let p = s.parent; p && depth < 20; depth += 1) p = list.find(x => x.id === p)?.parent

  return depth
}

/** The steps that do the work: all of them except groups. */
export const leavesOf = (list: readonly Step[]) => list.filter(s => !s.group)

/** A group's parts counted, and its cost and tokens as the sum of its parts. */
export const rollupOf = (list: readonly Step[], g: Step) => {
  const all = [g, ...descendantsOf(list, g.id)]
  const leaves = leavesOf(all)

  return {
    total: leaves.length,
    done: leaves.filter(x => x.status === 'done').length,
    cost: all.reduce((n, x) => n + x.cost, 0),
    mainCost: all.reduce((n, x) => n + x.mainCost, 0),
    usage: all.reduce((u, x) => addUsage(u, x.usage), EMPTY_USAGE),
    helper: helperTotalsOf(all),
  }
}

/** Every group's status from its parts: done when all are, planned when none has started, else running. */
export const settleGroups = (list: Step[]): Step[] => {
  const groups = list.filter(s => s.group).sort((a, b) => depthOf(list, b) - depthOf(list, a))
  const status = new Map(list.map(s => [s.id, s.status]))
  for (const g of groups) {
    const kids = list.filter(s => s.parent === g.id).map(s => status.get(s.id)!)
    if (kids.length === 0) continue
    status.set(g.id, kids.every(k => k === 'done') ? 'done' : kids.every(k => k === 'planned') ? 'planned' : 'running')
  }

  return list.map(s => (status.get(s.id) === s.status ? s : { ...s, status: status.get(s.id)! }))
}

/** The ids a plan call names, expanded: a group stands for every part under it. */
export const expandIds = (list: readonly Step[], ids: readonly string[]) =>
  new Set(ids.flatMap(id => (list.some(s => s.id === id) ? [id, ...descendantsOf(list, id).map(s => s.id)] : [])))

/** Ids as a short list: consecutive numbered ones (s1, s2, s3) as a range (s1-s3), at most `max` entries. */
export const idsText = (ids: readonly string[], max = 12) => {
  const num = ids.map(id => /^(.*?)(\d+)$/.exec(id))
  const parts: string[] = []
  let i = 0
  while (i < ids.length) {
    let j = i
    while (num[i] && num[j + 1] && num[j + 1]![1] === num[i]![1] && Number(num[j + 1]![2]) === Number(num[j]![2]) + 1) j += 1
    parts.push(j - i >= 2 ? `${ids[i]}-${ids[j]}` : ids.slice(i, j + 1).join(', '))
    i = j + 1
  }

  return parts.length > max ? `${parts.slice(0, max).join(', ')} and ${parts.length - max} more` : parts.join(', ')
}

/**
 * Whether a swap carries the unfinished plan into the new session (O19). A plugin's own swap to a new session (no id:
 * session-handoff moving the work on) and a branch (no id, the chat's rows come along) continue the work, so the plan
 * comes too. Claude Code's own /clear (origin `engine`, no rows) starts clean: someone who wants to go on hands off
 * instead (owner, 2026-12-18). /resume and a rewind name a session and keep that session's own plan.
 */
export const carriesPlan = (load: { id?: string; messages?: readonly unknown[] }, originPlugin: string): boolean =>
  load.id === undefined && (originPlugin !== 'engine' || (load.messages?.length ?? 0) > 0)

/** What a chat with no plan tells the lead (a new session, /clear or a hand-off starts with none). */
export const NO_PLAN = `This chat has no plan: a new session, /clear or a hand-off starts with none. Post the remaining steps with steps: [...], or open a saved plan (plan: {action: 'list'}).`

/**
 * The answer to done, start or update calls naming ids the plan lacks: each unknown id, what it asked for, and what to do.
 * `posted` holds ids the same call posts as steps (done and start are applied before steps, so they wait for the next call).
 * Undefined when every id is known.
 */
export const unknownIdsText = (list: readonly Step[], asked: readonly { id: string; verb: 'done' | 'start' | 'update' }[], posted: ReadonlySet<string> = new Set()) => {
  const known = new Set(list.map(s => s.id))
  const lost = asked.filter(a => !known.has(a.id))
  if (lost.length === 0) return undefined
  const verbsOf = (id: string) => [...new Set(lost.filter(a => a.id === id).map(a => a.verb))].join('/')
  const ids = [...new Set(lost.map(a => a.id))]
  const sentences = ids.map(id =>
    posted.has(id)
      ? `Step ${id} is posted in this same call: ${verbsOf(id)} is applied only to steps the plan already holds, so send it in the next call.`
      : list.length === 0
        ? `${verbsOf(id)} of ${id} was not applied.`
        : `No step ${id} in this chat's plan (it holds ${idsText(list.map(s => s.id))}): ${verbsOf(id)} was not applied.`,
  )
  const unposted = ids.some(id => !posted.has(id))
  if (!unposted) return sentences.join(' ')
  if (list.length === 0) return `${NO_PLAN} ${sentences.join(' ')}`

  return `${sentences.join(' ')} If the plan was lost, post the remaining steps with steps: [...], or open a saved plan (plan: {action: 'list'}).`
}

/** The plan tool's steps as a flat list in reading order, parts after their parent, with hierarchical ids. */
export const flattenPlan = (nodes: readonly PlanNode[]) => {
  const out: { id: string; title: string; tier: Tier; where: Where; parent?: string; group: boolean; count?: number; kind?: string; dependsOn?: string[]; gate?: boolean | string; links?: StepLinks }[] = []
  const dropped: string[] = []
  const seen = new Set<string>()
  const walk = (list: readonly PlanNode[], up?: { id: string; tier: Tier }) => {
    for (const n of list) {
      // A part's id extends its parent's: "a" under s3 is s3.a.
      const id = up && !n.id.startsWith(`${up.id}.`) ? `${up.id}.${n.id}` : n.id
      if (seen.has(id)) {
        dropped.push(id)
        continue
      }
      seen.add(id)
      const tier = isTier(n.tier) ? n.tier : (up?.tier ?? 'standard')
      const parts = Array.isArray(n.parts) ? n.parts : []
      const count = !parts.length && typeof n.count === 'number' && n.count >= 2 ? Math.floor(n.count) : undefined
      const kind = parts.length ? undefined : normKind(n.kind)
      const dependsOn = asDeps(n.dependsOn)
      const gate = asGate(n.gate)
      const links = cleanLinks(n.links)
      out.push({
        id,
        title: n.title,
        tier,
        where: n.where ?? 'agent',
        ...(up ? { parent: up.id } : {}),
        group: parts.length > 0,
        ...(count ? { count } : {}),
        ...(kind ? { kind } : {}),
        ...(dependsOn ? { dependsOn } : {}),
        ...(gate !== undefined ? { gate } : {}),
        ...(links ? { links } : {}),
      })
      if (parts.length) walk(parts, { id, tier })
    }
  }
  walk(nodes)

  return { steps: out, dropped }
}

// --- Helper steps: which helper, how long, what it used ---------------------------------

export const EMPTY_HELPER: HelperTotals = { steps: 0, ms: 0, usage: [] }

/** A step run by a helper: planned as one, or reported with a helper when started. */
export const isHelperRun = (s: Step) => s.where === 'helper' || !!s.helper

/** The helper a step runs on, as its card shows it: "copilot-standard · Claude Sonnet 5.5". */
export const helperName = (s: Step) =>
  s.helper ? `${s.helper}${s.helperModel ? ` · ${s.helperModel}` : ''}${s.helperEffort ? ` · ${s.helperEffort}` : ''}` : ''

/** A helper template name that is safe to build a file path from. */
export const isTemplateName = (v: string) => /^[a-z0-9][a-z0-9._-]{0,60}$/i.test(v)

/** A thinking level as the lead reported it from the helper's screen: a short word or two, else nothing. */
export const asHelperEffort = (v: unknown) => {
  const t = typeof v === 'string' ? v.trim().replace(/\s+/g, ' ') : ''

  return t && t.length <= 20 ? t : undefined
}

/**
 * The thinking level a helper template sets on its command line (front matter `command:`): Kiro's `--effort X`,
 * Copilot's `--reasoning-effort X`, Claude's `--effort X` (another account's helper), Codex's `-c model_reasoning_effort=X`; for agy, the level its model id ends with (`gemini-4-argon-high`). Nothing when it sets none.
 */
export const effortOfTemplate = (text: string) => {
  const front = /^---\r?\n([\s\S]*?)\r?\n---/.exec(text)?.[1] ?? ''
  const command = /^command:\s*(.+)$/m.exec(front)?.[1] ?? ''
  const flag = (
    /(?:^|\s)--(?:reasoning-)?effort(?:=|\s+)([a-z]+)\b/i.exec(command) ?? /(?:^|\s)(?:-c|--config)(?:=|\s+)['"]?model_reasoning_effort\s*=\s*['"]?([a-z]+)\b/i.exec(command)
  )?.[1]?.toLowerCase()
  if (flag) return EFFORTS.includes(flag as Effort) ? flag : undefined
  if (!/(?:^|\s)agy\s/.test(command)) return undefined
  const model = /--model(?:=|\s+)(\S+)/.exec(command)?.[1] ?? ''

  return /-(low|medium|high|xhigh|max)$/i.exec(model)?.[1]?.toLowerCase()
}

// --- Pane edits to a running plan, held back until sent --------------------------

/** A step as the pane shows it: the plan's values with its unsent edits laid over. */
export const applyDraft = (s: Step, d: StepDraft | undefined): Step =>
  !d
    ? s
    : {
        ...s,
        ...(d.where !== undefined ? { where: d.where } : {}),
        ...(d.tier !== undefined ? { tier: d.tier } : {}),
        ...('model' in d ? { model: d.model ?? undefined } : {}),
        ...('effort' in d ? { effort: d.effort ?? undefined } : {}),
        // A change of model, effort or place ends a try one rung below: the step runs where the owner put it.
        ...((d.where !== undefined && d.where !== s.where) || ('model' in d && (d.model ?? undefined) !== s.model) || ('effort' in d && (d.effort ?? undefined) !== s.effort)
          ? { explored: undefined }
          : {}),
      }

/** An edit with the fields that equal the plan's own values removed (an edit put back is no edit); undefined when nothing is left. */
export const trimDraft = (s: Step, d: StepDraft): StepDraft | undefined => {
  const out: StepDraft = {}
  if (d.where !== undefined && d.where !== s.where) out.where = d.where
  if (d.tier !== undefined && d.tier !== s.tier) out.tier = d.tier
  if ('model' in d && (d.model ?? undefined) !== s.model) out.model = d.model ?? null
  if ('effort' in d && (d.effort ?? undefined) !== s.effort) out.effort = d.effort ?? null

  return Object.keys(out).length > 0 ? out : undefined
}

/** How many values the draft changes. */
export const draftCount = (d: Record<string, StepDraft>) => Object.values(d).reduce((n, x) => n + Object.keys(x).length, 0)

/** A usage report from the plan tool, if it is one: provider, a number and a unit. */
export const asHelperUsage = (v: unknown): HelperUsage | undefined => {
  const u = v as { provider?: unknown; amount?: unknown; unit?: unknown } | null | undefined
  const amount = typeof u?.amount === 'string' ? Number(u.amount) : u?.amount
  if (typeof u?.provider !== 'string' || typeof u.unit !== 'string' || typeof amount !== 'number') return undefined
  const provider = u.provider.trim().toLowerCase()
  const unit = u.unit.trim()

  // 0 is not a report: a helper whose screen showed no usage must not read as "used nothing".
  return provider && unit && Number.isFinite(amount) && amount > 0 ? { provider, amount, unit } : undefined
}

export const addHelperUsage = (list: readonly HelperUsage[], u: HelperUsage): HelperUsage[] => {
  const at = list.findIndex(x => x.provider === u.provider && x.unit === u.unit)
  if (at < 0) return [...list, u]

  return list.map((x, i) => (i === at ? { ...x, amount: x.amount + u.amount } : x))
}

/** Per provider, the helper runs counted and how many of them reported usage, added up. */
export const addHelperRuns = (a: HelperTotals['runs'], b: HelperTotals['runs']): NonNullable<HelperTotals['runs']> => {
  const out: Record<string, HelperRuns> = { ...(a ?? {}) }
  for (const [provider, r] of Object.entries(b ?? {})) {
    out[provider] = { n: (out[provider]?.n ?? 0) + r.n, reported: (out[provider]?.reported ?? 0) + r.reported }
  }

  return out
}

export const addHelperTotals = (a: HelperTotals | undefined, b: HelperTotals): HelperTotals => {
  const runs = addHelperRuns(a?.runs, b.runs)

  return {
    steps: (a?.steps ?? 0) + b.steps,
    ms: (a?.ms ?? 0) + b.ms,
    usage: b.usage.reduce(addHelperUsage, a?.usage ?? []),
    ...(Object.keys(runs).length > 0 ? { runs } : {}),
  }
}

/** The totals without usage entries of 0 (an old report of "nothing" that was really "not reported"); the same object when there are none. */
export const withoutZeroUsage = <T extends { usage: HelperUsage[] }>(h: T): T =>
  h.usage.some(u => !(u.amount > 0)) ? { ...h, usage: h.usage.filter(u => u.amount > 0) } : h

/** The provider a helper run belongs to: the part of its template name before the first '-', else the router's pick, else what it reported. */
export const providerOfRun = (s: Step) => {
  const named = s.helper?.split('-')[0]?.trim().toLowerCase()

  return named || s.helperPick?.provider?.toLowerCase() || s.helperUsage?.provider || undefined
}

/** How long a step ran, from its start to when it was marked done (helper steps), in ms; 0 when unknown. */
export const runSpan = (s: Step) => {
  const ms = s.startedAt && s.endedAt ? Date.parse(s.endedAt) - Date.parse(s.startedAt) : 0

  return Number.isFinite(ms) && ms > 0 ? ms : 0
}

/** What the finished helper steps in a list moved off Claude. A group's own usage counts, its steps do not. */
export const helperTotalsOf = (list: readonly Step[]): HelperTotals => {
  const run = leavesOf(list).filter(s => isHelperRun(s) && s.status === 'done')
  // A run reported usage itself, or through a group above it (ids extend the parent's).
  const groups = list.filter(g => g.group && g.helperUsage).map(g => `${g.id}.`)
  const runs: Record<string, HelperRuns> = {}
  for (const s of run) {
    const provider = providerOfRun(s)
    if (!provider) continue
    const r = (runs[provider] ??= { n: 0, reported: 0 })
    r.n += 1
    if (s.helperUsage || groups.some(g => s.id.startsWith(g))) r.reported += 1
  }

  return {
    steps: run.length,
    ms: run.reduce((n, s) => n + runSpan(s), 0),
    usage: list.flatMap(s => (s.helperUsage ? [s.helperUsage] : [])).reduce(addHelperUsage, [] as HelperUsage[]),
    ...(Object.keys(runs).length > 0 ? { runs } : {}),
  }
}

/** What changed between two states of a plan: helper steps newly done, and usage newly reported. */
export const helperGain = (before: readonly Step[], after: readonly Step[]): HelperTotals => {
  let gain = EMPTY_HELPER
  for (const s of after) {
    const was = before.find(x => x.id === s.id)
    if (!s.group && isHelperRun(s) && s.status === 'done' && was?.status !== 'done') {
      gain = addHelperTotals(gain, { steps: 1, ms: runSpan(s), usage: [] })
    }
    if (s.helperUsage && !was?.helperUsage) gain = addHelperTotals(gain, { steps: 0, ms: 0, usage: [s.helperUsage] })
  }
  // The runs per provider that are newly counted, and those newly reported (also through a group's usage).
  const now = helperTotalsOf(after).runs ?? {}
  const then = helperTotalsOf(before).runs ?? {}
  const runs: Record<string, HelperRuns> = {}
  for (const [provider, r] of Object.entries(now)) {
    const n = r.n - (then[provider]?.n ?? 0)
    const reported = r.reported - (then[provider]?.reported ?? 0)
    if (n > 0 || reported > 0) runs[provider] = { n: Math.max(0, n), reported: Math.max(0, reported) }
  }

  return Object.keys(runs).length > 0 ? { ...gain, runs } : gain
}

export const fmtMin = (ms: number) => {
  const m = Math.round(ms / 60000)

  return m < 1 ? '<1 min' : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`
}

export const fmtAmount = (n: number) => `${Number(n.toFixed(2))}`

const cap = (v: string) => v.charAt(0).toUpperCase() + v.slice(1)

/** An amount with its unit: "30 AIC", but "1.5% of 7d" (a percent unit follows the number without a space). */
export const amountWithUnit = (amount: number, unit: string) => `${fmtAmount(amount)}${unit.startsWith('%') ? '' : ' '}${unit}`

/** "Copilot 30 AIC": one provider's usage in its own unit. */
export const usageLabel = (u: HelperUsage) => `${providerLabel(u.provider)} ${amountWithUnit(u.amount, u.unit)}`

/** The unit a provider reports in when the config names none, for saying that it did not: what its screen shows. */
const UNIT_OF: Record<string, string> = { kiro: 'credits', copilot: 'AIC' }
const unitOf = (provider: string) => helperEnv?.units[provider] ?? UNIT_OF[provider] ?? 'usage'

/**
 * The one-line account of what was moved off Claude, or undefined when nothing was. A provider whose runs did not all
 * report usage says so: "Kiro 2.1 credits (3 of 6 runs reported)", or "Kiro: credits not reported" when none did.
 */
export const helperLine = (h: HelperTotals | undefined) => {
  if (!h || (h.steps === 0 && h.usage.length === 0)) return undefined
  const used = h.usage.filter(u => u.amount > 0)
  const sorted = [...used].sort((a, b) => a.provider.localeCompare(b.provider) || a.unit.localeCompare(b.unit))
  const runs = h.runs ?? {}
  const partial = (provider: string) => {
    const r = runs[provider]

    return r && r.reported < r.n ? ` (${r.reported} of ${r.n} runs reported)` : ''
  }
  const parts = sorted.map(u => `${usageLabel(u)}${partial(u.provider)}`)
  const silent = Object.entries(runs)
    .filter(([provider, r]) => r.n > 0 && !used.some(u => u.provider === provider))
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([provider]) => `${providerLabel(provider)}: ${unitOf(provider)} not reported`)
  const head = `${h.steps} helper step${h.steps === 1 ? '' : 's'}${h.ms > 0 ? `, ${fmtMin(h.ms)}` : ''}`

  return `Moved off Claude: ${[head, ...parts, ...silent].join('; ')}`
}

/** A helper step's usage and time for its card: "30.04 AIC · 12 min", or when it started while it runs. */
export const helperFacts = (s: Step) => {
  const parts: string[] = []
  if (s.helperUsage && s.helperUsage.amount > 0) parts.push(amountWithUnit(s.helperUsage.amount, s.helperUsage.unit))
  if (runSpan(s) > 0) parts.push(fmtMin(runSpan(s)))
  else if (s.startedAt && s.status !== 'done') {
    parts.push(`started ${new Date(s.startedAt).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}`)
  }

  return parts.join(' · ')
}

// --- What the history says ------------------------------------------------------

/** A verdict from the plan tool, if it is one. */
export const asVerdict = (v: unknown): Verdict | undefined => {
  const x = typeof v === 'string' ? v.trim().toLowerCase() : ''

  if (x === 'cut-short' || x === 'cut short' || x === 'cutshort') return 'cut-short'

  return x === 'ok' || x === 'weak' || x === 'overkill' ? x : undefined
}

/** The runs that say something about the model: a run cut short (lost connection, quota, crash, stopped) is left out of every judgment. */
export const judgedRuns = (h: readonly HistoryEntry[]) => h.filter(x => x.verdict !== 'cut-short')

/** A step the router or a helper ran for the lead, which needs a verdict when it is done: not a group, not a here step. */
export const isDelegated = (s: Step) => !s.group && (s.where === 'agent' || isHelperRun(s))

const isAgentRun = (x: HistoryEntry) => (x.where ?? 'agent') === 'agent' && !!x.model && !!x.effort

/** The rung a run ran on: model/effort, or the helper template. */
export const entryRung = (x: HistoryEntry) => (x.where === 'helper' ? (x.helper ?? 'helper') : `${x.model}/${x.effort}`)

// Facts weigh at least as much as verdicts: a rerun makes a run weak whatever its verdict said.
const isWeak = (x: HistoryEntry) => x.rerun || x.verdict === 'weak'
// Auto mode counts overkill as passing: the rung was more than enough, which is no reason to leave it (the advice still weighs it).
const isGood = (x: HistoryEntry) => !x.rerun && (x.verdict === 'ok' || x.verdict === 'overkill')
const isOverkill = (x: HistoryEntry) => !x.rerun && x.verdict === 'overkill'

/**
 * The runs auto mode judges a rung by: a run with no verdict (and no rerun) says nothing either way, since the lead did not judge
 * it, so it is left out instead of counting against the rung (0.29.4: with a third of runs unjudged, no rung could reach 90%).
 */
export const voicedRuns = (h: readonly HistoryEntry[]) => judgedRuns(h).filter(x => x.rerun || !!x.verdict)

export type VerdictCounts = { ok: number; weak: number; overkill: number; none: number; cutShort: number }

const countVerdicts = (xs: readonly HistoryEntry[]): VerdictCounts => ({
  ok: xs.filter(x => x.verdict === 'ok').length,
  weak: xs.filter(x => x.verdict === 'weak').length,
  overkill: xs.filter(x => x.verdict === 'overkill').length,
  none: xs.filter(x => !x.verdict).length,
  cutShort: xs.filter(x => x.verdict === 'cut-short').length,
})

/** "2 ok, 1 weak, 1 no verdict, 2 cut short", leaving out what is zero. */
export const verdictLine = (c: VerdictCounts) =>
  [
    c.ok ? `${c.ok} ok` : '',
    c.weak ? `${c.weak} weak` : '',
    c.overkill ? `${c.overkill} overkill` : '',
    c.none ? `${c.none} no verdict` : '',
    c.cutShort ? `${c.cutShort} cut short` : '',
  ]
    .filter(Boolean)
    .join(', ')

export type RungStats = { label: string; n: number; reruns: number; avgCost: number; setupHeavy: number; isHelper: boolean; verdicts: VerdictCounts }

export const rungStats = (h: readonly HistoryEntry[]): RungStats[] => {
  const by = new Map<string, HistoryEntry[]>()
  for (const x of h) by.set(entryRung(x), [...(by.get(entryRung(x)) ?? []), x])
  return [...by.entries()].map(([label, xs]) => ({
    label,
    n: xs.length,
    reruns: xs.filter(x => x.rerun).length,
    avgCost: xs.reduce((n, x) => n + x.cost, 0) / xs.length,
    setupHeavy: xs.filter(x => x.setupHeavy).length,
    isHelper: xs.every(x => x.where === 'helper'),
    verdicts: countVerdicts(xs),
  }))
}

/** The kinds the history has seen, most used first. */
export const kindsOf = (h: readonly HistoryEntry[], cap = 30) => {
  const n = new Map<string, number>()
  for (const x of h) if (x.kind) n.set(x.kind, (n.get(x.kind) ?? 0) + 1)

  return [...n.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, cap)
    .map(([k]) => k)
}

export type KindStats = { kind: string; n: number; reruns: number; verdicts: VerdictCounts }

export const kindStats = (h: readonly HistoryEntry[]): KindStats[] =>
  kindsOf(h).map(kind => {
    const xs = h.filter(x => x.kind === kind)

    return { kind, n: xs.length, reruns: xs.filter(x => x.rerun).length, verdicts: countVerdicts(xs) }
  })

/** One piece of advice: a kind (or, for runs with no kind, a tier) to move one rung, with its evidence. */
export type Suggestion = { tier?: Tier; kind?: string; from: Rung; to: Rung; why: string; isRaise: boolean }

const sameRung = (x: HistoryEntry, r: Rung) => x.model === r.model && x.effort === r.effort

/** Up when at least half the runs were weak (a weak verdict or a rerun); down when at least half were overkill and none of the last few was weak. */
const judgeRuns = <R>(xs: readonly HistoryEntry[], label: string, up: R | undefined, down: R | undefined) => {
  if (xs.length < LEARN.minRuns) return undefined
  const weak = xs.filter(isWeak).length
  const over = xs.filter(isOverkill).length
  if (weak / xs.length >= LEARN.weakShare && up) return { to: up, isRaise: true, why: `${label}: ${weak} of ${xs.length} weak` }
  const recent = [...xs].sort((a, b) => a.at.localeCompare(b.at)).slice(-LEARN.recent)
  if (over / xs.length >= LEARN.overkillShare && !recent.some(isWeak) && down) {
    return { to: down, isRaise: false, why: `${label}: ${over} of ${xs.length} overkill` }
  }
  return undefined
}

const judge = (xs: readonly HistoryEntry[], from: Rung, label: string, set: Settings) => judgeRuns(xs, label, nextRung(from, set), prevRung(from, set))

/** What the history argues for: per kind on the rung it runs on now, and per tier for runs with no kind. Subagent runs only. */
export const suggestions = (h: readonly HistoryEntry[], set: Settings): Suggestion[] => {
  const runs = judgedRuns(h).filter(isAgentRun)
  const byTier = TIER_ORDER.flatMap(tier => {
    const now = set.tiers[tier]
    const j = judge(runs.filter(x => !x.kind && x.tier === tier && sameRung(x, now)), now, `${tier} steps on ${rungLabel(now)}`, set)
    return j ? [{ tier, from: { model: now.model, effort: now.effort }, ...j }] : []
  })
  const byKind = kindsOf(runs, Infinity).flatMap(kind => {
    const own = set.kinds?.[kind]
    const mine = runs.filter(x => x.kind === kind)
    // With a default of its own the kind is judged on that rung; else on each tier's rung, the busiest first.
    const groups = own
      ? [{ xs: mine.filter(x => sameRung(x, own)), from: own, label: `${kind} on ${rungLabel(own)}`, tier: undefined as Tier | undefined }]
      : TIER_ORDER.map(t => ({ xs: mine.filter(x => x.tier === t && sameRung(x, set.tiers[t])), from: set.tiers[t] as Rung, label: `${kind} on ${t}`, tier: t as Tier | undefined })).sort(
          (a, b) => b.xs.length - a.xs.length,
        )
    for (const g of groups) {
      const j = judge(g.xs, g.from, g.label, set)
      if (j) return [{ kind, ...(g.tier ? { tier: g.tier } : {}), from: { model: g.from.model, effort: g.from.effort }, ...j }]
    }
    return []
  })

  return [...byTier, ...byKind]
}

/** Auto mode: per kind, the cheapest allowed rung (allowedLadder's bounds) that did it well (ok or overkill in at least `autoOkPercent` of at least `autoMinRuns` runs there). */
export const learnedRungs = (h: readonly HistoryEntry[], set: Settings): Learned => {
  const out: Learned = {}
  const runs = voicedRuns(h).filter(isAgentRun)
  for (const kind of kindsOf(runs, Infinity)) {
    const by = new Map<string, HistoryEntry[]>()
    for (const x of runs.filter(r => r.kind === kind)) by.set(entryRung(x), [...(by.get(entryRung(x)) ?? []), x])
    const good = [...by.values()]
      .filter(xs => xs.length >= set.autoMinRuns && (xs.filter(isGood).length * 100) / xs.length >= set.autoOkPercent)
      .map(xs => ({ rung: { model: xs[0]!.model!, effort: xs[0]!.effort! }, n: xs.length }))
      .filter(g => isAllowedRung(g.rung, set))
      .sort((a, b) => rank(a.rung, set)! - rank(b.rung, set)!)
    if (good[0]) out[kind] = good[0]
  }

  return out
}

/** P(X >= k) for X ~ Binomial(n, p): the chance that a rung whose true weak rate is p shows k or more weak runs of n. */
export const binomialTail = (k: number, n: number, p: number) => {
  if (k <= 0) return 1
  if (k > n) return 0
  if (p <= 0) return 0
  if (p >= 1) return 1
  // Log-space sum of the pmf from k to n (n stays in the hundreds at most).
  const logChoose = (m: number) => {
    let c = 0
    for (let i = 1; i <= m; i++) c += Math.log(n - m + i) - Math.log(i)

    return c
  }
  let tail = 0
  for (let x = k; x <= n; x++) tail += Math.exp(logChoose(x) + x * Math.log(p) + (n - x) * Math.log(1 - p))

  return Math.min(1, tail)
}

/**
 * Auto mode's climb: per kind, the rung above the highest rung that is weak with confidence, so a kind whose history is bad on the
 * rung it runs on no longer keeps running there (`learnedRungs` only picks rungs that did well, so it never leaves a bad one).
 *
 * A rung counts as weak when its weak runs (a weak verdict or a rerun, among the voiced runs, never a cut-short one) are too many
 * to be chance if the rung really were as good as auto mode asks of a rung: the chance of at least that many weak runs when the
 * true weak rate is the share `autoOkPercent` allows (1 - autoOkPercent/100) is at most 1 - `confidence`. So the number of runs it
 * takes follows the data: 2 weak runs of 2, or 4 of 7 at the defaults, but 1 of 10 never.
 *
 * `confidence` is a required argument with no default: how sure the person wants to be before a kind moves up without being asked,
 * the only number here that is a choice (percent, Settings `autoConfidence`; its default 95 is the usual one-sided 5% error rate).
 * Raised entries carry `raised`; a kind that has a good rung is left to `learnedRungs`.
 */
export const raisedRungs = (h: readonly HistoryEntry[], set: Settings, confidence: number): Learned => {
  const out: Learned = {}
  const runs = voicedRuns(h).filter(isAgentRun)
  const alpha = 1 - confidence / 100
  const p0 = 1 - set.autoOkPercent / 100
  for (const kind of kindsOf(runs, Infinity)) {
    const by = new Map<string, HistoryEntry[]>()
    for (const x of runs.filter(r => r.kind === kind)) by.set(entryRung(x), [...(by.get(entryRung(x)) ?? []), x])
    const weakRungs = [...by.values()].flatMap(xs => {
      const rung = { model: xs[0]!.model!, effort: xs[0]!.effort! }
      const weak = xs.filter(isWeak).length
      const to = rank(rung, set) === undefined ? undefined : nextRung(rung, set)

      return to && weak > 0 && binomialTail(weak, xs.length, p0) <= alpha + 1e-12 ? [{ to, weak, n: xs.length }] : []
    })
    const top = weakRungs.sort((a, b) => rank(b.to, set)! - rank(a.to, set)!)[0]
    if (top) out[kind] = { rung: top.to, n: top.n, raised: { weak: top.weak } }
  }

  return out
}

/** What auto mode runs each kind on: the cheapest rung that did well, else (a kind weak where it runs) the rung above its weak ones. */
export const autoRungs = (h: readonly HistoryEntry[], set: Settings): Learned => ({ ...raisedRungs(h, set, set.autoConfidence), ...learnedRungs(h, set) })

/** Auto mode's exploration: after this many runs on a learned rung since the last try below it, the next run tries the rung below. */
export const EXPLORE = { every: 4 }

/**
 * Auto mode with `autoExplore`: per kind, the learned rung, or now and then the rung below it, so a cheaper rung can earn its place
 * (auto mode alone only picks among rungs with history, so a kind that always ran on Sonnet never learns that Haiku would do).
 * The rung below is tried while it has fewer than `autoMinRuns` voiced runs (and fewer than twice that in all, so unjudged tries
 * end) and none of them weak; once it has enough and does well, `learnedRungs` picks it as the cheapest good rung, and the tries
 * move one rung further down. `busy`: rungs a step of the kind is trying now, so parallel steps do not all try at once.
 * `n` is the rung below's voiced runs. Only for routing an Agent call and the pane's hint: comparisons use `learnedRungs` alone.
 */
export const exploreRungs = (h: readonly HistoryEntry[], set: Settings, learned: Learned, busy: readonly { kind: string; rung: Rung }[] = []): Learned => {
  const out: Learned = { ...learned }
  const all = judgedRuns(h).filter(isAgentRun)
  for (const [kind, got] of Object.entries(learned)) {
    const below = prevRung(got.rung, set)
    if (!below || busy.some(b => b.kind === kind && b.rung.model === below.model && b.rung.effort === below.effort)) continue
    const mine = all.filter(x => x.kind === kind)
    const low = mine.filter(x => sameRung(x, below))
    const lowVoiced = voicedRuns(low)
    if (lowVoiced.some(isWeak) || lowVoiced.length >= set.autoMinRuns || low.length >= 2 * set.autoMinRuns) continue
    const last = low.map(x => x.at).sort().at(-1) ?? ''
    if (mine.filter(x => sameRung(x, got.rung) && x.at > last).length < EXPLORE.every) continue
    out[kind] = { rung: { model: below.model, effort: below.effort }, n: lowVoiced.length, explore: got.rung }
  }

  return out
}

/** The tries one rung below that steps are on now (started or pinned, not finished): the others of their kind stay on the learned rung. */
export const exploreBusy = (list: readonly Step[]) => list.flatMap(s => (s.status !== 'done' && s.kind && s.explored ? [{ kind: s.kind, rung: s.explored }] : []))

/** The strange-loop observation the lead is asked to record when a kind's advice first reaches its threshold. */
export const genomeNote = (a: Suggestion, unit: string) => {
  const what = `model-router's history says ${a.why}; it suggests ${a.isRaise ? 'raising' : 'lowering'} ${a.kind} to ${rungLabel(a.to)}`

  return `Advice for kind "${a.kind}" reached its threshold (${a.why}). Record it once as a strange-loop observation: python3 "$(cat ~/.config/strange-loop/genome)/plugins/strange-loop/skills/strange-loop/scripts/loop.py" note ${unit} ${a.isRaise ? 'friction' : 'wish'} "routing: ${what}" --harness claude-code --context "model-router history"`
}

/** "≈$0.12", or with a part that has no price "≈$0.12 + ?", or "?" when none of it has one. */
export const fmtCost = (n: number, unpriced?: boolean) => (unpriced ? (n > 0 ? `≈${fmtUsd(n)} + ?` : '?') : `≈${fmtUsd(n)}`)

// --- The main chat's model ------------------------------------------------------

/** A hint to run this chat on a cheaper model when the plan has no deep step. */
export const modelHint = (list: readonly Step[], mainModel: Model | undefined) => {
  if (!mainModel || list.length === 0 || list.some(s => s.tier === 'deep')) return undefined
  if (mainModel !== 'opus' && mainModel !== 'fable') return undefined
  const ratio = PRICES.sonnet!.output / PRICES[mainModel]!.output

  return `No step in this plan is deep: Sonnet could run this chat for about ${Math.round(ratio * 100)}% of the cost. Switch it in the model menu if the conversation itself is routine.`
}

// --- Text -------------------------------------------------------------------

export const fmtTok = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(n >= 100_000 ? 0 : 1)}k` : `${n}`)

export const fmtUsd = (n: number) =>
  n === 0 ? '$0' : n < 0.01 ? `$${n.toFixed(4)}` : n < 10 ? `$${n.toFixed(2)}` : `$${n.toFixed(0)}`

// --- Helper models: the config helpers.py holds, its ladder, advice and picks -----------------

/** A model and a thinking level on a helper provider's CLI. */
export type HelperRung = { model: string; effort: string }

/** helpers.py's `config` output, if it is one: an object with providers. */
export const parseHelperConfig = (text: string): HelperConfig | undefined => {
  try {
    const v = JSON.parse(text) as HelperConfig | null

    return v && typeof v === 'object' && v.providers && typeof v.providers === 'object' ? v : undefined
  } catch {
    return undefined
  }
}

/** The cache of offered models (models.json): an object per provider, else nothing. */
export const parseModelsCache = (text: string): ModelsCache | undefined => {
  try {
    const v = JSON.parse(text) as ModelsCache | null

    return v && typeof v === 'object' && !Array.isArray(v) ? v : undefined
  } catch {
    return undefined
  }
}

/** The lines `helpers.py models` printed that need a look: models no longer offered, newer ones, a CLI that failed. */
export const modelWarnings = (out: string) =>
  out
    .split(/\r?\n/)
    .map(l => l.trim())
    .filter(l => /^(NOT OFFERED|NEWER)\b/.test(l) || /\bERROR:/.test(l))
    .map(l => l.replace(/\s{2,}/g, ' '))

/** The day models were last checked, from the cache (the latest of the providers'), or nothing. */
export const modelsChecked = (cache: ModelsCache | undefined) =>
  Object.values(cache ?? {})
    .map(e => e?.checked ?? e?.date)
    .filter((d): d is string => typeof d === 'string')
    .sort()
    .at(-1)

/** A provider's tiers that are a model and a level (not a router's fixed command), the router's tiers first. */
export const helperTierNames = (cfg: HelperConfig, provider: string): string[] => {
  const tiers = cfg.providers[provider]?.tiers ?? {}
  const own = Object.keys(tiers).filter(t => !tiers[t]?.command && tiers[t]?.model && tiers[t]?.effort)

  return [...TIER_ORDER.filter(t => own.includes(t)), ...own.filter(t => !TIER_ORDER.includes(t as Tier)).sort()]
}

/** The providers of the config, in the order the tiers' helper orders first name them, then the rest. */
export const helperProviders = (cfg: HelperConfig, set: Settings): string[] => {
  const named = TIER_ORDER.flatMap(t => providersOf(helperItems(set, t)))
  const all = Object.keys(cfg.providers)

  return [...new Set([...named.filter(p => all.includes(p)), ...all])]
}

/** The providers a list of helper templates names, in order ("kiro-deep,agy-deep" gives kiro, agy). */
export const providersOf = (templates: readonly string[]) => [...new Set(templates.map(t => t.split('-')[0]!).filter(Boolean))]

/** A tier's model and level, or nothing when it has none (a router's fixed command, a missing tier). */
export const helperTierRung = (cfg: HelperConfig | undefined, provider: string, tier: string): HelperRung | undefined => {
  const t = cfg?.providers[provider]?.tiers?.[tier]

  return t && !t.command && t.model && t.effort ? { model: t.model, effort: t.effort } : undefined
}

const escapeRe = (v: string) => v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** An id the CLI offers, without the level when the provider's ids carry it (agy: `gemini-4-argon-high`). */
export const baseModelId = (cfg: HelperConfig, provider: string, id: string) => {
  const prov = cfg.providers[provider]
  const efforts = prov?.efforts ?? []
  if (!prov || !(prov.model_id ?? '{model}').endsWith('-{effort}') || efforts.length === 0) return id

  return new RegExp(`^(.*)-(?:${efforts.map(escapeRe).join('|')})$`).exec(id)?.[1] ?? id
}

/** The models a provider's picker lists: those its CLI offered (as last checked), then those configured that it did not list. */
export const offeredModels = (cfg: HelperConfig, cache: ModelsCache | undefined, provider: string, extra: readonly string[] = []) => {
  const listed = (cache?.[provider]?.models ?? []).map(id => baseModelId(cfg, provider, id))
  const configured = helperTierNames(cfg, provider).map(t => helperTierRung(cfg, provider, t)!.model)

  return [...new Set([...listed, ...configured, ...extra])]
}

/** The thinking levels a provider's picker lists: its own, with the current one added if it is not among them. */
export const helperEfforts = (cfg: HelperConfig, provider: string, current?: string) => {
  const own = cfg.providers[provider]?.efforts ?? []

  return current && !own.includes(current) ? [...own, current] : own
}

/** The levels a model is offered at where the provider's ids carry the level (agy: `claude-sonnet-5-5-high`, while
 * `gpt-oss-120b` comes at medium only); elsewhere, or for a model the last check did not list, the provider's own. */
export const modelEfforts = (cfg: HelperConfig, cache: ModelsCache | undefined, provider: string, model: string) => {
  const prov = cfg.providers[provider]
  const own = prov?.efforts ?? []
  if (!prov || !(prov.model_id ?? '{model}').endsWith('-{effort}')) return own
  const ids = cache?.[provider]?.models ?? []
  const at = own.filter(e => ids.includes(`${model}-${e}`))

  return at.length > 0 ? at : own
}

/** The level a helper tier keeps when its model changes: the same where the new model has it, else the nearest
 * one it has (the higher on a tie), so `helpers.py set` never gets a model and level the CLI does not offer. */
export const fitEffort = (cfg: HelperConfig, cache: ModelsCache | undefined, provider: string, model: string, effort: string) => {
  const ok = modelEfforts(cfg, cache, provider, model)
  if (ok.length === 0 || ok.includes(effort)) return effort
  const order = cfg.providers[provider]?.efforts ?? ok
  const at = order.indexOf(effort)
  const gap = (e: string) => Math.abs(order.indexOf(e) - at)

  return [...ok].sort((a, b) => gap(a) - gap(b) || order.indexOf(b) - order.indexOf(a))[0]!
}

/** Whether a tier's model and level differ from the shipped defaults; a tier the defaults lack counts as different. */
/** A provider tier's shipped default: its own entry, else its kind's (another Claude account takes `kind_defaults.claude`). */
export const helperTierDefault = (cfg: HelperConfig | undefined, defaults: HelperConfig | undefined, provider: string, tier: string): HelperRung | undefined => {
  const own = helperTierRung(defaults, provider, tier)
  if (own) return own
  const kind = cfg?.providers[provider]?.kind
  const t = kind ? defaults?.kind_defaults?.[kind]?.tiers?.[tier] : undefined

  return t && !t.command && t.model && t.effort ? { model: t.model, effort: t.effort } : undefined
}

export const helperTierDiffers = (cfg: HelperConfig | undefined, defaults: HelperConfig | undefined, provider: string, tier: string) => {
  const now = helperTierRung(cfg, provider, tier)
  const was = helperTierDefault(cfg, defaults, provider, tier)
  // No default to compare with (no defaults file, or a tier the person added): nothing to mark.
  if (!defaults || !was) return { model: false, effort: false }

  return { model: now?.model !== was?.model, effort: now?.effort !== was?.effort }
}

const slugOf = (v: string) => v.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')

/** The name helpers.py gives a one-off template: `<provider>-<model slug>-<effort>`. */
export const customTemplate = (provider: string, model: string, effort: string) => `${provider}-${slugOf(model)}-${effort}`

/** The provider, tier, model and level a helper template stands for (`kiro-standard`, or a custom one), if it is one the config knows. */
export const templateRung = (cfg: HelperConfig | undefined, template: string): (HelperChoice & { tier?: string }) | undefined => {
  if (!cfg) return undefined
  for (const provider of Object.keys(cfg.providers)) {
    for (const tier of helperTierNames(cfg, provider)) {
      const r = helperTierRung(cfg, provider, tier)!
      if (`${provider}-${tier}` === template) return { provider, tier, ...r }
    }
  }
  for (const c of cfg.custom ?? []) if (customTemplate(c.provider, c.model, c.effort) === template) return { provider: c.provider, model: c.model, effort: c.effort }

  return undefined
}

/** A tier template that already stands for this provider, model and level (preferring `tier`'s own), so no one-off template is needed. */
export const templateOfRung = (cfg: HelperConfig, provider: string, r: HelperRung, tier?: string) => {
  const hits = helperTierNames(cfg, provider).filter(t => {
    const x = helperTierRung(cfg, provider, t)!

    return x.model === r.model && x.effort === r.effort
  })
  const at = tier && hits.includes(tier) ? tier : hits[0]

  return at ? `${provider}-${at}` : undefined
}

/**
 * The rungs a provider's helper can climb, weakest first: the models of its light, standard and deep tiers (ordered by Kiro's
 * credit multiplier when models.json has one for every one of them, else in tier order), each from the lowest level a tier gives
 * it up to `high`; the top model goes on to the provider's highest level. A model's levels never start below what the owner gave it.
 */
export const helperLadder = (cfg: HelperConfig, provider: string, cache?: ModelsCache): HelperRung[] => {
  const prov = cfg.providers[provider]
  if (!prov) return []
  const efforts = (prov.efforts ?? []).filter(e => e !== 'none' && e !== 'minimal')
  const models: string[] = []
  const floor = new Map<string, number>()
  for (const tier of TIER_ORDER) {
    const r = helperTierRung(cfg, provider, tier)
    if (!r) continue
    if (!models.includes(r.model)) models.push(r.model)
    floor.set(r.model, Math.min(floor.get(r.model) ?? Infinity, Math.max(0, efforts.indexOf(r.effort))))
  }
  const credits = cache?.[provider]?.credits
  const ordered = credits && models.every(m => typeof credits[m] === 'number') ? [...models].sort((a, b) => credits[a]! - credits[b]!) : models
  const high = efforts.indexOf('high')

  return ordered.flatMap((model, i) => {
    const from = floor.get(model)!
    const to = i === ordered.length - 1 || high < 0 ? efforts.length - 1 : Math.max(high, from)

    // A model offered at fewer levels (agy's gpt-oss-120b: medium only) keeps only those, so advice never names a pair helpers.py refuses.
    const offered = modelEfforts(cfg, cache, provider, model)

    return efforts.slice(from, to + 1).filter(effort => offered.includes(effort)).map(effort => ({ model, effort }))
  })
}

/** The rung `by` places from this one on a ladder (1 stronger, -1 weaker); nothing at an end or when it is not on the ladder. */
export const helperStep = (ladder: readonly HelperRung[], r: HelperRung, by: 1 | -1) => {
  const at = ladder.findIndex(x => x.model === r.model && x.effort === r.effort)

  return at < 0 ? undefined : ladder[at + by]
}

export const helperRungLabel = (r: HelperRung) => `${r.model}/${r.effort}`

/** How a pick came about, for the plan text and the card. */
export const pickSource = (p: HelperPick) => (p.source === 'auto' ? `auto: learned, ${p.n} runs` : 'its kind\'s choice')

const isHelperEntry = (x: HistoryEntry) => x.where === 'helper'

/** The provider, model and level a helper run ran on: as recorded, else what its template stands for now. */
export const helperRungOf = (x: HistoryEntry, cfg: HelperConfig | undefined): HelperChoice | undefined => {
  if (x.hrung) return x.hrung
  const t = x.helper ? templateRung(cfg, x.helper) : undefined

  return t ? { provider: t.provider, model: t.model, effort: t.effort } : undefined
}

const sameChoice = (a: HelperChoice | undefined, b: HelperChoice) => !!a && a.provider === b.provider && a.model === b.model && a.effort === b.effort

/** One piece of advice for a helper: a provider's tier (runs with no kind) or a kind, one rung up or down, with its evidence. */
export type HelperAdvice = { provider: string; tier?: string; kind?: string; from: HelperRung; to: HelperRung; why: string; isRaise: boolean }

/**
 * What the history argues for the helpers: per provider and tier on the model and level the tier has now, for runs with no kind;
 * per kind on the model and level it ran on (its own choice, or the busiest tier's). Weak at half of at least 3 runs: the next
 * stronger rung of that provider's ladder; overkill: the next weaker.
 */
export const helperSuggestions = (h: readonly HistoryEntry[], set: Settings, cfg: HelperConfig | undefined, cache?: ModelsCache): HelperAdvice[] => {
  if (!cfg) return []
  const runs = judgedRuns(h).filter(isHelperEntry)
  const out: HelperAdvice[] = []
  const judged = (xs: readonly HistoryEntry[], provider: string, from: HelperRung, label: string) => {
    const ladder = helperLadder(cfg, provider, cache)

    return judgeRuns(xs, label, helperStep(ladder, from, 1), helperStep(ladder, from, -1))
  }
  for (const provider of helperProviders(cfg, set).filter(p => !cfg.providers[p]?.self)) {
    for (const tier of helperTierNames(cfg, provider)) {
      const now = helperTierRung(cfg, provider, tier)!
      const xs = runs.filter(x => !x.kind && x.helper === `${provider}-${tier}` && sameChoice(helperRungOf(x, cfg), { provider, ...now }))
      const j = judged(xs, provider, now, `${provider}-${tier} on ${helperRungLabel(now)}`)
      if (j) out.push({ provider, tier, from: now, ...j })
    }
  }
  for (const kind of kindsOf(runs, Infinity)) {
    const mine = runs.filter(x => x.kind === kind)
    const own = set.helpers.kinds[kind]
    const groups = own
      ? [{ provider: own.provider, tier: undefined as string | undefined, from: { model: own.model, effort: own.effort }, xs: mine.filter(x => sameChoice(helperRungOf(x, cfg), own)) }]
      : helperProviders(cfg, set).filter(p => !cfg.providers[p]?.self)
          .flatMap(provider =>
            helperTierNames(cfg, provider).map(tier => {
              const now = helperTierRung(cfg, provider, tier)!

              return { provider, tier: tier as string | undefined, from: now, xs: mine.filter(x => x.helper === `${provider}-${tier}` && sameChoice(helperRungOf(x, cfg), { provider, ...now })) }
            }),
          )
          .sort((a, b) => b.xs.length - a.xs.length)
    for (const g of groups) {
      const j = judged(g.xs, g.provider, g.from, `${kind} on ${g.provider} ${g.tier ?? helperRungLabel(g.from)}`)
      if (j) {
        out.push({ provider: g.provider, ...(g.tier ? { tier: g.tier } : {}), kind, from: g.from, ...j })
        break
      }
    }
  }

  return out
}

/** Auto mode for helpers: per kind, the rungs that did it well (ok or overkill in at least `autoOkPercent` of at least `autoMinRuns` runs there), cheapest first within a provider. */
export type HelperLearned = Record<string, (HelperChoice & { n: number })[]>

export const learnedHelpers = (h: readonly HistoryEntry[], set: Settings, cfg: HelperConfig | undefined, cache?: ModelsCache): HelperLearned => {
  const out: HelperLearned = {}
  if (!cfg) return out
  const runs = voicedRuns(h).filter(isHelperEntry)
  for (const kind of kindsOf(runs, Infinity)) {
    const by = new Map<string, { choice: HelperChoice; xs: HistoryEntry[] }>()
    for (const x of runs.filter(r => r.kind === kind)) {
      const choice = helperRungOf(x, cfg)
      if (!choice) continue
      const key = `${choice.provider}|${choice.model}|${choice.effort}`
      by.set(key, { choice, xs: [...(by.get(key)?.xs ?? []), x] })
    }
    const good = [...by.values()]
      .filter(g => g.xs.length >= set.autoMinRuns && (g.xs.filter(isGood).length * 100) / g.xs.length >= set.autoOkPercent)
      .flatMap(g => {
        const at = helperLadder(cfg, g.choice.provider, cache).findIndex(r => r.model === g.choice.model && r.effort === g.choice.effort)

        return at < 0 ? [] : [{ ...g.choice, n: g.xs.length, at }]
      })
      .sort((a, b) => a.at - b.at)
      .map(({ at: _at, ...c }) => c)
    if (good.length) out[kind] = good
  }

  return out
}

/**
 * The model and level the router picks for a helper step that has not started: what auto mode learned for its kind, else its kind's
 * stored choice. Only a provider the step's tier lists (the owner's configured helpers) can be picked; the tier order still follows.
 */
export const helperPickFor = (s: Step, set: Settings, learned: HelperLearned | undefined, cfg: HelperConfig | undefined): Omit<HelperPick, 'template' | 'error'> | undefined => {
  if (s.group || s.where !== 'helper' || s.status !== 'planned' || s.helper || !s.kind || !cfg) return undefined
  const allowed = providersOf(helperList(set, s.tier)).filter(p => cfg.providers[p] && !cfg.providers[p]!.self)
  const auto = (learned?.[s.kind] ?? []).filter(c => allowed.includes(c.provider)).sort((a, b) => allowed.indexOf(a.provider) - allowed.indexOf(b.provider))[0]
  if (auto) return { provider: auto.provider, model: auto.model, effort: auto.effort, source: 'auto', n: auto.n }
  const own = set.helpers.kinds[s.kind]

  return own && allowed.includes(own.provider) ? { ...own, source: 'kind' } : undefined
}

/** Whether a stored pick says the same as a fresh one (the template and any error are about making it, not choosing it). */
export const samePick = (a: HelperPick | undefined, b: Omit<HelperPick, 'template' | 'error'> | undefined) =>
  !a ? !b : !!b && a.provider === b.provider && a.model === b.model && a.effort === b.effort && a.source === b.source && a.n === b.n

/** Orders two version strings ("0.6.0", "0.10.1") by their numbers; positive when `a` is newer. */
export const compareVersions = (a: string, b: string) => {
  const [x, y] = [a, b].map(v => v.split(/[.-]/).map(n => Number.parseInt(n, 10) || 0))
  for (let i = 0; i < Math.max(x!.length, y!.length); i += 1) {
    const d = (x![i] ?? 0) - (y![i] ?? 0)
    if (d !== 0) return d
  }

  return 0
}

// --- Diagnostics: the health line, empty states, the log and the report ---------------

/** The pane's first line: quiet when all is well, the first failing check when helpers are on and cannot run. */
export const healthLine = (set: Settings, checks: readonly Check[], status: HelperState['status'], providers: readonly string[] = []) => {
  if (!set.helpers.enabled) return { ok: true, text: 'Router on · helpers off' }
  const mode = helperMode()
  if (mode === 'herdr') return { ok: true, text: `✓ Router on · helpers: Herdr${providers.length ? ` (${providers.join(', ')})` : ''}` }
  if (mode === 'direct') {
    // The reason is what is missing, whatever state its check shows (in auto mode a missing Herdr is a skip, not a failure).
    const why = set.helpers.run === 'direct' ? 'set in Settings' : checks.some(c => c.id === 'hc' && c.state !== 'ok') ? "no Herdr's hc" : 'no Herdr terminal'

    return { ok: true, text: `✓ Router on · helpers: direct mode (${why})` }
  }
  if (status === 'unknown') return { ok: true, text: 'Router on · helpers: looking for them…' }
  const failing = checks.find(c => c.state === 'fail')

  return { ok: false, text: `✗ Helpers can't run: ${failing ? lowerFirst(failing.text) : 'unknown reason'}`, failing }
}

const lowerFirst = (v: string) => (/^[A-Z][a-z]/.test(v) ? v.charAt(0).toLowerCase() + v.slice(1) : v)

/** The providers the helper orders use, as labels, in order of first use ("Copilot, Claude uni, Agy"). */
export const liveProviders = (set: Settings) => providersOf(TIER_ORDER.flatMap(t => helperList(set, t))).map(providerLabel)

/** "· 2 ran as subagents: no Herdr terminal", or nothing without fallbacks. */
export const fallbackLine = (n: number | undefined, reason: string | undefined) =>
  n && n > 0 ? ` · ${n} ran as subagent${n === 1 ? '' : 's'}${reason ? `: ${reason}` : ''}` : ''

/** The fallbacks of a plan's steps: how many, and the latest reason (the last step that has one). */
export const planFallbacks = (list: readonly Step[]) => {
  const fell = list.filter(s => s.fallback)

  return { n: fell.length, reason: fell.at(-1)?.fallback }
}

/** A fallback reason as the lead gave it: a short line, else nothing. */
export const asReason = (v: unknown) => {
  const t = typeof v === 'string' ? v.trim().replace(/\s+/g, ' ') : ''

  return t ? t.slice(0, 80) : undefined
}

/** The history's one line when it has no advice to show: no runs yet, or how many runs and what advice needs. */
export const historyLine = (h: readonly HistoryEntry[]) =>
  h.length === 0
    ? `History: no runs yet; advice starts after ${LEARN.minRuns} runs of a kind.`
    : `History: ${h.length} run${h.length === 1 ? '' : 's'}; advice needs ${LEARN.minRuns} on one rung.`

/**
 * This Claude account's tag in the router's own file names under ~/.config/model-router: '' for the default account
 * (CLAUDE_CONFIG_DIR unset, or ~/.claude), else `<name>-<hash>`: the config dir's last part without its `.claude-`
 * (`.claude-uni` -> `uni`), and 8 hex characters of an FNV-1a hash of the dir as written, so two accounts whose dirs
 * end alike still get two files. Two accounts on one machine (one the other's helper) keep their settings apart.
 */
export function accountTagOf(configDir: string | undefined, home: string | undefined): string {
  const trim = (p: string) => p.trim().replace(/(.)[\\/]+$/, '$1')
  const dir = trim(configDir ?? '')
  if (!dir) return ''
  if (dir === '~/.claude' || (home && dir === trim(`${home}/.claude`))) return ''
  const last = dir.split(/[\\/]/).pop() ?? ''
  const name = last
    .replace(/^\.?claude[-_.]?/i, '')
    .replace(/^\.+/, '')
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 24)
  let h = 0x811c9dc5
  for (const ch of new TextEncoder().encode(dir)) h = Math.imul(h ^ ch, 0x01000193) >>> 0
  const hash = h.toString(16).padStart(8, '0')

  return name ? `${name}-${hash}` : hash
}

/**
 * The settings that stay one Claude account's own even while the accounts share the rest (0.45): the helper orders,
 * the per-kind helper choices and helpers.py's path. They name helpers, and each account's helpers are the others
 * (the university account's helper is the personal account, and the other way round).
 */
export type AccountSettings = { helpers: Pick<Settings['helpers'], 'tiers' | 'kinds' | 'script'> }

/** The settings file: the shared settings, the two switches, and each account's own part by its key (`default` or a tag). */
export type SettingsFile = {
  settings?: Partial<Settings>
  autoApprove?: boolean
  alwaysPlan?: boolean
  accounts?: Record<string, Partial<AccountSettings>>
  /** The account whose router wrote the file last (an edit by hand leaves it as it was). */
  by?: string
}

export const accountPartOf = (s: Settings): AccountSettings => ({
  helpers: { tiers: { ...s.helpers.tiers }, kinds: { ...s.helpers.kinds }, script: s.helpers.script },
})

/** The settings without one account's own part. */
export const sharedPartOf = (s: Settings): Partial<Settings> => {
  const { tiers: _t, kinds: _k, script: _s, ...rest } = s.helpers
  void _t
  void _k
  void _s

  return { ...s, helpers: rest as Settings['helpers'] }
}

/** Shared settings with one account's own part on top (a part not given keeps what the shared settings hold). */
export const joinSettings = (shared: Partial<Settings> | undefined, own: Partial<AccountSettings> | undefined): Settings => {
  const base = shared && typeof shared === 'object' ? shared : {}
  const h = own?.helpers && typeof own.helpers === 'object' ? own.helpers : {}

  return mergeSettings({ ...base, helpers: { ...(base.helpers ?? {}), ...h } as Settings['helpers'] })
}

/**
 * The settings a file gives this account. Shared: the file's shared settings with this account's own part: its entry
 * under `accounts`, else, in a file from before 0.45 (no `accounts`), the default account's part from the settings
 * themselves (that file was the default account's), else what this account holds now: another account's helper order
 * is never taken. Not shared: the file is this account's alone and read whole.
 */
export function settingsFromFile(file: SettingsFile, key: string, shared: boolean, current: Settings): Settings {
  const set = file.settings && typeof file.settings === 'object' ? file.settings : undefined
  if (!shared) return mergeSettings(set)
  const accounts = file.accounts && typeof file.accounts === 'object' ? file.accounts : undefined
  const own = accounts?.[key] ?? (!accounts && key === 'default' && set ? accountPartOf(mergeSettings(set)) : accountPartOf(current))

  return joinSettings(set ?? sharedPartOf(current), own)
}

/** What the router writes: the whole settings when not shared, else the shared part and every account's own part, this one's updated. */
export function settingsFileOf(s: Settings, switches: { autoApprove: boolean; alwaysPlan: boolean }, key: string, shared: boolean, was: SettingsFile | undefined): SettingsFile {
  if (!shared) return { settings: s, ...switches, by: key }
  const kept = was?.accounts && typeof was.accounts === 'object' ? { ...was.accounts } : {}
  // A file from before 0.45 was the default account's: its helper part is kept as that account's.
  if (was && !was.accounts && key !== 'default' && was.settings && typeof was.settings === 'object') kept.default = accountPartOf(mergeSettings(was.settings))

  return { settings: sharedPartOf(s), ...switches, accounts: { ...kept, [key]: accountPartOf(s) }, by: key }
}

/** The log file of a day: YYYY-MM-DD.jsonl (local date). */
export const logFileName = (d: Date) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}.jsonl`

const pad2 = (n: number) => String(n).padStart(2, '0')

/** The log files among `names` older than `days` days before `now` (by the date in their name). */
export const oldLogFiles = (names: readonly string[], now: Date, days = 14) => {
  const cut = logFileName(new Date(now.getTime() - days * 86_400_000))

  return names.filter(n => /^\d{4}-\d{2}-\d{2}\.jsonl$/.test(n) && n < cut)
}

/** The report's file name: report-YYYYMMDD-HHMM.md. */
export const reportFileName = (d: Date) => `report-${d.getFullYear()}${pad2(d.getMonth() + 1)}${pad2(d.getDate())}-${pad2(d.getHours())}${pad2(d.getMinutes())}.md`

/** One log line: `t`, `ev`, then the event's fields; values that are undefined are left out. */
export const logLine = (ev: string, fields: Record<string, unknown>, at = new Date()) =>
  JSON.stringify({ t: at.toISOString(), ev, ...Object.fromEntries(Object.entries(fields).filter(([, v]) => v !== undefined)) })

/** The settings that differ from the defaults, as flat dotted paths and their values (prices and per-kind maps summarised). */
export const settingsDiff = (set: Settings): Record<string, unknown> => {
  const out: Record<string, unknown> = {}
  const walk = (now: unknown, was: unknown, path: string) => {
    if (now && typeof now === 'object' && !Array.isArray(now) && was && typeof was === 'object' && !Array.isArray(was)) {
      for (const k of new Set([...Object.keys(now), ...Object.keys(was)])) walk((now as Record<string, unknown>)[k], (was as Record<string, unknown>)[k], path ? `${path}.${k}` : k)
      return
    }
    if (JSON.stringify(now) !== JSON.stringify(was)) out[path] = now
  }
  walk(set, DEFAULT_SETTINGS, '')

  return out
}

/** What the report says, given what the router has gathered. Never prompts, briefs, titles or why-texts. */
export type ReportInput = {
  version: string
  at: Date
  platform?: string
  surface?: string
  model?: string
  set: Settings
  checks: readonly Check[]
  mode: HelperMode
  st: Pick<HelperState, 'status' | 'message' | 'script' | 'config' | 'hc' | 'terminal'>
  history: number
  lifetime: { steps: number; plans: number; helperSteps: number; fallbacks?: number; since?: string }
  events: readonly string[]
  /** The model check: see `modelCheckLines`. */
  models?: ReturnType<typeof modelCheckLines>
}

export const reportMarkdown = (r: ReportInput) => {
  const glyph = { ok: '✓', fail: '✗', skip: '–' } as const
  const diff = settingsDiff(r.set)
  const providers = Object.entries(r.st.config?.providers ?? {}).map(
    ([name, p]) => `| ${name} | ${p.label ?? ''} | ${p.cli_found === false ? 'no' : 'yes'} | ${p.direct === true ? 'yes' : 'no'} | ${p.self ? 'yes' : ''} |`,
  )
  const lines = [
    `# model-router report`,
    '',
    `- Written: ${r.at.toISOString()}`,
    `- Router version: ${r.version}`,
    `- Platform: ${r.platform ?? 'unknown'}; surface: ${r.surface ?? 'unknown'}`,
    `- Main chat model: ${r.model ?? 'not seen yet'}`,
    `- Helper mode: ${r.mode} (setting: ${r.set.helpers.run}); helpers.py status: ${r.st.status}${r.st.message ? ` (${r.st.message})` : ''}`,
    `- hc found: ${r.st.hc === undefined ? 'not checked' : r.st.hc ? 'yes' : 'no'}; Herdr terminal: ${r.st.terminal === undefined ? 'not checked' : r.st.terminal ? 'yes' : 'no'}`,
    `- herdr-delegate's script: ${r.st.script ?? 'not found'}`,
    `- History entries: ${r.history}; all time: ${r.lifetime.steps} subagent steps, ${r.lifetime.helperSteps} helper steps, ${r.lifetime.fallbacks ?? 0} fallbacks, ${r.lifetime.plans} plans${r.lifetime.since ? ` since ${r.lifetime.since}` : ''}`,
    '',
    '## Health checks',
    '',
    ...r.checks.map(c => `- ${glyph[c.state]} ${c.text}${c.state === 'fail' && c.fix ? ` — fix: ${c.fix}` : ''}`),
    '',
    '## Settings that differ from the defaults',
    '',
    ...(Object.keys(diff).length ? Object.entries(diff).map(([k, v]) => `- ${k}: ${JSON.stringify(v)}`) : ['- none']),
    '',
    '## Helpers',
    '',
    ...(providers.length ? ['| provider | label | CLI found | direct | this account |', '|---|---|---|---|---|', ...providers] : ['No helper config read.']),
    '',
    ...TIER_ORDER.map(t => `- ${t} order: ${helperList(r.set, t).join(', ') || 'none'}`),
    '',
    ...(r.models
      ? [
          '## Model check',
          '',
          `- Models ${r.models.checked}`,
          `- New in the last 14 days: ${r.models.new}`,
          `- No longer offered in the last 14 days: ${r.models.gone}`,
          `- Pending proposals: ${r.models.proposals}; model notes: ${r.models.notes}`,
          '',
        ]
      : []),
    `## Last ${r.events.length} log events`,
    '',
    '```',
    ...r.events,
    '```',
    '',
  ]

  return lines.join('\n')
}

// --- New models: the report, what is new, the proposals and the card --------------------------------------

/** The day as YYYY-MM-DD, in local time. */
export const dayOf = (d: Date) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`

const NEW_DAYS = 14
const STALE_DAYS = 7

/** Whole days from one YYYY-MM-DD to another (negative when `to` is earlier); NaN for something that is not a day. */
export const daysBetween = (from: string, to: string) => Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000)

const rows = <T>(v: unknown, ok: (x: Record<string, unknown>) => boolean): T[] => (Array.isArray(v) ? (v.filter(x => x && typeof x === 'object' && ok(x as Record<string, unknown>)) as T[]) : [])
const str = (v: unknown) => typeof v === 'string' && v !== ''

/** `helpers.py models --json`'s one JSON object, else nothing (an older helpers.py ignores the flag and prints text). */
export const parseModelsReport = (text: string): ModelsReport | undefined => {
  try {
    const v = JSON.parse(text) as Record<string, unknown> | null
    if (!v || typeof v !== 'object' || Array.isArray(v) || !v.providers || typeof v.providers !== 'object') return undefined

    return {
      providers: v.providers as ModelsReport['providers'],
      not_offered: rows(v.not_offered, x => str(x.template) && str(x.model)),
      newer: rows(v.newer, x => str(x.template) && str(x.model) && Array.isArray(x.candidates)),
      new: rows(v.new, x => str(x.provider) && str(x.model) && str(x.first_seen)),
      gone: rows(v.gone, x => str(x.provider) && str(x.model) && str(x.since)),
    }
  } catch {
    return undefined
  }
}

/** The herdr-delegate version a helpers.py path sits under (`.../herdr-delegate/0.15.0/skills/...`), or nothing for a path set by hand. */
export const scriptVersion = (script: string | undefined) => /herdr-delegate[\\/](\d+(?:\.\d+)*)[\\/]skills/.exec(script ?? '')?.[1]

/** Whether this helpers.py can print `models --json` (0.15.0 or later; a path whose version is unknown is tried). */
export const hasModelsJson = (script: string | undefined) => {
  const v = scriptVersion(script)

  return v === undefined || compareVersions(v, '0.15.0') >= 0
}

/** Providers whose model list is missing or older than 7 days: installed CLIs, not this account, not another Claude account. */
export const staleProviders = (cfg: HelperConfig | undefined, report: ModelsReport | undefined, cache: ModelsCache | undefined, today: string) =>
  Object.entries(cfg?.providers ?? {})
    .filter(([, p]) => p.cli_found !== false && !p.self && p.kind !== 'claude')
    .map(([name]) => name)
    .filter(name => {
      const p = report?.providers[name]
      const date = p?.date ?? cache?.[name]?.date
      // A list that failed today (a CLI logged out) is not asked for again until tomorrow, as helpers.py does.
      if ((p?.checked ?? cache?.[name]?.checked) === today) return false
      const age = typeof date === 'string' ? daysBetween(date, today) : NaN

      return !(age <= STALE_DAYS)
    })

/** The day a report's providers were last listed (the latest), or nothing. */
export const reportChecked = (report: ModelsReport | undefined) =>
  Object.values(report?.providers ?? {})
    .map(p => p?.date)
    .filter((d): d is string => typeof d === 'string')
    .sort()
    .at(-1)

const stringsOf = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [])

/** `proposalKey`: what makes two proposals the same. */
export const proposalKey = (p: Pick<Proposal, 'provider' | 'tier' | 'model' | 'effort'>) => `${p.provider}|${p.tier}|${p.model}|${p.effort}`

/** The remembered news as stored, with anything missing or malformed made empty. */
export const asModelNews = (v: unknown): ModelNews => {
  const x = (v && typeof v === 'object' ? v : {}) as Partial<ModelNews>
  const seen = Object.fromEntries(Object.entries(x.seen && typeof x.seen === 'object' ? x.seen : {}).filter(([, d]) => typeof d === 'string')) as Record<string, string>
  const proposals = (Array.isArray(x.proposals) ? x.proposals : []).filter(
    (p): p is Proposal => !!p && typeof p === 'object' && str(p.provider) && str(p.tier) && str(p.model) && str(p.effort) && typeof p.why === 'string',
  )

  return { seen, asked: stringsOf(x.asked).slice(-200), proposals: proposals.map(p => ({ ...p, key: proposalKey(p), at: str(p.at) ? p.at : '' })).slice(-20), dismissed: stringsOf(x.dismissed).slice(-200), dismissedTries: stringsOf(x.dismissedTries).slice(-200) }
}

/** Records models of a report as first seen (the earliest day wins); returns the news changed, or the same object when nothing was new. */
export const notedNew = (news: ModelNews, found: readonly { provider: string; model: string; first_seen: string }[]): ModelNews => {
  const seen = { ...news.seen }
  let changed = false
  for (const f of found) {
    const key = `${f.provider}:${f.model}`
    if (seen[key] === undefined || seen[key]! > f.first_seen) {
      seen[key] = f.first_seen
      changed = true
    }
  }

  return changed ? { ...news, seen } : news
}

export type NewModel = { provider: string; model: string; first: string }

/** The models first seen in the last 14 days, newest first. */
export const newModels = (news: ModelNews, today: string): NewModel[] =>
  Object.entries(news.seen)
    .map(([key, first]) => ({ provider: key.slice(0, key.indexOf(':')), model: key.slice(key.indexOf(':') + 1), first }))
    .filter(m => m.provider && m.model && daysBetween(m.first, today) <= NEW_DAYS && daysBetween(m.first, today) >= -1)
    .sort((a, b) => b.first.localeCompare(a.first) || a.model.localeCompare(b.model))

/** The configured tiers whose model is no longer offered: `not_offered` of the report, as `template: model`. */
export const goneConfigured = (report: ModelsReport | undefined) => (report?.not_offered ?? []).map(r => ({ provider: r.template.split('-')[0]!, template: r.template, model: r.model }))

/** The models to ask the main agent about now: new ones with no note and not asked before, and configured models no longer offered not asked about. */
export const toAsk = (news: ModelNews, notes: Record<string, ModelNote>, report: ModelsReport | undefined, today: string) => ({
  fresh: newModels(news, today).filter(m => !findNote(notes, m.model) && !news.asked.includes(`${m.provider}:${m.model}`)),
  gone: goneConfigured(report).filter(g => !news.asked.includes(`gone:${g.provider}:${g.model}`)),
})

/** The router note that asks the main agent for notes and proposals. `label` names a provider. */
export const modelsAskNote = (a: ReturnType<typeof toAsk>, tool: string, label: (provider: string) => string) => {
  const parts = [`New models offered: ${a.fresh.map(m => `${label(m.provider)} ${m.model} (first seen ${m.first})`).join(', ') || 'none'}`]
  if (a.gone.length) parts.push(`no longer offered: ${a.gone.map(g => `${label(g.provider)} ${g.model}, used by ${g.template}`).join('; ')}`)

  return `${parts.join('; ')}. When the current task is finished (do not interrupt it), offer the person to look them up: release, benchmarks, strengths, weaknesses, which tier and level each fits, sources (free JSON catalogues: https://openrouter.ai/api/v1/models, https://models.dev/api.json; the provider's changelog). A light or standard subagent step is enough. Then call ${tool} with models: {notes: [...], proposals: [...]}. Propose a change only where the new model is clearly better or cheaper for that tier, with a one-line reason.`
}

export type ProposalContext = { cfg: HelperConfig | undefined; cache: ModelsCache | undefined; set: Settings; news: ModelNews; today: string }

/** The proposals the main agent sent: those that can be stored, and a line for each that cannot. */
export const checkProposals = (raw: unknown, c: ProposalContext): { ok: Proposal[]; skipped: string[] } => {
  const ok: Proposal[] = []
  const skipped: string[] = []
  for (const item of Array.isArray(raw) ? raw : []) {
    const x = (item && typeof item === 'object' ? item : {}) as Record<string, unknown>
    const [provider, tier, model, effort, why] = ['provider', 'tier', 'model', 'effort', 'why'].map(k => (typeof x[k] === 'string' ? (x[k] as string).trim() : ''))
    const label = `${provider || '?'} ${tier || '?'} ${model || '?'}`
    if (!provider || !tier || !model || !effort || !why) {
      skipped.push(`proposal ${label}: provider, tier, model, effort and why are all needed`)
      continue
    }
    let chosen = model
    if (provider === 'claude') {
      if (!isTier(tier)) {
        skipped.push(`proposal ${label}: claude has the tiers light, standard and deep`)
        continue
      }
      chosen = modelOf(model, c.set) ?? model
      if (!knownModels(c.set).includes(chosen)) {
        skipped.push(`proposal ${label}: ${model} is not a Claude model the router knows`)
        continue
      }
      if (!EFFORTS.includes(effort as Effort)) {
        skipped.push(`proposal ${label}: effort ${effort} is not one of ${EFFORTS.join(', ')}`)
        continue
      }
      if (c.set.tiers[tier].model === chosen && c.set.tiers[tier].effort === effort) {
        skipped.push(`proposal ${label}: the tier has that already`)
        continue
      }
    } else {
      const prov = c.cfg?.providers[provider]
      if (!c.cfg || !prov) {
        skipped.push(`proposal ${label}: ${provider} is not a helper provider in the config`)
        continue
      }
      if (!helperTierNames(c.cfg, provider).includes(tier)) {
        skipped.push(`proposal ${label}: ${provider} has the tiers ${helperTierNames(c.cfg, provider).join(', ') || 'none'}`)
        continue
      }
      const offered = offeredModels(c.cfg, c.cache, provider)
      const hit = offered.find(m => m === model) ?? offered.find(m => normId(m) === normId(model))
      if (!hit) {
        skipped.push(`proposal ${label}: ${provider} does not offer ${model}`)
        continue
      }
      chosen = hit
      if (!modelEfforts(c.cfg, c.cache, provider, chosen).includes(effort)) {
        skipped.push(`proposal ${label}: ${chosen} on ${provider} comes at ${modelEfforts(c.cfg, c.cache, provider, chosen).join(', ')}`)
        continue
      }
      const now = helperTierRung(c.cfg, provider, tier)
      if (now?.model === chosen && now.effort === effort) {
        skipped.push(`proposal ${label}: the tier has that already`)
        continue
      }
    }
    const p: Proposal = { key: '', provider, tier, model: chosen, effort, why: why.replace(/\s+/g, ' ').slice(0, 200), ...(typeof x.source === 'string' && /^https?:\/\//i.test(x.source) ? { source: x.source.slice(0, 300) } : {}), at: c.today }
    p.key = proposalKey(p)
    if (c.news.dismissed.includes(p.key)) {
      skipped.push(`proposal ${label}: dismissed by the person before; not stored again`)
      continue
    }
    if (c.news.proposals.some(q => q.key === p.key) || ok.some(q => q.key === p.key)) {
      skipped.push(`proposal ${label}: already pending`)
      continue
    }
    ok.push(p)
  }

  return { ok, skipped }
}

export type CardModel = { key: string; name: string; providers: string; released?: string; summary?: string; note?: ModelNote }
export type CardProposal = { key: string; tier: string; label: string; from: string; to: string; why: string; source?: string }
export type NewModelsCard = { checked?: string; models: CardModel[]; proposals: CardProposal[] }

/** What the New models card shows, or nothing when no proposal is pending and every new model has a note. */
export const newModelsCard = (i: { news: ModelNews; notes: Record<string, ModelNote>; report: ModelsReport | undefined; cache: ModelsCache | undefined; cfg: HelperConfig | undefined; set: Settings; today: string }): NewModelsCard | undefined => {
  const byModel = new Map<string, NewModel[]>()
  for (const m of newModels(i.news, i.today)) byModel.set(normId(m.model), [...(byModel.get(normId(m.model)) ?? []), m])
  const models: CardModel[] = [...byModel.values()].map(list => {
    const note = findNote(i.notes, list[0]!.model)

    return { key: normId(list[0]!.model), name: note?.name ?? list[0]!.model, providers: [...new Set(list.map(m => providerLabel(m.provider)))].join(', '), ...(note?.released ? { released: note.released } : {}), ...(note ? { summary: note.summary, note } : {}) }
  })
  const proposals = i.news.proposals.flatMap((p): CardProposal[] => {
    const now = p.provider === 'claude' ? i.set.tiers[p.tier as Tier] : helperTierRung(i.cfg, p.provider, p.tier)
    // A change the person made in the meantime that already matches is no proposal any more.
    if (p.provider !== 'claude' && !now) return []
    if (now && now.model === p.model && now.effort === p.effort) return []

    return [{ key: p.key, tier: p.tier, label: providerLabel(p.provider), from: now ? `${now.model}/${now.effort}` : '?', to: `${p.model}/${p.effort}`, why: p.why, ...(p.source ? { source: p.source } : {}) }]
  })
  if (proposals.length === 0 && !models.some(m => !m.note)) return undefined

  return { checked: reportChecked(i.report) ?? modelsChecked(i.cache), models, proposals }
}

/** One line for a new model on the card; `max` cuts the summary where the view is narrow. */
export const cardModelLine = (m: CardModel, max?: number) => {
  const summary = m.summary ? (max && m.summary.length > max ? `${m.summary.slice(0, max - 1)}…` : m.summary) : 'notes not written yet'

  return [m.name, m.providers, m.released, summary].filter(Boolean).join(' · ')
}

/** The lines the report and the status check give of the model check. */
export const modelCheckLines = (i: { report: ModelsReport | undefined; cache: ModelsCache | undefined; news: ModelNews; notes: number; today: string }) => {
  const dates = Object.entries(i.report?.providers ?? {}).map(([p, v]) => `${p} ${v?.date ?? 'never'}${v?.error ? ` (error: ${v.error})` : ''}`)
  const fresh = newModels(i.news, i.today).map(m => `${m.provider}:${m.model} (${m.first})`)

  return {
    checked: i.report ? `checked ${reportChecked(i.report) ?? 'never'}${dates.length ? `: ${dates.join(', ')}` : ''}` : modelsChecked(i.cache) ? `checked ${modelsChecked(i.cache)} (no JSON report: older helpers.py, or not read yet)` : 'not checked',
    new: fresh.length ? fresh.join(', ') : 'none',
    gone: i.report?.gone.length ? i.report.gone.map(g => `${g.provider}:${g.model} (since ${g.since})`).join(', ') : 'none',
    proposals: String(i.news.proposals.length),
    notes: String(i.notes),
  }
}

/** The lines the pane shows under Check models, taken from a report instead of the command's text (the same words). */
export const reportWarnings = (r: ModelsReport) => [
  ...Object.entries(r.providers).flatMap(([p, v]) => (v?.error ? [`${p} ERROR: ${v.error}`] : [])),
  ...r.not_offered.map(x => `NOT OFFERED ${x.template}: ${x.model} (provider ${x.template.split('-')[0]}); change it with: helpers.py set`),
  ...r.newer.map(x => `NEWER ${x.template}: ${x.model} -> ${x.candidates.join(', ')}`),
]
