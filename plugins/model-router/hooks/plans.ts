// Pure logic for O13: step artifact links, dependencies, approval gates, persistence, <hc> capture, and job health.
import type { JobCheckConfig, JobHealthState, JobStatus, LinkFromMap, PersistedPlan, PlanSummary, Settings, Step, StepLinks } from '../types'

const trimStr = (v: unknown, max = 240): string | undefined => {
  if (typeof v !== 'string') return undefined
  const t = v.trim()

  return t ? t.slice(0, max) : undefined
}

const uniqStr = (raw: unknown, max = 64): string[] | undefined => {
  if (!Array.isArray(raw)) return undefined
  const out: string[] = []
  for (const item of raw) {
    const s = trimStr(item, max)
    if (s && !out.includes(s)) out.push(s)
  }

  return out.length > 0 ? out : undefined
}

/** Normalizes a step's artifact links, dropping empty values; returns undefined when empty. */
export const cleanLinks = (raw: unknown): StepLinks | undefined => {
  if (!raw || typeof raw !== 'object') return undefined
  const r = raw as Record<string, unknown>
  const out: StepLinks = {}
  const branch = trimStr(r.branch, 120)
  const worktree = trimStr(r.worktree, 240)
  const helper = trimStr(r.helper, 64)
  const report = trimStr(r.report, 240)
  const jobs = uniqStr(r.jobs, 40)
  const refs = uniqStr(r.refs, 64)
  if (branch) out.branch = branch
  if (worktree) out.worktree = worktree
  if (helper) out.helper = helper
  if (report) out.report = report
  if (jobs) out.jobs = jobs
  if (refs) out.refs = refs

  return Object.keys(out).length > 0 ? out : undefined
}

/** Patches existing links with named fields from `patch`. Empty string or null clears a scalar; [] clears an array. */
export const mergeLinks = (base: StepLinks | undefined, patch: unknown): StepLinks | undefined => {
  if (!patch || typeof patch !== 'object') return base
  const r = patch as Record<string, unknown>
  const next: StepLinks = { ...(base ?? {}) }
  for (const key of ['branch', 'worktree', 'helper', 'report'] as const) {
    if (!(key in r)) continue
    const v = trimStr(r[key], key === 'helper' ? 64 : 240)
    if (v) next[key] = v
    else delete next[key]
  }
  for (const key of ['jobs', 'refs'] as const) {
    if (!(key in r)) continue
    if (Array.isArray(r[key])) {
      const v = uniqStr(r[key], key === 'jobs' ? 40 : 64)
      if (v) next[key] = v
      else delete next[key]
    } else if (r[key] === null) {
      delete next[key]
    }
  }

  return Object.keys(next).length > 0 ? next : undefined
}

export const asDeps = (raw: unknown): string[] | undefined => uniqStr(raw, 64)

export const asGate = (raw: unknown): boolean | string | undefined => {
  if (raw === true) return true
  if (typeof raw === 'string') {
    const t = raw.trim()
    return t ? t.slice(0, 120) : undefined
  }

  return undefined
}

export const gatePrompt = (gate: boolean | string | undefined): string =>
  typeof gate === 'string' && gate.trim() ? gate.trim() : 'approval needed'

/**
 * Validates dependsOn across a plan: removes unknown ids, self-dependencies, and back-edges that form cycles.
 * Returns the cleaned steps and human-readable warnings for router notes.
 */
export const validateDeps = (list: Step[]): { steps: Step[]; warnings: string[] } => {
  const ids = new Set(list.map(s => s.id))
  const warnings: string[] = []
  const cleaned = list.map(s => {
    if (!s.dependsOn?.length) return s
    const bad: string[] = []
    const kept: string[] = []
    for (const d of s.dependsOn) {
      if (d === s.id || !ids.has(d)) bad.push(d)
      else if (!kept.includes(d)) kept.push(d)
    }
    if (bad.length) warnings.push(`Step [${s.id}] ignored unknown/self dependsOn: ${bad.join(', ')}.`)

    return { ...s, dependsOn: kept.length ? kept : undefined }
  })

  // Detect and break cycles via DFS (0 = unvisited, 1 = visiting, 2 = done).
  const byId = new Map(cleaned.map(s => [s.id, s]))
  const color = new Map<string, number>()
  const dropEdge = new Map<string, Set<string>>()
  const cycles: string[] = []

  const dfs = (id: string) => {
    color.set(id, 1)
    const step = byId.get(id)
    for (const dep of step?.dependsOn ?? []) {
      const c = color.get(dep) ?? 0
      if (c === 1) {
        let set = dropEdge.get(id)
        if (!set) {
          set = new Set()
          dropEdge.set(id, set)
        }
        set.add(dep)
        cycles.push(`${id} -> ${dep}`)
      } else if (c === 0) {
        dfs(dep)
      }
    }
    color.set(id, 2)
  }

  for (const s of cleaned) {
    if ((color.get(s.id) ?? 0) === 0) dfs(s.id)
  }
  if (cycles.length) warnings.push(`Ignored dependency cycle (${cycles.join(', ')}).`)

  const final = cleaned.map(s => {
    const drop = dropEdge.get(s.id)
    if (!drop || !s.dependsOn) return s
    const kept = s.dependsOn.filter(d => !drop.has(d))

    return { ...s, dependsOn: kept.length ? kept : undefined }
  })

  return { steps: final, warnings }
}

/** Dependency ids of `s` that are not yet done. */
export const unmetDeps = (list: readonly Step[], s: Step): string[] => {
  if (!s.dependsOn?.length) return []
  const byId = new Map(list.map(x => [x.id, x]))

  return s.dependsOn.filter(id => byId.get(id)?.status !== 'done')
}

export const isBlocked = (list: readonly Step[], s: Step): boolean =>
  s.status === 'planned' && unmetDeps(list, s).length > 0

export const isGated = (s: Step): boolean =>
  s.status === 'planned' && !!s.gate && !s.gateApproved

/** What `gateApprovedBy` holds when auto-approve approved the gate. */
export const AUTO_APPROVER = 'auto-approve'

/** A gate auto-approve may approve: set by the lead (a step without `gateBy` counts as the lead's), not yet approved. */
export const isLeadGate = (s: Step): boolean => !!s.gate && !s.gateApproved && s.gateBy !== 'person'

/** The state of a step's gate for the plan text and the step details. */
export const gateStateText = (s: Step): string =>
  !s.gateApproved ? 'waiting' : s.gateApprovedBy === AUTO_APPROVER ? `approved by ${AUTO_APPROVER}` : s.gateApprovedBy ? `approved from chat: "${s.gateApprovedBy}"` : 'approved'

/** Extra metadata suffix for `planText`: dependencies, gate state, and artifact links. */
export const stepMetaText = (list: readonly Step[], s: Step): string => {
  const parts: string[] = []
  const unmet = s.status === 'done' ? [] : unmetDeps(list, s)
  if (unmet.length) parts.push(`waits on ${unmet.join(', ')}`)
  if (s.gate) {
    parts.push(`gate: ${gatePrompt(s.gate)} (${gateStateText(s)})`)
  }
  const l = s.links
  if (l?.branch) parts.push(`branch ${l.branch}`)
  if (l?.worktree) parts.push(`worktree ${l.worktree}`)
  if (l?.helper) parts.push(`helper ${l.helper}`)
  if (l?.jobs?.length) parts.push(`jobs ${l.jobs.join(', ')}`)
  if (l?.report) parts.push(`report ${l.report}`)
  if (l?.refs?.length) parts.push(`refs ${l.refs.join(', ')}`)

  return parts.length ? `, ${parts.join(', ')}` : ''
}

// --- Persistent named plans (O13) -------------------------------------------------

/** Normalizes a persistent plan name to a safe lowercase slug, or undefined if invalid. */
export const normPlanName = (raw: unknown): string | undefined => {
  if (typeof raw !== 'string') return undefined
  const slug = raw
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 64)

  return /^[a-z0-9][a-z0-9._-]{0,63}$/.test(slug) ? slug : undefined
}

/** Deterministic 8-hex-char FNV-1a hash (no node:crypto dependency). */
const fnv1a = (s: string): string => {
  let h = 0x811c9dc5
  for (let i = 0; i < s.length; i += 1) {
    h ^= s.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }

  return (h >>> 0).toString(16).padStart(8, '0')
}

/** Stable per-project folder key from a canonical repo root (or cwd): `<basename>-<8hex>`. */
export const projectKeyOf = (root: string): string => {
  const clean = root.replace(/[\\/]+$/, '') || 'default'
  const base =
    clean
      .split(/[\\/]/)
      .filter(Boolean)
      .at(-1)
      ?.toLowerCase()
      .replace(/[^a-z0-9._-]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 32) || 'project'

  return `${base}-${fnv1a(clean)}`
}

export const parsePersistedPlan = (raw: string): PersistedPlan | undefined => {
  try {
    const p = JSON.parse(raw) as Partial<PersistedPlan>
    if (!p || typeof p !== 'object' || p.version !== 1 || typeof p.name !== 'string' || !Array.isArray(p.steps)) return undefined
    const status = p.status === 'closed' ? 'closed' : 'open'

    return {
      version: 1,
      name: p.name,
      project: typeof p.project === 'string' ? p.project : '',
      status,
      createdAt: typeof p.createdAt === 'string' ? p.createdAt : new Date().toISOString(),
      updatedAt: typeof p.updatedAt === 'string' ? p.updatedAt : new Date().toISOString(),
      revision: typeof p.revision === 'number' && Number.isFinite(p.revision) ? p.revision : 1,
      planStatus: p.planStatus === 'pending' || p.planStatus === 'approved' ? p.planStatus : 'approved',
      steps: p.steps,
    }
  } catch {
    return undefined
  }
}

export const planSummaryOf = (p: PersistedPlan): PlanSummary => {
  const leaves = p.steps.filter(s => !s.group)

  return {
    name: p.name,
    status: p.status,
    done: leaves.filter(s => s.status === 'done').length,
    total: leaves.length,
    updatedAt: p.updatedAt,
  }
}

const STATUS_RANK: Record<Step['status'], number> = { planned: 0, running: 1, done: 2 }

const unionArr = (a?: string[], b?: string[]): string[] | undefined => {
  const out = [...(a ?? [])]
  for (const x of b ?? []) if (!out.includes(x)) out.push(x)

  return out.length ? out : undefined
}

const mergeConcurrentLinks = (disk?: StepLinks, local?: StepLinks): StepLinks | undefined => {
  if (!disk && !local) return undefined
  const out: StepLinks = {
    ...(disk?.branch || local?.branch ? { branch: local?.branch ?? disk?.branch } : {}),
    ...(disk?.worktree || local?.worktree ? { worktree: local?.worktree ?? disk?.worktree } : {}),
    ...(disk?.helper || local?.helper ? { helper: local?.helper ?? disk?.helper } : {}),
    ...(disk?.report || local?.report ? { report: local?.report ?? disk?.report } : {}),
  }
  const jobs = unionArr(disk?.jobs, local?.jobs)
  const refs = unionArr(disk?.refs, local?.refs)
  if (jobs) out.jobs = jobs
  if (refs) out.refs = refs

  return Object.keys(out).length ? out : undefined
}

/**
 * Step-level merge when another session bumped `revision` on disk before this session wrote.
 * Keeps higher status progression (planned < running < done), union of links, and any gate approval.
 */
export const mergePersistedSteps = (disk: readonly Step[], local: readonly Step[]): Step[] => {
  const diskById = new Map(disk.map(s => [s.id, s]))
  const localIds = new Set(local.map(s => s.id))
  const merged = local.map(l => {
    const d = diskById.get(l.id)
    if (!d) return l
    const dWins = STATUS_RANK[d.status] > STATUS_RANK[l.status]
    const base = dWins ? d : l
    const other = dWins ? l : d

    return {
      ...base,
      gateApproved: base.gateApproved || other.gateApproved || undefined,
      gateApprovedBy: base.gateApprovedBy ?? other.gateApprovedBy,
      gateBy: base.gateBy === 'person' || other.gateBy === 'person' ? ('person' as const) : base.gateBy ?? other.gateBy,
      links: mergeConcurrentLinks(d.links, l.links),
      verdict: base.verdict ?? other.verdict,
      why: base.why ?? other.why,
    }
  })
  // Preserve steps added on disk by another session
  for (const d of disk) {
    if (!localIds.has(d.id)) merged.push(d)
  }

  return merged
}

// --- Passive link capture from Herdr <hc from="tXX"> messages (O13) ---------------

const HC_MSG = /<hc\s+from="([^"]+)">([\s\S]*?)<\/hc>/

/**
 * Best-effort extraction of artifact links from a helper's `<hc from="tXX">` message.
 * Targets a unique step matching `links.helper === from` or an explicit `[stepId]` in the body.
 * Never overwrites scalar links already set by the lead; appends unique jobs and refs.
 */
export const extractHcLinks = (
  text: string,
  list: readonly Step[],
): { stepId: string; from: string; links: StepLinks; changed: boolean } | undefined => {
  const m = HC_MSG.exec(text)
  if (!m || list.length === 0) return undefined
  const from = m[1]!.trim()
  const body = m[2]!
  if (!from) return undefined

  const byHelper = list.filter(s => !s.group && s.links?.helper && (s.links.helper === from || s.links.helper.startsWith(`${from} `)))
  let target: Step | undefined
  if (byHelper.length === 1) {
    target = byHelper[0]
  } else {
    const pool = byHelper.length > 1 ? byHelper : list.filter(s => !s.group)
    const cited = new Set<string>()
    for (const hit of body.matchAll(/\[([a-zA-Z0-9._-]+)\]/g)) cited.add(hit[1]!)
    for (const hit of body.matchAll(/\bstep\s+([a-zA-Z0-9._-]+)\b/gi)) cited.add(hit[1]!)
    const matched = pool.filter(s => cited.has(s.id))
    if (matched.length === 1) target = matched[0]
  }
  if (!target) return undefined

  const jobs: string[] = []
  for (const hit of body.matchAll(/Submitted batch job (\d{5,9})\b/gi)) {
    if (!jobs.includes(hit[1]!)) jobs.push(hit[1]!)
  }
  for (const hit of body.matchAll(/\bjob[:# ]+(\d{5,9})\b/gi)) {
    if (!jobs.includes(hit[1]!)) jobs.push(hit[1]!)
  }
  const refs: string[] = []
  for (const hit of body.matchAll(/\b(R\d+|D\d+|PR#\d+)\b/g)) {
    if (!refs.includes(hit[1]!)) refs.push(hit[1]!)
  }
  const repMatch = /\breport[: ]+([\w./-]+\.md)\b/i.exec(body) ?? /(\.scratch\/REPORT\.md)\b/.exec(body)
  const report = repMatch?.[1]?.replace(/[.,;:]+$/, '')
  const brMatch = /\bbranch[: ]+([a-zA-Z0-9._/-]+)/i.exec(body)
  const branch = brMatch?.[1]?.replace(/[.,;:]+$/, '')

  const prev = target.links ?? {}
  const next: StepLinks = { ...prev }
  if (!next.helper) next.helper = from
  if (!next.branch && branch) next.branch = branch
  if (!next.report && report) next.report = report
  const mergedJobs = unionArr(prev.jobs, jobs)
  if (mergedJobs) next.jobs = mergedJobs
  const mergedRefs = unionArr(prev.refs, refs)
  if (mergedRefs) next.refs = mergedRefs

  const changed = JSON.stringify(prev) !== JSON.stringify(next)

  return { stepId: target.id, from, links: next, changed }
}

// --- Cluster job health checks (O13) ----------------------------------------------

// A job id goes into a shell command, so only plain characters, and never a leading `-` (squeue and sacct would read it as
// an option). `+` is a hetjob component (`777+0`), `_` an array element (`123_4`).
const JOB_ID_RE = /^[A-Za-z0-9][A-Za-z0-9._+-]{0,31}$/

export const validJobId = (id: string): boolean => JOB_ID_RE.test(id)

/** An id as squeue and sacct print it, which may be an array range (`123_[5-10%2]`); only read, never sent to a shell. */
const LINE_ID_RE = /^[A-Za-z0-9][A-Za-z0-9._+\-[\],%:]{0,79}$/

/** The job an array element (`123_4`, `123_[5-10]`) or a hetjob component (`777+0`) belongs to; any other id is its own. */
export const parentJobId = (id: string): string => id.replace(/(?:_(?:\d+|\[[^\]]*\])|\+\d+)$/, '')

/** Whether array index `n` is in a range squeue prints, `[5-10,12%2]` (the `%2` throttle is not part of the range). */
const inArrayRange = (range: string, n: number): boolean =>
  range
    .replace(/%\d+$/, '')
    .split(',')
    .some(part => {
      const [a, b] = part.split('-').map(Number)
      return Number.isInteger(a) && (b === undefined ? n === a : Number.isInteger(b) && n >= a! && n <= b)
    })

// Which element of an array or hetjob stands for it: running before the rest while one is active; once all have ended,
// the worst way one ended.
const ACTIVE_FIRST = ['R', 'CG', 'CF', 'PD']
const WORST_FIRST = ['FAIL', 'OOM', 'NF', 'TO', 'CA', 'PR', 'gone', 'CD']

/** An array's or hetjob's state from its elements: active while any is, else the worst end; the reason counts them. */
const aggregateJob = (id: string, parts: readonly JobStatus[]): JobStatus => {
  const active = parts.filter(p => !jobEnded(p))
  const rank = (order: readonly string[], p: JobStatus) => (order.includes(p.badge) ? order.indexOf(p.badge) : order.length)
  const pick = active.length
    ? [...active].sort((a, b) => rank(ACTIVE_FIRST, a) - rank(ACTIVE_FIRST, b))[0]!
    : [...parts].sort((a, b) => rank(WORST_FIRST, a) - rank(WORST_FIRST, b))[0]!
  const counts = new Map<string, number>()
  for (const p of parts) counts.set(p.badge, (counts.get(p.badge) ?? 0) + 1)
  const reason = `${parts.length} parts: ${[...counts].map(([b, n]) => `${n} ${b}`).join(', ')}`

  return { id, state: pick.state, badge: pick.badge, ...(pick.elapsed ? { elapsed: pick.elapsed } : {}), reason, ...(pick.bad && !active.length ? { bad: true } : {}) }
}

/** Effective jobCheck config: per-project override over global default; command '' means off. */
export const effectiveJobCheck = (set: Settings, projectKey: string): JobCheckConfig => {
  const base = set.jobCheck ?? { command: '', intervalSec: 0, timeoutMs: 15_000 }
  const proj = projectKey ? set.jobCheckByProject?.[projectKey] : undefined

  return {
    command: (proj?.command !== undefined ? proj.command : base.command) ?? '',
    intervalSec: proj?.intervalSec ?? base.intervalSec ?? 0,
    timeoutMs: proj?.timeoutMs ?? base.timeoutMs ?? 15_000,
  }
}

/** Unique valid job ids across non-done steps of the plan. */
export const activeJobIds = (list: readonly Step[]): string[] => {
  const out: string[] = []
  for (const s of list) {
    if (s.group || s.status === 'done') continue
    for (const id of s.links?.jobs ?? []) {
      if (validJobId(id) && !out.includes(id)) out.push(id)
    }
  }

  return out
}

const SLURM_BADGE: Record<string, { badge: string; bad?: boolean }> = {
  RUNNING: { badge: 'R' },
  R: { badge: 'R' },
  PENDING: { badge: 'PD' },
  PD: { badge: 'PD' },
  CONFIGURING: { badge: 'CF' },
  CF: { badge: 'CF' },
  COMPLETING: { badge: 'CG' },
  CG: { badge: 'CG' },
  COMPLETED: { badge: 'CD' },
  CD: { badge: 'CD' },
  FAILED: { badge: 'FAIL', bad: true },
  F: { badge: 'FAIL', bad: true },
  OUT_OF_MEMORY: { badge: 'OOM', bad: true },
  OOM: { badge: 'OOM', bad: true },
  TIMEOUT: { badge: 'TO', bad: true },
  TO: { badge: 'TO', bad: true },
  CANCELLED: { badge: 'CA', bad: true },
  CA: { badge: 'CA', bad: true },
  NODE_FAIL: { badge: 'NF', bad: true },
  NF: { badge: 'NF', bad: true },
  PREEMPTED: { badge: 'PR', bad: true },
}

/**
 * Parses `squeue -h -o '%i %T %M %R'` and `sacct -X -n -o jobid%20,state%20,elapsed,reason%30` lines, or any
 * `<id> <STATE> [elapsed] [reason...]`. sacct's "CANCELLED by 1234" has spaces in its state (the state stays CANCELLED,
 * "by 1234" goes to the reason), a truncated "CANCELLED+" is CANCELLED, and its reason "None" is no reason.
 */
export const parseJobOutput = (stdout: string, queried: readonly string[]): Record<string, JobStatus> => {
  const out: Record<string, JobStatus> = {}
  const lines: JobStatus[] = []
  for (const raw of stdout.split('\n')) {
    const line = raw.trim()
    if (!line) continue
    const cols = line.split(/\s+/)
    const id = cols[0]
    const st = cols[1]?.toUpperCase().replace(/\+$/, '')
    if (!id || !st || !LINE_ID_RE.test(id)) continue
    const mapped = SLURM_BADGE[st] ?? { badge: st.slice(0, 6) }
    let rest = cols.slice(2)
    let by = ''
    if (st === 'CANCELLED' && rest[0]?.toLowerCase() === 'by' && rest.length >= 2) {
      by = `by ${rest[1]}`
      rest = rest.slice(2)
    }
    const elapsed = rest[0]
    const said = rest.slice(1).join(' ')
    const reason = [by, /^none$/i.test(said) ? '' : said].filter(Boolean).join(' ') || undefined
    const job: JobStatus = { id, state: st, badge: mapped.badge, ...(elapsed ? { elapsed } : {}), ...(reason ? { reason } : {}), ...(mapped.bad ? { bad: true } : {}) }
    lines.push(job)
    if (validJobId(id)) out[id] = job
  }
  // A job asked about by its own id: its line; else, for an array or hetjob, its elements' lines together (squeue and
  // sacct print `123_4`, `123_[5-10]`, `777+0`, never `123`); an element asked about may still sit in a pending range.
  for (const id of queried) {
    if (lines.some(l => l.id === id)) continue
    const parts = lines.filter(l => parentJobId(l.id) === id)
    const el = /^(.+)_(\d+)$/.exec(id)
    const range = el ? lines.find(l => l.id.startsWith(`${el[1]}_[`) && inArrayRange(l.id.slice(el[1]!.length + 2, -1), Number(el[2]))) : undefined
    out[id] = parts.length ? aggregateJob(id, parts) : range ? { ...range, id } : { id, state: 'GONE', badge: 'gone' }
  }

  return out
}

export const formatJobSummary = (health: JobHealthState, ids: readonly string[]): string => {
  const items = ids.map(id => {
    const st = health.jobs[id]
    return st ? `${id} ${st.badge}${st.elapsed ? ` (${st.elapsed})` : ''}` : `${id} ?`
  })
  const head = health.stale ? 'Jobs (stale)' : 'Jobs'
  const err = health.error ? ` · error: ${health.error}` : ''

  return `${head}: ${items.join(', ')}${err}`
}

/** The shell command for a batch of job ids: `{ids}` becomes them, comma-separated; without it they go at the end. */
export const jobCommandFor = (cmd: string, ids: readonly string[]): string => {
  const joined = ids.join(',')

  return cmd.includes('{ids}') ? cmd.replace(/\{ids\}/g, joined) : `${cmd} ${joined}`
}

/** Job ids typed by hand (commas or spaces between them), valid ones only, each once. */
export const parseJobIds = (raw: string): string[] => {
  const out: string[] = []
  for (const id of raw.split(/[\s,]+/)) if (id && validJobId(id) && !out.includes(id)) out.push(id)

  return out
}

export type JobScope = 'project' | 'all'

/**
 * Settings with one scope's job check changed (O15): 'all' edits the default for every project, 'project' this project's
 * override, where a field set to undefined goes back to the default (an override left empty is removed).
 */
export const withJobCheck = (set0: Settings, scope: JobScope, key: string, patch: Partial<Record<keyof JobCheckConfig, string | number | undefined>>): Settings => {
  // A command set or cleared here is the one in force for the scope: what waited there, and who approved the one before, go.
  const set = typeof patch.command === 'string' ? withJobApprovedBy(withJobPending(set0, jobScopeKey(scope, key), undefined), jobScopeKey(scope, key), undefined) : set0
  if (scope === 'all' || !key) {
    const base: JobCheckConfig = set.jobCheck ?? { command: '', intervalSec: 0, timeoutMs: 15_000 }
    const next = { ...base }
    if (typeof patch.command === 'string') next.command = patch.command.trim()
    if (typeof patch.intervalSec === 'number') next.intervalSec = patch.intervalSec
    if (typeof patch.timeoutMs === 'number') next.timeoutMs = patch.timeoutMs

    return { ...set, jobCheck: next }
  }
  const own: Partial<JobCheckConfig> = { ...(set.jobCheckByProject?.[key] ?? {}) }
  for (const k of ['command', 'intervalSec', 'timeoutMs'] as const) {
    if (!(k in patch)) continue
    const v = patch[k]
    if (v === undefined || (k === 'command' && typeof v === 'string' && !v.trim())) delete own[k]
    else if (k === 'command') own.command = String(v).trim()
    else own[k] = Number(v)
  }
  const all = { ...(set.jobCheckByProject ?? {}) }
  if (Object.keys(own).length) all[key] = own
  else delete all[key]

  return { ...set, jobCheckByProject: all }
}

/** Where the job check in force comes from: this project's override, the default for all projects, or nowhere (off). */
export const jobCheckSource = (set: Settings, key: string): 'project' | 'all' | 'off' => {
  const own = key ? set.jobCheckByProject?.[key] : undefined
  if (own?.command !== undefined) return own.command.trim() ? 'project' : 'off'

  return set.jobCheck?.command?.trim() ? 'all' : 'off'
}

/** What the plan tool's `jobs` asks for, checked: nothing changes when `errors` is not empty. */
export type JobsRequest = {
  scope: JobScope
  patch: Partial<Record<keyof JobCheckConfig, string | number | undefined>>
  wake?: boolean
  test?: true | string[]
  /** The person's words of approval, quoted by the lead, for a command it sets or one that waits (0.45). */
  approvedBy?: string
  errors: string[]
}

/** The shortest interval a periodic check takes, in seconds: its timer looks once a minute. */
export const MIN_INTERVAL_SEC = 60

/** Checks the plan tool's `jobs` object (scope, command, intervalSec, timeoutMs, wake, test) against what the Settings group accepts. */
export const parseJobsRequest = (raw: unknown): JobsRequest => {
  const r = raw && typeof raw === 'object' && !Array.isArray(raw) ? (raw as Record<string, unknown>) : {}
  const out: JobsRequest = { scope: 'project', patch: {}, errors: [] }
  if (raw !== undefined && r !== raw) out.errors.push('jobs must be an object, e.g. { command, intervalSec }.')
  if (r.scope !== undefined) {
    if (r.scope === 'project' || r.scope === 'all') out.scope = r.scope
    else out.errors.push('scope must be "project" (this project, the default) or "all".')
  }
  if (r.command !== undefined) {
    if (typeof r.command === 'string') out.patch.command = r.command.trim()
    else out.errors.push('command must be text ("" turns checks off).')
  }
  if (r.intervalSec !== undefined) {
    const n = r.intervalSec as number
    if (Number.isInteger(n) && (n === 0 || (n >= MIN_INTERVAL_SEC && n <= 86_400))) out.patch.intervalSec = n
    else out.errors.push(`intervalSec must be 0 (only when asked) or a whole number of seconds from ${MIN_INTERVAL_SEC} to 86400: periodic checks look once a minute.`)
  }
  if (r.timeoutMs !== undefined) {
    if (Number.isInteger(r.timeoutMs) && (r.timeoutMs as number) >= 1000 && (r.timeoutMs as number) <= 120_000) out.patch.timeoutMs = r.timeoutMs as number
    else out.errors.push('timeoutMs must be a whole number from 1000 to 120000.')
  }
  if (r.wake !== undefined) {
    if (typeof r.wake === 'boolean') out.wake = r.wake
    else out.errors.push('wake must be true or false.')
  }
  if (r.approvedBy !== undefined) {
    const quote = typeof r.approvedBy === 'string' ? r.approvedBy.trim().slice(0, 120) : ''
    if (quote) out.approvedBy = quote
    else out.errors.push('approvedBy must be a short quote of the person\'s approval in this chat.')
  }
  if (r.test !== undefined && r.test !== false) {
    if (r.test === true) out.test = true
    else if (Array.isArray(r.test) && r.test.every(x => typeof x === 'string')) out.test = r.test as string[]
    else out.errors.push('test must be true (the plan\'s jobs) or a list of job ids.')
  }

  return out
}

/** "every 15 min", "every 90 s" or "on demand" (only when asked). */
export const everyText = (sec: number): string => (sec <= 0 ? 'on demand' : sec % 60 ? `every ${sec} s` : `every ${sec / 60} min`)

/** The job check in force, as the plan tool answers: where it comes from, the command, how often, the time limit, and waking. */
export const jobConfigText = (set: Settings, key: string): string => {
  const src = jobCheckSource(set, key)
  const wake = `wake ${set.jobWake === false ? 'off' : 'on'}`
  const waiting = pendingJobs(set, key).map(
    p => `Waits for the person's OK, not run until then (${p.scope === 'project' ? 'this project' : 'all projects'}): ${p.command}\nThey Allow it in Settings → Cluster jobs, or you pass jobs.approvedBy with their words of approval in this chat.`,
  )
  if (src === 'off') return [`Job checks are off for this project (no command set); ${wake}.`, ...waiting].join('\n')
  const cfg = effectiveJobCheck(set, key)
  const by = approvalText(set.jobApprovedBy?.[jobScopeKey(src, key)])

  return [`Job checks (${src === 'project' ? 'this project' : 'all projects'}): ${cfg.command}${by ? ` (${by})` : ''}`, `${everyText(cfg.intervalSec)}, gives up after ${Math.round(cfg.timeoutMs / 1000)} s, ${wake}.`, ...waiting].join('\n')
}

// --- Approving a job check command the lead set (0.45) -------------------------------------------------------------
// A command the lead sets through the plan tool runs outside Claude Code's own Bash permissions, so it is kept apart, in
// jobPending, and never runs until the person allows it in the pane, the lead quotes their approval (approvedBy), or
// auto-approve is on. Commands in jobCheck and jobCheckByProject are approved: the person typed them, allowed them, or they
// were stored before 0.45.

/** Where a scope's approval lives: '*' for all projects, else the project's key. */
export const jobScopeKey = (scope: JobScope, key: string): string => (scope === 'all' || !key ? '*' : key)

/** Commands the lead set that wait for the person, for this project and for all projects, this project's first. */
export const pendingJobs = (set: Settings, key: string): { scope: JobScope; sk: string; command: string; at?: string }[] =>
  (key ? [key, '*'] : ['*']).flatMap(sk => {
    const p = set.jobPending?.[sk]
    return p?.command ? [{ scope: (sk === '*' ? 'all' : 'project') as JobScope, sk, command: p.command, ...(p.at ? { at: p.at } : {}) }] : []
  })

/** The waiting command that would be in force here once allowed: this project's, or all projects' when this project has none of its own. */
export const pendingInForce = (set: Settings, key: string) =>
  pendingJobs(set, key).find(p => p.scope === 'project' || set.jobCheckByProject?.[key]?.command === undefined)

/** Settings with a scope's waiting command set, or removed (undefined). */
export const withJobPending = (set: Settings, sk: string, command: string | undefined, at?: string): Settings => {
  const all = { ...(set.jobPending ?? {}) }
  if (command) all[sk] = { command, ...(at ? { at } : {}) }
  else delete all[sk]
  const { jobPending: _, ...rest } = set

  return Object.keys(all).length ? { ...rest, jobPending: all } : rest
}

/** Settings with who approved a scope's command (AUTO_APPROVER or the person's quoted words), or nobody named (undefined). */
export const withJobApprovedBy = (set: Settings, sk: string, by: string | undefined): Settings => {
  const all = { ...(set.jobApprovedBy ?? {}) }
  if (by) all[sk] = by
  else delete all[sk]
  const { jobApprovedBy: _, ...rest } = set

  return Object.keys(all).length ? { ...rest, jobApprovedBy: all } : rest
}

/** "approved by auto-approve", "approved from chat: "yes"", or '' for a command the person typed or allowed. */
export const approvalText = (by: string | undefined): string => (!by ? '' : by === AUTO_APPROVER ? `approved by ${AUTO_APPROVER}` : `approved from chat: "${by}"`)

/** How long ago, in a few words: "just now", "4 min ago", "2 h ago", "3 d ago". */
export const agoText = (iso: string | undefined, now: number): string => {
  const t = iso ? Date.parse(iso) : NaN
  if (!Number.isFinite(t)) return ''
  const min = Math.max(0, Math.round((now - t) / 60_000))
  if (min < 1) return 'just now'
  if (min < 60) return `${min} min ago`
  const h = Math.round(min / 60)

  return h < 48 ? `${h} h ago` : `${Math.round(h / 24)} d ago`
}

/**
 * A step's jobs in one short badge: `job 482910 R` for one; `jobs 2R 1PD` for several, unchecked ones as `?`; `3 jobs`
 * before any check. `bad` when one failed (FAIL, OOM, TO, CA…), `running` when one runs and none failed.
 */
export const jobsBadge = (ids: readonly string[], health: JobHealthState): { text: string; bad: boolean; running: boolean } => {
  const states = ids.map(id => health.jobs[id])
  const bad = states.some(s => s?.bad)
  const running = !bad && states.some(s => s?.badge === 'R')
  if (ids.length === 1) return { text: `job ${ids[0]}${states[0] ? ` ${states[0].badge}` : ''}`, bad, running }
  if (states.every(s => !s)) return { text: `${ids.length} jobs`, bad, running }
  const counts = new Map<string, number>()
  for (const s of states) counts.set(s?.badge ?? '?', (counts.get(s?.badge ?? '?') ?? 0) + 1)

  return { text: `jobs ${[...counts].map(([b, n]) => `${n}${b}`).join(' ')}`, bad, running }
}

/** When the jobs were last checked, and whether that check failed: "checked 4 min ago", "not checked yet", "check failed 2 min ago: …". */
export const jobsCheckedText = (health: JobHealthState, now: number): string => {
  if (!health.checkedAt) return 'not checked yet'
  const ago = agoText(health.checkedAt, now)
  if (health.routeDown) return `${routeDownText(health, now)} (failed ${ago}: ${health.error ?? 'no connection'})`

  return health.stale ? `check failed ${ago}: ${health.error ?? 'unknown error'}; states are from before` : `checked ${ago}`
}

/** Badges of a job that has ended: completed, failed in some way, or gone from the queue. */
export const ENDED_BADGES = new Set(['CD', 'FAIL', 'OOM', 'TO', 'CA', 'NF', 'PR', 'gone'])
export const jobEnded = (st: JobStatus | undefined): boolean => !!st && ENDED_BADGES.has(st.badge)

/** The job ids a periodic check still asks about: those of unfinished steps whose last known state has not ended. */
export const jobsToWatch = (list: readonly Step[], health: JobHealthState): string[] => activeJobIds(list).filter(id => !jobEnded(health.jobs[id]))

const ROUTE_RE = /vpn (is )?(down|off)|could not resolve|name or service not known|nodename nor servname|timed out|timeout|no route to host|network is unreachable|connection refused|connection closed|connection reset|host is down|kex_exchange_identification|broken pipe|port 22/i

/** A failed check that says the way to the cluster is down (VPN off, no network): ssh exits 255, or a connection error. */
export const isRouteError = (error: string | undefined, exitCode?: number): boolean => exitCode === 255 || ROUTE_RE.test(error ?? '')

/** Minutes to wait after the n-th route failure in a row: 5, 10, 20, 40, 80, then 120 at most. */
export const backoffMin = (fails: number): number => Math.min(120, 5 * 2 ** Math.max(0, fails - 1))

/**
 * Unfinished steps whose jobs have all ended, not yet told (O14): its key (step and job set, so a new job set is told
 * again) and the line for the chat, "All jobs of [s2] ended: 2 CD, 1 FAIL."
 */
export const endedSteps = (list: readonly Step[], health: JobHealthState, told: readonly string[]): { id: string; key: string; text: string }[] =>
  list.flatMap(s => {
    if (s.group || s.status === 'done') return []
    const ids = (s.links?.jobs ?? []).filter(validJobId)
    if (ids.length === 0 || !ids.every(id => jobEnded(health.jobs[id]))) return []
    const key = `${s.id}:${[...ids].sort().join(',')}`
    if (told.includes(key)) return []
    const counts = new Map<string, number>()
    for (const id of ids) counts.set(health.jobs[id]!.badge, (counts.get(health.jobs[id]!.badge) ?? 0) + 1)

    return [{ id: s.id, key, text: `All jobs of [${s.id}] ended: ${[...counts].map(([b, n]) => `${n} ${b}`).join(', ')}.` }]
  })

/** The route-down line: "route down, next try in 8 min" (or "next try now" once due). */
export const routeDownText = (health: JobHealthState, now: number): string => {
  if (!health.routeDown) return ''
  const left = Math.ceil((Date.parse(health.routeDown.nextAt) - now) / 60_000)

  return left > 0 ? `route down, next try in ${left} min` : 'route down, next try now'
}

export type LinkField = keyof StepLinks

/** A step's links with one field set from what the person typed: lists split at commas or spaces (job ids must be valid), empty clears it. */
export const withLinkField = (links: StepLinks | undefined, field: LinkField, raw: string): { links: StepLinks | undefined; dropped: string[] } => {
  const next: Record<string, unknown> = { ...(links ?? {}) }
  const dropped: string[] = []
  if (field === 'jobs' || field === 'refs') {
    const items = raw.split(/[\s,]+/).filter(Boolean)
    const kept = field === 'jobs' ? items.filter(id => validJobId(id) || (dropped.push(id), false)) : items
    next[field] = kept.length ? kept : undefined
  } else {
    next[field] = raw.trim() || undefined
  }

  return { links: cleanLinks(next), dropped }
}

/** The person ticks or unticks one step a step waits on: the new list, or why not (itself, its own parts, or a loop). */
export const toggleDep = (list: readonly Step[], id: string, dep: string): { deps?: string[]; error?: string } => {
  const s = list.find(x => x.id === id)
  if (!s || dep === id || !list.some(x => x.id === dep)) return { error: `${dep} is not another step of this plan.` }
  if (dep.startsWith(`${id}.`) || id.startsWith(`${dep}.`)) return { error: `${id} cannot wait on its own group or parts.` }
  const had = s.dependsOn ?? []
  const deps = had.includes(dep) ? had.filter(d => d !== dep) : [...had, dep]
  const trial = list.map(x => (x.id === id ? { ...x, dependsOn: deps.length ? deps : undefined } : x))
  if (!had.includes(dep) && validateDeps(trial).warnings.some(w => w.includes('cycle'))) return { error: `${id} cannot wait on ${dep}: ${dep} already waits on ${id}, directly or through other steps.` }

  return { deps: deps.length ? deps : undefined }
}

export type LinkFrom = LinkFromMap

/** What a helper message added to a step's links, by field and sender (O13 capture; shown as "← t21" in the pane). */
export const capturedFields = (prev: StepLinks | undefined, next: StepLinks | undefined, from: string, had: LinkFrom | undefined): LinkFrom | undefined => {
  const out: LinkFrom = { ...(had ?? {}) }
  for (const f of ['branch', 'worktree', 'helper', 'report'] as const) {
    if (next?.[f] && next[f] !== prev?.[f]) out[f] = { from, value: next[f]! }
  }
  for (const f of ['jobs', 'refs'] as const) {
    const added = (next?.[f] ?? []).filter(x => !(prev?.[f] ?? []).includes(x))
    if (added.length === 0) continue
    const kept = had?.[f]?.from === from && Array.isArray(had[f]!.value) ? (had[f]!.value as string[]) : []
    out[f] = { from, value: [...kept, ...added.filter(x => !kept.includes(x))] }
  }

  return Object.keys(out).length ? out : undefined
}

/** The helper a link (or one item of a list link) came from, while it still holds what the helper sent. */
export const linkSource = (s: Step, field: LinkField, item?: string): string | undefined => {
  const got = s.linkFrom?.[field]
  if (!got) return undefined
  if (Array.isArray(got.value)) return item !== undefined && got.value.includes(item) && s.links?.[field]?.includes(item as never) ? got.from : undefined

  return s.links?.[field] === got.value ? got.from : undefined
}
