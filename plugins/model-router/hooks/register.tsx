// The model-router mod: plan tool, routing of tagged Agent calls, cost accounting, rules delivery and the pane.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Hook, ModelUsage, Register } from 'claude-code'

import type { CostView, Effort, EffortSwitch, HelperChoice, HelperPick, HelperState, HelperTotals, HelperUsage, HistoryEntry, JobStatus, Lifetime, ModelNews, ModelNote, ModelsReport, PersistedPlan, PlanNode, PlanSummary, Proposal, Rung, Settings, Step, StepDraft, StepKnown, Tier, Totals, Usage, Verdict, Where } from '../types'
import {
  EMPTY_HELPER,
  EMPTY_USAGE,
  PANE,
  PLAN_TOOL,
  SKILL_TAG,
  STATUS_GLYPH,
  STEP_TAG,
  addHelperTotals,
  addUsage,
  applyDraft,
  asHelperEffort,
  asHelperUsage,
  asScriptPath,
  asVerdict,
  baseRung,
  costOf,
  depthOf,
  descendantsOf,
  draftCount,
  effortOfTemplate,
  compareVersions,
  expandIds,
  flattenPlan,
  NO_PLAN,
  unknownIdsText,
  fmtCost,
  fmtTok,
  fmtUsd,
  genomeNote,
  fitEffort,
  modelEfforts,
  helperFacts,
  helperGain,
  helperItems,
  helperLine,
  helperList,
  helperName,
  helperOrder,
  helperPickFor,
  helperProviders,
  helperRungLabel,
  helperSuggestions,
  helperTierDiffers,
  helperTierNames,
  helperTierRung,
  helperTotalsOf,
  helpersOff,
  helperEffective,
  hereNeeds,
  isDelegated,
  isHelperRun,
  isSetupHeavy,
  isTemplateName,
  isTier,
  kindStats,
  kindsOf,
  knownChanges,
  knownModels,
  knownOf,
  learnedHelpers,
  autoRungs,
  exploreBusy,
  exploreRungs,
  leavesOf,
  mergeSettings,
  modelsChecked,
  modelWarnings,
  modelHint,
  modelOf,
  moveHelper,
  newStep,
  helpersLive,
  noHelperCli,
  nextRung,
  atCeiling,
  isAllowedRung,
  addRung,
  addableRungs,
  addedLabels,
  ladderOf,
  ladderProblems,
  ladderText,
  outsideBounds,
  parseRung,
  removeRung,
  toggleRungOff,
  withLadder,
  normKind,
  offeredModels,
  orderIsCustom,
  parseHelperConfig,
  parseModelsCache,
  parseList,
  parsePrice,
  pickSource,
  planText,
  priceOf,
  rollupOf,
  runSpan,
  samePick,
  settleGroups,
  setHelperConfig,
  stepChangeNote,
  trimDraft,
  VERSION,
  rungLabel,
  rungStats,
  runsOn,
  suggestions,
  templateLabel,
  templateOfRung,
  templateRung,
  verdictLine,
  withoutZeroUsage,
  asReason,
  directAvailable,
  fallbackLine,
  healthChecks,
  healthLine,
  helperMode,
  helperModeOf,
  helperRuleSig,
  historyLine,
  liveProviders,
  logFileName,
  logLine,
  oldLogFiles,
  planFallbacks,
  reportFileName,
  reportMarkdown,
  asModelNews,
  cardModelLine,
  checkProposals,
  dayOf,
  hasModelsJson,
  modelCheckLines,
  modelsAskNote,
  newModelsCard,
  notedNew,
  parseModelsReport,
  providerLabel,
  reportChecked,
  reportWarnings,
  staleProviders,
  toAsk,
  applyPreset,
  presetOf,
  stepOpen,
  tiersSummary,
  whereLabel,
} from './logic'
import { CHECK_TIMEOUT_MS, UPDATING_URL, afterCheck, changelogUrl, dueForCheck, guideUrl, isDevInstall, isNewer, manifestUrl, updateRequest, versionOfManifest } from './update'
import type { UpdateState } from './update'
import { TAGS, checkNote, findNote, mergeNotes, normId, parseNotesFile } from './notes'
import { activeJobIds, asDeps, jobConfigText, parseJobsRequest, asGate, cleanLinks, effectiveJobCheck, extractHcLinks, formatJobSummary, gatePrompt, gateStateText, isLeadGate, AUTO_APPROVER, isBlocked, backoffMin, endedSteps, capturedFields, isGated, isRouteError, linkSource, toggleDep, withLinkField, jobCheckSource, jobCommandFor, jobsBadge, jobsCheckedText, jobsToWatch, routeDownText, approvalText, everyText, jobScopeKey, pendingInForce, pendingJobs, withJobApprovedBy, withJobPending, mergeLinks, normPlanName, parseJobIds, parseJobOutput, parsePersistedPlan, planSummaryOf, projectKeyOf, unmetDeps, validateDeps, withJobCheck, isPlanRevision, mergePlanSteps, newestStamp, stampChanged } from './plans'
import type { JobScope, LinkField } from './plans'
import { defaultKindTags, kindList, kindTagsEdited, noteMapLine, runsNow, runsNowText, tagsOfKind, tierOfKind, toggleTag, trySuggestions, withKindTags } from './strengths'
import type { Try } from './strengths'
import { accountTagOf, carriesPlan, settingsFileOf, settingsFromFile } from './logic'
import type { SettingsFile } from './logic'
import type { Check, HelperAdvice, HelperMode, Learned, Suggestion } from './logic'
import { buildSnapshot, chatKeyOf, newsLines, oldStateFiles, snapshotKey } from './snapshot'
import type { RouterState } from './snapshot'
import { DEFAULT_SETTINGS, EFFORT_LIMITS, EFFORTS, MODELS, PRESETS, PRICES, SCOPE_NOTE, TIER_ORDER, TIER_USE } from './tiers'

// --- State: the session's (atoms) and what is remembered across sessions ($.store) --

const steps = atom({ plugin: 'model-router', key: 'steps' } as const, [])
const main = atom({ plugin: 'model-router', key: 'main' } as const, { usage: EMPTY_USAGE, cost: 0 })
const planStatus = atom({ plugin: 'model-router', key: 'planStatus' } as const, 'none')
const autoApprove = atom({ plugin: 'model-router', key: 'autoApprove' } as const, false)
const alwaysPlan = atom({ plugin: 'model-router', key: 'alwaysPlan' } as const, false)
const settings = atom({ plugin: 'model-router', key: 'settings' } as const, DEFAULT_SETTINGS)
const history = atom({ plugin: 'model-router', key: 'history' } as const, [])
const seenSkills = atom({ plugin: 'model-router', key: 'seenSkills' } as const, [])
const showSettings = atom({ plugin: 'model-router', key: 'showSettings' } as const, false)
const notes = atom({ plugin: 'model-router', key: 'notes' } as const, [])
const told = atom({ plugin: 'model-router', key: 'told' } as const, {})
const toldHelpers = atom({ plugin: 'model-router', key: 'toldHelpers' } as const, '')
const policySent = atom({ plugin: 'model-router', key: 'policy' } as const, {})
const delivery = atom({ plugin: 'model-router', key: 'delivery' } as const, { inChat: false, planDue: false })
const EMPTY_TOTALS: Totals = { mainCost: 0, agentCost: 0, mainEquivalent: 0, steps: 0, helper: EMPTY_HELPER }
const newLifetime = (): Lifetime => ({ ...EMPTY_TOTALS, since: new Date().toISOString(), plans: 0, byTier: { light: 0, standard: 0, deep: 0 } })
const chatTotals = atom({ plugin: 'model-router', key: 'chatTotals' } as const, EMPTY_TOTALS)
const planBase = atom({ plugin: 'model-router', key: 'planBase' } as const, { mainCost: 0 })
const costView = atom({ plugin: 'model-router', key: 'costView' } as const, 'plan')
const lifetime = atom({ plugin: 'model-router', key: 'lifetime' } as const, newLifetime())
const effortLog = atom({ plugin: 'model-router', key: 'effortLog' } as const, [])
const lastMain = atom({ plugin: 'model-router', key: 'lastMain' } as const, { context: 0 })
const ruleKinds = atom({ plugin: 'model-router', key: 'ruleKinds' } as const, [])
const genomeNoted = atom({ plugin: 'model-router', key: 'genomeNoted' } as const, [])
const draft = atom({ plugin: 'model-router', key: 'draft' } as const, {})
const showHelperPath = atom({ plugin: 'model-router', key: 'showHelperPath' } as const, false)
const showChecks = atom({ plugin: 'model-router', key: 'showChecks' } as const, false)
const inputNote = atom({ plugin: 'model-router', key: 'inputNote' } as const, { key: '', text: '' })
const helperCfg = atom({ plugin: 'model-router', key: 'helperCfg' } as const, { status: 'unknown', warnings: [] })
const showHealth = atom({ plugin: 'model-router', key: 'showHealth' } as const, false)
const reportNote = atom({ plugin: 'model-router', key: 'reportNote' } as const, '')
const modelNews = atom({ plugin: 'model-router', key: 'modelNews' } as const, { seen: {}, asked: [], proposals: [], dismissed: [], dismissedTries: [] })
const modelNotes = atom({ plugin: 'model-router', key: 'modelNotes' } as const, mergeNotes(undefined))
const modelFeedback = atom({ plugin: 'model-router', key: 'modelFeedback' } as const, {})
const showCardNotes = atom({ plugin: 'model-router', key: 'showCardNotes' } as const, false)
const showAllNotes = atom({ plugin: 'model-router', key: 'showAllNotes' } as const, false)
const showModelMap = atom({ plugin: 'model-router', key: 'showModelMap' } as const, false)
const editKindTags = atom({ plugin: 'model-router', key: 'editKindTags' } as const, '')
const paneView = atom({ plugin: 'model-router', key: 'paneView' } as const, { toggled: {} })
const showGlossary = atom({ plugin: 'model-router', key: 'showGlossary' } as const, false)
const glanceOpen = atom({ plugin: 'model-router', key: 'glanceOpen' } as const, false)
const glancePage = atom({ plugin: 'model-router', key: 'glancePage' } as const, 0)
const showCostDetails = atom({ plugin: 'model-router', key: 'showCostDetails' } as const, false)
const editOrder = atom({ plugin: 'model-router', key: 'editOrder' } as const, '')
const picking = atom({ plugin: 'model-router', key: 'picking' } as const, '')
/** The open terminal list's buttons (the picker, then its options) as last drawn, and the element holding the ring:
 * while the ring is on one of them, ↑ ↓ move it along the list instead of scrolling the pane. */
const pickNav = { keys: [] as string[], focused: '' }
const showHelperGrid = atom({ plugin: 'model-router', key: 'showHelperGrid' } as const, false)
const confirmReset = atom({ plugin: 'model-router', key: 'confirmReset' } as const, '')
const resetNote = atom({ plugin: 'model-router', key: 'resetNote' } as const, '')
const updates = atom({ plugin: 'model-router', key: 'updates' } as const, { dev: true, state: {} })
const updateNote = atom({ plugin: 'model-router', key: 'updateNote' } as const, '')
// True until the remembered state says otherwise, so the welcome never flashes for someone who has used the router.
const welcomeSeen = atom({ plugin: 'model-router', key: 'welcomeSeen' } as const, true)
// Active named persistent plan ('' = ephemeral) and per-project plan switcher state (O13).
const planName = atom({ plugin: 'model-router', key: 'planName' } as const, '')
const planRevision = atom({ plugin: 'model-router', key: 'planRevision' } as const, 0)
// The named plan's tombstones (step ids a replan removed, and when) and when its open/closed status last changed (0.45).
const planRemoved = atom({ plugin: 'model-router', key: 'planRemoved' } as const, {})
const planStatusAt = atom({ plugin: 'model-router', key: 'planStatusAt' } as const, 0)
const openPlans = atom({ plugin: 'model-router', key: 'openPlans' } as const, [])
const showPlans = atom({ plugin: 'model-router', key: 'showPlans' } as const, false)
// Closed saved plans of this project (the drawer's Closed list), whether it is open, and why a pane action was refused.
const closedPlans = atom({ plugin: 'model-router', key: 'closedPlans' } as const, [])
const showClosed = atom({ plugin: 'model-router', key: 'showClosed' } as const, false)
const plansNote = atom({ plugin: 'model-router', key: 'plansNote' } as const, '')
// Editing a step's waits or links in its details (one step at a time), and the one-line answer under it (a refusal, "copied").
const editingDeps = atom({ plugin: 'model-router', key: 'editingDeps' } as const, '')
const editingLinks = atom({ plugin: 'model-router', key: 'editingLinks' } as const, '')
const stepNote = atom({ plugin: 'model-router', key: 'stepNote' } as const, { id: '', text: '', bad: false })
const jobHealth = atom({ plugin: 'model-router', key: 'jobHealth' } as const, { jobs: {} })
// Settings → Cluster jobs (O15): the scope being edited ('' = the one in force), the Test button's result, and whether
// /router jobs asked for the group (it is shown then even with no jobs and nothing set).
const jobScope = atom({ plugin: 'model-router', key: 'jobScope' } as const, '')
const jobTest = atom({ plugin: 'model-router', key: 'jobTest' } as const, { running: false, ok: false, text: '', ran: '', raw: '' })
// What the lead changed in Cluster jobs through the plan tool (0.43), said in Settings until the person changes something there.
const jobsLead = atom({ plugin: 'model-router', key: 'jobsLead' } as const, '')
const jobsAsked = atom({ plugin: 'model-router', key: 'jobsAsked' } as const, false)
// What happened to a hand edit of settings.json (O15), said once in Settings.
const mirrorNote = atom({ plugin: 'model-router', key: 'mirrorNote' } as const, '')
// Whether this account shares its settings with the machine's other Claude accounts (0.45; kept in its store).
const shareSettings = atom({ plugin: 'model-router', key: 'shareSettings' } as const, true)
const projectInfo = { key: '', root: '' }
let jobCheckBusy = false
// The periodic job check's timer (O14), and whether the main chat is in a turn (a wake then waits as a note).
let jobTimer: { cancel: () => void } | undefined
const JOB_TICK_MS = 60_000
let leadBusy = false

const STORE = { mirrorAt: 'mirrorAt', auto: 'autoApprove', always: 'alwaysPlan', settings: 'settings', history: 'history', lifetime: 'lifetime', effortLog: 'effortLog', genome: 'genomeNoted', modelNews: 'modelNews', welcome: 'welcomeSeen', update: 'update', share: 'shareSettings' }
const EFFORT_LOG_CAP = 200
const HISTORY_CAP = 500

// What the router saw in this load, for the plan tool's status check.
const diag = { turns: 0, appends: 0, composes: 0, composeSeen: 0, lastError: '' }
// Whether this module registered its prompt.compose and session.compact hooks (the composeHooks option), and whether
// this load already looked for them being sent past it (0.45).
let composeHooksOn = true
let composeLooked = false

// The surface the chat started on, for the log and the report.
let surfaceNow: string | undefined

// --- The log: one JSON object per line, a file a day, under <config base>/model-router/log ---------
//
// Never prompts, briefs, file contents, titles or why-texts: only ids, tiers, models, verdicts, usage, reasons and errors.

const LOG_DAYS = 14

async function logDir($: EngineInterface) {
  const base = await configBase($)
  const tag = await accountTag($)

  // Another Claude account on this machine logs into its own folder (log/<tag>), so a report reads one account.
  return base ? `${base}/model-router/log${tag ? `/${tag}` : ''}` : undefined
}

/**
 * This Claude account's tag for the router's own files (accountTagOf): '' for the default account, so its files keep
 * their names. Found once per module load.
 */
let accountTagCache: string | undefined

/**
 * A helper chat: Claude Code started by herdr-delegate for a lead, working to a brief (MODEL_ROUTER_HELPER set, 0.45).
 * There the router keeps no plan: it loads none of the project's saved plans, saves none, takes no links from <hc>
 * messages and sends no planning rules; subagents are still routed. Found at each session start.
 */
let helperChat = false
const isHelperChat = async ($: EngineInterface) => {
  try {
    const v = ((await $.env.get('MODEL_ROUTER_HELPER')) ?? '').trim()

    return v !== '' && v !== '0' && v.toLowerCase() !== 'false'
  } catch {
    return false
  }
}
async function accountTag($: EngineInterface): Promise<string> {
  if (accountTagCache !== undefined) return accountTagCache
  try {
    const home = (await $.env.get('HOME')) ?? (await $.env.get('USERPROFILE'))
    accountTagCache = accountTagOf(await $.env.get('CLAUDE_CONFIG_DIR'), home?.replace(/[\\/]+$/, ''))
  } catch {
    // No environment to read: the default account's names.
    accountTagCache = ''
  }

  return accountTagCache
}

/** Appends one event to today's log file. Never throws: a failure is kept in the status check only. */
async function logEvent($: EngineInterface, ev: string, fields: Record<string, unknown> = {}) {
  try {
    if (!(await read($, settings)).log) return
    const dir = await logDir($)
    if (!dir) return
    const line = logLine(ev, fields)
    const path = `${dir}/${logFileName(new Date())}`
    // The fs API has no append: the day file is read and written whole, one writer at a time.
    await locked(`log:${path}`, async () => {
      const was = (await readText($, path)) ?? ''
      await $.fs.write(path, `${was}${line}\n`)
    })
  } catch (err) {
    diag.lastError = `log: ${String(err).slice(0, 200)}`
  }
}

/** A caught error: kept for the status check and written to the log. */
async function fault($: EngineInterface, where: string, err: unknown) {
  const message = String(err).slice(0, 200)
  diag.lastError = `${where}: ${message}`
  await logEvent($, 'error', { where, message })
}

/** Deletes log files older than 14 days (the fs API has no delete: rm, best effort). */
async function pruneLogs($: EngineInterface) {
  try {
    const dir = await logDir($)
    if (!dir) return
    let names: string[]
    try {
      names = (await $.fs.list(dir)).filter(x => x.kind === 'file').map(x => x.name)
    } catch {
      return
    }
    const old = oldLogFiles(names, new Date(), LOG_DAYS)
    if (old.length) await $.process.run(['rm', '-f', '--', ...old.map(n => `${dir}/${n}`)], { timeoutMs: 10_000 })
  } catch (err) {
    await fault($, 'prune-logs', err)
  }
}

// --- The state file for the Herdr view: <config base>/model-router/state/<chat>.json -------------------
//
// Short display strings of the plan and the money, so a Herdr mod can show them in a scrollable pane. Written only when
// ~/.config/herdr-app exists (checked at the chat's start), at most once a second, and only when something changed.

const chatKey = atom({ plugin: 'model-router', key: 'chatKey' } as const, '')
const STATE_EVERY_MS = 1000
const state = { on: false, cwd: '', last: 0, key: '', timer: false }

const stateDir = async ($: EngineInterface) => {
  const base = await configBase($)

  return base ? `${base}/model-router/state` : undefined
}

/** At a chat's start: is Herdr here, which chat is this, and clear out files of chats older than two days. Never throws. */
async function startState($: EngineInterface, e: { cwd?: string; sessionId?: unknown }) {
  try {
    state.on = false
    state.last = 0
    state.key = ''
    state.cwd = e.cwd ?? ''
    const base = await configBase($)
    if (!base || !(await $.fs.exists(`${base}/herdr-app`))) return
    state.on = true
    if (!(await read($, chatKey))) {
      const key = chatKeyOf(e.sessionId, () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`)
      await update($, chatKey, () => key)
    }
    const dir = await stateDir($)
    if (!dir) return
    const names = (await $.fs.list(dir)).filter(x => x.kind === 'file').map(x => x.name)
    const files = await Promise.all(names.map(async name => {
      try {
        return { name, at: (JSON.parse(String(await $.fs.read(`${dir}/${name}`))) as { at?: string }).at }
      } catch {
        return { name }
      }
    }))
    const old = oldStateFiles(files, new Date())
    if (old.length) await $.process.run(['rm', '-f', '--', ...old.map(n => `${dir}/${n}`)], { timeoutMs: 10_000 })
  } catch (err) {
    diag.lastError = `state: ${String(err).slice(0, 200)}`
  }
}

/** Writes the state file when what it shows has changed: at most once a second (a change inside that second is written at its end). Never throws. */
async function publishState($: EngineInterface) {
  try {
    if (!state.on || !(await read($, settings)).herdrView) return
    const wait = state.last + STATE_EVERY_MS - Date.now()
    if (wait > 0) {
      if (!state.timer && typeof setTimeout === 'function') {
        state.timer = true
        setTimeout(() => {
          state.timer = false
          void publishState($)
        }, wait)
      }

      return
    }
    const dir = await stateDir($)
    const key = await read($, chatKey)
    if (!dir || !key) return
    const set = await read($, settings)
    const hs = await read($, helperCfg)
    const checks = healthChecks({ set, st: hs, rules: (await read($, delivery)).inChat && (await read($, toldHelpers)) === helperRuleSig(set) })
    const health = healthLine(set, checks, hs.status, liveProviders(set))
    const snap: RouterState = buildSnapshot({
      router: VERSION,
      chat: key,
      cwd: state.cwd,
      at: new Date(),
      status: await read($, planStatus),
      planName: (await read($, planName)) || undefined,
      health: { ok: health.ok, text: health.text },
      list: await read($, steps),
      set,
      learned: await learnedOf($),
      main: await read($, main),
      planBaseCost: (await read($, planBase)).mainCost,
      totals: await read($, chatTotals),
      jobs: await read($, jobHealth),
      news: newsLines(newModelsCard({ news: await read($, modelNews), notes: await read($, modelNotes), report: hs.report, cache: hs.models, cfg: hs.status === 'ready' ? hs.config : undefined, set, today: dayOf(new Date()) })),
    })
    const same = snapshotKey(snap)
    if (same === state.key) return
    state.key = same
    state.last = Date.now()
    // One line, so the Herdr view can read the newest files in one command, here or on another machine.
    await $.fs.write(`${dir}/${key}.json`, `${JSON.stringify(snap)}\n`)
  } catch (err) {
    diag.lastError = `state: ${String(err).slice(0, 200)}`
  }
}

/** The last `n` lines of the log, across the newest files. */
async function lastLogLines($: EngineInterface, n = 100) {
  const dir = await logDir($)
  if (!dir) return []
  let names: string[] = []
  try {
    names = (await $.fs.list(dir)).filter(x => x.kind === 'file' && /^\d{4}-\d{2}-\d{2}\.jsonl$/.test(x.name)).map(x => x.name).sort()
  } catch {
    names = [logFileName(new Date())]
  }
  const out: string[] = []
  for (const name of names.reverse()) {
    const text = await readText($, `${dir}/${name}`)
    if (!text) continue
    out.unshift(...text.split('\n').filter(Boolean))
    if (out.length >= n) break
  }

  return out.slice(-n)
}

// Nothing is written to the store before what it holds has been read: a write that raced
// ahead of the load would put the defaults over the remembered values.
let loading: Promise<boolean> | undefined

/** Resolves once the remembered state is loaded (loading it if need be); false when loading failed, so nothing may be written. */
function ready($: EngineInterface) {
  loading ??= loadRemembered($).then(
    () => true,
    err => {
      void fault($, 'load', err)
      loading = undefined

      return false
    },
  )

  return loading
}

// Read-modify-write of one stored value runs one at a time.
const locks = new Map<string, Promise<unknown>>()
function locked<T>(key: string, fn: () => Promise<T>): Promise<T> {
  const run = (locks.get(key) ?? Promise.resolve()).then(fn)
  locks.set(key, run.catch(() => undefined))

  return run
}

// Settings, auto-approve and always-plan are also kept in a file outside the store, which a new store file (re-adding
// the marketplace) would otherwise lose, and through which the Claude accounts of one machine share them (0.45).
// Shared (the default): ~/.config/model-router/settings.json holds the shared settings and, under `accounts`, each
// account's own part (helper orders, per-kind helpers, helpers.py's path: AccountSettings); another account's write is
// read like a hand edit, but only the shared part and this account's own entry are taken. Not shared: the account's
// own file settings-<key>.json, read whole. Before 0.45 every account wrote the whole settings to settings.json and,
// since 0.37, read the others' writes as its own hand edits, so each took the other's helper order too.
const MIRROR_DIR = '.config/model-router'

/** This account's key in the settings file: `default` (~/.claude) or its tag (accountTag). */
const accountKey = async ($: EngineInterface) => (await accountTag($)) || 'default'

/** Whether this account shares its settings with the machine's other Claude accounts (on unless switched off here). */
const sharing = async ($: EngineInterface) => (await $.store.get(STORE.share)) !== false

/** The settings file's name for this account: settings.json while shared, else settings-<key>.json. */
async function mirrorName($: EngineInterface, shared?: boolean) {
  return (shared ?? (await sharing($))) ? 'settings.json' : `settings-${await accountKey($)}.json`
}

async function mirrorPath($: EngineInterface, shared?: boolean) {
  const home = (await $.env.get('HOME')) ?? (await $.env.get('USERPROFILE'))

  return home ? `${home.replace(/[\\/]+$/, '')}/${MIRROR_DIR}/${await mirrorName($, shared)}` : undefined
}

/** The settings file as Settings name it: ~/.config/model-router/<name>. */
const mirrorShown = async ($: EngineInterface) => `~/${MIRROR_DIR}/${await mirrorName($)}`

type Mirror = SettingsFile

/** The file's text and what it says: `bad` when there is text that is not a JSON object. */
async function readMirrorRaw($: EngineInterface, shared?: boolean): Promise<{ raw?: string; file?: Mirror; bad: boolean }> {
  const path = await mirrorPath($, shared)
  const raw = path ? await readText($, path) : undefined
  if (raw === undefined) return { bad: false }
  try {
    const parsed = JSON.parse(raw) as Mirror
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? { raw, file: parsed, bad: false } : { raw, bad: true }
  } catch {
    return { raw, bad: true }
  }
}

async function readMirror($: EngineInterface, shared?: boolean): Promise<Mirror | undefined> {
  try {
    return (await readMirrorRaw($, shared)).file
  } catch {
    return undefined
  }
}

async function writeMirror($: EngineInterface) {
  try {
    const path = await mirrorPath($)
    if (!path) return
    await locked('mirror', async () => {
      // Another session may have changed them since this one last looked: the file follows the store.
      await syncShared($)
      const shared = await sharing($)
      const key = await accountKey($)
      const { raw, file, bad } = await readMirrorRaw($, shared)
      const body = settingsFileOf(await read($, settings), { autoApprove: await read($, autoApprove), alwaysPlan: await read($, alwaysPlan) }, key, shared, file)
      // A hand edit that is not valid JSON is kept beside the file before the router's form replaces it.
      if (bad && raw !== undefined) {
        await $.fs.write(`${path}.unreadable`, raw)
        const name = await mirrorName($, shared)
        await update($, mirrorNote, () => `${name} was not valid JSON, so it was not read; your text is kept in ${name}.unreadable and the file holds these settings again.`)
        await logEvent($, 'mirror-unreadable', { kept: true })
      }
      // Nothing to change, nothing written: when the file already says this in the router's form (whoever wrote it), it
      // stays, so two accounts that agree do not rewrite it for each other at every turn.
      const unchanged = !bad && raw === `${JSON.stringify({ ...body, by: file?.by }, null, 2)}\n`
      if (!unchanged) await $.fs.write(path, `${JSON.stringify(body, null, 2)}\n`)
      // The file's time as this account last saw it: a later time is someone else's change (a hand edit or another
      // account's write).
      await $.store.set(STORE.mirrorAt, (await mirrorTime($)) ?? Date.now())
    })
  } catch (err) {
    await fault($, 'mirror', err)
  }
}

/** The mirror file's modification time in ms, or undefined (no home, no file, or no listing). */
async function mirrorTime($: EngineInterface): Promise<number | undefined> {
  try {
    const path = await mirrorPath($)
    if (!path) return undefined
    const cut = path.lastIndexOf('/')
    const hit = (await $.fs.list(path.slice(0, cut))).find(x => x.name === path.slice(cut + 1))

    return typeof hit?.mtimeMs === 'number' ? hit.mtimeMs : undefined
  } catch {
    return undefined
  }
}

/**
 * O15: the settings file changed since this account last wrote or read it (more than a second later: an edit by hand,
 * or another Claude account's write while shared) is read into the store and then written back in the router's form
 * when that changes anything. Only the shared part and this account's own entry are taken (settingsFromFile). Checked
 * when a chat starts, at each turn and when Settings open. A file that is not valid JSON is not read (said in Settings)
 * and kept as <name>.unreadable when the router next writes. Never throws.
 */
async function adoptNewerMirror($: EngineInterface): Promise<boolean> {
  try {
    const t = await mirrorTime($)
    if (t === undefined) return false
    const at = await $.store.get(STORE.mirrorAt)
    const shared = await sharing($)
    const key = await accountKey($)
    // No time kept yet (an older version wrote the file): this file is the baseline, not an edit. Versions before 0.37
    // never wrote a project's job check there (no way to set one), so one the store lacks is a hand edit (O15): read it.
    if (typeof at !== 'number') {
      await $.store.set(STORE.mirrorAt, t)
      const m = await readMirror($)
      const fileSet = m?.settings && typeof m.settings === 'object' ? mergeSettings(m.settings) : undefined
      const cur = await read($, settings)
      const fresh = Object.entries(fileSet?.jobCheckByProject ?? {}).filter(([k, v]) => v.command?.trim() && !cur.jobCheckByProject?.[k])
      if (fresh.length === 0) return false
      // Straight to the store: this runs while the remembered state loads, before editSettings may.
      await locked('settings', async () => {
        const base = mergeSettings(((await $.store.get(STORE.settings)) as Partial<Settings> | undefined) ?? cur)
        const next = { ...base, jobCheckByProject: { ...(base.jobCheckByProject ?? {}), ...Object.fromEntries(fresh) } }
        await $.store.set(STORE.settings, next)
        await update($, settings, () => next)
      })
      const shown = await mirrorShown($)
      await update($, mirrorNote, () => `Read the cluster job settings from your edit of ${shown}.`)
      await logEvent($, 'mirror-read', { jobsOnly: true })
      await writeMirror($)
      return true
    }
    if (t <= at + 1000) return false
    await $.store.set(STORE.mirrorAt, t)
    const { file: m, bad } = await readMirrorRaw($, shared)
    if (!m) {
      if (bad) {
        const name = await mirrorName($, shared)
        await update($, mirrorNote, () => `${name} was edited but is not valid JSON, so it was not read; Settings here are unchanged.`)
        await logEvent($, 'mirror-unreadable')
      }
      return false
    }
    let changed = false
    await locked('settings', async () => {
      if (!m.settings || typeof m.settings !== 'object') return
      const cur = mergeSettings(((await $.store.get(STORE.settings)) as Partial<Settings> | undefined) ?? (await read($, settings)))
      const next = settingsFromFile(m, key, shared, cur)
      if (JSON.stringify(next) === JSON.stringify(cur)) return
      changed = true
      await $.store.set(STORE.settings, next)
      await update($, settings, () => next)
    })
    if (await takeSwitches($, m)) changed = true
    // Another account's write while shared is no edit of the person's: taken quietly (the log says so).
    const fromOther = shared && typeof m.by === 'string' && m.by !== key
    if (changed && !fromOther) {
      const shown = await mirrorShown($)
      await update($, mirrorNote, () => `Read your edit of ${shown}.`)
    }
    await logEvent($, fromOther ? 'mirror-sync' : 'mirror-read', changed ? {} : { same: true })
    await writeMirror($)

    return changed
  } catch (err) {
    await fault($, 'mirror', err)
    return false
  }
}

/** Auto-approve and always-plan from a settings file, where it says them and they differ: whether either changed. */
async function takeSwitches($: EngineInterface, m: Mirror) {
  let changed = false
  const auto = m.autoApprove
  if (typeof auto === 'boolean' && auto !== (await read($, autoApprove))) {
    changed = true
    await $.store.set(STORE.auto, auto)
    await update($, autoApprove, () => auto)
  }
  const always = m.alwaysPlan
  if (typeof always === 'boolean' && always !== (await read($, alwaysPlan))) {
    changed = true
    await $.store.set(STORE.always, always)
    await update($, alwaysPlan, () => always)
  }

  return changed
}

/**
 * The share switch (Settings > Diagnostics). Off: this account's settings move to settings-<key>.json and stop following
 * the others. On: the shared settings are taken (this account keeps its own part) and the account writes settings.json
 * again. The switch itself is this account's (kept in its store, not in a file).
 */
async function setSharing($: EngineInterface, on: boolean) {
  if (!(await ready($))) return
  if ((await sharing($)) === on) return
  await adoptNewerMirror($)
  await $.store.set(STORE.share, on)
  await update($, shareSettings, () => on)
  if (on) {
    const m = await readMirror($, true)
    if (m?.settings && typeof m.settings === 'object') {
      await locked('settings', async () => {
        const cur = mergeSettings(((await $.store.get(STORE.settings)) as Partial<Settings> | undefined) ?? (await read($, settings)))
        const next = settingsFromFile(m, await accountKey($), true, cur)
        await $.store.set(STORE.settings, next)
        await update($, settings, () => next)
      })
      await takeSwitches($, m)
    }
  }
  await writeMirror($)
  await logEvent($, 'share', { on })
}

/** The user's config directory: $XDG_CONFIG_HOME, else ~/.config. */
const configBase = async ($: EngineInterface) => {
  const xdg = await $.env.get('XDG_CONFIG_HOME')
  const home = (await $.env.get('HOME')) ?? (await $.env.get('USERPROFILE'))
  const base = xdg || (home ? `${home.replace(/[\\/]+$/, '')}/.config` : undefined)

  return base ? base.replace(/[\\/]+$/, '') : undefined
}

/** The thinking level a helper's template sets (its `command:` line), or nothing: no home, no such template, or no level on it. */
async function templateEffort($: EngineInterface, template: string) {
  try {
    if (!isTemplateName(template)) return undefined
    const base = await configBase($)
    if (!base) return undefined

    return effortOfTemplate(String(await $.fs.read(`${base}/herdr-core/templates/${template}.md`)))
  } catch {
    return undefined
  }
}

const asLifetime = (v: unknown): Lifetime | undefined => {
  const life = v as Lifetime | undefined
  if (!life?.since) return undefined
  const merged = { ...newLifetime(), ...life }

  return { ...merged, helper: { ...EMPTY_HELPER, ...merged.helper, usage: Array.isArray(merged.helper?.usage) ? merged.helper.usage : [] } }
}

/**
 * Brings the session's settings, auto-approve and always-plan up to what the store holds, which another
 * session may have changed since this one loaded. Reads only; nothing is written.
 */
async function syncShared($: EngineInterface) {
  await locked('settings', async () => {
    const stored = await $.store.get(STORE.settings)
    if (stored === undefined) return
    const next = mergeSettings(stored as Partial<Settings>)
    if (JSON.stringify(next) !== JSON.stringify(await read($, settings))) await update($, settings, () => next)
  })
  const auto = await $.store.get(STORE.auto)
  if (typeof auto === 'boolean' && auto !== (await read($, autoApprove))) await update($, autoApprove, () => auto)
  const always = await $.store.get(STORE.always)
  if (typeof always === 'boolean' && always !== (await read($, alwaysPlan))) await update($, alwaysPlan, () => always)
}

/** `syncShared`, once the remembered state is loaded (and only then: before it, the store is not read). */
async function refreshShared($: EngineInterface) {
  if (!(await ready($))) return
  try {
    await adoptNewerMirror($)
    await syncShared($)
  } catch (err) {
    await fault($, 'refresh', err)
  }
}

async function loadRemembered($: EngineInterface) {
  const welcomeStored = await $.store.get(STORE.welcome)
  const stored = (await $.store.get(STORE.settings)) as Partial<Settings> | undefined
  const storedAuto = await $.store.get(STORE.auto)
  const storedAlways = await $.store.get(STORE.always)
  // The store wins; the mirror fills what a fresh store lacks: this account's own file if it kept one (sharing off),
  // else the shared file, of which it takes the shared part and its own entry only (never another account's helpers).
  const needsMirror = stored === undefined || storedAuto === undefined || storedAlways === undefined
  if (needsMirror && (await $.store.get(STORE.share)) === undefined && (await readMirror($, false))) await $.store.set(STORE.share, false)
  const shared = await sharing($)
  await update($, shareSettings, () => shared)
  const mirror = needsMirror ? await readMirror($) : undefined
  const restored =
    stored ?? (mirror?.settings && typeof mirror.settings === 'object' ? settingsFromFile(mirror, await accountKey($), shared, mergeSettings(undefined)) : undefined)
  const auto = storedAuto ?? (typeof mirror?.autoApprove === 'boolean' ? mirror.autoApprove : undefined)
  const always = storedAlways ?? (typeof mirror?.alwaysPlan === 'boolean' ? mirror.alwaysPlan : undefined)
  if (stored === undefined && restored) await $.store.set(STORE.settings, mergeSettings(restored))
  if (storedAuto === undefined && auto !== undefined) await $.store.set(STORE.auto, auto)
  if (storedAlways === undefined && always !== undefined) await $.store.set(STORE.always, always)

  await update($, settings, () => mergeSettings(restored))
  const switches = (await $.store.get(STORE.effortLog)) as EffortSwitch[] | undefined
  await update($, effortLog, () => (Array.isArray(switches) ? switches : []))
  await update($, autoApprove, () => auto === true)
  await update($, alwaysPlan, () => always === true)
  const past = (await $.store.get(STORE.history)) as HistoryEntry[] | undefined
  await update($, history, () => (Array.isArray(past) ? past : []))
  // An amount of 0 that an older version stored for "no usage shown" is dropped; written back at once.
  const life = await locked('lifetime', async () => {
    const was = asLifetime(await $.store.get(STORE.lifetime)) ?? newLifetime()
    const helper = withoutZeroUsage(was.helper)
    if (helper === was.helper) return was
    const cleaned = { ...was, helper }
    await $.store.set(STORE.lifetime, cleaned)

    return cleaned
  })
  await update($, lifetime, () => life)
  const news = asModelNews(await $.store.get(STORE.modelNews))
  await update($, modelNews, () => news)
  await update($, welcomeSeen, () => welcomeStored === true)
  const noted = await $.store.get(STORE.genome)
  await update($, genomeNoted, () => (Array.isArray(noted) ? noted.filter((x): x is string => typeof x === 'string') : []))
  // The store is the source: bring the mirror up to date with it, unless the file was edited by hand since the router last
  // wrote it (O15): then the edit is read first (and the file rewritten from the result).
  if (stored !== undefined && !(await adoptNewerMirror($))) await writeMirror($)
}

async function editLifetime($: EngineInterface, fn: (l: Lifetime) => Lifetime) {
  const ok = await ready($)
  await locked('lifetime', async () => {
    // Applied to what the store holds, so an atom that is behind never overwrites it.
    const base = (ok ? asLifetime(await $.store.get(STORE.lifetime)) : undefined) ?? (await read($, lifetime))
    const next = fn(base)
    if (ok) await $.store.set(STORE.lifetime, next)
    await update($, lifetime, () => next)
  })
}

async function setAuto($: EngineInterface, on: boolean) {
  const ok = await ready($)
  if (ok) await adoptNewerMirror($)
  await update($, autoApprove, () => on)
  if (!ok) return
  await $.store.set(STORE.auto, on)
  await writeMirror($)
}

async function setAlways($: EngineInterface, on: boolean) {
  const ok = await ready($)
  if (ok) await adoptNewerMirror($)
  await update($, alwaysPlan, () => on)
  if (!ok) return
  await $.store.set(STORE.always, on)
  await writeMirror($)
}

async function editSettings($: EngineInterface, fn: (s: Settings) => Settings) {
  const ok = await ready($)
  // A hand edit of settings.json made since the router last wrote it is read first, so this change lands on top of it
  // and the file's rewrite below does not overwrite it (0.43).
  if (ok) await adoptNewerMirror($)
  await locked('settings', async () => {
    // Applied to what the store holds, so a session that loaded earlier never writes its older copy over newer settings.
    const stored = ok ? await $.store.get(STORE.settings) : undefined
    const next = fn(stored !== undefined ? mergeSettings(stored as Partial<Settings>) : await read($, settings))
    await update($, settings, () => next)
    if (ok) await $.store.set(STORE.settings, next)
  })
  if (ok) await writeMirror($)
}

async function editHistory($: EngineInterface, fn: (h: HistoryEntry[]) => HistoryEntry[]) {
  const ok = await ready($)
  await locked('history', async () => {
    const stored = ok ? ((await $.store.get(STORE.history)) as HistoryEntry[] | undefined) : undefined
    const next = fn(Array.isArray(stored) ? stored : await read($, history)).slice(-HISTORY_CAP)
    if (ok) await $.store.set(STORE.history, next)
    await update($, history, () => next)
  })
  await noteForGenome($)
  await resolveHelperPicks($)
}

/** Changes the remembered model news, applied to what the store holds so a chat that loaded earlier never writes its older copy over newer news. */
async function editModelNews($: EngineInterface, fn: (n: ModelNews) => ModelNews) {
  const ok = await ready($)
  await locked('modelNews', async () => {
    const stored = ok ? await $.store.get(STORE.modelNews) : undefined
    const next = fn(stored !== undefined ? asModelNews(stored) : await read($, modelNews))
    await update($, modelNews, () => next)
    if (ok) await $.store.set(STORE.modelNews, next)
  })
}

/**
 * Auto mode's learned rung per kind, or nothing while auto mode is off. Never the tries one rung below (`exploringOf`): what the
 * agent was told, the pane's comparisons and the model map all see the learned rung, which does not flip as steps start and end.
 */
async function learnedOf($: EngineInterface): Promise<Learned | undefined> {
  const set = await read($, settings)

  return set.autoRoute ? autoRungs(await read($, history), set) : undefined
}

/** The learned rungs with `autoExplore`'s tries one rung below laid over: only for routing an Agent call and the pane's hint. */
async function exploringOf($: EngineInterface, set: Settings, learned: Learned | undefined): Promise<Learned | undefined> {
  if (!learned || !set.autoExplore) return learned
  return exploreRungs(await read($, history), set, learned, exploreBusy(await read($, steps)))
}

/** The strange-loop unit an observation about a kind belongs to: the skill of that name, else model-router. */
async function unitOf($: EngineInterface, kind: string) {
  const skills = [...Object.keys((await read($, settings)).skills), ...(await read($, seenSkills))].map(normKind)

  return skills.includes(kind) ? kind : 'model-router'
}

/** Whether this machine has a strange-loop genome (the file ~/.config/strange-loop/genome that the note's command reads). */
async function genomeKnown($: EngineInterface) {
  try {
    const base = await configBase($)

    return !!base && (await readText($, `${base}/strange-loop/genome`)) !== undefined
  } catch {
    return false
  }
}

/**
 * Advice for a kind that has just reached its threshold queues one router note asking the lead
 * to record a strange-loop observation (model-router O1): once per kind and direction, remembered.
 */
async function noteForGenome($: EngineInterface) {
  const items = suggestions(await read($, history), await read($, settings)).filter(a => a.kind)
  if (items.length === 0) return
  const ok = await ready($)
  const keyOf = (a: Suggestion) => `${a.kind}:${a.isRaise ? 'up' : 'down'}`
  let fresh: Suggestion[] = []
  await locked('genome', async () => {
    const stored = ok ? await $.store.get(STORE.genome) : undefined
    const was = Array.isArray(stored) ? (stored as string[]) : await read($, genomeNoted)
    fresh = items.filter(a => !was.includes(keyOf(a)))
    if (fresh.length === 0) return
    // The note's command runs the strange-loop genome's loop.py: with no genome file there is nothing to record into, and nothing is marked as noted.
    if (!(await genomeKnown($))) {
      fresh = []
      return
    }
    const next = [...was, ...fresh.map(keyOf)].slice(-500)
    if (ok) await $.store.set(STORE.genome, next)
    await update($, genomeNoted, () => next)
  })
  for (const a of fresh) {
    const note = genomeNote(a, await unitOf($, a.kind!))
    await update($, notes, n => [...n, note])
  }
}

/** A model seen in usage that the router does not know yet joins the known models (and the pickers). */
async function rememberModel($: EngineInterface, model: string | undefined) {
  if (!model || knownModels(await read($, settings)).includes(model)) return
  await editSettings($, s => (knownModels(s).includes(model) ? s : { ...s, models: [...s.models, model].slice(-30) }))
  // A Claude model the router has not seen before is new: it gets a note like a helper's new model.
  await editModelNews($, n => notedNew(n, [{ provider: 'claude', model, first_seen: dayOf(new Date()) }]))
  await queueModelsNote($)
}

// --- What the main agent knows of the plan ----------------------------------------------

/** Records every step as the agent now knows it: it was just handed the plan, or told of the change. */
async function tellSteps($: EngineInterface, only?: readonly string[]) {
  const set = await read($, settings)
  const learned = await learnedOf($)
  const list = (await read($, steps)).filter(s => !only || only.includes(s.id))
  await update($, told, t => ({ ...t, ...Object.fromEntries(list.map(s => [s.id, knownOf(s, set, learned)])) }))
}

/** Steps the user changed since the agent last knew them, final value against known value. Only while a plan is approved. */
async function stepChanges($: EngineInterface) {
  if ((await read($, planStatus)) !== 'approved') return []
  const set = await read($, settings)
  const learned = await learnedOf($)
  const was = await read($, told)

  return (await read($, steps)).flatMap(s => {
    const known = was[s.id]
    const note = !s.group && s.status !== 'done' && known ? stepChangeNote(s, known, knownOf(s, set, learned)) : undefined

    return note ? [{ id: s.id, note }] : []
  })
}

/** The rules or a helper note reached the agent: it now knows helpers as they stand. */
async function helpersTold($: EngineInterface) {
  const sig = helperRuleSig(await read($, settings))
  await update($, toldHelpers, () => sig)
}

// --- Rules in the chat ------------------------------------------------------------

/**
 * The rules ride a row of the chat; when the chat no longer holds that row (a compaction left it behind, a
 * /clear or a rewind), they and the plan go out with the next turn. `{ deny }` is that answer; a read that
 * fails for any other reason changes nothing.
 */
async function checkRulesRow($: EngineInterface) {
  const how = await read($, delivery)
  if (!how.inChat || !how.rulesRow) return
  const got = await $.session.messages({ after: how.rulesRow }).catch(() => undefined)
  if (!got || !('deny' in got) || !got.deny) return
  await update($, delivery, d => ({ ...d, inChat: false, planDue: true, rulesRow: undefined }))
  await logEvent($, 'rules', { lost: true, why: String(got.deny).slice(0, 120) })
}

/** Keep "rules sent to <model>" true from the turn itself: the model the chat runs on, while the rules are in it. */
async function noteRulesModel($: EngineInterface) {
  const { inChat } = await read($, delivery)
  const id = inChat ? await $.session.model().catch(() => undefined) : undefined
  // Only a known family: `/model default` and the like name no model, and prompt.compose's word then stands.
  const set = await read($, settings)
  const found = id ? modelOf(id, set) : undefined
  const model = found && knownModels(set).includes(found) ? found : undefined
  if (inChat && !model) return
  if ((await read($, policySent)).model === model) return
  await update($, policySent, () => ({ model, sentAt: new Date().toISOString() }))
  await refreshStatus($)
}

// --- Actions ------------------------------------------------------------------

async function summary($: EngineInterface) {
  const list = await read($, steps)
  const set = await read($, settings)
  const sent = await read($, policySent)
  const always = await read($, alwaysPlan)

  // No plan: say the router is on and whether the active model has its rules.
  const broken = (await helpersBroken($)) ? ' · helpers ✗' : ''
  if (list.length === 0) {
    const rules = sent.model ? `rules sent to ${sent.model}` : 'rules go out with your next message'
    return `⇄ Router on · ${rules}${always ? ' · always plan' : ''}${broken} · /router for the pane`
  }

  const status = await read($, planStatus)
  // Groups are the sum of their parts: counted and drawn once, through the parts.
  const work = leavesOf(list)
  const done = work.filter(s => s.status === 'done').length
  const running = work.find(s => s.status === 'running')
  const cost = list.reduce((n, s) => n + s.cost, 0)
  const saved = list.reduce((n, s) => n + Math.max(0, s.mainCost - s.cost), 0)
  const dots = work.map(s => (isGated(s) ? '◇' : isBlocked(list, s) ? '◌' : STATUS_GLYPH[s.status])).join('')
  const head = status === 'pending' ? 'plan awaiting approval' : `${done}/${work.length} done`
  const now = running ? ` · ${running.id} on ${rungLabel(runsOn(running, set, await learnedOf($)))}` : ''
  const money = cost > 0 ? ` · plan agents ≈${fmtUsd(cost)}${saved > 0 ? `, saved ≈${fmtUsd(saved)}` : ''}` : ''

  return `⇄ Router ${dots} ${head}${now}${money}${broken} · /router`
}

async function refreshStatus($: EngineInterface) {
  $.ui.status(await summary($))
  await publishState($)
}

// A hybrid clock for step change stamps (0.45): milliseconds, never back, always past every stamp read from a saved plan,
// so a change made here after reading another chat's change is the newer one even when that chat's clock runs ahead.
let clockFloor = 0
const stampNow = (): number => (clockFloor = Math.max(Date.now(), clockFloor + 1))
const observeStamp = (at: number) => {
  if (at > clockFloor) clockFloor = at
}

/** Changes the plan's steps; a group's status follows its parts, and a step that changed is stamped (`changedAt`). */
async function setSteps($: EngineInterface, fn: (list: Step[]) => Step[]) {
  await update($, steps, list => stampChanged(list, settleGroups(fn(list)), stampNow))
}

async function editStep($: EngineInterface, id: string, fn: (s: Step) => Step) {
  await setSteps($, list => list.map(s => (s.id === id ? fn(s) : s)))
  await refreshStatus($)
}

async function clearPlan($: EngineInterface) {
  await update($, steps, () => [])
  await update($, picking, () => '')
  await update($, paneView, v => ({ ...v, toggled: {} }))
  await update($, draft, () => ({}))
  await update($, planStatus, () => 'none')
  await update($, planName, () => '')
  await update($, planRevision, () => 0)
  await update($, planRemoved, () => ({}))
  await update($, planStatusAt, () => 0)
  await refreshStatus($)
}

// --- Persistent named plans per project (O13) -------------------------------------

async function resolveProject($: EngineInterface, cwd?: string) {
  const dir = (cwd ?? state.cwd ?? '').replace(/[\\/]+$/, '')
  let root = dir
  if (dir) {
    try {
      const r = await $.process.run(['git', '-C', dir, 'rev-parse', '--git-common-dir'], { timeoutMs: 3000 })
      const out = r.exitCode === 0 ? r.stdout.trim() : ''
      if (out && out !== '.git') {
        const abs = out.startsWith('/') ? out : `${dir}/${out}`
        root = abs.replace(/[\\/]+\.git$/, '')
      }
    } catch {
      // Fall back to cwd when git is unavailable or cwd is not a git repo.
    }
  }
  projectInfo.root = root
  projectInfo.key = projectKeyOf(root || 'default')
}

async function plansDir($: EngineInterface) {
  // A helper chat never reads or writes the project's plans: they are the lead's.
  if (helperChat) return undefined
  try {
    const base = await configBase($)
    if (!base) return undefined
    if (!projectInfo.key) await resolveProject($)

    return `${base}/model-router/plans/${projectInfo.key}`
  } catch {
    return undefined
  }
}

async function listProjectPlans($: EngineInterface): Promise<PersistedPlan[]> {
  const dir = await plansDir($)
  if (!dir) return []
  let names: string[] = []
  try {
    names = (await $.fs.list(dir)).filter(x => x.kind === 'file' && x.name.endsWith('.json')).map(x => x.name)
  } catch {
    return []
  }
  const found: PersistedPlan[] = []
  for (const file of names) {
    const raw = await readText($, `${dir}/${file}`)
    const parsed = raw ? parsePersistedPlan(raw) : undefined
    if (parsed) found.push(parsed)
  }

  return found.sort((a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt))
}

async function refreshOpenPlans($: EngineInterface) {
  const all = await listProjectPlans($)
  const open = all.filter(p => p.status === 'open').map(planSummaryOf)
  await update($, openPlans, () => open)
  await update($, closedPlans, () => all.filter(p => p.status === 'closed').map(planSummaryOf))

  return all
}

/** A saved plan of this project, or undefined (none, unreadable, or no plans folder). */
async function readPlanDoc($: EngineInterface, name: string): Promise<PersistedPlan | undefined> {
  const dir = await plansDir($)
  if (!dir) return undefined
  const raw = await readText($, `${dir}/${name}.json`)

  return raw ? parsePersistedPlan(raw) : undefined
}

/**
 * Read-modify-write of one plan file (0.45). Chats in other processes write the same file and the fs API has neither a
 * lock nor a rename, so the file is read immediately before each write (`make` builds the new doc from what it holds,
 * synchronously) and read back after it: if another chat wrote in between, the change is made again on top of what that
 * chat wrote, up to three times. Within this process `locked` serialises the writes. `make` returning undefined writes nothing.
 */
async function writePlanDoc($: EngineInterface, name: string, make: (disk: PersistedPlan | undefined) => PersistedPlan | undefined): Promise<PersistedPlan | undefined> {
  const dir = await plansDir($)
  if (!dir) throw new Error('no plans folder (HOME not set)')
  const path = `${dir}/${name}.json`

  return locked(`plan:${name}`, async () => {
    let written: PersistedPlan | undefined
    for (let i = 0; i < 3; i += 1) {
      const raw = await readText($, path)
      const doc = make(raw ? parsePersistedPlan(raw) : undefined)
      if (!doc) return written
      const text = `${JSON.stringify(doc, null, 2)}\n`
      await $.fs.write(path, text)
      written = doc
      if ((await readText($, path)) === text) break
    }

    return written
  })
}

/** The saved plan was closed after this chat last read or wrote it: a close made elsewhere sticks (0.45). */
const closedSince = (disk: PersistedPlan, rev: number, statusAt: number) => disk.status === 'closed' && (disk.revision > rev || (disk.statusAt ?? 0) > statusAt)

/** This chat's copy takes in a saved doc: per step the newer copy, tombstones from both, and the doc's revision and status time. */
async function takeDoc($: EngineInterface, doc: PersistedPlan) {
  observeStamp(newestStamp(doc.steps, doc.removed, doc.statusAt))
  const removed = await read($, planRemoved)
  let left: Record<string, number> = {}
  await update($, steps, cur => {
    const m = mergePlanSteps(doc, { steps: cur, removed })
    left = m.removed

    return settleGroups(m.steps)
  })
  await update($, planRemoved, () => left)
  await update($, planRevision, r => Math.max(r, doc.revision))
  await update($, planStatusAt, at => Math.max(at, doc.statusAt ?? 0))
}

/** The plan in force was closed in another chat: this chat keeps its steps, stops saving them, and the lead is told. */
async function detachClosed($: EngineInterface, name: string) {
  await update($, planName, () => '')
  await update($, planRevision, () => 0)
  await update($, planRemoved, () => ({}))
  await update($, planStatusAt, () => 0)
  await update($, notes, n => [
    ...n,
    `The plan "${name}" was closed in another chat: this chat keeps its steps but no longer saves them. To work on the saved plan again, open it (${PLAN_TOOL} with plan: {action: "open", name: "${name}", discard: true}).`,
  ])
  await refreshOpenPlans($).catch(() => undefined)
  await refreshStatus($)
}

/**
 * Saves the plan in force to its file, merged with what the file holds (`mergePlanSteps`): never throws. `status` sets the
 * plan open or closed (stamped, so the newest open or close wins); without it a plan closed elsewhere since this chat last
 * looked is not reopened: this chat lets go of it instead. `fresh` writes the plan anew over a closed plan of the same
 * name: the old steps are not merged in, and tombstones keep other chats' copies of them out. False when the write failed
 * (the lead is told by a router note).
 */
async function saveActivePlan($: EngineInterface, opts: { status?: 'open' | 'closed'; fresh?: boolean } = {}): Promise<boolean> {
  const name = await read($, planName)
  // No name, or no plans folder (no HOME): nothing to save, as before.
  if (!name || !(await plansDir($))) return true
  try {
    const local = await read($, steps)
    const removed = await read($, planRemoved)
    const rev = await read($, planRevision)
    const statusAt = await read($, planStatusAt)
    const pStatus = await read($, planStatus)
    let closed = false
    const doc = await writePlanDoc($, name, disk => {
      if (!opts.status && disk && closedSince(disk, rev, statusAt)) {
        closed = true
        return undefined
      }
      let merged: { steps: Step[]; removed: Record<string, number> }
      if (disk && !opts.fresh) {
        merged = mergePlanSteps(disk, { steps: local, removed })
      } else if (disk) {
        observeStamp(newestStamp(disk.steps, disk.removed, disk.statusAt))
        const ids = new Set(local.map(s => s.id))
        const gone: Record<string, number> = {}
        for (const s of disk.steps) if (!ids.has(s.id)) gone[s.id] = stampNow()
        merged = { steps: local.map(s => ({ ...s, changedAt: stampNow() })), removed: gone }
      } else {
        merged = { steps: [...local], removed: { ...removed } }
      }
      const now = new Date().toISOString()
      const at = opts.status ? stampNow() : Math.max(statusAt, disk?.statusAt ?? 0)

      return {
        version: 1,
        name,
        project: projectInfo.root || disk?.project || '',
        status: opts.status ?? 'open',
        createdAt: disk && !opts.fresh ? disk.createdAt : now,
        updatedAt: now,
        revision: Math.max(disk?.revision ?? 0, rev) + 1,
        planStatus: pStatus,
        steps: settleGroups(merged.steps),
        ...(Object.keys(merged.removed).length ? { removed: merged.removed } : {}),
        ...(at ? { statusAt: at } : {}),
      }
    })
    if (closed) {
      await detachClosed($, name)
      return true
    }
    if (doc) {
      if (opts.fresh) await update($, planRemoved, () => ({}))
      await takeDoc($, doc)
      await update($, planRevision, () => doc.revision)
      await update($, planStatusAt, () => doc.statusAt ?? 0)
    }
    await refreshOpenPlans($)

    return true
  } catch (err) {
    await fault($, 'plan-save', err)
    await update($, notes, n => [...n, `Could not save the plan "${name}" (${String(err).slice(0, 120)}): the change holds in this chat; the next save tries again.`])

    return false
  }
}

/** Takes in what other chats saved of the plan in force since this chat last looked (a merge, never a replacement); never throws. */
async function syncActivePlan($: EngineInterface) {
  const name = await read($, planName)
  if (!name) return
  try {
    const disk = await readPlanDoc($, name)
    if (!disk) return
    const rev = await read($, planRevision)
    if (disk.revision <= rev) return
    if (closedSince(disk, rev, await read($, planStatusAt))) return void (await detachClosed($, name))
    await takeDoc($, disk)
    // An approval in another chat counts here; a plan whose question is open in this chat keeps waiting for it.
    if ((await read($, planStatus)) !== 'pending') await update($, planStatus, () => disk.planStatus)
    await refreshStatus($)
  } catch (err) {
    await fault($, 'plan-sync', err)
  }
}

/** Makes a saved plan the one in force: its steps, name, revision, tombstones, status time and approval as saved. */
async function loadPlanDoc($: EngineInterface, disk: PersistedPlan) {
  observeStamp(newestStamp(disk.steps, disk.removed, disk.statusAt))
  await update($, steps, () => settleGroups(disk.steps))
  await update($, planName, () => disk.name)
  await update($, planRevision, () => disk.revision)
  await update($, planRemoved, () => ({ ...(disk.removed ?? {}) }))
  await update($, planStatusAt, () => disk.statusAt ?? 0)
  // A plan saved while it waited for approval still waits (0.45: it was always loaded as approved).
  await update($, planStatus, () => disk.planStatus)
}

/** Whether a plan still has work to do: a leaf that is not done (a plan with every step done is not carried). */
const unfinished = (list: readonly Step[]) => list.filter(x => !x.group && x.status !== 'done')

/**
 * The plan in force as a saved plan holds it, to carry into the session a swap binds (O19): steps with their statuses,
 * links, helper usage, verdicts and gates, the name, revision, tombstones and approval. A named plan is saved first, so
 * its file is current. Undefined when nothing is unfinished. Never throws.
 */
async function captureCarry($: EngineInterface): Promise<PersistedPlan | undefined> {
  try {
    if (unfinished(await read($, steps)).length === 0) return undefined
    if (await read($, planName)) await saveActivePlan($)
    const at = new Date().toISOString()
    const statusAt = await read($, planStatusAt)

    return {
      version: 1,
      name: await read($, planName),
      project: projectInfo.root,
      status: 'open',
      createdAt: at,
      updatedAt: at,
      revision: await read($, planRevision),
      planStatus: await read($, planStatus),
      steps: await read($, steps),
      removed: await read($, planRemoved),
      ...(statusAt ? { statusAt } : {}),
    }
  } catch (err) {
    await fault($, 'carry-capture', err)

    return undefined
  }
}

/** The new session starts this chat's count from the plan's own, so the pane's views agree (also a reload mid-plan). */
async function seedChatTotals($: EngineInterface) {
  const plan = await read($, steps)
  if ((await read($, chatTotals)).agentCost === 0 && plan.some(x => x.cost > 0)) {
    await update($, chatTotals, t => ({
      ...t,
      agentCost: plan.reduce((n, x) => n + x.cost, 0),
      mainEquivalent: plan.reduce((n, x) => n + x.mainCost, 0),
      steps: plan.filter(x => x.where === 'agent' && x.status === 'done').length,
    }))
  }
  // Likewise the helper steps already finished in the plan.
  const moved = helperTotalsOf(plan)
  const chat = await read($, chatTotals)
  if (chat.helper.steps === 0 && chat.helper.usage.length === 0 && (moved.steps > 0 || moved.usage.length > 0)) {
    await update($, chatTotals, t => ({ ...t, helper: moved }))
  }
}

/** The plan a `session.load` hook captured, waiting for the swap to bind the new session: taken by whichever of the swap's own events (Claude Code's SessionStart, the load's answer) comes first. */
let carryPending: { doc: PersistedPlan; from: string } | undefined

/** Applies the pending carried plan, once. Never throws. */
async function takeCarry($: EngineInterface) {
  const c = carryPending
  carryPending = undefined
  if (!c) return
  try {
    await applyCarry($, c.doc, c.from)
  } catch (err) {
    await fault($, 'carry-apply', err)
  }
}

/**
 * Puts a carried plan into the session a swap has just bound, and tells the lead once (a router note, sent with the next
 * turn: it needs no prompt.compose). Atoms are per session, so nothing else of the old chat's plan came with it; "this
 * plan" cost is the steps' own costs (carried) plus the main chat's since this session began (the old session's main-chat
 * cost stays with the old session).
 */
async function applyCarry($: EngineInterface, doc: PersistedPlan, from: string) {
  await loadPlanDoc($, doc)
  await seedChatTotals($)
  const open = unfinished(doc.steps)
  const list = open.slice(0, 12).map(x => `[${x.id}] ${x.title.slice(0, 60)}`)
  const more = open.length > list.length ? `, and ${open.length - list.length} more` : ''
  const note =
    `The plan from the previous chat${from ? ` (${from.slice(0, 8)})` : ''} came along into this new chat${doc.name ? `: the saved plan "${doc.name}"` : ''}: ${open.length} step${open.length === 1 ? '' : 's'} open: ${list.join('; ')}${more}. ` +
    `Keep using these ids with done, start and update: the runs land in this chat's history as usual. ` +
    `If the person did not mean to continue it, they drop it with /router plans drop, or you post new steps.`
  // discoverProjectPlans may have announced the same saved plan when the swap began the chat.
  await update($, notes, n => [...n.filter(x => !(doc.name && x.startsWith(`Loaded open plan "${doc.name}"`))), note])
  await logEvent($, 'plan-carry', { steps: doc.steps.length, open: open.length, named: !!doc.name })
  await refreshStatus($)
}

/**
 * Opens a saved plan. The plan in force is not dropped silently: a named one is saved first; an unnamed one with
 * unfinished steps is refused unless `discard` (the person's own open from the pane or /router passes it).
 */
async function openNamedPlan($: EngineInterface, rawName: string, discard = false): Promise<{ ok: boolean; text: string }> {
  const name = normPlanName(rawName)
  if (!name) return { ok: false, text: `Invalid plan name "${rawName}". Use lowercase letters, digits, dots, underscores or hyphens.` }
  const dir = await plansDir($)
  if (!dir) return { ok: false, text: 'Cannot resolve plans directory (HOME not set).' }
  const active = await read($, planName)
  if (active) {
    if (!(await saveActivePlan($))) return { ok: false, text: `Could not save the plan in force ("${active}") first, so nothing was opened.` }
  } else if (!discard && (await read($, steps)).some(s => !s.group && s.status !== 'done')) {
    return { ok: false, text: `The plan in force has unfinished steps and no name: save it first (plan: {action: "save", name}), or open with discard: true to drop it.` }
  }
  const disk = await readPlanDoc($, name)
  if (!disk) return { ok: false, text: `No saved plan named "${name}" in this project.` }
  await loadPlanDoc($, disk)
  await update($, draft, () => ({}))
  await update($, showPlans, () => false)
  if (disk.status === 'closed') await saveActivePlan($, { status: 'open' })
  else await refreshOpenPlans($)
  await refreshStatus($)
  const s = planSummaryOf(disk)

  return { ok: true, text: `Opened plan "${disk.name}" (${s.done}/${s.total} done).` }
}

/**
 * Saves the plan in force under a name (the plan tool's save, the pane's Save as, /router plans save). From the pane and
 * the slash command (`fresh`), a name another saved plan already has is refused rather than merged into it. A closed
 * plan of that name is written over, never merged in (0.45).
 */
async function saveNamedPlan($: EngineInterface, rawName: unknown, fresh = false): Promise<{ ok: boolean; text: string }> {
  const slug = normPlanName(rawName)
  if (!slug) return { ok: false, text: fresh ? 'Use lowercase letters, digits, dots, underscores or hyphens (e.g. v1-sweep).' : 'Invalid plan name for save.' }
  if ((await read($, steps)).length === 0) return { ok: false, text: 'No active plan steps to save.' }
  const active = await read($, planName)
  const other = slug !== active ? await readPlanDoc($, slug) : undefined
  if (fresh && other) return { ok: false, text: `A saved plan is already called "${slug}": open it from Plans, or pick another name.` }
  if (slug !== active) {
    await update($, planName, () => slug)
    await update($, planRevision, () => 0)
    await update($, planRemoved, () => ({}))
    await update($, planStatusAt, () => 0)
  }
  const ok = await saveActivePlan($, { status: 'open', fresh: other?.status === 'closed' })
  await refreshStatus($)

  return ok ? { ok: true, text: `Saved plan as "${slug}".` } : { ok: false, text: `Could not save the plan as "${slug}".` }
}

/** The pane's or /router's plan actions: done, and the lead told, since the plan it works from may have changed. */
async function planActionFromPerson($: EngineInterface, act: 'save' | 'open' | 'close', name: string): Promise<{ ok: boolean; text: string }> {
  const res = act === 'save' ? await saveNamedPlan($, name, true) : act === 'open' ? await openNamedPlan($, name, true) : await closeNamedPlan($, name)
  if (res.ok) {
    const after = await read($, steps)
    const note =
      act === 'save'
        ? `The person saved this plan as "${normPlanName(name)}"; it persists across sessions.`
        : act === 'open'
          ? `The person opened the saved plan "${normPlanName(name)}"; follow its steps now:\n${planText(after, await read($, settings), (await read($, main)).model, await learnedOf($))}`
          : `The person closed the saved plan "${normPlanName(name)}".${after.length === 0 ? ' There is no plan in force now.' : ''}`
    await update($, notes, n => [...n, note])
    await logEvent($, 'plan-action', { act, via: 'person' })
  }
  await update($, plansNote, () => (res.ok ? '' : res.text))

  return res
}

/** Closes a saved plan: the one in force (saved closed, then cleared here) or another (read, set closed and written back, merged as any save is). */
async function closeNamedPlan($: EngineInterface, rawName?: string): Promise<{ ok: boolean; text: string }> {
  const active = await read($, planName)
  const target = rawName ? normPlanName(rawName) : active
  if (!target) return { ok: false, text: 'No active named plan to close.' }
  const dir = await plansDir($)
  if (!dir) return { ok: false, text: 'Cannot resolve plans directory (HOME not set).' }
  if (target === active) {
    if (!(await saveActivePlan($, { status: 'closed' }))) return { ok: false, text: `Could not close plan "${target}": its file could not be written.` }
    await clearPlan($)
  } else {
    try {
      let found = false
      await writePlanDoc($, target, disk => {
        found = !!disk
        return disk ? { ...disk, status: 'closed', statusAt: stampNow(), updatedAt: new Date().toISOString(), revision: disk.revision + 1 } : undefined
      })
      if (!found) return { ok: false, text: `No saved plan named "${target}" in this project.` }
      await refreshOpenPlans($)
    } catch (err) {
      await fault($, 'plan-close', err)
      return { ok: false, text: `Could not close plan "${target}": its file could not be written.` }
    }
  }

  return { ok: true, text: `Closed plan "${target}".` }
}

async function discoverProjectPlans($: EngineInterface) {
  try {
    const all = await refreshOpenPlans($)
    const open = all.filter(p => p.status === 'open')
    if (open.length === 0 || (await read($, steps)).length > 0) return
    if (open.length === 1) {
      const p = open[0]!
      const s = planSummaryOf(p)
      await loadPlanDoc($, p)
      await update($, notes, n => [...n, `Loaded open plan "${p.name}" (${s.done}/${s.total} done).`])
      return
    }
    const summary = open.map(p => {
      const s = planSummaryOf(p)
      return `${s.name} (${s.done}/${s.total})`
    })
    await update($, notes, n => [...n, `Open plans in this project: ${summary.join(', ')}. Call ${PLAN_TOOL} with plan: {action: "open", name} to resume one.`])
  } catch {
    // Never abort session.start if fs or env is unavailable.
  }
}

/** The time in ms from the engine's clock, or the system's where nothing answers it. */
async function nowMs($: EngineInterface): Promise<number> {
  try {
    const t = await $.clock.now()
    return typeof t === 'number' && Number.isFinite(t) ? t : Date.now()
  } catch {
    return Date.now()
  }
}

/** Runs a job check command on a batch of ids: the parsed states, or the first line of what went wrong. Never throws. */
async function execJobCommand($: EngineInterface, command: string, ids: readonly string[], timeoutMs: number): Promise<{ ok: boolean; jobs?: Record<string, JobStatus>; error?: string; exitCode?: number; cmd: string; raw?: string }> {
  const cmd = jobCommandFor(command, ids)
  try {
    const r = await $.process.run(['sh', '-c', cmd], { timeoutMs })
    const raw = firstLine(r.stdout).replace(/\s+/g, ' ')
    if (r.exitCode !== 0) return { ok: false, error: firstLine(r.stderr || r.stdout || `exit ${r.exitCode}`), exitCode: r.exitCode ?? undefined, cmd, raw }

    return { ok: true, jobs: parseJobOutput(r.stdout, ids), cmd, raw }
  } catch (err) {
    return { ok: false, error: firstLine(String(err)), cmd }
  }
}

/**
 * Runs the configured cluster job health check, batched across job ids. A periodic check (not forced) asks only about jobs
 * that have not ended, at the set interval, and while the route is down only once its back-off window has passed (O14):
 * never more than one try per window. A forced check (↻, Test, checkJobs) asks about every job of unfinished steps.
 */
async function runJobCheck($: EngineInterface, force = false): Promise<{ ran: boolean; text: string }> {
  const set = await read($, settings)
  const cfg = effectiveJobCheck(set, projectInfo.key)
  if (!cfg.command.trim()) return { ran: false, text: 'Job health check is not configured.' }
  const list = await read($, steps)
  const prev = await read($, jobHealth)
  const ids = force ? activeJobIds(list) : jobsToWatch(list, prev)
  if (ids.length === 0) return { ran: false, text: force ? 'No active cluster jobs in the plan.' : '' }
  const now = await nowMs($)
  if (!force) {
    if (cfg.intervalSec <= 0) return { ran: false, text: '' }
    // The interval holds while the route is down too: a back-off shorter than it never checks more often (0.45).
    const last = prev.checkedAt ? Date.parse(prev.checkedAt) : 0
    if (last && now - last < cfg.intervalSec * 1000) return { ran: false, text: '' }
    if (prev.routeDown && now < Date.parse(prev.routeDown.nextAt)) return { ran: false, text: '' }
  }
  if (jobCheckBusy) return { ran: false, text: 'Job health check already running.' }
  jobCheckBusy = true
  try {
    const r = await execJobCommand($, cfg.command, ids, cfg.timeoutMs)
    const checkedAt = new Date(now).toISOString()
    if (!r.ok) {
      const route = isRouteError(r.error, r.exitCode)
      const fails = route ? (prev.routeDown?.fails ?? 0) + 1 : 0
      // The next periodic try: after the back-off, or the interval when that is longer, so the line says when it really is.
      const wait = Math.max(backoffMin(fails) * 60_000, cfg.intervalSec * 1000)
      const next = { ...prev, checkedAt, stale: true, error: r.error, routeDown: route ? { fails, nextAt: new Date(now + wait).toISOString() } : undefined }
      await update($, jobHealth, () => next)
      await logEvent($, 'job-check-error', { ids: ids.length, error: r.error, ...(route ? { routeDown: fails } : {}) })
      const down = route ? ` · ${routeDownText(next, now)}` : ''
      return { ran: true, text: `${formatJobSummary(next, ids)}${down}` }
    }
    const next = { ...prev, checkedAt, stale: false, error: undefined, routeDown: undefined, jobs: { ...prev.jobs, ...r.jobs } }
    await update($, jobHealth, () => next)
    await logEvent($, 'job-check', { ids: ids.length })
    await tellEndedJobs($)
    return { ran: true, text: formatJobSummary(next, ids) }
  } finally {
    jobCheckBusy = false
    await watchJobs($)
  }
}

/**
 * O14: steps whose jobs have all ended are told to the chat once per step and job set. An idle chat gets a turn of its own
 * (one prompt for what ended in this check), unless "Wake the chat when jobs end" is off; a busy chat, or one with waking
 * off, gets a router note at its next turn.
 */
async function tellEndedJobs($: EngineInterface) {
  const health = await read($, jobHealth)
  const ended = endedSteps(await read($, steps), health, health.told ?? [])
  if (ended.length === 0) return
  await update($, jobHealth, h => ({ ...h, told: [...(h.told ?? []), ...ended.map(e => e.key)].slice(-200) }))
  const wake = (await read($, settings)).jobWake !== false && !leadBusy
  await logEvent($, 'jobs-ended', { steps: ended.map(e => e.id), wake })
  if (wake) {
    try {
      await $.prompt.submit({ text: `[model-router] ${ended.map(e => e.text).join(' ')}` })
      return
    } catch {
      // The chat took no prompt: the note below reaches it at its next turn.
    }
  }
  await update($, notes, n => [...n, ...ended.map(e => e.text)])
}

/**
 * Keeps one timer while periodic checks can matter (a command, an interval, and jobs that have not ended), so jobs are
 * checked while the chat is idle too, not only when a turn starts; runJobCheck decides each minute whether one is due.
 */
async function watchJobs($: EngineInterface) {
  const cfg = effectiveJobCheck(await read($, settings), projectInfo.key)
  const wanted = !!cfg.command.trim() && cfg.intervalSec > 0 && jobsToWatch(await read($, steps), await read($, jobHealth)).length > 0
  if (wanted && !jobTimer) {
    try {
      jobTimer = $.clock.every(JOB_TICK_MS, () => void runJobCheck($, false).catch(() => undefined))
    } catch {
      // No timer here: checks then run when a turn starts, as before 0.39.
    }
  } else if (!wanted && jobTimer) {
    jobTimer.cancel()
    jobTimer = undefined
  }
}

/** Opens Settings at Cluster jobs (the pane's "Set up ▸" and /router jobs). */
async function openJobSettings($: EngineInterface) {
  await update($, jobsAsked, () => true)
  await update($, showSettings, () => true)
  await editSettings($, s => (s.openGroups.includes('jobs') ? s : { ...s, openGroups: [...s.openGroups, 'jobs'] }))
  // The group sits below the others: bring it to the top of the pane.
  void (async () => {
    for (const wait of [100, 400]) {
      await $.clock.sleep(wait).catch(() => undefined)
      const r = (await $.ui.scroll({ to: { key: 'group:jobs' }, in: PANE, block: 'start' } as never).catch(err => ({ deny: String(err) }))) as { deny?: string } | undefined
      if (!r?.deny) return
    }
  })()
}

/**
 * Settings → Cluster jobs → Test (O15): runs the command in force on the plan's job ids or ids typed, and shows what came
 * back. Never while another check runs (one at a time, with the periodic one), and never a command that waits for the
 * person's OK (0.45). A test leaves periodic checks and their back-off as they are.
 */
async function testJobCheck($: EngineInterface, typed?: string, via?: string): Promise<{ route: boolean; text: string; ran: string; raw: string }> {
  const set = await read($, settings)
  const cfg = effectiveJobCheck(set, projectInfo.key)
  const say = async (text: string, ok = false, ran = '', raw = '') => {
    await update($, jobTest, () => ({ running: false, ok, text, ran, raw }))
    return { route: false, text, ran, raw }
  }
  if ((await read($, jobTest)).running) return { route: false, text: 'A test is already running: try again in a moment.', ran: '', raw: '' }
  if (jobCheckBusy) return say('A check is running: try again in a moment.')
  const ids = typed !== undefined ? parseJobIds(typed) : activeJobIds(await read($, steps))
  if (pendingInForce(set, projectInfo.key)) return say("✗ Not run: the command waits for the person's OK.")
  if (!cfg.command.trim()) return say('No command set yet: type one above and Save.')
  if (ids.length === 0) return say('No job ids to test: type one or more (e.g. 482910).')
  jobCheckBusy = true
  try {
    await update($, jobTest, () => ({ running: true, ok: false, text: `Testing ${ids.length} job${ids.length === 1 ? '' : 's'}…`, ran: '', raw: '' }))
    const r = await execJobCommand($, cfg.command, ids, cfg.timeoutMs)
    const text = r.ok
      ? `✓ ${ids.map(id => { const j = r.jobs![id]!; return `${id} ${j.state}${j.elapsed ? ` ${j.elapsed}` : ''}` }).join(' · ')}`
      : `✗ ${r.error}`
    await update($, jobTest, () => ({ running: false, ok: r.ok, text, ran: r.cmd, raw: r.raw ?? '' }))
    await logEvent($, 'job-check-test', { ids: ids.length, ok: r.ok, ...(via ? { via } : {}) })
    return { route: !r.ok && isRouteError(r.error, r.exitCode), text, ran: r.cmd, raw: r.raw ?? '' }
  } catch (err) {
    return say(`✗ ${firstLine(String(err))}`)
  } finally {
    jobCheckBusy = false
  }
}

/**
 * Moves a scope's waiting command into force (0.45): the person allowed it in the pane (`by` undefined), or the lead
 * quoted their approval, or auto-approve is on. The approver is kept with the scope and said in the pane. Never throws.
 */
async function approvePendingJob($: EngineInterface, sk: string, by?: string): Promise<string | undefined> {
  let cmd: string | undefined
  try {
    await editSettings($, s => {
      cmd = s.jobPending?.[sk]?.command
      if (!cmd) return s

      return withJobApprovedBy(withJobCheck(s, sk === '*' ? 'all' : 'project', sk === '*' ? '' : sk, { command: cmd }), sk, by)
    })
    if (!cmd) return undefined
    await update($, jobsLead, () => '')
    await logEvent($, 'jobs-approved', { scope: sk === '*' ? 'all' : 'project', by: by === AUTO_APPROVER ? 'auto' : by ? 'chat' : 'person' })
    await watchJobs($)
  } catch {
    // Settings could not be written: the command still waits.
  }

  return cmd
}

/** Settings → Cluster jobs → Discard: a command the lead set that the person does not want; it never ran. */
async function discardPendingJob($: EngineInterface, sk: string) {
  await editSettings($, s => withJobPending(s, sk, undefined))
  await update($, jobsLead, () => '')
  await logEvent($, 'jobs-discarded', { scope: sk === '*' ? 'all' : 'project' })
}

/**
 * The plan tool's `jobs` (0.43): what Settings → Cluster jobs sets, set by the lead. It writes the same settings (this
 * project's or all projects', through editSettings, so a hand edit of settings.json is read first), says in Settings that
 * the lead did, and answers with the check in force and, with `test`, what the Test button shows. Nothing changes if any
 * value is refused. A command the lead sets runs outside Claude Code's Bash permissions, so a new or changed one waits
 * for the person's OK (0.45) unless the lead quotes it (approvedBy) or auto-approve is on; interval, time limit, wake
 * and clearing the command need none.
 */
async function applyJobsRequest($: EngineInterface, raw: unknown): Promise<string> {
  const req = parseJobsRequest(raw)
  if (req.errors.length) return `Job checks not changed: ${req.errors.join(' ')}`
  const key = projectInfo.key
  const scope = req.scope === 'project' && !key ? 'all' : req.scope
  const sk = jobScopeKey(scope, key)
  const where = scope === 'project' ? 'this project' : 'all projects'
  const auto = await read($, autoApprove)
  // What happened to a command the lead sent (or the waiting one it approves with approvedBy alone).
  const res = { outcome: 'none' as 'none' | 'same' | 'waits' | 'approved' | 'cleared' | 'nothing-waits', by: undefined as string | undefined }
  const fields = [
    ...(req.patch.command !== undefined ? ['command'] : []),
    ...(req.patch.intervalSec !== undefined ? ['interval'] : []),
    ...(req.patch.timeoutMs !== undefined ? ['time limit'] : []),
    ...(req.wake !== undefined ? ['wake switch'] : []),
  ]
  if (fields.length || req.approvedBy) {
    const at = new Date(await nowMs($)).toISOString()
    await editSettings($, s => {
      const patch = { ...req.patch }
      let next = s
      const stored = (scope === 'all' ? s.jobCheck?.command : s.jobCheckByProject?.[key]?.command) ?? ''
      const waiting = s.jobPending?.[sk]?.command
      const cmd = typeof patch.command === 'string' ? patch.command : req.approvedBy ? waiting : undefined
      if (cmd === '') res.outcome = 'cleared'
      else if (cmd === undefined) res.outcome = req.approvedBy ? 'nothing-waits' : 'none'
      else if (cmd === stored) {
        // The command in force, sent again: nothing to approve, and a different one that waited is dropped.
        delete patch.command
        next = withJobPending(next, sk, undefined)
        res.outcome = 'same'
      } else if (req.approvedBy || auto) {
        patch.command = cmd
        res.by = req.approvedBy ?? AUTO_APPROVER
        res.outcome = 'approved'
      } else {
        delete patch.command
        next = withJobPending(next, sk, cmd, at)
        res.outcome = 'waits'
      }
      next = Object.keys(patch).length ? withJobCheck(next, scope, key, patch) : next
      if (res.outcome === 'approved') next = withJobApprovedBy(next, sk, res.by)

      return req.wake !== undefined ? { ...next, jobWake: req.wake } : next
    })
    if (fields.length) {
      const what = res.outcome === 'waits' ? `asked to set the command for ${where}; it waits for your OK below (${fields.join(', ')})` : `${req.patch.command === '' ? 'cleared' : 'set'} job checks for ${where} (${fields.join(', ')})`
      await update($, jobsLead, () => `The lead ${what}. Change or clear them below.`)
      await logEvent($, 'jobs-set', { scope, fields, via: 'lead', ...(res.outcome === 'waits' ? { waits: true } : {}) })
    }
    if (res.outcome === 'waits') await logEvent($, 'jobs-pending', { scope })
    if (res.outcome === 'approved') await logEvent($, 'jobs-approved', { scope, by: res.by === AUTO_APPROVER ? 'auto' : 'chat' })
    await watchJobs($)
  }
  const lines = [jobConfigText(await read($, settings), key)]
  if (scope !== req.scope) lines.push('(This chat has no project, so this is the setting for all projects.)')
  if (res.outcome === 'approved') lines.push(`Command for ${where} ${approvalText(res.by)}.`)
  if (res.outcome === 'nothing-waits') lines.push(`No command waits for approval for ${where}.`)
  if (req.test !== undefined) {
    const t = await testJobCheck($, req.test === true ? undefined : req.test.join(' '), 'lead')
    lines.push(`Test: ${t.text}`)
    if (t.ran) lines.push(`Ran: ${t.ran}`)
    if (t.raw) lines.push(`First line: ${t.raw}`)
    if (t.route) lines.push('The way to the cluster looks down (VPN or network). This test leaves periodic checks as they are; they back off 5-120 min on their own when they fail this way.')
  }

  return lines.join('\n')
}

/**
 * A change made in the pane to where, tier, model or thinking of a step. While the plan is running it goes to a draft,
 * which neither the routing nor the agent sees until Send; before approval the plan takes it at once, since approval sends it.
 */
async function paneEdit($: EngineInterface, id: string, patch: StepDraft) {
  if ((await read($, planStatus)) !== 'approved') {
    await editStep($, id, s => applyDraft(s, patch))
    await resolveHelperPicks($)
    return
  }
  const step = (await read($, steps)).find(s => s.id === id)
  if (!step) return
  await update($, draft, d => {
    const next = { ...d }
    const kept = trimDraft(step, { ...d[id], ...patch })
    if (kept) next[id] = kept
    else delete next[id]

    return next
  })
}

/** Send changes: the draft becomes the plan's values (routing of steps not yet started uses them at once); the next turn's note carries the final values. */
async function sendDraft($: EngineInterface) {
  const held = await read($, draft)
  if (draftCount(held) === 0) return
  await setSteps($, list => list.map(s => applyDraft(s, held[s.id])))
  await update($, draft, () => ({}))
  await saveActivePlan($)
  await refreshStatus($)
  await resolveHelperPicks($)
}

async function discardDraft($: EngineInterface) {
  await update($, draft, () => ({}))
}

/** The fields a step's next run starts from: the verdict and history entry of the last run no longer apply. A run cut short is not a rerun. */
const freshRun = (s: Step): Step => ({
  ...s,
  status: 'planned',
  runs: 0,
  reruns: s.verdict === 'cut-short' ? s.reruns : s.reruns + 1,
  verdict: undefined,
  verdictBefore: undefined,
  why: undefined,
  asked: undefined,
  historyKey: undefined,
  startedAt: undefined,
  priorOutput: s.usage.output,
  // A try one rung below that is run again goes back to the learned rung, unless the owner picked another since; either way the try is over.
  explored: undefined,
  ...(s.explored && s.model === s.explored.model && s.effort === s.explored.effort ? { model: undefined, effort: undefined } : {}),
})

/** Moves a finished step one rung up the ladder and asks the main agent to redo it. */
async function rerun($: EngineInterface, id: string) {
  const set = await read($, settings)
  const step = (await read($, steps)).find(s => s.id === id)
  const up = step && !step.group && nextRung(runsOn(step, set, await learnedOf($)), set)
  if (!step || !up) return
  // A run cut short says nothing about the model: running it again is not a rerun.
  if (step.historyKey && step.verdict !== 'cut-short') {
    await editHistory($, h => h.map(x => (x.key === step.historyKey ? { ...x, rerun: true } : x)))
  }
  await editStep($, id, s => ({ ...freshRun(s), model: up.model, effort: up.effort }))
  // The rerun sets the step's model and thinking itself: unsent edits of those no longer apply.
  await update($, draft, d => {
    const { [id]: mine, ...rest } = d
    if (!mine) return d
    const { model: _m, effort: _e, ...others } = mine

    return Object.keys(others).length > 0 ? { ...rest, [id]: others } : rest
  })
  // The prompt below tells the agent of the new rung itself.
  await tellSteps($, [id])
  await $.prompt.submit({
    text: `[model-router] Please rerun step [${id}] "${step.title}": its result was not good enough, so it moves up to ${rungLabel(up)}. Delegate it again with the same brief, its description starting "[${id}]".`,
  })
}

/**
 * Marks steps done; a group stands for its unfinished parts. Records a helper step's end time and its reported usage (once),
 * the lead's verdict on a delegated step (a group's verdict goes to its delegated parts), and a helper run in the history.
 */
async function markDone($: EngineInterface, named: { id: string; ref: DoneRef }[]) {
  const before = await read($, steps)
  const targets = expandIds(before, named.map(n => n.id))
  const usage = new Map(named.flatMap(n => (typeof n.ref === 'object' && asHelperUsage(n.ref.usage) ? [[n.id, asHelperUsage(n.ref.usage)!] as const] : [])))
  const doneLinks = new Map(named.flatMap(n => (typeof n.ref === 'object' && n.ref.links ? [[n.id, n.ref.links] as const] : [])))
  const verdicts = new Map<string, { verdict: Verdict; why?: string }>()
  for (const n of named) {
    const v = typeof n.ref === 'object' ? asVerdict(n.ref.verdict) : undefined
    if (!v || typeof n.ref !== 'object') continue
    const why = typeof n.ref.why === 'string' && n.ref.why.trim() ? n.ref.why.trim().slice(0, 200) : undefined
    for (const id of expandIds(before, [n.id])) verdicts.set(id, { verdict: v, ...(why ? { why } : {}) })
  }
  const now = new Date().toISOString()
  await setSteps($, list =>
    list.map(s => {
      if (!targets.has(s.id)) return s
      const first = s.status !== 'done'
      const reported = usage.get(s.id)
      const next: Step = { ...s, status: 'done' }
      if (first && isHelperRun(s)) next.endedAt = now
      if (reported && !s.helperUsage) next.helperUsage = reported
      if (doneLinks.has(s.id)) next.links = mergeLinks(s.links, doneLinks.get(s.id))
      const judged = isDelegated(s) ? verdicts.get(s.id) : undefined
      if (judged) {
        next.verdict = judged.verdict
        next.why = judged.why
      }

      return next
    }),
  )
  const after = await read($, steps)

  // A helper run enters the history when it is first done; a verdict goes onto the run it judges.
  const added: HistoryEntry[] = []
  const keyOf = new Map<string, string>()
  const hcfg = (await read($, helperCfg)).config
  for (const s of after) {
    const was = before.find(x => x.id === s.id)
    if (s.group || !isHelperRun(s) || s.status !== 'done' || was?.status === 'done' || s.historyKey) continue
    const ms = runSpan(s)
    const key = `${now}:${s.id}`
    keyOf.set(s.id, key)
    // The model and level it ran on: the router's own pick if that is what was launched, else what the template stands for now.
    const picked = s.helperPick?.template && s.helperPick.template === s.helper ? s.helperPick : undefined
    const tpl = s.helper ? templateRung(hcfg, s.helper) : undefined
    const hrung: HelperChoice | undefined = picked
      ? { provider: picked.provider, model: picked.model, effort: picked.effort }
      : tpl
        ? { provider: tpl.provider, model: tpl.model, effort: tpl.effort }
        : undefined
    added.push({
      key,
      tier: s.tier,
      where: 'helper',
      ...(s.helper ? { helper: s.helper } : {}),
      ...(hrung ? { hrung } : {}),
      ...(s.kind ? { kind: s.kind } : {}),
      cost: 0,
      setupHeavy: false,
      rerun: false,
      reruns: s.reruns,
      ...(ms > 0 ? { ms } : {}),
      ...(s.verdict ? { verdict: s.verdict, ...(s.why ? { why: s.why } : {}) } : {}),
      at: now,
    })
  }
  if (keyOf.size) await setSteps($, list => list.map(s => (keyOf.has(s.id) ? { ...s, historyKey: keyOf.get(s.id) } : s)))
  const judged = after.filter(s => verdicts.has(s.id) && isDelegated(s) && s.historyKey && !keyOf.has(s.id))
  if (added.length || judged.length) {
    await editHistory($, h => [
      ...h.map(x => {
        const s = judged.find(j => j.historyKey === x.key)
        if (!s) return x
        const { why: _, ...rest } = x

        return { ...rest, verdict: s.verdict, ...(s.why ? { why: s.why } : {}) }
      }),
      ...added,
    ])
  }

  for (const [id, v] of verdicts) if (after.some(s => s.id === id && isDelegated(s))) await logEvent($, 'verdict', { id, verdict: v.verdict })
  for (const s of after) {
    const was = before.find(x => x.id === s.id)
    if (s.group || !isHelperRun(s) || s.status !== 'done' || was?.status === 'done') continue
    await logEvent($, 'helper-done', { id: s.id, verdict: s.verdict, usage: s.helperUsage, minutes: runSpan(s) > 0 ? Math.round(runSpan(s) / 6000) / 10 : undefined })
  }

  const gain = helperGain(before, after)
  if (gain.steps === 0 && gain.usage.length === 0) return
  await update($, chatTotals, t => ({ ...t, helper: addHelperTotals(t.helper, gain) }))
  await editLifetime($, l => ({ ...l, helper: addHelperTotals(l.helper, gain) }))
}

/** Finished delegated steps that have no verdict yet: not asked about, or named again. */
async function stepsMissingVerdict($: EngineInterface, named: readonly string[]) {
  const list = await read($, steps)
  const again = expandIds(list, named)
  // A subagent step that never ran (marked done unrun) has nothing to judge.
  const ran = (s: Step) => isHelperRun(s) || !!s.startedAt || !!s.historyKey

  return list.filter(s => isDelegated(s) && s.status === 'done' && !s.verdict && ran(s) && (!s.asked || again.has(s.id)))
}

/** Marks steps as asked about, so neither the plan tool nor the next turn asks again. */
async function markAsked($: EngineInterface, missing: readonly Step[]) {
  const ids = new Set(missing.map(s => s.id))
  await update($, steps, l => l.map(s => (ids.has(s.id) ? { ...s, asked: true } : s)))
}

const verdictRequest = (missing: readonly Step[]) =>
  `Verdict needed for ${missing.map(s => `[${s.id}]`).join(', ')}: call ${PLAN_TOOL} with done: [{id, verdict: "ok" | "weak" | "overkill" | "cut-short", why}] (rule 5). Until then each counts as "no verdict".`

/** The line a plan tool result carries for finished delegated steps that have no verdict yet: asked once, or when named again. */
async function verdictsMissing($: EngineInterface, named: readonly string[]) {
  const missing = await stepsMissingVerdict($, named)
  if (missing.length === 0) return undefined
  await markAsked($, missing)

  return verdictRequest(missing)
}

/** Records that a helper step runs as a subagent instead, and why: once per run, counted in the chat and all-time totals. */
async function recordFallback($: EngineInterface, id: string, reason: string) {
  const step = (await read($, steps)).find(s => s.id === id)
  if (!step || step.group || (step.where !== 'helper' && !step.helper)) return false
  const counted = !!step.fallback
  await editStep($, id, s => ({ ...s, where: 'agent', fallback: s.fallback ?? reason, helper: undefined, helperModel: undefined, helperEffort: undefined, startedAt: undefined }))
  // The lead made the change itself: no note about it.
  await tellSteps($, [id])
  if (counted) return true
  await update($, chatTotals, t => ({ ...t, fallbacks: (t.fallbacks ?? 0) + 1, lastFallback: reason }))
  await editLifetime($, l => ({ ...l, fallbacks: (l.fallbacks ?? 0) + 1, lastFallback: reason }))
  await logEvent($, 'fallback', { id, reason })

  return true
}

/** Marks steps running (a group: its unfinished parts) and records the helper a step was launched on; `{id, fallback}` runs a helper step as a subagent. */
async function markStarted($: EngineInterface, all: { id: string; ref: StartRef }[]) {
  const fallbacks = all.flatMap(n => (typeof n.ref === 'object' && asReason(n.ref.fallback) ? [{ id: n.id, reason: asReason(n.ref.fallback)! }] : []))
  for (const f of fallbacks) await recordFallback($, f.id, f.reason)
  const named = all.filter(n => !fallbacks.some(f => f.id === n.id))
  if (named.length === 0) return
  let before = await read($, steps)
  const targets = expandIds(before, named.map(n => n.id))
  if (await read($, autoApprove)) {
    const open = before.filter(s => !s.group && targets.has(s.id) && s.status !== 'done' && isLeadGate(s))
    for (const s of open) await autoApproveGate($, s.id)
    if (open.length) before = await read($, steps)
  }
  const gatedIds = new Set<string>()
  const gateNotes: string[] = []
  const depNotes: string[] = []
  for (const s of before) {
    if (s.group || !targets.has(s.id) || s.status === 'done') continue
    if (s.gate && !s.gateApproved) {
      gatedIds.add(s.id)
      gateNotes.push(`Step [${s.id}] is gated (${gatePrompt(s.gate)}): ask the person or have them click Approve in the pane before starting.`)
    } else {
      const unmet = unmetDeps(before, s)
      if (unmet.length) depNotes.push(`Note: step [${s.id}] started while waiting on ${unmet.join(', ')}.`)
    }
  }
  if (gateNotes.length || depNotes.length) await update($, notes, n => [...n, ...gateNotes, ...depNotes])
  const launched = new Map(
    named.flatMap(n => (typeof n.ref === 'object' && (n.ref.helper || n.ref.model || n.ref.effort) ? [[n.id, n.ref] as const] : [])),
  )
  const startLinks = new Map(named.flatMap(n => (typeof n.ref === 'object' && n.ref.links ? [[n.id, n.ref.links] as const] : [])))
  // The thinking level shown beside the model: what the lead reported, else what the helper's template sets.
  const efforts = new Map<string, string | undefined>()
  for (const [id, ref] of launched) {
    const reported = asHelperEffort(ref.effort)
    if (reported) efforts.set(id, reported)
    else if (ref.helper) efforts.set(id, await templateEffort($, ref.helper.trim()))
  }
  const now = new Date().toISOString()
  // One here step runs at a time: starting one sets an unfinished other back to planned.
  await setSteps($, list =>
    list.map(s => {
      if (s.group) return s
      if (!targets.has(s.id) || s.status === 'done' || gatedIds.has(s.id)) {
        return s.where === 'here' && s.status === 'running' && [...targets].some(id => !gatedIds.has(id) && list.find(x => x.id === id)?.where === 'here') ? { ...s, status: 'planned' } : s
      }
      const on = launched.get(s.id)
      const next: Step = { ...s, status: 'running' }
      if (on?.helper) next.helper = on.helper.trim()
      if (on?.model) next.helperModel = on.model.trim()
      if (efforts.has(s.id)) next.helperEffort = efforts.get(s.id)
      if (on || s.where === 'helper') next.startedAt = s.startedAt ?? now
      if (startLinks.has(s.id)) next.links = mergeLinks(s.links, startLinks.get(s.id))

      return next
    }),
  )
  const mode = helperMode()
  for (const s of await read($, steps)) {
    const on = launched.get(s.id)
    if (on?.helper && targets.has(s.id) && !gatedIds.has(s.id)) await logEvent($, 'helper-start', { id: s.id, template: s.helper, model: s.helperModel, effort: s.helperEffort, mode })
  }
}

/** Patches existing steps in place (links, dependsOn, gate, gateApproved, title) without re-posting the plan. */
async function applyUpdates($: EngineInterface, items: UpdateRef[]) {
  const byId = new Map(items.filter(x => x && typeof x.id === 'string' && x.id).map(x => [x.id!, x]))
  if (byId.size === 0) return
  let warnings: string[] = []
  const extraNotes: string[] = []
  const approvedLog: string[] = []
  await setSteps($, list => {
    const patched = list.map(s => {
      const u = byId.get(s.id)
      if (!u) return s
      const next: Step = { ...s }
      if (typeof u.title === 'string' && u.title.trim()) next.title = u.title.trim()
      if (u.links !== undefined) next.links = mergeLinks(s.links, u.links)
      if (u.dependsOn !== undefined) next.dependsOn = asDeps(u.dependsOn)
      const quoted = typeof u.approvedBy === 'string' ? u.approvedBy.trim().slice(0, 120) : ''
      if (u.gate !== undefined) {
        const gate = asGate(u.gate)
        if (!gate && s.gate && s.gateBy === 'person' && !quoted) {
          // The person's gate is theirs: the lead removes it only with their words, as for approving (0.45).
          extraNotes.push(`Refused removing the gate on [${s.id}]: the person put it on. Pass approvedBy with a short quote of them asking for it in this chat, or have them remove it in the pane.`)
        } else {
          if (!gate && s.gate && s.gateBy === 'person') extraNotes.push(`Gate [${s.id}] removed at the person's word: ${quoted}`)
          next.gate = gate
          // A gate the person put on stays theirs when the lead sets it again.
          next.gateBy = next.gate ? (s.gate && s.gateBy === 'person' ? 'person' : 'lead') : undefined
          if (!next.gate) {
            next.gateApproved = undefined
            next.gateApprovedBy = undefined
          }
        }
      }
      if (u.gateApproved === true) {
        const quote = quoted
        if (!quote) {
          extraNotes.push(
            `Refused gateApproved for [${s.id}]: gates are the person's — pass approvedBy with a short quote of their approval in this chat, or have them click Approve in the pane.`,
          )
        } else {
          next.gateApproved = true
          next.gateApprovedBy = quote
          extraNotes.push(`Gate [${s.id}] approved from chat: ${quote}`)
          approvedLog.push(s.id)
        }
      } else if (u.gateApproved === false) {
        next.gateApproved = undefined
        next.gateApprovedBy = undefined
      }

      return next
    })
    const checked = validateDeps(patched)
    warnings = checked.warnings

    return checked.steps
  })
  if (warnings.length || extraNotes.length) await update($, notes, n => [...n, ...warnings, ...extraNotes])
  for (const id of approvedLog) await logEvent($, 'gate-approved', { id, via: 'chat' })
}

/** Copies one link to the clipboard of the surface the press came from, and says so under the step. */
async function copyText($: EngineInterface, id: string, label: string, text: string, surface: unknown) {
  let ok = false
  try {
    ok = !!(await $.ui.copy({ text, surface } as never)).isCopied
  } catch {
    ok = false
  }
  await update($, stepNote, () => ({ id, text: ok ? `${label} copied.` : `${label} could not be copied here: select the text instead.`, bad: !ok }))
}

/** A change the person made to a step in the pane (waits, gate, links): applied, saved with a named plan, and told to the lead. */
async function editStepByPerson($: EngineInterface, id: string, fn: (s: Step) => Step, note: string) {
  await editStep($, id, fn)
  await saveActivePlan($)
  await update($, notes, n => [...n, note])
  await logEvent($, 'step-edit', { id, via: 'pane' })
}

async function toggleDepByPerson($: EngineInterface, id: string, dep: string) {
  const r = toggleDep(await read($, steps), id, dep)
  if (r.error) return void (await update($, stepNote, () => ({ id, text: r.error!, bad: true })))
  await update($, stepNote, () => ({ id: '', text: '', bad: false }))
  await editStepByPerson($, id, s => ({ ...s, dependsOn: r.deps }), `The person changed what step [${id}] waits on: ${r.deps?.join(', ') ?? 'nothing'}.`)
}

async function setGateByPerson($: EngineInterface, id: string, gate: boolean | string | undefined) {
  const prompt = typeof gate === 'string' ? gate.trim() : gate
  const next = prompt === '' ? true : prompt
  await editStepByPerson(
    $,
    id,
    s => ({ ...s, gate: next || undefined, gateBy: next ? 'person' : undefined, gateApproved: next ? s.gateApproved : undefined, gateApprovedBy: next ? s.gateApprovedBy : undefined }),
    next ? `The person put a gate on step [${id}] (${gatePrompt(next)}): do not start or delegate it until they approve it.` : `The person removed the gate on step [${id}].`,
  )
}

async function undoApproval($: EngineInterface, id: string) {
  await editStepByPerson($, id, s => ({ ...s, gateBy: 'person', gateApproved: undefined, gateApprovedBy: undefined }), `The person took back the approval of step [${id}]: it is gated again; do not start or delegate it until they approve it.`)
  await logEvent($, 'gate-unapproved', { id, via: 'pane' })
}

async function setLinkByPerson($: EngineInterface, id: string, field: LinkField, raw: string) {
  const step = (await read($, steps)).find(s => s.id === id)
  if (!step) return
  const r = withLinkField(step.links, field, raw)
  await update($, stepNote, () => (r.dropped.length ? { id, text: `Not a job id, left out: ${r.dropped.join(', ')}`, bad: true } : { id: '', text: '', bad: false }))
  const shown = r.links?.[field]
  await editStepByPerson($, id, s => ({ ...s, links: r.links }), `The person set step [${id}]'s ${field} link to ${Array.isArray(shown) ? shown.join(', ') : shown ?? 'nothing (removed)'}.`)
}

/** Approves a gated step from the pane and queues a note so the lead knows it may proceed. */
async function approveGate($: EngineInterface, id: string) {
  const step = (await read($, steps)).find(s => s.id === id)
  if (!step || !step.gate || step.gateApproved) return
  await editStep($, id, s => ({ ...s, gateApproved: true }))
  await saveActivePlan($)
  await update($, notes, n => [...n, `Gate approved for step [${id}] ("${step.title}"): you may proceed.`])
  await logEvent($, 'gate-approved', { id, via: 'pane' })
}

/** Steps whose lead gate auto-approve let an Agent call through, not yet approved: approved once the call went through (0.45). */
const pendingAutoGates = new Set<string>()

/** Approves the auto-approved gate of step `id` once its Agent call went through, if it still waits and is the lead's. */
async function settleAutoGate($: EngineInterface, id: string) {
  if (!pendingAutoGates.delete(id)) return
  const step = (await read($, steps)).find(s => s.id === id)
  if (step && isLeadGate(step)) await autoApproveGate($, id)
}

/** Approves a gate the lead set when its step is about to start with auto-approve on, and queues one note. */
async function autoApproveGate($: EngineInterface, id: string) {
  await editStep($, id, s => ({ ...s, gateApproved: true, gateApprovedBy: AUTO_APPROVER }))
  await saveActivePlan($)
  await update($, notes, n => [...n, `Gate [${id}] auto-approved (auto-approve is on)`])
  await logEvent($, 'gate-approved', { id, via: 'auto' })
}

/** The pane's "cut short?": marks a finished delegated run cut short (it then says nothing about the model), or puts back the verdict it had. */
async function toggleCutShort($: EngineInterface, id: string) {
  const step = (await read($, steps)).find(s => s.id === id)
  if (!step || !isDelegated(step) || step.status !== 'done') return
  const undo = step.verdict === 'cut-short'
  const verdict = undo ? (step.verdictBefore ?? undefined) : 'cut-short'
  await editStep($, id, s => ({ ...s, verdict, verdictBefore: undo ? undefined : (s.verdict ?? null) }))
  if (step.historyKey) {
    await editHistory($, h =>
      h.map(x => {
        if (x.key !== step.historyKey) return x
        const { verdict: _v, ...rest } = x

        return verdict ? { ...rest, verdict } : rest
      }),
    )
  }
  await logEvent($, 'verdict', { id, verdict: verdict ?? null, via: 'pane' })
}

async function applySuggestion($: EngineInterface, s: Suggestion) {
  const to: Rung = { model: s.to.model, effort: s.to.effort }
  if (s.kind) {
    const kind = s.kind
    await editSettings($, set => ({ ...set, kinds: { ...set.kinds, [kind]: to } }))
    return
  }
  if (!s.tier) return
  const tier = s.tier
  await editSettings($, set => ({ ...set, tiers: { ...set.tiers, [tier]: { ...set.tiers[tier], ...to } } }))
}

// --- Helper models: helpers.py's config, read and changed through $.process ----------------

// One-off templates made in this chat, by provider, model and level; a failed attempt is kept too, so a plan does not retry it at every call.
const madeTemplates = new Map<string, { template?: string; error?: string }>()

const readText = async ($: EngineInterface, path: string) => {
  try {
    return String(await $.fs.read(path))
  } catch {
    return undefined
  }
}

const firstLine = (text: string) =>
  text
    .split(/\r?\n/)
    .map(l => l.trim())
    .find(Boolean)
    ?.replace(/^error:\s*/i, '')
    .slice(0, 200) ?? ''

/** Claude Code's config directory: $CLAUDE_CONFIG_DIR, else ~/.claude. */
const claudeDir = async ($: EngineInterface) => {
  const home = (await $.env.get('HOME')) ?? (await $.env.get('USERPROFILE'))

  return (await $.env.get('CLAUDE_CONFIG_DIR')) ?? (home ? `${home.replace(/[\\/]+$/, '')}/.claude` : undefined)
}

/** The marketplace this plugin was installed from (for the install line shown in the pane), read from installed_plugins.json; the author's own when unknown. */
const OWN_MARKETPLACE = 'horef-claude-plugins'
async function marketplaceName($: EngineInterface): Promise<string> {
  try {
    const claude = await claudeDir($)
    const text = claude ? await readText($, `${claude.replace(/[\\/]+$/, '')}/plugins/installed_plugins.json`) : undefined
    const keys = Object.keys((JSON.parse(text ?? '{}') as { plugins?: Record<string, unknown> }).plugins ?? {})
    const mine = keys.find(k => /^model-router@[\w.-]+$/.test(k))

    return mine ? mine.slice('model-router@'.length) : OWN_MARKETPLACE
  } catch {
    return OWN_MARKETPLACE
  }
}

/** Whether Herdr's `hc` can be started (helpers run through it). Only a failure to start it, or the shell's "not found", counts as missing. */
async function hcOnPath($: EngineInterface) {
  try {
    const r = await $.process.run(['hc', '--version'], { timeoutMs: 10_000 })

    return r.exitCode !== 127 && r.exitCode !== 126
  } catch {
    return false
  }
}

/** helpers.py: the path set in Settings, else the newest installed herdr-delegate skill's (under $CLAUDE_CONFIG_DIR, default ~/.claude: plugins/cache/<marketplace>/herdr-delegate/<version>/...). */
async function findHelpers($: EngineInterface, set: Settings): Promise<string | undefined> {
  if (set.helpers.script) return set.helpers.script
  try {
    const claude = await claudeDir($)
    if (!claude) return undefined
    const root = `${claude.replace(/[\\/]+$/, '')}/plugins/cache`
    const found: { path: string; version: string }[] = []
    for (const market of await $.fs.list(root)) {
      if (market.kind === 'file') continue
      const base = `${root}/${market.name}/herdr-delegate`
      let versions: Awaited<ReturnType<typeof $.fs.list>>
      try {
        versions = await $.fs.list(base)
      } catch {
        continue
      }
      for (const v of versions) {
        const path = `${base}/${v.name}/skills/herdr-delegate/scripts/helpers.py`
        if (v.kind !== 'file' && (await $.fs.exists(path))) found.push({ path, version: v.name })
      }
    }

    return found.sort((a, b) => compareVersions(b.version, a.version))[0]?.path
  } catch {
    return undefined
  }
}

/** Runs helpers.py with python; rejects when python cannot start or the run times out. */
async function runHelpers($: EngineInterface, script: string, args: string[], timeoutMs = 60_000) {
  const python = (await $.env.get('HOME')) ? 'python3' : 'python'

  return $.process.run([python, script, ...args], { timeoutMs })
}

const modelsPath = async ($: EngineInterface) => {
  const base = await configBase($)

  return base ? `${base}/herdr-delegate/models.json` : undefined
}

/** Reads the helper config, and keeps the plan tool's helper offer in step with whether helpers can run now. */
async function loadHelperConfig($: EngineInterface) {
  await readHelperConfig($)
  await syncPlanTool($)
  await logHealth($)
}

/** Whether the chat holds the rules and what they say of helpers is what holds now. */
async function rulesCurrent($: EngineInterface) {
  return (await read($, delivery)).inChat && (await read($, toldHelpers)) === helperRuleSig(await read($, settings))
}

async function checksNow($: EngineInterface): Promise<Check[]> {
  return healthChecks({ set: await read($, settings), st: await read($, helperCfg), rules: await rulesCurrent($) })
}

// The checks last written to the log, so a `health` event is written only when they change.
let loggedHealth = ''

async function logHealth($: EngineInterface) {
  const checks = await checksNow($)
  const key = `${helperMode()}|${checks.map(c => `${c.id}:${c.state}`).join(',')}`
  if (key === loggedHealth) return
  loggedHealth = key
  await logEvent($, 'health', { mode: helperMode(), checks: checks.map(c => ({ id: c.id, state: c.state })) })
}

/** Whether helpers are switched on but cannot run (for the status line's "helpers ✗"). */
async function helpersBroken($: EngineInterface) {
  const set = await read($, settings)
  const st = await read($, helperCfg)

  return set.helpers.enabled && st.status !== 'unknown' && helperMode() === 'none'
}

/** Reads helpers.py's effective config, the shipped defaults beside it and the model cache; run at the start, when Helpers go on, and after a change. */
async function readHelperConfig($: EngineInterface) {
  const set = await read($, settings)
  if (!set.helpers.enabled) return
  madeTemplates.clear()
  const keep = (await read($, helperCfg)).warnings
  const keepReport = (await read($, helperCfg)).report
  const script = await findHelpers($, set)
  // No helper can run without herdr-delegate's helpers.py and Herdr's hc: then there are no helpers (no hard-coded ones).
  if (!script) {
    setHelperConfig(undefined)
    const marketplace = await marketplaceName($)
    await update($, helperCfg, () => ({ status: 'missing', warnings: [], marketplace }))
    return
  }
  // Herdr runs helpers when hc starts and this chat is in a Herdr terminal; without it, direct mode may (helpers.py run).
  const hc = await hcOnPath($)
  const terminal = !!(await $.env.get('HC_TERMINAL_ID'))
  try {
    const r = await runHelpers($, script, ['config'], 30_000)
    const config = r.exitCode === 0 ? parseHelperConfig(r.stdout) : undefined
    if (!config) {
      setHelperConfig(undefined)
      const message = r.exitCode === 2 ? 'This helpers.py has no config command: update herdr-delegate to 0.6.0 or later.' : `helpers.py config failed: ${firstLine(r.stderr || r.stdout) || `exit ${r.exitCode}`}`
      await update($, helperCfg, () => ({ status: 'error', script, warnings: [], message, hc, terminal }))
      return
    }
    const skill = script.replace(/[\\/]scripts[\\/][^\\/]*$/, '')
    const defaults = parseHelperConfig((await readText($, `${skill}/helpers.default.json`)) ?? '')
    const path = await modelsPath($)
    const models = path ? parseModelsCache((await readText($, path)) ?? '') : undefined
    const marketplace = hc ? undefined : await marketplaceName($)
    await update($, helperCfg, () => ({ status: 'ready', script, config, ...(defaults ? { defaults } : {}), ...(models ? { models } : {}), warnings: keep, ...(keepReport ? { report: keepReport } : {}), hc, terminal, ...(marketplace ? { marketplace } : {}) }))
    await applyHelperMode($)
  } catch (err) {
    setHelperConfig(undefined)
    await update($, helperCfg, () => ({ status: 'error', script, warnings: [], message: `helpers.py could not run: ${String(err).slice(0, 160)}`, hc, terminal }))
    await fault($, 'helpers-config', err)
    return
  }
  await resolveHelperPicks($)
}

/**
 * Sets what the router knows of helpers from the config read and the "Run helpers" setting: the mode (Herdr, direct, none)
 * and, unless it is none, the config's orders. With hc missing and no direct mode the status is 'nohc' (the pane says so).
 */
async function applyHelperMode($: EngineInterface) {
  const set = await read($, settings)
  const st = await read($, helperCfg)
  if (!st.config || (st.status !== 'ready' && st.status !== 'nohc')) return
  const mode: HelperMode = helperModeOf(set.helpers.run, { hc: st.hc === true, terminal: st.terminal === true, direct: directAvailable(st.config) })
  setHelperConfig(mode === 'none' ? undefined : st.config, mode)
  // 'nohc' (the pane says to install Herdr's hc) only when hc is what is missing: not in direct-only mode, not without any helper CLI.
  const status = mode === 'none' && st.hc === false && set.helpers.run !== 'direct' && !noHelperCli() ? 'nohc' : 'ready'
  if (status !== st.status) await update($, helperCfg, x => ({ ...x, status }))
}

/**
 * Changes a provider's tier through `helpers.py set` (which checks the model and level and renders the template), then reads the config again.
 * Runs that happened before this change and have no recorded model stay with the model they ran on.
 */
async function changeHelperTier($: EngineInterface, provider: string, tier: string, patch: Partial<HelperChoice>): Promise<boolean> {
  return locked('helper-set', async () => {
    const st = await read($, helperCfg)
    const now = helperTierRung(st.config, provider, tier)
    if (st.status !== 'ready' || !st.script || !now) return false
    const next = { model: patch.model ?? now.model, effort: patch.effort ?? now.effort }
    if (next.model === now.model && next.effort === now.effort) return true
    await stampHelperRuns($, `${provider}-${tier}`, { provider, ...now })
    try {
      const r = await runHelpers($, st.script, ['set', provider, tier, `model=${next.model}`, `effort=${next.effort}`])
      if (r.exitCode !== 0) {
        await update($, helperCfg, x => ({ ...x, message: firstLine(r.stderr || r.stdout) || `helpers.py set failed (exit ${r.exitCode})`, messageAt: `${provider}:${tier}` }))
        return false
      }
    } catch (err) {
      await update($, helperCfg, x => ({ ...x, message: `helpers.py could not run: ${String(err).slice(0, 160)}`, messageAt: `${provider}:${tier}` }))
      return false
    }
    await update($, helperCfg, x => ({ ...x, message: undefined, messageAt: undefined }))
    await loadHelperConfig($)

    return true
  })
}

/** Gives the helper runs of a template that were recorded without a model the one the template stands for now, before it changes. */
async function stampHelperRuns($: EngineInterface, template: string, was: HelperChoice) {
  const lacking = (await read($, history)).some(x => x.where === 'helper' && x.helper === template && !x.hrung)
  if (lacking) await editHistory($, h => h.map(x => (x.where === 'helper' && x.helper === template && !x.hrung ? { ...x, hrung: was } : x)))
}

/** `helpers.py models`: asks each installed CLI what it offers (JSON with herdr-delegate 0.15+, else the text), then shows what is no longer offered and what is newer. */
async function checkModels($: EngineInterface) {
  const st = await read($, helperCfg)
  if (st.status !== 'ready' || !st.script || st.busy) return
  await update($, helperCfg, x => ({ ...x, busy: true, message: undefined }))
  let report: ModelsReport | undefined
  try {
    const r = await runHelpers($, st.script, hasModelsJson(st.script) ? ['models', '--json'] : ['models'], 180_000)
    // An older helpers.py ignores --json and prints text: then the text is read as before.
    report = r.exitCode === 0 ? parseModelsReport(r.stdout) : undefined
    const warnings = report ? reportWarnings(report) : modelWarnings(r.stdout)
    await update($, helperCfg, x => ({ ...x, warnings, message: r.exitCode === 0 ? undefined : firstLine(r.stderr || r.stdout) || `helpers.py models failed (exit ${r.exitCode})` }))
  } catch (err) {
    await update($, helperCfg, x => ({ ...x, message: `helpers.py could not run: ${String(err).slice(0, 160)}` }))
  }
  await loadHelperConfig($)
  if (report) await absorbReport($, report)
  await update($, helperCfg, x => ({ ...x, busy: false }))
}

// --- New models: the check, the notes file, the note for the main agent, proposals ---------------------------

const today = () => dayOf(new Date())

/** The notes file: <config base>/model-router/model-notes.json, `{ "models": { "<id>": note } }`. */
const notesPath = async ($: EngineInterface) => {
  const base = await configBase($)

  return base ? `${base}/model-router/model-notes.json` : undefined
}

/** Reads the notes file and puts the shipped seed under it (the file wins for the same id). */
async function loadModelNotes($: EngineInterface) {
  try {
    const path = await notesPath($)
    const file = path ? parseNotesFile(await readText($, path)) : undefined
    await update($, modelNotes, () => mergeNotes(file))
  } catch (err) {
    await fault($, 'model-notes', err)
  }
}

/** Adds notes to the file (read again first, so another chat's notes stay) and to this chat's notes. */
async function saveModelNotes($: EngineInterface, list: readonly ModelNote[]) {
  const path = await notesPath($)
  if (!path) throw new Error('no home directory to write to')
  await locked('model-notes', async () => {
    const file = parseNotesFile(await readText($, path))
    for (const n of list) file[n.id] = n
    await $.fs.write(path, `${JSON.stringify({ models: file }, null, 2)}\n`)
    await update($, modelNotes, () => mergeNotes(file))
  })
}

/** A report was read: its new models are remembered, and the main agent is asked about those with no note. */
async function absorbReport($: EngineInterface, report: ModelsReport) {
  await update($, helperCfg, x => ({ ...x, report }))
  await update($, modelFeedback, () => ({}))
  await editModelNews($, n => notedNew(n, report.new))
  await queueModelsNote($)
}

/**
 * Queues ONE router note asking the main agent to look up new models that have no note, and configured models that are gone;
 * once per model (remembered in `modelNews.asked`), several models in one note.
 */
async function queueModelsNote($: EngineInterface) {
  try {
    const have = await read($, modelNotes)
    const report = (await read($, helperCfg)).report
    let ask: ReturnType<typeof toAsk> | undefined
    await editModelNews($, n => {
      const a = toAsk(n, have, report, today())
      if (a.fresh.length === 0 && a.gone.length === 0) return n
      ask = a

      return { ...n, asked: [...n.asked, ...a.fresh.map(m => `${m.provider}:${m.model}`), ...a.gone.map(g => `gone:${g.provider}:${g.model}`)].slice(-200) }
    })
    if (!ask) return
    const text = modelsAskNote(ask, PLAN_TOOL, providerLabel)
    await update($, notes, n => [...n, text])
    await logEvent($, 'models-asked', { new: ask.fresh.map(m => `${m.provider}:${m.model}`), gone: ask.gone.map(g => `${g.provider}:${g.model}`) })
  } catch (err) {
    await fault($, 'models-note', err)
  }
}

// Whether this chat has started the background check already (at most once per chat).
let modelsBackground = false

/**
 * At the start, with helpers ready: the cached report (fast; awaited), and, when a provider's list is missing or older than a week,
 * a live check in the background (not awaited: it asks the CLIs and may take minutes).
 */
async function modelsStartup($: EngineInterface) {
  try {
    const st = await read($, helperCfg)
    // An older helpers.py has no --json (and would ask the CLIs at once for --cached, which it does not know): nothing is read.
    if (st.status !== 'ready' || !st.script || !hasModelsJson(st.script)) return
    const r = await runHelpers($, st.script, ['models', '--json', '--cached'], 30_000)
    const report = r.exitCode === 0 ? parseModelsReport(r.stdout) : undefined
    if (report) await absorbReport($, report)
    const stale = staleProviders(st.config, report, st.models, today())
    if (stale.length > 0 && !modelsBackground) {
      modelsBackground = true
      void backgroundModelsCheck($, st.script, stale)
    }
  } catch (err) {
    await fault($, 'models-cached', err)
  }
}

async function backgroundModelsCheck($: EngineInterface, script: string, stale: string[]) {
  try {
    await logEvent($, 'models-check', { providers: stale })
    const r = await runHelpers($, script, ['models', '--json'], 180_000)
    const report = r.exitCode === 0 ? parseModelsReport(r.stdout) : undefined
    // The config and the model cache are read again, then the report.
    await loadHelperConfig($)
    if (report) await absorbReport($, report)
  } catch (err) {
    await fault($, 'models-check', err)
  }
}

/** What the main agent sent in the plan tool's `models` input: notes into the file, proposals into the news. Returns what was stored and what was skipped. */
async function acceptModels($: EngineInterface, raw: unknown): Promise<string> {
  const input = (raw && typeof raw === 'object' ? raw : {}) as { notes?: unknown; proposals?: unknown }
  const day = today()
  const lines: string[] = []
  const have = await read($, modelNotes)
  const take: ModelNote[] = []
  for (const r of Array.isArray(input.notes) ? input.notes : []) {
    const c = checkNote(r, day)
    for (const d of c.dropped) lines.push(`left out: ${d}`)
    if (!c.note) {
      lines.push(`note skipped: ${c.error}`)
      continue
    }
    const note = c.note
    // The same model under another spelling keeps its id, so there is one note.
    const same = Object.keys(have).find(k => normId(k) === normId(note.id))
    if (same) note.id = same
    if (have[note.id]?.by === 'person') {
      lines.push(`note skipped: ${note.id} was written by the person; it stays`)
      continue
    }
    take.push(note)
  }
  let stored: string[] = []
  if (take.length) {
    try {
      await saveModelNotes($, take)
      stored = take.map(n => n.id)
    } catch (err) {
      lines.push(`notes not stored: ${String(err).slice(0, 120)}`)
    }
  }
  const st = await read($, helperCfg)
  const set = await read($, settings)
  let added: Proposal[] = []
  let skipped: string[] = []
  await editModelNews($, n => {
    const r = checkProposals(input.proposals, { cfg: st.status === 'ready' ? st.config : undefined, cache: st.models, set, news: n, today: day })
    added = r.ok
    skipped = r.skipped

    return r.ok.length ? { ...n, proposals: [...n.proposals, ...r.ok].slice(-20) } : n
  })
  await logEvent($, 'models-from-agent', { notes: stored, proposals: added.map(p => p.key), skipped: lines.length + skipped.length })
  const out = [
    stored.length ? `Stored notes: ${stored.join(', ')}.` : 'No notes stored.',
    added.length ? `Stored proposals (the person sees them under New models and applies or dismisses them): ${added.map(p => `${p.provider} ${p.tier} -> ${p.model}/${p.effort}`).join('; ')}.` : 'No proposals stored.',
    ...[...lines, ...skipped].map(l => `Skipped: ${l}`),
  ]

  return `model-router models: ${out.join('\n')}`
}

/** Applies a proposal from the card: a helper's tier through `helpers.py set`, a Claude tier in the settings. `line` is the card's line, kept as the feedback. */
async function applyProposal($: EngineInterface, key: string, line: string) {
  const p = (await read($, modelNews)).proposals.find(x => x.key === key)
  if (!p) return
  let ok = false
  let text = 'applied'
  if (p.provider === 'claude') {
    if (isTier(p.tier)) {
      const tier = p.tier
      await editSettings($, s => ({ ...s, tiers: { ...s.tiers, [tier]: { ...s.tiers[tier], model: p.model, effort: p.effort as Effort } } }))
      ok = true
    }
  } else {
    ok = await changeHelperTier($, p.provider, p.tier, { model: p.model, effort: p.effort })
    if (!ok) text = (await read($, helperCfg)).message ?? 'could not be applied'
  }
  if (ok) await editModelNews($, n => ({ ...n, proposals: n.proposals.filter(x => x.key !== key) }))
  await update($, modelFeedback, f => ({ ...f, [key]: { line, text, ok } }))
  await logEvent($, ok ? 'model-applied' : 'model-apply-refused', { provider: p.provider, tier: p.tier, model: p.model, effort: p.effort, ...(ok ? {} : { message: text }) })
}

async function dismissProposal($: EngineInterface, key: string) {
  await editModelNews($, n => ({ ...n, proposals: n.proposals.filter(x => x.key !== key), dismissed: n.dismissed.includes(key) ? n.dismissed : [...n.dismissed, key].slice(-200) }))
  await update($, modelFeedback, f => Object.fromEntries(Object.entries(f).filter(([k]) => k !== key)))
  await logEvent($, 'model-dismissed', { key })
}

/** Applies a "Try" suggestion: a Claude model becomes the kind's default, a helper model the kind's helper choice. Nothing else changes. */
async function applyTry($: EngineInterface, t: Try) {
  if (t.provider === 'claude') await editSettings($, set => ({ ...set, kinds: { ...set.kinds, [t.kind]: { model: t.model, effort: t.effort as Effort } } }))
  else {
    await editSettings($, set => ({ ...set, helpers: { ...set.helpers, kinds: { ...set.helpers.kinds, [t.kind]: { provider: t.provider, model: t.model, effort: t.effort } } } }))
    await resolveHelperPicks($)
  }
  await logEvent($, 'try-applied', { kind: t.kind, provider: t.provider, model: t.model, effort: t.effort })
}

async function dismissTry($: EngineInterface, t: Try) {
  await editModelNews($, n => ({ ...n, dismissedTries: n.dismissedTries.includes(t.key) ? n.dismissedTries : [...n.dismissedTries, t.key].slice(-200) }))
  await logEvent($, 'try-dismissed', { kind: t.kind, provider: t.provider, model: t.model, effort: t.effort })
}

/** The template to launch for a pick: a tier template that already has this model and level, else a one-off made by `helpers.py custom`. */
async function templateFor($: EngineInterface, st: HelperState, want: HelperChoice, tier: Tier): Promise<{ template?: string; error?: string }> {
  const existing = st.config ? templateOfRung(st.config, want.provider, want, tier) : undefined
  if (existing) return { template: existing }
  const key = `${want.provider}|${want.model}|${want.effort}`
  const hit = madeTemplates.get(key)
  if (hit) return hit
  if (!st.script) return { error: 'helpers.py not found' }
  try {
    const r = await runHelpers($, st.script, ['custom', want.provider, `model=${want.model}`, `effort=${want.effort}`])
    const name = r.stdout.trim().split(/\r?\n/).at(-1)?.trim() ?? ''
    const made = r.exitCode === 0 && isTemplateName(name) ? { template: name } : { error: firstLine(r.stderr || r.stdout) || `helpers.py custom failed (exit ${r.exitCode})` }
    madeTemplates.set(key, made)

    return made
  } catch (err) {
    return { error: `helpers.py could not run: ${String(err).slice(0, 120)}` }
  }
}

// A router note about a helper step's launch template starts with this, so a newer one replaces it.
const LAUNCH_NOTE = 'Helper launch'

/**
 * Gives each helper step that has not started the model and level the router picks for it (auto mode's learned rung for its kind,
 * else its kind's stored choice) and the template to launch; the plan text and the card say so. A step with no pick keeps the tier order.
 */
async function resolveHelperPicks($: EngineInterface) {
  try {
    await locked('picks', async () => {
      const set = await read($, settings)
      const st = await read($, helperCfg)
      if (!set.helpers.enabled || st.status !== 'ready' || !st.config) return
      const learned = set.autoRoute ? learnedHelpers(await read($, history), set, st.config, st.models) : undefined
      const next = new Map<string, HelperPick | undefined>()
      for (const s of await read($, steps)) {
        if (s.group || s.where !== 'helper' || s.status !== 'planned' || s.helper) continue
        const want = helperPickFor(s, set, learned, st.config)
        if (!want) {
          if (s.helperPick) next.set(s.id, undefined)
          continue
        }
        if (samePick(s.helperPick, want) && (s.helperPick?.template || s.helperPick?.error)) continue
        next.set(s.id, { ...want, ...(await templateFor($, st, want, s.tier)) })
      }
      if (next.size === 0) return
      const before = await read($, steps)
      await setSteps($, list => list.map(s => (next.has(s.id) ? { ...s, helperPick: next.get(s.id) } : s)))
      // The lead was told the plan already: it hears of a template that changed.
      if ((await read($, planStatus)) !== 'approved') return
      const was = await read($, told)
      for (const [id, pick] of next) {
        const old = before.find(x => x.id === id)
        if (!old || !was[id] || old.helperPick?.template === pick?.template) continue
        const text = pick?.template
          ? `${LAUNCH_NOTE} for step [${id}] "${old.title}" changed: launch ${pick.template} (${pickSource(pick)}), then the tier order if it is not usable.`
          : `${LAUNCH_NOTE} for step [${id}] "${old.title}" changed: no template is named any more; use the tier order.`
        await update($, notes, n => [...n.filter(x => !x.startsWith(`${LAUNCH_NOTE} for step [${id}]`)), text])
      }
    })
  } catch (err) {
    await fault($, 'picks', err)
  }
}

/** Applies the history's advice for a helper: a tier through `helpers.py set`, a kind as the model the router launches for it. */
async function applyHelperAdvice($: EngineInterface, a: HelperAdvice) {
  if (a.kind) {
    const kind = a.kind
    await editSettings($, set => ({ ...set, helpers: { ...set.helpers, kinds: { ...set.helpers.kinds, [kind]: { provider: a.provider, model: a.to.model, effort: a.to.effort } } } }))
    await resolveHelperPicks($)
    return
  }
  if (a.tier) await changeHelperTier($, a.provider, a.tier, a.to)
}

// --- The plan tool ---------------------------------------------------------------

/** Whether the plan tool as last registered offers helper steps (undefined: not registered yet this session). */
let planToolHelpers: boolean | undefined

/** Registers the plan tool again when whether helpers can run has changed since it was registered. */
async function syncPlanTool($: EngineInterface) {
  if (planToolHelpers === undefined || planToolHelpers === helpersLive(await read($, settings))) return
  try {
    await registerPlanTool($)
  } catch (err) {
    // Keep the first registration; see registerPlanTool.
    await fault($, 'register-plan-tool', err)
  }
}

/**
 * Registers the plan tool. The schema offers where = 'helper' only while Helpers are on and can run,
 * so with them off it is the 0.9.3 schema exactly. It is registered when the chat starts
 * and again when Helpers are switched in the pane: a name registered again is replaced
 * (the engine's documented behaviour). The tool call also stores 'helper' as 'agent' while off.
 */
async function registerPlanTool($: EngineInterface) {
  const set = await read($, settings)
  // Helpers are offered only when they can run: on, with helpers.py, hc and a helper CLI found.
  const helpersOn = helpersLive(set)
  planToolHelpers = helpersOn
  const wheres = helpersOn ? ['agent', 'here', 'helper'] : ['agent', 'here']
  const hereOn = set.hereEffort.enabled
  const id = { type: 'string', description: 'Step id' }
  const linksSchema = {
    type: 'object',
    description: 'Artifact links for a step: branch, worktree, helper terminal (e.g. t21), cluster job ids, report path, RESULTS/D/PR refs',
    properties: {
      branch: { type: 'string' },
      worktree: { type: 'string' },
      helper: { type: 'string' },
      jobs: { type: 'array', items: { type: 'string' } },
      report: { type: 'string' },
      refs: { type: 'array', items: { type: 'string' } },
    },
  }
  // Offered only while here-step effort or helpers are on, so with both off the schema is as before.
  const start =
    hereOn || helpersOn
      ? {
          start: {
            type: 'array',
            items: helpersOn
              ? {
                  anyOf: [
                    { type: 'string' },
                    {
                      type: 'object',
                      properties: {
                        id,
                        helper: { type: 'string', description: 'The helper template you launched, e.g. copilot-standard' },
                        model: { type: 'string', description: 'The model the helper reports on its screen' },
                        effort: { type: 'string', description: 'The thinking level the helper reports on its screen, if it shows one (e.g. high)' },
                        fallback: { type: 'string', description: 'Instead of helper: the helper step runs as a subagent, for this short reason (e.g. "no Herdr terminal", "picker found nothing", "out of quota")' },
                        links: linksSchema,
                      },
                      required: ['id'],
                    },
                  ],
                }
              : { type: 'string' },
            description: `Step ids you are starting now${hereOn ? ': the router runs this chat at a here step\'s tier\'s effort' : ''}${helpersOn ? '. A helper step may be {id, helper, model, effort}: the template you launched, and the model and thinking level its screen shows; or {id, fallback}: it runs as a subagent instead, and why' : ''}`,
          },
        }
      : {}
  // A done item is an id or {id, verdict, why}; with helpers on it may also carry the helper's usage.
  const done = {
    type: 'array',
    items: {
      anyOf: [
        { type: 'string' },
        {
          type: 'object',
          properties: {
            id,
            verdict: {
              type: 'string',
              enum: ['ok', 'weak', 'overkill', 'cut-short'],
              description: 'For a delegated step: ok = result used as returned or with small edits; weak = it needed a rerun, you redid part of it, or review found a substantive error; overkill = plainly mechanical work (finding, listing, extracting, short output, no judgment) that ran above the light tier; cut-short = the run was stopped by something outside the model (lost connection, quota or rate limit, a crash, the person stopping it): it says nothing about the model',
            },
            why: { type: 'string', description: 'A few words on the verdict' },
            links: linksSchema,
            ...(helpersOn
              ? {
                  usage: {
                    type: 'object',
                    description: 'A helper step\'s usage, exactly as `helpers.py usage <name>` printed it, e.g. {provider: "copilot", amount: 30.04, unit: "AIC"} or {provider: "codex", amount: 1.5, unit: "% of 7d"}. Leave it out when that printed nothing; never send 0 or a guess',
                    properties: { provider: { type: 'string' }, amount: { type: 'number' }, unit: { type: 'string' } },
                    required: ['provider', 'amount', 'unit'],
                  },
                }
              : {}),
          },
          required: ['id'],
        },
      ],
    },
    description: 'Step ids now done, with your verdict on each delegated step; a group id marks its unfinished parts done too',
  }
  const updateSchema = {
    type: 'array',
    description: 'Patch existing steps (links, dependsOn, gate, gateApproved, title) without re-posting the plan',
    items: {
      type: 'object',
      properties: {
        id,
        title: { type: 'string' },
        links: linksSchema,
        dependsOn: { type: 'array', items: { type: 'string' } },
        gate: { anyOf: [{ type: 'boolean' }, { type: 'string' }] },
        gateApproved: {
          type: 'boolean',
          description: 'Set to true ONLY when the person explicitly approved the gate in this chat; requires approvedBy quoting their words (refused without it)',
        },
        approvedBy: {
          type: 'string',
          description: 'Short quote of the person\'s approval in this chat (required when setting gateApproved: true, or removing a gate the person set)',
        },
      },
      required: ['id'],
    },
  }
  await $.tool.register({
    name: 'plan',
    description:
      'Model router: set the plan for the current task (steps replaces the plan and waits for the user to approve it; overrides the user set are kept for step ids that stay) and/or mark steps done. A step may have parts (sub-steps, nested as deep as needed).',
    inputSchema: {
      type: 'object',
      properties: {
        name: { type: 'string', description: 'Optional persistent plan name (slug, e.g. v1-sweep) to save across sessions for this project' },
        plan: {
          type: 'object',
          description: 'Manage persistent named plans for this project: list, open, close, or save the current unnamed plan',
          properties: {
            action: { type: 'string', enum: ['list', 'open', 'close', 'save'] },
            name: { type: 'string', description: 'Plan name (required for open and save; optional for close)' },
            discard: { type: 'boolean', description: 'open: drop the unsaved plan in force even though it has unfinished steps' },
          },
          required: ['action'],
        },
        checkJobs: { type: 'boolean', description: 'Run the configured cluster job health check now for all active job ids in the plan' },
        jobs: {
          type: 'object',
          description:
            'Cluster job checks, as in Settings → Cluster jobs. {} reads them. command: shell command, {ids} = job ids, "" = off; a new one waits for the person\'s OK unless approvedBy quotes it; intervalSec: 0 = only checkJobs, else 60+; timeoutMs; wake: wake the chat when a step\'s jobs end; scope: "project" (default) or "all"; test: true (the plan\'s jobs) or job ids, runs the check and returns the parsed states',
          properties: {
            scope: { type: 'string', enum: ['project', 'all'] },
            command: { type: 'string' },
            intervalSec: { type: 'integer', minimum: 0, maximum: 86_400 },
            timeoutMs: { type: 'integer', minimum: 1000, maximum: 120_000 },
            wake: { type: 'boolean' },
            test: { anyOf: [{ type: 'boolean' }, { type: 'array', items: { type: 'string' } }] },
            approvedBy: { type: 'string', description: "Short quote of the person's approval of the command in this chat" },
          },
        },
        steps: { type: 'array', items: stepSchema(wheres, PARTS_DEPTH) },
        done,
        ...start,
        update: updateSchema,
        status: { type: 'boolean', description: 'Report what the router sees (version, rule delivery, counters) instead of the plan' },
        models: {
          type: 'object',
          description:
            'Notes on models and proposed tier changes, after looking up new models (works on its own, without steps). The router stores the notes (by "agent", dated today) and shows the proposals to the person, who applies or dismisses each; nothing changes without their click',
          properties: {
            notes: {
              type: 'array',
              items: {
                type: 'object',
                properties: {
                  id: { type: 'string', description: 'The model id as the provider offers it, lowercase, e.g. gemini-4-neon' },
                  name: { type: 'string', description: 'Display name, e.g. Gemini 4 Neon' },
                  providers: { type: 'array', items: { type: 'string' }, description: 'Helper providers (agy, copilot, kiro, ...) or claude that offer it' },
                  released: { type: 'string', description: 'YYYY-MM-DD' },
                  summary: { type: 'string', description: 'One line' },
                  strengths: { type: 'array', items: { type: 'string' } },
                  weaknesses: { type: 'array', items: { type: 'string' } },
                  tags: { type: 'array', items: { type: 'string', enum: [...TAGS] }, description: 'code, review, research, judgment, long-context, fast, cheap, careful (low hallucination), second-opinion (a family other than Claude), agentic' },
                  fits: {
                    type: 'array',
                    items: { type: 'object', properties: { tier: { type: 'string', description: 'light, standard, deep, or a provider tier such as second' }, effort: { type: 'string' }, why: { type: 'string' } }, required: ['tier', 'why'] },
                    description: 'Which tier and thinking level the model fits, and why',
                  },
                  sources: { type: 'array', items: { type: 'object', properties: { title: { type: 'string' }, url: { type: 'string' }, date: { type: 'string', description: 'YYYY-MM-DD' } }, required: ['url'] } },
                },
                required: ['id', 'summary'],
              },
            },
            proposals: {
              type: 'array',
              description: 'Only where the model is clearly better or cheaper for that tier',
              items: {
                type: 'object',
                properties: {
                  provider: { type: 'string', description: 'A helper provider in the config, or claude for the subagent tiers' },
                  tier: { type: 'string', description: 'A tier the provider has (claude: light, standard, deep)' },
                  model: { type: 'string', description: 'A model the provider offers' },
                  effort: { type: 'string', description: "One of the provider's thinking levels" },
                  why: { type: 'string', description: 'One line' },
                  source: { type: 'string', description: 'A url' },
                },
                required: ['provider', 'tier', 'model', 'effort', 'why'],
              },
            },
          },
        },
      },
    },
    isDeferred: false,
  })
}

// How many levels of `parts` the tool's schema spells out (a schema cannot refer to itself
// everywhere); a plan nested deeper is still taken.
const PARTS_DEPTH = 3

/** The schema of one plan step; `levels` more levels of parts may sit inside it. */
function stepSchema(wheres: string[], levels: number): Record<string, unknown> {
  return {
    type: 'object',
    properties: {
      id: { type: 'string', description: levels === PARTS_DEPTH ? 'Short id, e.g. s1. A part\'s id extends its parent\'s: s1.a, s1.a.1' : 'Id extending the parent\'s, e.g. s1.a' },
      title: { type: 'string', description: 'A few words' },
      tier: {
        type: 'string',
        enum: TIER_ORDER,
        description: 'How hard the step is. Picks the model of a subagent or helper; for a "here" step or a step with parts it is only a rating',
      },
      where: { type: 'string', enum: wheres },
      kind: { type: 'string', description: 'Short label for the kind of work (e.g. code-review, summarize, search, write-code, figure); reuse a kind the rules list' },
      count: { type: 'integer', minimum: 2, description: 'N identical agents with this id, run in parallel (a step without parts)' },
      dependsOn: { type: 'array', items: { type: 'string' }, description: 'Step or group ids this step waits on' },
      gate: { anyOf: [{ type: 'boolean' }, { type: 'string' }], description: 'Human approval gate (true or short prompt); blocks start/delegation until approved (with auto-approve on, a gate you set is approved when the step starts)' },
      links: {
        type: 'object',
        description: 'Artifact links: branch, worktree, helper terminal, cluster jobs, report path, RESULTS/D/PR refs',
        properties: {
          branch: { type: 'string' },
          worktree: { type: 'string' },
          helper: { type: 'string' },
          jobs: { type: 'array', items: { type: 'string' } },
          report: { type: 'string' },
          refs: { type: 'array', items: { type: 'string' } },
        },
      },
      ...(levels > 0
        ? {
            parts: {
              type: 'array',
              items: stepSchema(wheres, levels - 1),
              description: 'Sub-steps, same fields. The step becomes a group: done when all its parts are',
            },
          }
        : {}),
    },
    required: ['id', 'title', 'tier', 'where'],
  }
}

// A router note about helpers starts with this. It is worked out when a note is delivered (helperNote), not queued.
const HELPER_NOTE = 'Helpers changed'

/**
 * The note that brings what the chat knows of helpers up to date, when it changed since the rules were delivered: whether they
 * can run, the mode, what they are used for, the orders. Undefined when the chat has no rules yet (they will carry it) or nothing changed.
 */
async function helperNote($: EngineInterface) {
  const was = await read($, toldHelpers)
  if (!was || !(await read($, delivery)).inChat) return undefined
  const set = await read($, settings)
  if (helperRuleSig(set) === was) return undefined
  if (!helpersLive(set)) return 'Helpers are now off: run every step as a subagent or here; do not plan "helper" steps.'
  const fusion = set.helpers.fusion === 'off' ? '' : ` (Copilot Fusion ${set.helpers.fusion})`

  return `${HELPER_NOTE}${fusion}; this replaces rule 6: ${helperRule(set, (await read($, helperCfg)).script)}`
}

async function editHelpers($: EngineInterface, patch: Partial<Settings['helpers']> | ((h: Settings['helpers']) => Partial<Settings['helpers']>)) {
  const was = (await read($, settings)).helpers
  const wasOn = was.enabled
  await editSettings($, s => ({ ...s, helpers: { ...s.helpers, ...(typeof patch === 'function' ? patch(s.helpers) : patch) } }))
  const after = await read($, settings)
  // Helpers just went on, or helpers.py is somewhere else now: read its config.
  if (after.helpers.enabled && (!wasOn || after.helpers.script !== was.script)) await loadHelperConfig($)
  // The way helpers run changed: the mode follows from what was read.
  else if (after.helpers.run !== was.run) await applyHelperMode($)
  await resolveHelperPicks($)
  // The plan tool offers "helper" only while helpers can run. The rules sit in the chat once; what changed reaches it as
  // one router note at the next turn (helperNote).
  await syncPlanTool($)
  await logHealth($)
  await refreshStatus($)
}

/** Switches a helper off, moves one, or puts one back, for a tier. */
async function editHelperOrder($: EngineInterface, tier: Tier, fn: (list: string[]) => string) {
  // Worked out from the settings as stored, not from this session's copy; a default order is first made explicit.
  await editHelpers($, h => ({ tiers: { ...h.tiers, [tier]: fn(helperEffective({ helpers: h } as Settings, tier)) } }))
}

async function editHereEffort($: EngineInterface, patch: Partial<Settings['hereEffort']>) {
  const wasOn = (await read($, settings)).hereEffort.enabled
  await editSettings($, s => ({ ...s, hereEffort: { ...s.hereEffort, ...patch } }))
  const after = (await read($, settings)).hereEffort
  if (after.enabled === wasOn) return
  // The rules sit in the chat once; the change reaches it as a router note.
  const note = after.enabled
    ? `Here-step effort is now on. ${hereEffortRule(await read($, settings))}`
    : 'Here-step effort is now off: no need to call the plan tool with start any more.'
  await update($, notes, n => [...n, note])
  try {
    await registerPlanTool($)
  } catch (err) {
    // Keep the first registration; see registerPlanTool.
    await fault($, 'register-plan-tool', err)
  }
}

// --- Here-step effort (opt-in experiment) ----------------------------------------

const kTok = (n: number) => `${Math.round(n / 1000)}k`
const effortRank = (x: Step['effort'] | number | undefined) => (typeof x === 'string' ? EFFORTS.indexOf(x) : -1)

/**
 * The effort a main-chat request goes out with: the running here step's tier effort, lower
 * or higher than the chat's own, while the chat is still small; else the chat's own. The
 * note says which, for the step's card.
 */
function hereEffortFor(set: Settings, step: Step | undefined, own: Effort | number | undefined, context: number) {
  if (!step || typeof own !== 'string') return { effort: own, note: undefined }
  const want = set.tiers[step.tier].effort
  if (want === own) return { effort: own, note: `Runs at this chat's ${own}, the ${step.tier} tier's level too.` }
  if (context > set.hereEffort.maxContext) {
    return {
      effort: own,
      note: `Kept at ${own}: this chat is at ${kTok(context)} tokens, over the ${kTok(set.hereEffort.maxContext)} limit for switching (a switch rewrites the cache).`,
    }
  }
  return { effort: want, note: `Runs at ${want} instead of this chat's ${own} (${effortRank(want) > effortRank(own) ? 'higher' : 'lower'}).` }
}

async function logSwitch($: EngineInterface, entry: EffortSwitch) {
  const ok = await ready($)
  await update($, effortLog, l => [...l, entry].slice(-EFFORT_LOG_CAP))
  if (ok) await $.store.set(STORE.effortLog, await read($, effortLog))
}

const hereEffortRule = (set: Settings) =>
  `Before you begin a "here" step, call ${PLAN_TOOL} with start: [<id>] (in the same call as done: [<previous id>]). While it runs, the router sends this chat's requests at that tier's thinking level (${TIER_ORDER.map(t => `${t} ${set.tiers[t].effort}`).join(', ')}), lower or higher than the chat's own, and only while the chat is under ${kTok(set.hereEffort.maxContext)} tokens, since a change of level makes the API write the conversation to the cache again. Mark the step done when it is finished, so the chat returns to its own level.`

// --- Money ---------------------------------------------------------------------

// Which plan step a subagent runs, by the tag its Agent call's description starts with.
const stepByAgent = new Map<string, string>()
// Agents of a counted step whose run has been counted.
const finishedAgents = new Set<string>()
// The rung each routed step's latest Agent call was given, for its subagent's spawn and requests (O8).
const routedRung = new Map<string, Rung>()

/** The rung a routed step's subagent runs on: the one its Agent call was routed to, or (after a reload) the step's own. */
async function rungOfStep($: EngineInterface, step: Step, set: Settings): Promise<Rung> {
  return routedRung.get(step.id) ?? runsOn(step, set, await learnedOf($))
}

async function stepOfAgent($: EngineInterface, agentId: string) {
  let id = stepByAgent.get(agentId)
  if (!id) {
    const agent = (await $.agent.list()).find(a => a.id === agentId)
    id = agent ? STEP_TAG.exec(agent.description)?.[1] : undefined
    if (id) stepByAgent.set(agentId, id)
  }
  const step = id ? (await read($, steps)).find(s => s.id === id) : undefined

  // A helper step has no Claude subagent: nothing is counted for it.
  return step?.where === 'helper' ? undefined : step
}

/** Adds one model response's cost to the chat, the step it belongs to, and the totals. A model with no price adds tokens, not money. */
async function account($: EngineInterface, used: Usage, modelId: string, agentId: string | undefined) {
  const model = modelOf(modelId, await read($, settings))
  await rememberModel($, model)
  const set = await read($, settings)
  if (!agentId) {
    const cost = costOf(used, model, set)
    await update($, main, m => ({ usage: addUsage(m.usage, used), cost: m.cost + (cost ?? 0), model: model ?? m.model, unpriced: m.unpriced || cost === undefined || undefined }))
    if (cost !== undefined) await editLifetime($, l => ({ ...l, mainCost: l.mainCost + cost }))
    await refreshStatus($)
    return
  }
  const step = await stepOfAgent($, agentId)
  if (!step) return
  const cost = costOf(used, model ?? runsOn(step, set, await learnedOf($)).model, set)
  if (cost === undefined) {
    // No price: the tokens show on the card, the money is "?", and the step is left out of savings.
    await editStep($, step.id, s => ({ ...s, usage: addUsage(s.usage, used), unpriced: true, resolvedModel: s.resolvedModel ?? model }))
    await update($, chatTotals, t => ({ ...t, unpriced: true }))
    return
  }
  // The main chat's model with no price: no saving can be worked out, so none is counted.
  const equivalent = costOf(used, (await read($, main)).model ?? 'opus', set) ?? cost
  const add = (t: Totals): Totals => ({ ...t, agentCost: t.agentCost + cost, mainEquivalent: t.mainEquivalent + equivalent })
  await update($, chatTotals, add)
  await editLifetime($, l => ({ ...l, ...add(l) }))
  await editStep($, step.id, s => ({ ...s, usage: addUsage(s.usage, used), cost: s.cost + cost, mainCost: s.mainCost + equivalent }))
}

// --- Policy -------------------------------------------------------------------

/**
 * Rule 6, the helper rule, without its number: how to run a helper step in the mode helpers run in now (through Herdr, or
 * directly with helpers.py run), the orders, the fallback and the usage. `script` is the helpers.py found, for direct mode.
 */
const helperRule = (set: Settings, script?: string) => {
  const h = set.helpers
  const use =
    h.use === 'all'
      ? 'Use it for every self-contained step that would otherwise be "agent".'
      : 'Use it for long self-contained steps (research, code to a spec, sweeps, anything over ~15 tool calls) and for any step that may wait more than ~5 minutes at a time (a long test run or eval, a job): a subagent\'s prompt cache lives 5 minutes, so after each such wait it pays for its whole context again, while a helper keeps its own cache. Shorter self-contained steps stay "agent".'
  const orders = TIER_ORDER.map(t => `${t}: ${helperList(set, t).join(',') || 'none installed'}`).join('; ')
  const fallback = `If no helper is usable, call ${PLAN_TOOL} with start: [{id, fallback: "<short reason>"}] (e.g. "no Herdr terminal", "picker found nothing", "out of quota"), then run the step as "agent" with the Agent tool, its description starting with "[<step id>]", and say so.`
  if (helperMode() === 'direct') {
    const py = `python3 ${h.script || script || `<the ${h.skill} skill's folder>/scripts/helpers.py`}`

    return `where = "helper" runs a step on an agent from another subscription or account, directly, without Herdr (direct mode). ${use} The ${h.skill} skill's direct-mode section has the details. Pick the helper with \`${py} pick <order>\` in this order for the step's tier: ${orders}. When a helper step's plan line says "launch <template>", the router chose that model and level for it: pick <template>,<the order>. Write the brief to a file inside the workspace; nobody can approve the helper's commands while it runs, so the brief must keep it to reading and editing files in its workspace. Run \`${py} run <template> --brief <file> --cwd <dir>\` with Bash in the background (in Claude Code: run_in_background); you are notified when it ends. When you start it, call ${PLAN_TOOL} with start: [{id, helper: "<the template>", model: "<the template's model>"}]. Its last stdout line is JSON with "out" (the helper's report file), "model", "effort" and "usage". Read the report and review the work yourself. Then mark the step done with ${PLAN_TOOL}: done: [{id, verdict, why, usage}], passing the JSON's usage as it is; leave usage out when it is null, and never send 0 or a guess. ${fallback}`
  }
  const usageCmd = `python3 ${h.script ? h.script : `<the ${h.skill} skill's folder>/scripts/helpers.py`} usage <the helper's name>`

  return `where = "helper" runs a step on an agent from another subscription or account, through the ${h.skill} skill. ${use} To run one, load the ${h.skill} skill and follow it. Pick the helper with its picker in this order for the step's tier: ${orders}. When a helper step's plan line says "launch <template>", the router chose that model and level for it (the template already exists): give the picker that template first, then the tier's order (pick <template>,<the order>), and launch what it prints. ${fallback} When you start a helper step, call ${PLAN_TOOL} with start: [{id, helper: "<the template you launched>", model: "<the model the helper reports on its screen>", effort: "<its thinking level, if the screen shows one>"}], so the pane shows them (leave effort out when the screen shows none; the pane then reads it from the template). Review the helper's result yourself. Before you close the helper, run \`${usageCmd}\`: it prints the helper's usage as JSON {"provider","amount","unit"}, or nothing. Then mark the step done with ${PLAN_TOOL}: done: [{id, verdict, why, usage: {provider, amount, unit}}], passing that JSON as usage; leave usage out when it printed nothing, and never send 0 or a guess. Helper steps whose pieces touch (a shared interface or file) may run as a team, tried once so far: you form it (a helper may only ask), following the ${h.skill} skill's references/teams.md (one shared page, one member who decides; you still recount every number for the record), and add links: {refs: ["team:<the page's short path, 64 characters at most>"]} to each member step. Where a clear border between the pieces does, form no team.`
}

const policy = (set: Settings, kinds: readonly string[] = [], script?: string) => {
  const tiers = TIER_ORDER.map(t => `- ${t} (${rungLabel(set.tiers[t])}): ${TIER_USE[t]}`).join('\n')
  const skills = Object.entries(set.skills)
  // With helpers on but no helper able to run, the rules do not advertise helpers or their orders.
  const live = helpersLive(set)
  const skillRule = skills.length
    ? `\n${live ? 7 : 6}. These skills run in a subagent on a tier: ${skills.map(([n, t]) => `${n} (${t})`).join(', ')}. To use one, delegate with the Agent tool, its description starting "[${SKILL_TAG}<name>]", and a brief that tells the subagent to invoke that skill with everything it needs from this conversation.`
    : ''
  const helperText = live ? `\n6. ${helperRule(set, script)}` : ''

  return `# Model routing (model-router mod)

The user installed this mod so that each step of a task runs on the cheapest model tier that does it well, and authorizes delegating steps to subagents for this purpose.

1. When a request has several distinct steps (more than a handful of tool calls in all), first call ${PLAN_TOOL} with the steps. Tag each with a tier and with where it runs. Skip this for single-step or conversational requests. The call waits for the user to approve the plan (unless they turned on auto-approve) and returns the approved plan, which the user may have edited: follow what it returns. If it returns a revision request, revise and call it again. A step that splits into pieces may carry "parts" (the same fields, nested as deep as the work needs; a part's id extends its parent's: s3, s3.a, s3.a.1). A step with parts is a group: its tier only rates it, and each part runs where and on the tier it names. A part done by several identical agents at once (N readers, say) has "count": N. Give each step that does work a "kind": a short label for the kind of work (${
    kinds.length ? `kinds used so far: ${kinds.join(', ')}; reuse one when it fits, else a new short label` : 'e.g. code-review, summarize, search, write-code, figure'
  }; a step that runs a skill takes the skill's name). The router learns per kind which model does it well.
2. Tiers:
${tiers}
3. where = "here" for steps that need this conversation's accumulated context or back-and-forth with the user, and for small steps (under ~5 tool calls: a subagent costs ~15-40k tokens just to start). where = "agent" for self-contained steps, above all ones that read a lot. A "here" step runs on this chat's own model and thinking level, which no tier can change: still give it the tier its work needs, since that is the default if the user sends it to a subagent, and the router flags a here step rated above this chat's model. Do not mark a step "light" to mean "do it quickly here".
4. Delegate an "agent" step with the Agent tool, its description starting with "[<step id>]". Do not set model or effort: the router sets them from the plan. Never use subagent_type "fork" for a routed step, since a fork ignores the model. Delegate a part under its own id ("[s3.a]"); with "count": N make N Agent calls with that id, started together, and the part is done when all N finish. Write a self-contained brief: goal, files, what to return. Light-tier briefs ask for a findings list, not fixes; spot-check surprising findings. If a light result is weak, say so: the user can rerun the step one rung higher from the pane.
5. Mark "here" steps done through ${PLAN_TOOL} (done: [ids]) as you finish them. A group is done when all its parts are; naming it in done marks its unfinished parts done. Every delegated step (a subagent${live ? ' or helper' : ''} step, parts included) needs a verdict once you have checked its result: call ${PLAN_TOOL} with done: [{id, verdict, why}] (a subagent step is marked done when its agent ends; still give it one). The verdict says what happened, not how it felt: "ok" = you used the result as returned or with small edits; "weak" = it needed a rerun, you redid part of it, or review found a substantive error; "overkill" = plainly mechanical work (finding, listing, extracting, short output, no judgment) that ran above the light tier; "cut-short" = the run was stopped by something outside the model (lost connection, quota or rate limit, a crash, the person stopping it): it says nothing about the model. why: a few words. ${PLAN_TOOL} also sets job checks (jobs) and a step's links, gates and waits (update).${helperText}${skillRule}${
    set.hereEffort.enabled ? `\n\nHere-step effort (an experiment the user turned on): ${hereEffortRule(set)}` : ''
  }`
}

/**
 * After the main chat's first finished turn: when prompt.compose never reached this module, something above it (on a
 * Team account, Claude Code's sec-default) sends it past every person's mod, and Claude Code says so in each new chat.
 * The router then switches its composeHooks option off, so later chats register neither hook (session.compact is kept
 * from mods by the same plugin); it needs neither. Once per load; never throws.
 */
async function composeBypassed($: EngineInterface) {
  if (!composeHooksOn || composeLooked) return
  composeLooked = true
  if (diag.composeSeen > 0) return
  try {
    const r = await $.config.set({ key: 'model-router.composeHooks', value: false })
    const deny = r && typeof r === 'object' && 'deny' in r ? String((r as { deny: unknown }).deny) : ''
    await logEvent($, 'compose-bypassed', deny ? { set: false, deny: deny.slice(0, 120) } : { set: true })
  } catch (err) {
    await fault($, 'compose-option', err)
  }
}

/** What a helper chat is told in place of the rules (0.45). */
const HELPER_CHAT_NOTE = 'Model router: this chat is a helper working to a brief from a lead (MODEL_ROUTER_HELPER is set), so the router keeps no plan here and loads none of the project\'s saved plans. Do not call the plan tool; just do the brief.'
const REMINDER = `Model router: "Always plan" is on. Before any tool call for this message, call ${PLAN_TOOL} with the steps (one step is fine), unless the current approved plan already covers it. Answer without a plan only if no tools are needed.`

const usageOf = (u: ModelUsage): Usage => ({
  input: u.input_tokens,
  cacheWrite: u.cache_creation_input_tokens ?? 0,
  cacheRead: u.cache_read_input_tokens ?? 0,
  output: u.output_tokens,
})

type StartRef = string | { id?: string; helper?: string; model?: string; effort?: string; fallback?: string; links?: unknown }
type DoneRef = string | { id?: string; usage?: unknown; verdict?: unknown; why?: unknown; links?: unknown }
type UpdateRef = { id?: string; title?: string; links?: unknown; dependsOn?: unknown; gate?: unknown; gateApproved?: boolean; approvedBy?: unknown }
type PlanAction = { action: 'list' | 'open' | 'close' | 'save'; name?: string; discard?: boolean }
type PlanInput = {
  status?: boolean
  models?: unknown
  name?: string
  plan?: PlanAction
  checkJobs?: boolean
  jobs?: unknown
  steps?: PlanNode[]
  done?: DoneRef[]
  start?: StartRef[]
  update?: UpdateRef[]
}

const idOfRef = (r: StartRef | DoneRef) => (typeof r === 'string' ? r : r?.id)
const refs = <T extends StartRef | DoneRef>(list: T[] | undefined) =>
  (Array.isArray(list) ? list : []).flatMap(r => {
    const id = idOfRef(r)

    return typeof id === 'string' && id ? [{ id, ref: r }] : []
  })

// Run = go with the plan as it stands in the pane (tier, where, model, thinking edits
// included). Change = the steps themselves need work (add, drop, split, reword).
const APPROVE = 'Run it'
const APPROVE_AUTO = 'Run it, and auto-approve future plans'
const REVISE = 'Change the steps'


// --- The report ---------------------------------------------------------------

/** The model check as the report and the status check give it. */
async function modelCheck($: EngineInterface) {
  const st = await read($, helperCfg)

  return modelCheckLines({ report: st.report, cache: st.models, news: await read($, modelNews), notes: Object.keys(await read($, modelNotes)).length, today: today() })
}

/** One line each for the status check. */
async function modelStatus($: EngineInterface) {
  const c = await modelCheck($)

  return { modelsChecked: c.checked, modelsNew: c.new, modelsGone: c.gone, modelProposals: Number(c.proposals), modelNotes: Number(c.notes) }
}

/** Writes the diagnostics report to <config base>/model-router/report-YYYYMMDD-HHMM.md; the pane shows where, beside the button. */
async function writeReport($: EngineInterface): Promise<string | undefined> {
  try {
    const base = await configBase($)
    if (!base) throw new Error('no home directory to write to')
    const at = new Date()
    const path = `${base}/model-router/${reportFileName(at)}`
    const set = await read($, settings)
    const life = await read($, lifetime)
    let platform: string | undefined
    try {
      platform = (await $.session.info()).platform
    } catch {
      platform = undefined
    }
    const text = reportMarkdown({
      version: await shownVersion($),
      at,
      platform,
      surface: surfaceNow,
      model: (await read($, main)).model ?? (await read($, policySent)).model,
      set,
      checks: await checksNow($),
      mode: helperMode(),
      st: await read($, helperCfg),
      history: (await read($, history)).length,
      lifetime: { steps: life.steps, plans: life.plans, helperSteps: life.helper.steps, fallbacks: life.fallbacks, since: life.since },
      events: await lastLogLines($, 100),
      models: await modelCheck($),
    })
    await $.fs.write(path, text)
    const home = (await $.env.get('HOME')) ?? (await $.env.get('USERPROFILE'))
    const shown = home && path.startsWith(home) ? `~${path.slice(home.replace(/[\\/]+$/, '').length)}` : path
    await update($, reportNote, () => `Report written: ${shown} — send this file`)
    await logEvent($, 'report', {})

    return shown
  } catch (err) {
    await update($, reportNote, () => `Report not written: ${String(err).slice(0, 120)}`)
    await fault($, 'report', err)

    return undefined
  }
}

// --- The pane -----------------------------------------------------------------

const TIER_COLOR: Record<Tier, string> = { light: 'success', standard: 'suggestion', deep: 'claude' }
const STATUS_COLOR: Record<Step['status'], string> = { planned: 'inactive', running: 'warning', done: 'success' }
// A terminal shorter than this (a phone, a small split) seats the inline pane as a glance until it is focused,
// so the band above the prompt keeps rows of its own (the owner's phone, 2026-11-25).
const GLANCE_BELOW_ROWS = 50
// The engine seats the inline pane at up to a third of the terminal, whatever `rows` asks for (O11), and the band above the
// prompt gets what the pane leaves, nothing once the pane fills the third (O16). The paged pane is therefore a fixed
// frame of this many body rows: a third of the terminal, less the pane's two border rows and the three the band keeps
// (its main row and the two after it), never under 4.
const pagedBodyRows = (rows: number) => Math.max(4, Math.floor(rows / 3) - 5)

type Option = { value: string; label: string }

// What Settings offers for auto mode's thresholds (a stored value outside these is kept and listed too).
const AUTO_RUNS = [3, 5, 8, 10, 20]
const AUTO_OK = [70, 80, 90, 95, 100]
const AUTO_CONFIDENCE = [80, 90, 95, 99]
const withCurrent = (options: readonly number[], now: number) => (options.includes(now) ? options : [...options, now].sort((a, b) => a - b))

const cycle = (values: readonly string[], one: string) => values[(values.indexOf(one) + 1) % values.length]!

type RenderArgs = Parameters<Hook<'ui.render'>>

// The pane, one layout on every surface (0.26): health line, new-models card, plan, cost, footer.
// Layer 1: the plan as rows of two lines, one cost line, the footer. Layer 2: a step's details (▸),
// the glossary (?), cost details, and the Settings groups. Settings replace plan, cost and footer while open.
export async function renderPane($: RenderArgs[0], e: RenderArgs[1]) {
  const ui = $.ui.resolve(e)
  const { Box, Text, Button, Link } = ui
  const hasFields = e.surface !== 'mobile'
  const tty = e.surface === 'terminal'
  const site = e.props as { isFocused?: boolean; scroll?: { offset: number }; bodyColumns?: number }
  // A narrow terminal gets the short word for helpers.
  const tight = tty && (site.bodyColumns ?? 80) < 50
  // The terminal draws a Select's list inline, pushing its neighbours about, and only a
  // pick closes it: there a button that cycles to the next option on Enter reads better.
  const Select = hasFields && !tty && 'Select' in ui ? ui.Select : undefined
  const Input = hasFields && 'Input' in ui ? ui.Input : undefined

  const plan = await read($, steps)
  // Edits to a running plan wait in a draft: the rows show them laid over the plan's own values.
  const held = await read($, draft)
  const list = plan.map(x => applyDraft(x, held[x.id]))
  const planOf = (id: string) => plan.find(x => x.id === id)
  const heldCount = draftCount(held)
  const set = await read($, settings)
  const m = await read($, main)
  const status = await read($, planStatus)
  const auto = await read($, autoApprove)
  const always = await read($, alwaysPlan)
  const past = await read($, history)
  const seen = await read($, seenSkills)
  const isSettingsOpen = await read($, showSettings)
  // A short terminal (a phone) seats the pane inline at about a third of the screen, whatever it asks for. There
  // the pane is a glance until Show all (or focus); after Show all the plan view is paged: a fixed row with
  // Show less and ▲ ▼ on top, then the pane from one block on (the top, the plan's head, each step, the cost,
  // the footer), so a tap moves it where a swipe or ctrl+x may not (owner's phone, 2026-11-25).
  const shortInline =
    tty && (e.props as { placement?: string }).placement === 'inline' && (e.viewport?.rows ?? Infinity) < GLANCE_BELOW_ROWS
  const allShown = await read($, glanceOpen)
  const paged = shortInline && allShown && !isSettingsOpen
  const pathOpen = await read($, showHelperPath)
  const checksOpen = await read($, showChecks)
  const note = await read($, inputNote)
  const known = await read($, told)
  const pv = await read($, paneView)
  const glossaryOpen = await read($, showGlossary)
  const costOpen = await read($, showCostDetails)
  const orderEdit = await read($, editOrder)
  const gridOpen = await read($, showHelperGrid)
  const asking = await read($, confirmReset)
  const resetText = await read($, resetNote)
  const up = await read($, updates)
  const updateText = await read($, updateNote)
  const welcomed = await read($, welcomeSeen)
  const activePlanName = await read($, planName)
  const savedPlans = await read($, openPlans)
  const closedSaved = await read($, closedPlans)
  const closedOpen = await read($, showClosed)
  const plansSaid = await read($, plansNote)
  const plansOpen = await read($, showPlans)
  // Plans ▾ once there is something to switch to or keep: saved plans, a named plan, or a plan of several days (links,
  // waits, gates). A plain new plan keeps its controls few; /router plans save names it too.
  const multiDay = list.some(s => s.links || s.dependsOn?.length || s.gate)
  const plansHandle = savedPlans.length > 0 || closedSaved.length > 0 || !!activePlanName || multiDay
  const jobsState = await read($, jobHealth)
  const jobIds = activeJobIds(list)
  const jobCheckCfg = effectiveJobCheck(set, projectInfo.key)
  const jobSource = jobCheckSource(set, projectInfo.key)
  const jobTestState = await read($, jobTest)
  const jobsLeadText = await read($, jobsLead)
  // A command the lead set that waits for the person (0.45): the one that would be in force here, and all that wait.
  const jobWaiting = pendingInForce(set, projectInfo.key)
  const jobsWaiting = pendingJobs(set, projectInfo.key)
  const mirrorSaid = await read($, mirrorNote)
  const shareOn = await read($, shareSettings)
  const nowT = await nowMs($)
  const depsEdit = await read($, editingDeps)
  const linksEdit = await read($, editingLinks)
  const stepSaid = await read($, stepNote)
  const pickedScope = await read($, jobScope)
  const scope: JobScope = pickedScope === 'all' || pickedScope === 'project' ? pickedScope : jobSource === 'all' ? 'all' : 'project'
  // Cluster jobs shows in Settings once it can matter: a plan with job ids, something set, or /router jobs asked for it.
  const jobsGroupShown =
    jobIds.length > 0 || jobSource !== 'off' || !!set.jobCheck?.command?.trim() || Object.keys(set.jobCheckByProject ?? {}).length > 0 || !!jobsLeadText || jobsWaiting.length > 0 || (await read($, jobsAsked))

  // Groups are the sum of their parts: counted once, through the parts.
  const work = leavesOf(list)
  const done = work.filter(s => s.status === 'done').length
  const agentCost = list.reduce((n, s) => n + s.cost, 0)
  const saved = list.reduce((n, s) => n + Math.max(0, s.mainCost - s.cost), 0)
  const view = await read($, costView)
  const chat = await read($, chatTotals)
  const base = await read($, planBase)
  const life = await read($, lifetime)
  const switches = await read($, effortLog)
  const hint = modelHint(list, m.model)
  const advice = suggestions(past, set)
  // Helper models: what helpers.py holds (read at the start and after a change), and the advice the history gives for them.
  const hs = await read($, helperCfg)
  const hcfg = hs.status === 'ready' ? hs.config : undefined
  // Helpers are on and can run (helpers.py, hc and a helper CLI found): only then are orders and models shown.
  const helpersOn = helpersLive(set)
  const helperAdvice = set.helpers.enabled ? helperSuggestions(past, set, hcfg, hs.models) : []
  // Auto mode: the rung each kind has learned, for the rows (nothing while it is off).
  const learned = await learnedOf($)
  // With autoExplore, the tries one rung below: only for the hint on a step that has not started, never for the comparisons.
  const exploring = await exploringOf($, set, learned)
  const learnedHelp = set.autoRoute && helpersOn ? learnedHelpers(past, set, hcfg, hs.models) : undefined
  // The health line: quiet when helpers are off or can run; the first failing check, with the full list one click away, when not.
  const checks = healthChecks({ set, st: hs, rules: (await read($, delivery)).inChat && (await read($, toldHelpers)) === helperRuleSig(set) })
  const health = healthLine(set, checks, hs.status, liveProviders(set))
  const healthOpen = await read($, showHealth)
  const reportText = await read($, reportNote)
  const models = knownModels(set)
  // New models: the card (only with proposals pending or models without notes), and the list of notes in Settings.
  const news = await read($, modelNews)
  const allNotes = await read($, modelNotes)
  const feedback = await read($, modelFeedback)
  const nm = newModelsCard({ news, notes: allNotes, report: hs.report, cache: hs.models, cfg: hcfg, set, today: dayOf(new Date()) })
  const cardNotes = await read($, showCardNotes)
  const allNotesOpen = await read($, showAllNotes)
  const mapOpen = await read($, showModelMap)
  const tagEdit = await read($, editKindTags)
  // Strengths: the kinds seen, the models that suit the ones with little history (advice only), and where each kind would run now.
  const planTiers = Object.fromEntries(work.filter(s => s.kind).map(s => [s.kind!, s.tier]))
  const mapKinds = kindList(past, await read($, ruleKinds), work.flatMap(s => (s.kind ? [s.kind] : [])))
  const tries = trySuggestions({
    history: past,
    set,
    notes: allNotes,
    cfg: hcfg,
    cache: hs.models,
    helpersOn,
    kinds: mapKinds,
    planTiers,
    skip: new Set([...advice, ...helperAdvice].flatMap(a => (a.kind ? [a.kind] : []))),
    learned,
    learnedHelpers: learnedHelp,
    dismissed: news.dismissedTries,
  })

  // Settings that differ from the defaults get a quiet dot, so it shows which of your own values are active.
  const D = DEFAULT_SETTINGS
  const differs = {
    always,
    auto,
    openPane: set.openPane !== D.openPane,
    hereEffort: set.hereEffort.enabled !== D.hereEffort.enabled,
    hereLimit: set.hereEffort.maxContext !== D.hereEffort.maxContext,
    helpers: set.helpers.enabled !== D.helpers.enabled,
    // "Long steps / All steps" only exists while helpers are on: Off with an old "all" kept is still the default.
    use: set.helpers.enabled && set.helpers.use !== D.helpers.use,
    fusion: set.helpers.fusion !== D.helpers.fusion,
    autoRoute: set.autoRoute !== D.autoRoute,
    autoExplore: set.autoExplore !== D.autoExplore,
    autoMinRuns: set.autoMinRuns !== D.autoMinRuns,
    autoOkPercent: set.autoOkPercent !== D.autoOkPercent,
    autoConfidence: set.autoConfidence !== D.autoConfidence,
    ladder: !!set.ladder,
    run: set.helpers.run !== D.helpers.run,
    log: set.log !== D.log,
    herdrView: set.herdrView !== D.herdrView,
    updateCheck: set.updateCheck !== D.updateCheck,
  }
  // A model's price differs when Settings set one other than the default table's (or any, for a new model).
  const priceDiffers = (x: string) => !!set.prices[x] && JSON.stringify(set.prices[x]) !== JSON.stringify(PRICES[x])
  const tierDiffers = (t: Tier) => ({
    model: set.tiers[t].model !== D.tiers[t].model,
    effort: set.tiers[t].effort !== D.tiers[t].effort,
    scope: set.tiers[t].scopeNote !== D.tiers[t].scopeNote,
  })
  const orderDiffers = (t: Tier) => orderIsCustom(set, t)
  const helperDiffers = (provider: string, tier: string) => helperTierDiffers(hcfg, hs.defaults, provider, tier)
  const helperTiersDiffering = hcfg
    ? helperProviders(hcfg, set).flatMap(p => helperTierNames(hcfg, p).filter(t => helperDiffers(p, t).model || helperDiffers(p, t).effort).map(t => ({ provider: p, tier: t })))
    : []
  // What each Settings group holds that differs from the defaults: the dot on its closed header.
  const groupDiffers = {
    models: TIER_ORDER.some(t => tierDiffers(t).model || tierDiffers(t).effort),
    helpers:
      set.helpers.enabled &&
      (differs.run || differs.fusion || set.helpers.script !== D.helpers.script || Object.keys(set.helpers.kinds).length > 0 || helperTiersDiffering.length > 0 || TIER_ORDER.some(orderDiffers)),
    learning: differs.autoRoute || differs.autoExplore || differs.autoMinRuns || differs.autoOkPercent || differs.autoConfidence || differs.ladder || Object.keys(set.kinds).length > 0 || Object.keys(set.kindTags).length > 0,
    prices: set.models.length > 0 || models.some(priceDiffers),
    skills: Object.keys(set.skills).length > 0,
    diagnostics: differs.log || differs.herdrView || differs.updateCheck,
    jobs: !!set.jobCheck?.command?.trim() || Object.keys(set.jobCheckByProject ?? {}).length > 0 || set.jobWake === false,
    advanced: differs.hereEffort || (set.hereEffort.enabled && differs.hereLimit) || TIER_ORDER.some(t => tierDiffers(t).scope),
  }
  const preset = presetOf(set)
  const anyDiffers =
    Object.values(groupDiffers).some(Boolean) || differs.always || differs.auto || differs.openPane || differs.helpers || differs.use || preset !== 'balanced'
  const dot = (key: string, on: boolean) =>
    on ? (
      <Text key={`dflt:${key}`} dimColor size="footnote">
        •
      </Text>
    ) : null

  // The agent has not heard yet of a change to this step (it is told at its next turn).
  // (Judged on the plan's own values: an edit still in the draft has not been sent, so nothing is noted yet.)
  const changeNoted = (s: Step) => {
    const own = planOf(s.id) ?? s

    return status === 'approved' && own.status !== 'done' && !!known[s.id] && knownChanges(known[s.id]!, knownOf(own, set, learned)).length > 0
  }

  // A picker where the surface has one. In the terminal, a list of up to three cycles on Enter (⇄); a longer one
  // opens its options under the row (▾), one button each with the current one marked, and a press picks and closes.
  const openPick = await read($, picking)
  if (tty) pickNav.keys = []
  const optKey = (key: string, v: string) => `${key}:opt:${v}`
  const togglePick = async (key: string, value: string) => {
    const opening = openPick !== key
    await update($, picking, () => (opening ? key : ''))
    const to = opening ? optKey(key, value) : key
    // The ring a plugin moves is noted here too: the engine may not tell this plugin's own ui.focus hook.
    if (!(await $.ui.focus({ requestId: PANE, key: to }).catch(() => ({ deny: 'failed' }))).deny) pickNav.focused = to
  }
  const pick = (key: string, value: string, options: readonly Option[], onPick: (v: string) => void) => {
    const label = options.find(o => o.value === value)?.label ?? value
    if (Select) return <Select key={key} value={value} options={options} onSelect={v => onPick(v)} />
    if (!tty || options.length <= 3) {
      return (
        <Button key={key} onPress={() => onPick(cycle(options.map(o => o.value), value))}>
          {`${label}${tty ? ' ⇄' : ''}`}
        </Button>
      )
    }
    const open = openPick === key
    if (open) pickNav.keys = [key, ...options.map(o => optKey(key, o.value))]

    return [
      <Button key={key} onPress={() => void togglePick(key, value)}>{`${label} ${open ? '▴' : '▾'}`}</Button>,
      open ? (
        <Box key={`${key}:list`} flexDirection="column" width="100%" paddingLeft={2}>
          {options.map(o => (
            <Button
              key={optKey(key, o.value)}
              plain
              dimColor={o.value !== value}
              onPress={() =>
                void (async () => {
                  await update($, picking, () => '')
                  if (o.value !== value) onPick(o.value)
                  await $.ui.focus({ requestId: PANE, key }).catch(() => undefined)
                })()
              }
            >
              {`${o.value === value ? '●' : '○'} ${o.label}`}
            </Button>
          ))}
        </Box>
      ) : null,
    ]
  }

  // A settings row: the name and what it changes on the left, its control on the right. In the terminal the name (bold) and
  // its control share the first line and the one-line why sits dim under them, so names stand out from the text around them.
  const settingRow = (key: string, label: string, help: string | undefined, control: unknown, isCustom = false, below?: unknown) =>
    tty ? (
      <Box key={`row:${key}`} flexDirection="column">
        <Box flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
          <Text weight="semibold">{label}</Text>
          {dot(key, isCustom)}
          {control as never}
        </Box>
        {help ? <Text dimColor size="footnote" wrap="wrap">{help}</Text> : null}
        {(below ?? null) as never}
      </Box>
    ) : (
    <Box key={`row:${key}`} flexDirection="column">
      <Box flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" columnGap="sm" rowGap="xs">
        <Box flexDirection="column" flexShrink={1}>
          <Box flexDirection="row" columnGap="xs">
            <Text weight="medium">{label}</Text>
            {dot(key, isCustom)}
          </Box>
          {help ? <Text dimColor size="footnote" wrap="wrap">{help}</Text> : null}
        </Box>
        {control as never}
      </Box>
      {(below ?? null) as never}
    </Box>
    )
  const switchRow = (key: string, label: string, help: string, isOn: boolean, onPress: () => void, isCustom = false) =>
    settingRow(
      key,
      label,
      help,
      <Button key={key} variant={isOn ? 'primary' : 'secondary'} onPress={onPress}>
        {isOn ? 'On' : 'Off'}
      </Button>,
      isCustom,
    )

  // A Settings group: one line when closed (name, what is inside, a dot when something differs); open, its rows under it.
  const settingsGroup = (id: string, name: string, summary: string, flagged: { fail?: boolean; custom?: boolean }, body: () => unknown) => {
    const isOpen = set.openGroups.includes(id)

    return (
      <Box key={`settings-group:${id}`} flexDirection="column" rowGap="xs">
        <Box flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
          <Button
            key={`group:${id}`}
            plain
            onPress={() =>
              void (async () => {
                await update($, picking, () => '')
                await editSettings($, s => ({ ...s, openGroups: s.openGroups.includes(id) ? s.openGroups.filter(x => x !== id) : [...s.openGroups, id] }))
              })()
            }
          >
            {`${isOpen ? '▾' : '▸'} ${name}`}
          </Button>
          {dot(`group:${id}`, !!flagged.custom)}
          {!isOpen || flagged.fail ? (
            <Text key={`group-summary:${id}`} size="footnote" color={flagged.fail ? 'warning' : undefined} dimColor={!flagged.fail} wrap="wrap">
              {summary}
            </Text>
          ) : null}
        </Box>
        {isOpen ? (
          <Box key={`group-body:${id}`} flexDirection="column" rowGap="xs" paddingLeft={2}>
            {body() as never}
          </Box>
        ) : null}
      </Box>
    )
  }

  // Write report, with where it went (or why not) right beside it.
  const reportRow = (key: string) => (
    <Box key={`report-row:${key}`} flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
      <Button key={key} plain onPress={() => void writeReport($)}>
        Write report
      </Button>
      {reportText ? <Text color={reportText.startsWith('Report written') ? 'success' : 'warning'} size="footnote" wrap="wrap">{reportText}</Text> : null}
    </Box>
  )
  const checkGlyph = { ok: '✓', fail: '✗', skip: '–' } as const
  // The helper checks with their fixes: under the health line's Why, and in Settings → Other subscriptions.
  const checkList = (where: string, withFix = true) =>
    checks.map(c => (
      <Box key={`check:${where}:${c.id}`} flexDirection="column">
        <Text size="footnote" color={c.state === 'fail' ? 'warning' : undefined} dimColor={c.state === 'skip'} wrap="wrap">{`${checkGlyph[c.state]} ${c.text}`}</Text>
        {withFix && c.state === 'fail' && c.fix ? (
          <Box paddingLeft={2}>
            <Text dimColor size="footnote" wrap="wrap">{c.fix}</Text>
          </Box>
        ) : null}
      </Box>
    ))
  // In Settings: the failing checks with their fixes, and the rest as one count with Show (the health line's Why lists all).
  // A template as the person knows it: "Copilot", "Copilot fusion-max", "uni (this account)".
  const orderName = (template: string, t: string) => {
    const short = template.split(`-${t}`).join('')
    const provider = short.split('-')[0]!
    const rest = short.slice(provider.length + 1)

    return templateLabel(template, `${providerLabel(provider)}${rest ? ` ${rest}` : ''}`)
  }
  // A typed value that was not taken: why, under its input; the next value taken clears it.
  const refuse = (key: string, text: string) => void update($, inputNote, () => ({ key, text }))
  const accept = () => (note.key ? void update($, inputNote, () => ({ key: '', text: '' })) : undefined)
  const noteFor = (key: string) =>
    note.key === key ? <Text key={`input-note:${key}`} color="warning" size="footnote" wrap="wrap">{note.text}</Text> : null
  const settingsChecks = () => {
    // A pending check (the rules, before the next message) keeps its own quiet line: it is neither passed nor unneeded.
    const quiet = checks.filter(c => c.state !== 'fail' && !c.pending)
    // With helpers.py or hc missing the steps under Run helpers say what to install: the fixes would repeat them.
    const withFix = hs.status !== 'missing' && hs.status !== 'nohc'
    if (checksOpen || quiet.length < 2) return checkList('settings', withFix)
    const ok = quiet.filter(c => c.state === 'ok').length
    // Checks skipped because an earlier one failed are "skipped", not "not needed".
    const skipped = quiet.filter(c => c.blocked).length
    const notNeeded = quiet.length - ok - skipped

    return [
      ...checkList('settings', withFix).filter((_, i) => checks[i]!.state === 'fail' || checks[i]!.pending),
      <Box key="checks-quiet" flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
        <Text size="footnote">{`✓ ${ok} check${ok === 1 ? ' passes' : 's pass'}${notNeeded ? ` · ${notNeeded} not needed` : ''}${skipped ? ` · ${skipped} skipped` : ''}${tty ? ' ·' : ''}`}</Text>
        <Button key="checks-show" plain dimColor onPress={() => void update($, showChecks, () => true)}>
          Show
        </Button>
      </Box>,
    ]
  }
  // One quiet line under the health line when a newer release is known and not dismissed.
  const newer = noticeOf(up, set)
  const updateRow = newer ? (
    <Box key="section:update" flexDirection="column">
      <Box flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
        <Text key="update-line" dimColor size="footnote">{`↑ ${MOD} ${newer} available`}</Text>
        <Link key="update-news" href={changelogUrl(MOD)} label="What's new ↗" />
        <Button
          key="update-run"
          plain
          onPress={() =>
            void (async () => {
              const filled = await fillUpdateRequest($)
              await update($, updateNote, () => (filled ? 'The update request is in your prompt box: press Enter.' : `Send this to Claude to update: ${updateRequest(MOD)}`))
            })()
          }
        >
          Update
        </Button>
        <Link key="update-how" href={UPDATING_URL} label="How ↗" />
        <Button key="update-dismiss" plain dimColor onPress={() => void dismissUpdate($)}>
          ×
        </Button>
      </Box>
      {updateText ? <Text key="update-note" dimColor size="footnote" wrap="wrap">{updateText}</Text> : null}
    </Box>
  ) : null
  const healthRow = (
    <Box key="section:health" flexDirection="column" rowGap="xs">
      <Box flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
        <Text key="health-line" size="footnote" color={health.ok ? undefined : 'warning'} dimColor={health.ok} wrap="wrap">
          {health.text}
        </Text>
        {!health.ok && (
          <Button key="health-why" plain onPress={() => void update($, showHealth, v => !v)}>
            {healthOpen ? 'Why ▾' : 'Why ▸'}
          </Button>
        )}
      </Box>
      {updateRow}
      {!health.ok && healthOpen && (
        <Box key="health-checks" flexDirection="column" rowGap="xs" paddingLeft={2}>
          {checkList('health')}
          {reportRow('health-report')}
        </Box>
      )}
    </Box>
  )

  // Layer 1: new models and proposals, each with Apply and Dismiss. Layer 2 (Notes ▸): strengths, weaknesses, fits and sources.
  const applied = Object.entries(feedback).filter(([k, f]) => f.ok && !nm?.proposals.some(p => p.key === k))
  const modelsCard =
    nm || applied.length > 0 ? (
      <Box key="section:news" flexDirection="column" rowGap="xs" borderStyle="round" borderColor="suggestion" paddingX="sm" paddingY={tty ? 0 : 'xs'}>
        {nm && (
          <Box flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" columnGap="sm">
            <Text weight="semibold">{`New models (${nm.models.length || nm.proposals.length})`}</Text>
            {nm.checked ? <Text dimColor size="footnote">{`checked ${nm.checked}`}</Text> : null}
          </Box>
        )}
        {nm?.models.map(m => (
          <Text key={`new-model:${m.key}`} size="footnote" dimColor={!m.note} wrap={tty ? 'truncate' : 'wrap'}>
            {cardModelLine(m, tty ? 50 : undefined)}
          </Text>
        ))}
        {nm?.proposals.map(p => {
          const line = `${p.tier} ${p.label}: ${p.from} → ${p.to} · ${p.why}`
          const fb = feedback[p.key]

          return (
            <Box key={`proposal:${p.key}`} flexDirection="column">
              <Box flexDirection="row" flexWrap="wrap" alignItems="center" columnGap="sm" rowGap="xs">
                <Text size="footnote" wrap={tty ? 'truncate' : 'wrap'}>{line}</Text>
                <Button key={`model-apply:${p.key}`} onPress={() => void applyProposal($, p.key, line)}>
                  Apply
                </Button>
                <Button key={`model-dismiss:${p.key}`} plain dimColor onPress={() => void dismissProposal($, p.key)}>
                  Dismiss
                </Button>
              </Box>
              {fb && !fb.ok ? <Text color="warning" size="footnote" wrap="wrap">{fb.text}</Text> : null}
            </Box>
          )
        })}
        {applied.map(([k, f]) => (
          <Text key={`proposal-done:${k}`} color="success" size="footnote" wrap={tty ? 'truncate' : 'wrap'}>{`✓ ${f.line} · ${f.text}`}</Text>
        ))}
        {nm && nm.models.some(m => m.note) && (
          <Button key="model-card-notes" plain onPress={() => void update($, showCardNotes, v => !v)}>
            {cardNotes ? 'Notes ▾' : 'Notes ▸'}
          </Button>
        )}
        {nm && cardNotes
          ? nm.models.flatMap(m =>
              m.note
                ? [
                    <Box key={`card-note:${m.key}`} flexDirection="column" paddingLeft={2}>
                      <Text weight="medium" size="footnote">{m.name}</Text>
                      {m.note.strengths.length ? <Text size="footnote" wrap="wrap">{`Strengths: ${m.note.strengths.join('; ')}`}</Text> : null}
                      {m.note.weaknesses.length ? <Text size="footnote" wrap="wrap">{`Weaknesses: ${m.note.weaknesses.join('; ')}`}</Text> : null}
                      {m.note.fits.length ? <Text size="footnote" wrap="wrap">{`Fits: ${m.note.fits.map(f => `${f.tier}${f.effort ? ` ${f.effort}` : ''} (${f.why})`).join('; ')}`}</Text> : null}
                      {m.note.sources.length ? <Text dimColor size="footnote" wrap="wrap">{`Sources: ${m.note.sources.map(x => `${x.title} ${x.url}${x.date ? ` (${x.date})` : ''}`).join('; ')}`}</Text> : null}
                    </Box>,
                  ]
                : [],
            )
          : null}
      </Box>
    ) : null

  // --- Plan ---------------------------------------------------------------------

  // The four pickers of a step: where it runs, its level, and (for a Claude agent) model and effort.
  const stepPickers = (s: Step) => {
    // The default a step runs on without picks of its own: its level's, its kind's, or what auto mode learned.
    const base = baseRung(s, set, learned)
    const from = base.source === 'tier' ? 'level' : base.source === 'kind' ? 'kind' : 'auto'
    // An edit not yet sent carries a mark beside its picker.
    const mark = (field: keyof StepDraft) =>
      held[s.id] && field in held[s.id]! ? (
        <Text key={`edited:${field}:${s.id}`} color="suggestion" size="footnote">
          ✎
        </Text>
      ) : null

    return [
      pick(
        `where:${s.id}`,
        s.where,
        [
          { value: 'agent', label: whereLabel('agent') },
          { value: 'here', label: whereLabel('here') },
          ...(helpersLive(set) || s.where === 'helper' ? [{ value: 'helper', label: whereLabel('helper', tight) }] : []),
        ],
        v => void paneEdit($, s.id, { where: v as Where }),
      ),
      mark('where'),
      // On a here step the level is a rating, not a setting of this chat: a label, not a picker.
      // Sending the step to a Claude agent brings the picker back.
      s.where === 'here' ? (
        <Text key={`tier:${s.id}`} color={TIER_COLOR[s.tier]} size="footnote">{`rated ${s.tier}`}</Text>
      ) : (
        pick(`tier:${s.id}`, s.tier, TIER_ORDER.map(t => ({ value: t, label: t })), v =>
          void paneEdit($, s.id, { tier: v as Tier }),
        )
      ),
      mark('tier'),
      s.where === 'agent' &&
        pick(
          `model:${s.id}`,
          s.model ?? 'tier',
          [{ value: 'tier', label: `${base.model} (${from})` }, ...models.map(x => ({ value: x, label: x }))],
          v => void paneEdit($, s.id, { model: v === 'tier' ? null : (v as Step['model']) }),
        ),
      s.where === 'agent' && mark('model'),
      s.where === 'agent' &&
        pick(
          `effort:${s.id}`,
          s.effort ?? 'tier',
          [{ value: 'tier', label: `${base.effort} (${from})` }, ...EFFORTS.map(x => ({ value: x, label: x }))],
          v => void paneEdit($, s.id, { effort: v === 'tier' ? null : (v as Step['effort']) }),
        ),
      s.where === 'agent' && mark('effort'),
    ]
  }

  // N identical agents at once: "×4", and how many have finished while it runs.
  const countTag = (s: Step) =>
    s.count && s.count > 1 ? (
      <Text key={`count:${s.id}`} dimColor size="footnote">{`×${s.count}${s.status !== 'done' && (s.runs ?? 0) > 0 ? ` · ${s.runs} finished` : ''}`}</Text>
    ) : null
  // A helper step: the helper and the model it reported, then its usage and time.
  const helperInfo = (s: Step) =>
    isHelperRun(s) && s.helper ? (
      <Text key={`helper:${s.id}`} size="footnote" weight={s.status === 'done' ? undefined : 'medium'} dimColor={s.status === 'done'}>{helperName(s)}</Text>
    ) : null
  const helperFactsText = (s: Step) => {
    const facts = isHelperRun(s) ? helperFacts(s) : ''

    return facts ? <Text key={`facts:${s.id}`} dimColor size="footnote" tabular>{facts}</Text> : null
  }
  const kindTag = (s: Step) => (s.kind ? <Text key={`kind:${s.id}`} dimColor size="footnote">{s.kind}</Text> : null)
  // Where the rung comes from when it is not the level: "auto: sonnet · high (learned, 5 runs)".
  const rungFrom = (s: Step) => {
    if (s.where !== 'agent') return null
    const b = baseRung(s, set, learned)
    if (s.explored && s.model === s.explored.model && s.effort === s.explored.effort) {
      return <Text key={`from:${s.id}`} color="suggestion" size="footnote">{`auto: trying ${s.explored.model} · ${s.explored.effort}, one rung below what it learned`}</Text>
    }
    const t = s.status === 'planned' && !s.model && !s.effort && (s.count ?? 1) <= 1 ? baseRung(s, set, exploring) : undefined
    if (t?.source === 'auto' && t.explore) {
      return <Text key={`from:${s.id}`} color="suggestion" size="footnote">{`auto: next run tries ${t.model} · ${t.effort}, one rung below ${t.explore.model} · ${t.explore.effort}`}</Text>
    }
    // A pick of the model or the effort alone fills the rest from the rung it would otherwise run on.
    if (s.model || s.effort) return <Text key={`from:${s.id}`} dimColor size="footnote">{`your pick: ${s.model ?? b.model} · ${s.effort ?? b.effort}`}</Text>
    if (b.source === 'tier') return <Text key={`from:${s.id}`} dimColor size="footnote">{`${s.tier} level's default: ${b.model} · ${b.effort}`}</Text>
    const label =
      b.source === 'auto' && b.raised ? `auto: ${b.model} · ${b.effort} (raised: ${b.raised.weak} of ${b.n} runs weak on the rung below)` : b.source === 'auto' ? `auto: ${b.model} · ${b.effort} (learned, ${b.n} runs)` : `${s.kind} default: ${b.model} · ${b.effort}`

    return <Text key={`from:${s.id}`} color="suggestion" size="footnote">{label}</Text>
  }
  // A helper step the router picked a model for: the template to launch and why, or that making it failed.
  const pickLine = (s: Step) => {
    const p = s.where === 'helper' && !s.helper ? s.helperPick : undefined
    if (!p) return null

    return p.template ? (
      <Text key={`pick:${s.id}`} color="suggestion" size="footnote" wrap="wrap">{`launch ${p.template} · ${p.model} ${p.effort} · ${pickSource(p)}`}</Text>
    ) : (
      <Text key={`pick:${s.id}`} color="warning" size="footnote" wrap="wrap">{`no template for ${p.model} ${p.effort} (${p.error ?? 'unknown'}): the order applies`}</Text>
    )
  }
  // The lead's verdict on a finished delegated step: one word on the row, the why and "cut short?" in the details.
  const hasVerdictLine = (s: Step) => isDelegated(s) && s.status === 'done'
  const verdictColor = (s: Step) => (s.verdict === 'weak' ? 'warning' : s.verdict === 'overkill' ? 'suggestion' : undefined)
  const verdictWord = (s: Step) =>
    hasVerdictLine(s) ? (
      <Text key={`verdict-word:${s.id}`} color={verdictColor(s)} dimColor={!s.verdict || s.verdict === 'ok' || s.verdict === 'cut-short'} size="footnote">
        {s.verdict === 'cut-short' ? 'cut short' : (s.verdict ?? 'no verdict yet')}
      </Text>
    ) : null
  const verdictText = (s: Step) => {
    if (!hasVerdictLine(s)) return null
    const label =
      s.verdict === 'cut-short'
        ? 'cut short: says nothing about the model, left out of the advice'
        : s.verdict
          ? `verdict ${s.verdict}${s.why ? `: ${s.why}` : ''}`
          : 'no verdict yet'

    return (
      <Box key={`verdict-row:${s.id}`} flexDirection="row" flexWrap="wrap" columnGap="xs" alignItems="center">
        <Text key={`verdict:${s.id}`} color={verdictColor(s)} dimColor={!s.verdict || s.verdict === 'ok' || s.verdict === 'cut-short'} size="footnote" wrap="wrap">
          {label}
        </Text>
        {/* A run stopped by a lost connection, a quota or a crash: one quiet link takes it out of the advice; again puts it back. */}
        <Button key={`cut:${s.id}`} plain dimColor onPress={() => void toggleCutShort($, s.id)}>
          {s.verdict === 'cut-short' ? 'undo' : 'cut short?'}
        </Button>
      </Box>
    )
  }

  const isOpen = (s: Step) => stepOpen(pv, set, s.id)
  // Layer 2 of a step (its details): what it waits on, its gate and its links, each changeable here; the person owns gates.
  const LINK_FIELDS: [LinkField, string, string][] = [
    ['branch', 'Branch', 'feat/v1'],
    ['worktree', 'Worktree', '../repo-v1'],
    ['helper', 'Helper terminal', 't21'],
    ['report', 'Report', '.scratch/REPORT.md'],
    ['jobs', 'Job ids', '482910, 482911'],
    ['refs', 'Refs', 'R14, D22, PR#112'],
  ]
  const planEdits = (s: Step) => {
    const live = s.status !== 'done'
    const others = list.filter(x => x.id !== s.id && !x.id.startsWith(`${s.id}.`) && !s.id.startsWith(`${x.id}.`))
    const depsOpen = depsEdit === s.id
    const L = s.links ?? {}
    const mark = (field: LinkField, item?: string) => {
      const from = linkSource(s, field, item)
      return from ? ` ← ${from}` : ''
    }
    const copyRow = (field: string, label: string, value: string) => (
      <Box key={`lk:${s.id}:${field}`} flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
        <Text dimColor size="footnote" wrap="wrap">{`${label}: ${value}${mark(field as LinkField)}`}</Text>
        <Button key={`copy:${s.id}:${field}`} plain dimColor onPress={press => copyText($, s.id, label, value, press.surface)}>
          Copy
        </Button>
      </Box>
    )

    return [
      <Box key={`deps-row:${s.id}`} flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
        <Text dimColor size="footnote" wrap="wrap">
          {s.dependsOn?.length ? `Waits on: ${s.dependsOn.map(id => `${id} (${STATUS_GLYPH[list.find(x => x.id === id)?.status ?? 'planned']})`).join(', ')}` : 'Waits on nothing'}
        </Text>
        {live && others.length > 0 ? (
          <Button key={`deps-edit:${s.id}`} plain onPress={() => void update($, editingDeps, v => (v === s.id ? '' : s.id))}>
            {depsOpen ? 'Done' : 'Change ▾'}
          </Button>
        ) : null}
      </Box>,
      depsOpen ? (
        <Box key={`deps-list:${s.id}`} flexDirection="column" paddingLeft={2}>
          {others.map(x => {
            const on = !!s.dependsOn?.includes(x.id)
            return (
              <Button key={`dep:${s.id}:${x.id}`} plain dimColor={!on} onPress={() => toggleDepByPerson($, s.id, x.id)}>
                {`${on ? '●' : '○'} ${x.id} ${x.title}`}
              </Button>
            )
          })}
        </Box>
      ) : null,
      live || s.gate ? (
        <Box key={`gate-row:${s.id}`} flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
          <Text color={s.gate && !s.gateApproved ? 'warning' : undefined} dimColor={!s.gate || !!s.gateApproved} size="footnote" wrap="wrap">
            {s.gate ? `Gate: ${gatePrompt(s.gate)} (${gateStateText(s)})` : 'No gate'}
          </Text>
          {live ? (
            <Button key={`gate-toggle:${s.id}`} plain onPress={() => setGateByPerson($, s.id, s.gate ? undefined : true)}>
              {s.gate ? 'Remove gate' : 'Add gate'}
            </Button>
          ) : null}
          {live && s.gate && s.gateApproved ? (
            <Button key={`gate-undo:${s.id}`} plain onPress={() => undoApproval($, s.id)}>
              Undo approval
            </Button>
          ) : null}
        </Box>
      ) : null,
      live && s.gate && !s.gateApproved && Input ? (
        <Input key={`gate-prompt:${s.id}`} label="Check first" value={typeof s.gate === 'string' ? s.gate : ''} placeholder="what to check before it starts (optional)" submitLabel="Save" onSubmit={v => setGateByPerson($, s.id, v)} />
      ) : null,
      L.branch ? copyRow('branch', 'Branch', L.branch) : null,
      L.worktree ? copyRow('worktree', 'Worktree', L.worktree) : null,
      L.helper ? <Text key={`lhdet:${s.id}`} dimColor size="footnote" wrap="wrap">{`Helper: ${L.helper}`}</Text> : null,
      L.report ? copyRow('report', 'Report', L.report) : null,
      L.refs?.length ? <Text key={`lrefs:${s.id}`} dimColor size="footnote" wrap="wrap">{`Refs: ${L.refs.map(r => `${r}${mark('refs', r)}`).join(', ')}`}</Text> : null,
      (['branch', 'worktree', 'report'] as const).some(f => linkSource(s, f)) || (['jobs', 'refs'] as const).some(f => (L[f] ?? []).some(x => linkSource(s, f, x))) ? (
        <Text key={`lfrom:${s.id}`} dimColor size="footnote" wrap="wrap">← marks a link taken from a helper's message.</Text>
      ) : null,
    ]
  }
  // After the jobs: the links editor behind one handle, and the step's one-line answer (a refusal, "copied").
  const linkEditor = (s: Step) => {
    const open = linksEdit === s.id
    const L = (s.links ?? {}) as Record<string, string | string[] | undefined>

    return [
      Input ? (
        <Button key={`links-edit:${s.id}`} plain onPress={() => void update($, editingLinks, v => (v === s.id ? '' : s.id))}>
          {open ? 'Links ▴' : s.links ? 'Edit links ▸' : 'Add links ▸'}
        </Button>
      ) : null,
      open && Input ? (
        <Box key={`links-form:${s.id}`} flexDirection="column" rowGap="xs" paddingLeft={2}>
          {LINK_FIELDS.map(([f, label, ph]) => {
            const v = L[f]
            return <Input key={`link:${s.id}:${f}`} label={label} value={Array.isArray(v) ? v.join(', ') : (v ?? '')} placeholder={ph} submitLabel="Save" onSubmit={t => setLinkByPerson($, s.id, f, t)} />
          })}
          <Text dimColor size="footnote" wrap="wrap">Enter saves a field; an empty field removes that link.</Text>
        </Box>
      ) : null,
      stepSaid.id === s.id && stepSaid.text ? (
        <Text key={`step-note:${s.id}`} color={stepSaid.bad ? 'warning' : 'success'} size="footnote" wrap="wrap">
          {stepSaid.text}
        </Text>
      ) : null,
    ]
  }
  const opener = (s: Step) => (
    <Button key={`open:${s.id}`} plain onPress={() => void update($, paneView, v => ({ ...v, toggled: { ...v.toggled, [s.id]: !stepOpen(v, set, s.id) } }))}>
      {isOpen(s) ? '▾' : '▸'}
    </Button>
  )
  // Line 1 of a row: the opener, status, id and the title, which alone wraps (the id never breaks: "s14." over "a").
  // Tags (kind, count, a group's progress) go on line 2, so a narrow pane gives the title its whole width.
  const rowHead = (s: Step) => {
    const gated = isGated(s)
    const blocked = !gated && isBlocked(list, s)
    const glyph = gated ? '◇' : blocked ? '◌' : STATUS_GLYPH[s.status]
    const glyphColor = gated ? 'warning' : blocked ? undefined : STATUS_COLOR[s.status]

    return (
      <Box flexDirection="row" columnGap="sm" alignItems="flex-start">
        {opener(s)}
        <Text color={glyphColor} dimColor={blocked}>{glyph}</Text>
        <Box flexShrink={0}>
          <Text color={TIER_COLOR[s.tier]} mono size="footnote">{s.id}</Text>
        </Box>
        <Box flexShrink={1}>
          <Text weight={s.group ? 'semibold' : 'medium'} wrap="wrap" dimColor={s.status === 'done' || blocked}>{s.title}</Text>
        </Box>
      </Box>
    )
  }
  // A finished step's line 2 says where it ran, in quiet text: its pickers would change nothing now.
  const ranOn = (s: Step) => {
    const now = runsOn(s, set, learned)
    const text =
      s.where === 'here'
        ? `${whereLabel('here')} · rated ${s.tier}`
        : s.where === 'agent'
          ? `${whereLabel('agent')} · ${s.tier} · ${s.resolvedModel ?? now.model} ${now.effort}`
          : `${whereLabel('helper', tight)} · ${s.tier}`

    return <Text key={`ran:${s.id}`} dimColor size="footnote" wrap="wrap">{text}</Text>
  }

  // A group: its title, how many parts are done and what they cost together. Its level only rates it.
  const groupRow = (s: Step) => {
    const r = rollupOf(list, s)
    const moved = helperLine(r.helper)
    const tokens = r.usage.input + r.usage.cacheWrite + r.usage.output

    return (
      <Box key={`card:${s.id}`} flexDirection="column">
        {rowHead(s)}
        <Box flexDirection="row" flexWrap="wrap" columnGap="xs" rowGap="xs" alignItems="center" paddingLeft={4}>
          <Text key={`rated:${s.id}`} color={TIER_COLOR[s.tier]} size="footnote">{`rated ${s.tier}`}</Text>
          <Text key={`parts:${s.id}`} dimColor size="footnote">{`· ${r.done}/${r.total} done`}</Text>
          {r.cost > 0 ? <Text key={`gcost:${s.id}`} dimColor size="footnote" tabular>{`· ≈${fmtUsd(r.cost)}`}</Text> : null}
        </Box>
        {isOpen(s) ? (
          <Box key={`details:${s.id}`} flexDirection="column" paddingLeft={4}>
            {r.cost === 0 && !moved && <Text dimColor size="footnote" wrap="wrap">{r.done === 0 ? 'No part has run yet: its cost shows here once one has.' : 'No cost recorded for its parts.'}</Text>}
            {r.cost > 0 && (
              <Text dimColor size="footnote" tabular wrap="wrap">
                ≈{fmtUsd(r.cost)} · {fmtTok(tokens)} tok + {fmtTok(r.usage.cacheRead)} cached
                {r.mainCost > r.cost ? ` · saved ≈${fmtUsd(r.mainCost - r.cost)}` : ''}
              </Text>
            )}
            {moved && <Text dimColor size="footnote" wrap="wrap">{moved}</Text>}
          </Box>
        ) : null}
      </Box>
    )
  }

  // A step: two lines (title; pickers, cost, verdict, rerun), its details under it when open.
  const stepRow = (s: Step) => {
    if (s.group) return groupRow(s)
    const now = runsOn(s, set, learned)
    const own = planOf(s.id) ?? s
    const up = own.where === 'agent' && own.status === 'done' ? nextRung(runsOn(own, set, learned), set) : undefined
    const tokens = s.usage.input + s.usage.cacheWrite + s.usage.output
    const needs = hereNeeds(s, set, m.model)

    return (
      <Box key={`card:${s.id}`} flexDirection="column">
        {rowHead(s)}
        <Box flexDirection="row" flexWrap="wrap" columnGap="xs" rowGap="xs" alignItems="center" paddingLeft={4}>
          {s.status === 'done' ? ranOn(s) : stepPickers(s)}
          {countTag(s)}
          {kindTag(s)}
          {s.cost > 0 && !s.unpriced && <Text dimColor size="footnote" tabular>{`≈${fmtUsd(s.cost)}`}</Text>}
          {s.unpriced && <Text key={`unpriced:${s.id}`} color="warning" size="footnote">{fmtCost(s.cost, true)}</Text>}
          {helperInfo(s)}
          {verdictWord(s)}
          {needs && <Text color="warning" size="footnote">{`⚠ rated for ${needs}`}</Text>}
          {s.setupHeavy && <Text color="warning" size="footnote">⚠ start-up heavy</Text>}
          {changeNoted(s) && <Text key={`noted:${s.id}`} color="suggestion" size="footnote">change noted, applies from the next turn</Text>}
          {isBlocked(list, s) && <Text key={`waits:${s.id}`} dimColor size="footnote">{`· waits: ${unmetDeps(list, s).join(', ')}`}</Text>}
          {isGated(s) && <Text key={`gate:${s.id}`} color="warning" size="footnote">{`· gate: ${gatePrompt(s.gate)}`}</Text>}
          {isGated(s) && (
            <Button key={`gate-approve:${s.id}`} variant="primary" onPress={() => void approveGate($, s.id)}>
              Approve
            </Button>
          )}
          {s.links?.helper && <Text key={`lhelp:${s.id}`} dimColor size="footnote">{`· ${s.links.helper}`}</Text>}
          {s.links?.jobs?.length ? (() => {
            const b = jobsBadge(s.links!.jobs!, jobsState)
            return (
              <Text key={`ljob:${s.id}`} color={b.bad ? 'error' : b.running ? 'success' : undefined} dimColor={!b.bad && !b.running} size="footnote">
                {`· ${b.text}`}
              </Text>
            )
          })() : null}
          {s.links?.refs?.[0] && <Text key={`lref:${s.id}`} dimColor size="footnote">{`· ${s.links.refs[0]}`}</Text>}
          {up && (
            <Button key={`rerun:${s.id}`} plain onPress={() => void rerun($, s.id)}>
              {`↑ Rerun on ${rungLabel(up)}`}
            </Button>
          )}
          {!up && own.where === 'agent' && own.status === 'done' && atCeiling(runsOn(own, set, learned), set) && (
            <Text key={`ceiling:${s.id}`} dimColor size="footnote">at the ceiling</Text>
          )}
        </Box>
        {isOpen(s) && (
          <Box key={`details:${s.id}`} flexDirection="column" rowGap="xs" paddingLeft={4}>
            {rungFrom(s)}
            {pickLine(s)}
            {s.where === 'here' && (
              <Text dimColor size="footnote" wrap="wrap">
                {`Runs in this chat on ${m.model ?? 'its model'} at its own effort; the level is a rating, used if you send it to a Claude agent (then you can change it).`}
              </Text>
            )}
            {needs && (
              <Text color="warning" size="footnote" wrap="wrap">
                {`Rated ${s.tier} (${needs}), but this chat runs on ${m.model}: send it to a Claude agent, or switch this chat's model.`}
              </Text>
            )}
            {s.where === 'here' && s.effortNote && set.hereEffort.enabled && (
              <Text color={s.effortNote.startsWith('Kept') ? 'warning' : undefined} dimColor={!s.effortNote.startsWith('Kept')} size="footnote" wrap="wrap">
                {s.effortNote}
              </Text>
            )}
            {s.where === 'helper' && !s.helper && (
              <Text dimColor size="footnote" wrap="wrap">
                {`Runs on another subscription's agent (${helperOrder(set, s.tier)}); a Claude agent if none is usable.`}
              </Text>
            )}
            {helperFactsText(s)}
            {s.cost > 0 && !s.unpriced && (
              <Text dimColor size="footnote" tabular wrap="wrap">
                ≈{fmtUsd(s.cost)} · {fmtTok(tokens)} tok + {fmtTok(s.usage.cacheRead)} cached
                {s.mainCost > s.cost ? ` · saved ≈${fmtUsd(s.mainCost - s.cost)}` : ''}
                {s.reruns > 0 ? ` · rerun ${s.reruns}×` : ''}
              </Text>
            )}
            {s.unpriced && (
              <Text color="warning" size="footnote" tabular wrap="wrap">
                {`${fmtCost(s.cost, true)} · ${fmtTok(tokens)} tok + ${fmtTok(s.usage.cacheRead)} cached · no price for ${s.resolvedModel ?? now.model}: left out of savings (Settings → Models and prices)`}
              </Text>
            )}
            {verdictText(s)}
            {s.fallback ? <Text key={`fallback:${s.id}`} dimColor size="footnote" wrap="wrap">{`ran as a Claude agent: ${s.fallback}`}</Text> : null}
            {s.setupHeavy && <Text color="warning" size="footnote" wrap="wrap">Mostly start-up cost: a step this small is cheaper done here.</Text>}
            {planEdits(s)}
            {s.links?.jobs?.length ? (
              <Box key={`ljdet:${s.id}`} flexDirection="column">
                {s.links.jobs.map(id => {
                  const st = jobsState.jobs[id]
                  return (
                    <Text key={`ljob1:${s.id}:${id}`} color={st?.bad ? 'error' : undefined} dimColor={!st?.bad} size="footnote" wrap="wrap">
                      {`Job ${id}: ${st ? `${st.state}${st.elapsed ? ` ${st.elapsed}` : ''}${st.reason ? (st.reason.startsWith('(') ? ` ${st.reason}` : ` (${st.reason})`) : ''}` : 'not checked'}${linkSource(s, 'jobs', id) ? ` ← ${linkSource(s, 'jobs', id)}` : ''}`}
                    </Text>
                  )
                })}
                {jobWaiting ? (
                  <Box key={`ljwait:${s.id}`} flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
                    <Text key={`ljwait-text:${s.id}`} color="warning" size="footnote" wrap="wrap">
                      {`Job check waits for your OK: ${jobWaiting.command}`}
                    </Text>
                    <Button key={`jobs-allow:${s.id}`} plain onPress={() => void approvePendingJob($, jobWaiting.sk)}>
                      Allow
                    </Button>
                  </Box>
                ) : null}
                <Box flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
                  <Text key={`ljchk:${s.id}`} color={jobsState.stale ? 'warning' : undefined} dimColor={!jobsState.stale} size="footnote" wrap="wrap">
                    {jobCheckCfg.command.trim() ? jobsCheckedText(jobsState, nowT) : 'Job checks are off.'}
                  </Text>
                  {jobCheckCfg.command.trim() ? (
                    <Button key={`jobs-check:${s.id}`} plain onPress={() => runJobCheck($, true)}>
                      ↻ Check now
                    </Button>
                  ) : (
                    <Button key={`jobs-setup:${s.id}`} plain onPress={() => openJobSettings($)}>
                      Set up ▸
                    </Button>
                  )}
                </Box>
              </Box>
            ) : null}
            {linkEditor(s)}
          </Box>
        )}
      </Box>
    )
  }

  // Parts sit under their group, indented two cells a level; deeper than three levels keeps the last indent.
  const row = (s: Step) => {
    const indent = Math.min(depthOf(list, s), 3) * 2

    return indent > 0 ? (
      <Box key={`row:${s.id}`} flexDirection="column" paddingLeft={indent}>
        {stepRow(s)}
      </Box>
    ) : (
      stepRow(s)
    )
  }

  const allOpen = list.length > 0 && list.every(isOpen)
  const GLOSSARY: [string, string][] = [
    ['light · standard · deep', 'how hard a step is; it picks the model a Claude agent or other subscription runs on'],
    ['this chat', 'the step is done here, on this chat’s own model and effort'],
    ['Claude agent', 'a separate Claude helper (a subagent) on the level’s model'],
    ['other subscription', 'an agent of another account or service (Copilot, Codex, Kiro, Antigravity), through herdr-delegate'],
    ['kind', 'the sort of work (write-code, code-review…); the router learns per kind which model does it well'],
    ['verdict', 'ok · weak (needed more) · overkill (a cheaper model would do) · cut short (stopped by a fault, not counted)'],
    ['effort', 'how long the model thinks before it answers: low, medium, high, xhigh, max'],
    ['saved', 'what delegated steps cost less than the same work on this chat’s model'],
    ...(set.helpers.enabled ? ([['second', 'a helper level for a second opinion from another model family']] as [string, string][]) : []),
    ...(tty
      ? ([
          ['⇄', 'a button that picks the next option on Enter'],
          ['▾', 'a button that lists its options under it; Enter on one picks it'],
        ] as [string, string][])
      : []),
  ]
  // Only a fresh start: no plan, no history, no plan ever posted, and not dismissed. Whoever has used the router never sees it.
  const showWelcome = !welcomed && past.length === 0 && life.plans === 0 && life.steps === 0
  // Paged blocks: 0 the top (health, new models, hint), 1 the plan's head, then one per step, then cost, then footer.
  const pageCount = 2 + list.length + 2
  const page = paged ? Math.min(Math.max(0, await read($, glancePage)), pageCount - 1) : 0
  const stepFrom = Math.max(0, page - 2)
  const planHeadShown = page <= 1
  const planShown = page <= 1 + list.length
  const costShown = page <= 2 + list.length
  const planSection = !planShown ? null : (
    <Box key="section:plan" flexDirection="column" rowGap="xs">
      {!planHeadShown ? null : list.length === 0 && showWelcome ? (
        <Box key="welcome" flexDirection="column">
          <Text key="welcome-title" weight="semibold">New here? Three steps:</Text>
          <Text key="welcome-1" size="footnote" wrap="wrap">1. Ask for something with several steps (e.g. "In three steps: find the five largest files here, summarize each, and pick the one most worth cleaning up").</Text>
          <Text key="welcome-2" size="footnote" wrap="wrap">2. Approve the plan in the question that appears.</Text>
          <Text key="welcome-3" size="footnote" wrap="wrap">3. Watch the steps, models and cost here.</Text>
          <Box flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
            <Link key="welcome-guide" href={guideUrl(MOD)} label="Guide ↗" />
            <Text dimColor size="footnote">·</Text>
            <Button key="welcome-ok" plain onPress={() => void markWelcomed($)}>
              Got it
            </Button>
          </Box>
        </Box>
      ) : list.length === 0 ? (
        <Box flexDirection="column">
          <Text key="plan-empty" size="footnote" wrap="wrap">No plan yet. Multi-step tasks show their steps here.</Text>
          {!always && <Text dimColor size="footnote" wrap="wrap">Turn on "Plan every message" in Settings to plan single-step tasks too.</Text>}
          {plansHandle ? (
            <Button key="plans-toggle" plain onPress={() => void update($, showPlans, v => !v)}>
              {`Saved plans (${savedPlans.length + closedSaved.length}) ${plansOpen ? '▴' : '▾'}`}
            </Button>
          ) : null}
        </Box>
      ) : (
        <Box flexDirection="column" rowGap="xs">
          <Box flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" columnGap="sm">
            <Text key="plan-head" weight="semibold" wrap="wrap">
              {`${activePlanName ? `Plan: ${activePlanName}` : 'Plan'} · ${done} of ${work.length} done`}
              {status === 'pending' ? <Text color="warning">{' · awaiting your approval'}</Text> : null}
            </Text>
            {/* The buttons wrap among themselves: one long label (a route-down note) must not squeeze the others to one cell. */}
            <Box key="plan-head-buttons" flexDirection="row" flexWrap="wrap" columnGap="sm">
              {jobIds.length > 0 && jobCheckCfg.command.trim() ? (
                <Button key="check-jobs" plain onPress={() => void runJobCheck($, true)}>
                  {jobsState.routeDown ? `↻ Jobs (${routeDownText(jobsState, nowT)})` : '↻ Jobs'}
                </Button>
              ) : null}
              {plansHandle ? (
                <Button key="plans-toggle" plain onPress={() => void update($, showPlans, v => !v)}>
                  {plansOpen ? 'Plans ▴' : 'Plans ▾'}
                </Button>
              ) : null}
              <Button key="glossary" plain onPress={() => void update($, showGlossary, v => !v)}>
                {glossaryOpen ? '? ▾' : '?'}
              </Button>
              <Button
                key="expand-all"
                plain
                onPress={() =>
                  void (async () => {
                    await update($, paneView, () => ({ all: !allOpen, toggled: {} }))
                    // Remembered for new chats too, as the Minimal view was.
                    await editSettings($, s => ({ ...s, expandAll: !allOpen }))
                  })()
                }
              >
                {allOpen ? 'Collapse all' : 'Expand all'}
              </Button>
            </Box>
          </Box>
          {status === 'pending' && (
            <Text dimColor size="footnote" wrap="wrap">
              Change steps here, then pick "Run it" in the chat; "Change the steps" to add, drop or reword.
            </Text>
          )}
        </Box>
      )}
      {planHeadShown && plansOpen && plansHandle && (
        <Box key="plans-drawer" flexDirection="column" paddingLeft={2} rowGap="xs">
          {!activePlanName && list.length > 0 && Input ? (
            <Input key="plan-save-name" placeholder="Save this plan as… (e.g. v1-sweep)" submitLabel="Save" onSubmit={v => planActionFromPerson($, 'save', v)} />
          ) : null}
          {!activePlanName && list.length > 0 ? (
            <Text key="plans-save-why" dimColor size="footnote" wrap="wrap">
              A saved plan stays across sessions and worktrees of this repo.
            </Text>
          ) : null}
          {savedPlans.map(p => (
            <Box key={`plan-item:${p.name}`} flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
              <Text weight={p.name === activePlanName ? 'semibold' : undefined} size="footnote">
                {`${p.name === activePlanName ? '● ' : ''}${p.name} · ${p.done}/${p.total}`}
              </Text>
              {p.name !== activePlanName && (
                <Button key={`plan-open:${p.name}`} plain onPress={() => planActionFromPerson($, 'open', p.name)}>
                  Open
                </Button>
              )}
              <Button key={`plan-close:${p.name}`} plain dimColor onPress={() => planActionFromPerson($, 'close', p.name)}>
                Close
              </Button>
            </Box>
          ))}
          {closedSaved.length > 0 ? (
            <Button key="plans-closed" plain dimColor onPress={() => void update($, showClosed, v => !v)}>
              {`Closed (${closedSaved.length}) ${closedOpen ? '▾' : '▸'}`}
            </Button>
          ) : null}
          {closedOpen
            ? closedSaved.map(p => (
                <Box key={`plan-closed:${p.name}`} flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center" paddingLeft={2}>
                  <Text dimColor size="footnote">{`${p.name} · ${p.done}/${p.total} · ${p.updatedAt.slice(0, 10)}`}</Text>
                  <Button key={`plan-reopen:${p.name}`} plain onPress={() => planActionFromPerson($, 'open', p.name)}>
                    Reopen
                  </Button>
                </Box>
              ))
            : null}
          {plansSaid ? (
            <Text key="plans-note" color="warning" size="footnote" wrap="wrap">
              {plansSaid}
            </Text>
          ) : null}
        </Box>
      )}
      {planHeadShown && jobsState.error && (
        <Text key="job-check-err" color="warning" size="footnote" wrap="wrap">
          {`✗ Job check failed: ${jobsState.error}`}
        </Text>
      )}
      {planHeadShown && glossaryOpen && list.length > 0 && (
        <Box key="glossary-list" flexDirection="column" paddingLeft={2}>
          {/* The terminal gives each term its own line and indents what it means, so the list scans as a list. */}
          {GLOSSARY.map(([term, what]) =>
            tty ? (
              <Box key={`term:${term}`} flexDirection="column">
                <Text weight="medium" size="footnote">{term}</Text>
                <Box paddingLeft={2}>
                  <Text dimColor size="footnote" wrap="wrap">{what}</Text>
                </Box>
              </Box>
            ) : (
              <Text key={`term:${term}`} size="footnote" wrap="wrap">
                <Text weight="medium">{term}</Text>
                <Text dimColor>{`: ${what}`}</Text>
              </Text>
            ),
          )}
        </Box>
      )}
      {planHeadShown && heldCount > 0 && (
        <Box key="draft-bar" flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
          <Button key="draft-send" variant="primary" onPress={() => void sendDraft($)}>
            {`Send changes (${heldCount})`}
          </Button>
          <Button key="draft-discard" plain onPress={() => void discardDraft($)}>
            Discard
          </Button>
          <Text dimColor size="footnote" wrap="wrap">✎ edits wait until you send them</Text>
        </Box>
      )}
      {/* In the terminal a blank row between steps: without it the rows read as one block of text. */}
      <Box flexDirection="column" rowGap="xs">
        {list.slice(stepFrom).map(row)}
      </Box>
      {list.length > 0 && (
        <Box flexDirection="row">
          <Button key="clear" plain dimColor onPress={() => void clearPlan($)}>Clear plan</Button>
        </Box>
      )}
    </Box>
  )

  // --- Cost -----------------------------------------------------------------------

  const savedOf = (t: Totals) => Math.max(0, t.mainEquivalent - t.agentCost)
  const pct = (part: number, whole: number) => (whole > 0 ? `${Math.round((part / whole) * 100)}%` : '—')
  const since = (iso?: string) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '')
  const VIEWS: { value: CostView; label: string }[] = [
    { value: 'plan', label: 'This plan' },
    { value: 'chat', label: 'This chat' },
    { value: 'all', label: 'All time' },
  ]
  const stat = (label: string, value: string, color?: string, sub?: string) => (
    <Box flexDirection="column" flexGrow={1} flexShrink={1} minWidth={12}>
      <Text dimColor size="caption" wrap="wrap">{label}</Text>
      <Text weight="semibold" tabular color={color}>{value}</Text>
      {sub ? <Text size="caption" tabular color={color}>{sub}</Text> : null}
    </Box>
  )
  // Saved as a share of what the same work would have cost with no routing:
  // main chat + what the subagents' tokens would have cost on the main model.
  const savedStat = (amount: number, mainSpent: number, equivalent: number) =>
    stat('Saved', amount > 0 ? `≈${fmtUsd(amount)}` : '—', amount > 0 ? 'success' : undefined, amount > 0 ? `${pct(amount, mainSpent + equivalent)} of the total` : undefined)

  const planMain = Math.max(0, m.cost - base.mainCost)
  const chatSaved = savedOf(chat)
  const lifeSaved = savedOf(life)
  // Some tokens ran on a model with no price: their money is "?".
  const planUnpriced = list.some(x => x.unpriced)
  const planEquivalent = list.reduce((n, x) => n + x.mainCost, 0)
  const [mainSpent, agents, savedNow, equivalent] =
    view === 'plan'
      ? [planMain, agentCost, saved, planEquivalent]
      : view === 'chat'
        ? [m.cost, chat.agentCost, chatSaved, chat.mainEquivalent]
        : [life.mainCost, life.agentCost, lifeSaved, life.mainEquivalent]
  const [mainOpen, agentsOpen] = view === 'plan' ? [m.unpriced, planUnpriced] : view === 'chat' ? [m.unpriced, chat.unpriced] : [false, false]
  // What was moved to helpers, in each provider's own unit, for the span picked; with helpers on and none run yet, an empty state.
  // Helper steps that ran as subagents instead are counted beside it, with the latest reason.
  const fell = view === 'plan' ? planFallbacks(list) : view === 'chat' ? { n: chat.fallbacks ?? 0, reason: chat.lastFallback } : { n: life.fallbacks ?? 0, reason: life.lastFallback }
  const movedLine = helperLine(view === 'plan' ? helperTotalsOf(list) : view === 'chat' ? chat.helper : life.helper)
  const moved = movedLine
    ? `${movedLine}${fallbackLine(fell.n, fell.reason)}`
    : set.helpers.enabled || fell.n > 0
      ? `Off Claude: no helper steps yet${fallbackLine(fell.n, fell.reason)}`
      : undefined
  const tiles =
    view === 'plan' ? (
      <Box flexDirection="row" flexWrap="wrap" columnGap="md" rowGap="xs">
        {stat(`Main chat${m.model ? ` · ${m.model}` : ''}`, fmtCost(planMain, m.unpriced))}
        {stat('Subagents', fmtCost(agentCost, planUnpriced))}
        {savedStat(saved, planMain, planEquivalent)}
      </Box>
    ) : view === 'chat' ? (
      <Box flexDirection="row" flexWrap="wrap" columnGap="md" rowGap="xs">
        {stat(`Main chat${m.model ? ` · ${m.model}` : ''}`, fmtCost(m.cost, m.unpriced))}
        {stat('Subagents', fmtCost(chat.agentCost, chat.unpriced))}
        {savedStat(chatSaved, m.cost, chat.mainEquivalent)}
      </Box>
    ) : (
      <Box flexDirection="row" flexWrap="wrap" columnGap="md" rowGap="xs">
        {savedStat(lifeSaved, life.mainCost, life.mainEquivalent)}
        {stat('Subagents cost', `≈${fmtUsd(life.agentCost)}`)}
        {stat('On main model', `≈${fmtUsd(life.mainEquivalent)}`)}
      </Box>
    )
  const foot =
    view === 'plan'
      ? `Since this plan was posted${base.at ? ` (${new Date(base.at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })})` : ''}. A new plan starts a new count.`
      : view === 'chat'
        ? `Since this chat was opened or its plugins reloaded: ${chat.steps + chat.helper.steps} delegated steps${chat.helper.steps || set.helpers.enabled ? ` (${chat.helper.steps} on helpers)` : ''}. Earlier turns are not counted.`
        : `Since ${since(life.since)}: ${life.steps + life.helper.steps} delegated steps${life.helper.steps || set.helpers.enabled ? ` (${life.helper.steps} on helpers)` : ''} in ${life.plans} plans (light ${life.byTier.light} · standard ${life.byTier.standard} · deep ${life.byTier.deep}). Delegated steps cost ${pct(lifeSaved, life.mainEquivalent)} less than on the main model; main chats cost ≈${fmtUsd(life.mainCost)}.`
  const stats = rungStats(past)
  const kinds = kindStats(past)
  const hasAdvice = advice.length > 0 || helperAdvice.length > 0 || tries.length > 0

  const costSection = (
    <Box key="section:cost" flexDirection="column" rowGap="xs">
      <Box flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
        <Button key="cost-view" plain onPress={() => void update($, costView, v => cycle(VIEWS.map(x => x.value), v) as CostView)}>
          {`${VIEWS.find(x => x.value === view)?.label ?? 'This plan'} ⇄`}
        </Button>
        <Text key="cost-line" size="footnote" tabular wrap="wrap">
          <Text dimColor>{`this chat${m.model && view !== 'all' ? ` (${m.model})` : ''} `}</Text>
          {fmtCost(mainSpent, mainOpen)}
          <Text dimColor> · Claude agents </Text>
          {fmtCost(agents, agentsOpen)}
          <Text dimColor> · saved </Text>
          <Text color={savedNow > 0 ? 'success' : undefined}>{savedNow > 0 ? `≈${fmtUsd(savedNow)} (${pct(savedNow, mainSpent + equivalent)})` : '—'}</Text>
        </Text>
      </Box>
      {moved && <Text key="moved-line" size="footnote" wrap="wrap">{moved}</Text>}
      <Box flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
        <Text key="history-line" dimColor size="footnote" wrap="wrap">
          {hasAdvice ? `History: ${past.length} run${past.length === 1 ? '' : 's'}; advice below.` : historyLine(past)}
        </Text>
        <Button key="cost-details" plain onPress={() => void update($, showCostDetails, v => !v)}>
          {costOpen ? 'Details ▾' : 'Details ▸'}
        </Button>
      </Box>
      {costOpen && (
        <Box key="cost-detail-body" flexDirection="column" rowGap="xs" paddingLeft={2}>
          {tiles}
          <Text dimColor size="caption" wrap="wrap">{foot}</Text>
          {stats.map(r => (
            <Box key={`rung:${r.label}`} flexDirection="row" flexWrap="wrap" justifyContent="space-between" columnGap="sm">
              <Text mono size="footnote">{r.label}</Text>
              <Text dimColor size="footnote" tabular wrap="wrap">
                {r.n} runs · {r.reruns} reruns{r.isHelper ? '' : ` · ≈${fmtUsd(r.avgCost)} each`}{r.setupHeavy ? ` · ${r.setupHeavy} start-up heavy` : ''}
                {verdictLine(r.verdicts) ? ` · ${verdictLine(r.verdicts)}` : ''}
              </Text>
            </Box>
          ))}
          {kinds.map(k => (
            <Box key={`kind-stats:${k.kind}`} flexDirection="row" flexWrap="wrap" justifyContent="space-between" columnGap="sm">
              <Text size="footnote">{k.kind}</Text>
              <Text dimColor size="footnote" tabular wrap="wrap">
                {`${k.n} runs · ${k.reruns} reruns${verdictLine(k.verdicts) ? ` · ${verdictLine(k.verdicts)}` : ''}`}
              </Text>
            </Box>
          ))}
        </Box>
      )}
      {advice.map(a => {
        const key = a.kind ? `kind:${a.kind}` : `tier:${a.tier}`
        const what = a.kind ? `${a.kind}'s default` : `the ${a.tier} level`

        return (
          <Box key={`advice:${key}`} flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
            <Text size="footnote" color={a.isRaise ? 'warning' : 'success'}>{a.isRaise ? '↑' : '↓'}</Text>
            <Box flexShrink={1}>
              <Text size="footnote" wrap="wrap">
                {a.why}: {a.isRaise ? 'raise' : 'try lowering'} {what} to {rungLabel(a.to)}.
              </Text>
            </Box>
            <Button key={a.kind ? `apply-kind:${a.kind}` : `apply:${a.tier}`} variant="primary" onPress={() => void applySuggestion($, a)}>
              {`Apply: ${rungLabel(a.to)}`}
            </Button>
          </Box>
        )
      })}
      {helperAdvice.map(a => {
        const key = a.kind ? `kind:${a.kind}` : `tier:${a.provider}:${a.tier}`
        const what = a.kind ? `${a.kind}'s helper` : `${a.provider}'s ${a.tier} helper`

        return (
          <Box key={`helper-advice:${key}`} flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
            <Text size="footnote" color={a.isRaise ? 'warning' : 'success'}>{a.isRaise ? '↑' : '↓'}</Text>
            <Box flexShrink={1}>
              <Text size="footnote" wrap="wrap">
                {a.why}: {a.isRaise ? 'raise' : 'try lowering'} {what} from {helperRungLabel(a.from)} to {a.provider} {helperRungLabel(a.to)}.
              </Text>
            </Box>
            <Button key={a.kind ? `apply-helper-kind:${a.kind}` : `apply-helper:${a.provider}:${a.tier}`} variant="primary" onPress={() => void applyHelperAdvice($, a)}>
              {`Apply: ${a.provider} ${helperRungLabel(a.to)}`}
            </Button>
          </Box>
        )
      })}
      {tries.map(t => (
        <Box key={`try:${t.key}`} flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
          <Text size="footnote" color="suggestion">?</Text>
          <Box flexShrink={1}>
            <Text size="footnote" wrap="wrap">{t.text}</Text>
          </Box>
          <Button key={`try-apply:${t.key}`} variant="primary" onPress={() => void applyTry($, t)}>
            Apply
          </Button>
          <Button key={`try-dismiss:${t.key}`} plain dimColor onPress={() => void dismissTry($, t)}>
            Dismiss
          </Button>
        </Box>
      ))}
      {hint && <Text key="model-hint" color="suggestion" size="footnote" wrap="wrap">{hint}</Text>}
    </Box>
  )

  const footer = (
    <Box key="section:footer" flexDirection="row" flexWrap="wrap" columnGap="md" rowGap="xs" alignItems="center">
      <Button
        key="settings"
        plain
        onPress={() =>
          void (async () => {
            await refreshShared($)
            await update($, picking, () => '')
            await update($, showSettings, () => true)
          })()
        }
      >
        Settings ▸
      </Button>
      <Link key="guide" href={guideUrl(MOD)} label="Guide ↗" />
      {reportRow('footer-report')}
    </Box>
  )

  // --- Settings -----------------------------------------------------------------------

  const mapped = Object.entries(set.skills)
  const unmapped = seen.filter(n => !(n in set.skills))
  const helperState = !set.helpers.enabled
    ? 'off'
    : helperMode() === 'herdr'
      ? 'ready · Herdr'
      : helperMode() === 'direct'
        ? 'ready · direct'
        : hs.status === 'unknown'
          ? 'looking for them…'
          : `✗ ${health.failing ? health.failing.text : 'cannot run'}`
  const helperFails = set.helpers.enabled && helperState.startsWith('✗')
  const PRESET_OPTIONS: Option[] = [...PRESETS.map(p => ({ value: p.id, label: p.label })), { value: 'custom', label: 'Custom' }]
  const openGroup = (id: string) => editSettings($, s => (s.openGroups.includes(id) ? s : { ...s, openGroups: [...s.openGroups, id] }))
  const scopeOn = TIER_ORDER.filter(t => set.tiers[t].scopeNote)
  const noPrice = models.filter(x => !priceOf(x, set)).length
  const notesCount = Object.keys(allNotes).length
  const kindsTuned = Object.keys(set.kinds).length

  // Settings → Learning → Ladder (0.50.0): the rungs automatic moves may use. Press a rung to switch it off or on; the lowest and
  // highest are pickers that offer only rungs on their side of the other bound, so the pane never sets a floor above the ceiling.
  // 0.51.0: "Add a rung" offers every model/effort of the known priced models not on the ladder; an added rung (marked +) also has remove.
  const ladderRow = () => {
    const rungs = ladderOf(set)
    const labels = rungs.map(rungLabel)
    const b = set.ladder
    const added = addedLabels(set)
    const offLadder = added.filter(l => !labels.includes(l))
    const addable = addableRungs(set).map(rungLabel)
    const editBounds = (patch: { floor?: string; ceiling?: string }) => void editSettings($, s => withLadder(s, { ...s.ladder, ...patch }))
    const withStored = (v: string | undefined, xs: string[]) => (v && !xs.includes(v) ? [v, ...xs] : xs)
    const lo = b?.floor ? labels.indexOf(b.floor) : -1
    const hi = b?.ceiling ? labels.indexOf(b.ceiling) : -1
    const floorOpts = withStored(b?.floor, labels.filter((_, i) => hi < 0 || i <= hi))
    const ceilOpts = withStored(b?.ceiling, labels.filter((_, i) => lo < 0 || i >= lo))
    const outside = TIER_ORDER.flatMap(t => {
      const where = outsideBounds(set.tiers[t], set)
      return where ? [{ t, where }] : []
    })
    const problems = ladderProblems(set)

    return settingRow(
      'ladder',
      'Ladder',
      'Automatic moves (reruns, auto mode) stay inside these; your own picks win.',
      null,
      differs.ladder,
      <Box key="ladder-body" flexDirection="column" rowGap="xs">
        <Box key="ladder-rungs" flexDirection="row" flexWrap="wrap" columnGap="xs" rowGap="xs">
          {rungs.map(r => {
            const l = rungLabel(r)
            const off = !!b?.off?.includes(l)
            const inside = isAllowedRung(r, set)
            const mine = added.includes(l)
            const button = (
              <Button key={`rung:${l}`} variant={inside ? 'primary' : 'secondary'} dimColor={!inside} onPress={() => void editSettings($, s => toggleRungOff(s, l))}>
                {`${mine ? '+' : ''}${l}${off ? ' off' : ''}`}
              </Button>
            )

            // An added rung can leave the ladder again; a default rung only switches off.
            return mine ? (
              <Box key={`rung-box:${l}`} flexDirection="row" alignItems="center" columnGap="xs">
                {button}
                <Button key={`rung-remove:${l}`} plain dimColor onPress={() => void editSettings($, s => removeRung(s, l))}>
                  remove
                </Button>
              </Box>
            ) : (
              button
            )
          })}
        </Box>
        <Box key="ladder-add" flexDirection="row" flexWrap="wrap" alignItems="center" columnGap="xs" rowGap="xs">
          <Text dimColor size="footnote">Add a rung</Text>
          {addable.length
            ? pick('ladder-add-pick', 'none', [{ value: 'none', label: 'model/effort' }, ...addable.map(x => ({ value: x, label: x }))], v => v !== 'none' && void editSettings($, s => addRung(s, v)))
            : <Text dimColor size="footnote">every combination is on the ladder</Text>}
          {offLadder.map(l => (
            <Button key={`rung-remove:${l}`} plain dimColor onPress={() => void editSettings($, s => removeRung(s, l))}>
              {`remove ${l} (not on the ladder)`}
            </Button>
          ))}
        </Box>
        <Box key="ladder-bounds" flexDirection="row" flexWrap="wrap" alignItems="center" columnGap="xs" rowGap="xs">
          <Text dimColor size="footnote">Lowest</Text>
          {pick('ladder-floor', b?.floor ?? 'none', [{ value: 'none', label: 'none' }, ...floorOpts.map(x => ({ value: x, label: x }))], v => editBounds({ floor: v === 'none' ? undefined : v }))}
          <Text dimColor size="footnote">highest</Text>
          {pick('ladder-ceiling', b?.ceiling ?? 'none', [{ value: 'none', label: 'none' }, ...ceilOpts.map(x => ({ value: x, label: x }))], v => editBounds({ ceiling: v === 'none' ? undefined : v }))}
          {b ? (
            <Button key="ladder-reset" plain dimColor onPress={() => void editSettings($, s => withLadder(s, {}))}>
              reset
            </Button>
          ) : null}
        </Box>
        {outside.map(({ t, where }) => (
          <Text key={`ladder-tier:${t}`} dimColor size="footnote" wrap="wrap">
            {`${t}'s default ${rungLabel(set.tiers[t])} is ${where === 'off' ? 'switched off' : where === 'below' ? 'below the lowest rung' : 'above the highest rung'}: your pick wins, its steps start there.`}
          </Text>
        ))}
        {problems.map((p, i) => (
          <Text key={`ladder-problem:${i}`} color="warning" size="footnote" wrap="wrap">{`⚠ ${p[0]!.toUpperCase()}${p.slice(1)}.`}</Text>
        ))}
      </Box>,
    )
  }
  const tagsEditedCount = Object.keys(set.kindTags).length

  // The three resets: the first click names what goes, the second does it.
  const RESETS: Record<string, { key: string; label: string; ask: string; verb: string; done: string; run: () => Promise<void> }> = {
    tiers: {
      key: 'reset-tiers',
      label: 'Reset models per level',
      ask: 'Really put the three levels back to Balanced, scope notes off?',
      verb: 'Reset',
      done: 'Models per level reset.',
      run: () => editSettings($, s => ({ ...s, tiers: DEFAULT_SETTINGS.tiers })),
    },
    history: {
      key: 'clear-history',
      label: `Clear history (${past.length} run${past.length === 1 ? '' : 's'})`,
      ask: `Really clear ${past.length} run${past.length === 1 ? '' : 's'}? The advice and auto mode start again.`,
      verb: 'Clear',
      done: 'History cleared.',
      run: () => editHistory($, () => []),
    },
    stats: {
      key: 'reset-stats',
      label: 'Reset statistics',
      ask: `Really reset the all-time statistics (since ${since(life.since)})?`,
      verb: 'Reset',
      done: 'Statistics reset.',
      run: () => editLifetime($, () => newLifetime()),
    },
  }
  const resetRows = Object.entries(RESETS).map(([id, r]) =>
    asking === id ? (
      <Box key={`reset-ask:${id}`} flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
        <Text color="warning" size="footnote" wrap="wrap">{r.ask}</Text>
        <Button
          key="reset-confirm"
          variant="primary"
          onPress={() =>
            void (async () => {
              await r.run()
              await update($, confirmReset, () => '')
              await update($, resetNote, () => r.done)
            })()
          }
        >
          {r.verb}
        </Button>
        <Button key="reset-keep" plain onPress={() => void update($, confirmReset, () => '')}>
          Keep
        </Button>
      </Box>
    ) : (
      <Box key={`reset-row:${id}`} flexDirection="row">
        <Button
          key={r.key}
          plain
          dimColor
          onPress={() =>
            void (async () => {
              await update($, resetNote, () => '')
              await update($, confirmReset, () => id)
            })()
          }
        >
          {r.label}
        </Button>
      </Box>
    ),
  )

  const helpersBody = () => {
    if (!set.helpers.enabled) {
      return [
        <Text key="helpers-off-note" dimColor size="footnote" wrap="wrap">
          Off: every step runs in this chat or as a Claude agent. Turn on under "Other subscriptions" above to send long self-contained steps to agents of
          your other subscriptions or Claude accounts, started by herdr-delegate.
        </Text>,
      ]
    }
    const pathRow = (
      <Box key="helpers-path" flexDirection="column" rowGap="xs">
        <Box flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
          {!helpersOn && (
            <Button key="helpers-reload" plain onPress={() => void loadHelperConfig($)}>
              Look again
            </Button>
          )}
          <Button key="helpers-path-toggle" plain dimColor onPress={() => void update($, showHelperPath, v => !v)}>
            {pathOpen ? 'Hide path' : 'Set path by hand'}
          </Button>
          {dot('helper-script', set.helpers.script !== D.helpers.script)}
        </Box>
        {pathOpen && Input && (
          <Input
            key="helpers-script"
            placeholder={`Path to helpers.py (now: ${set.helpers.script || 'the newest installed herdr-delegate'}; empty to look it up)`}
            submitLabel="Set"
            onSubmit={v => {
              const path = asScriptPath(v)
              if (path === undefined && v.trim()) return refuse('helpers-script', 'Not taken: give the full path of a file named helpers.py.')
              accept()
              void editHelpers($, { script: path ?? '' })
            }}
          />
        )}
        {pathOpen ? noteFor('helpers-script') : null}
      </Box>
    )
    const orderReset = TIER_ORDER.some(orderDiffers) ? (
      <Box key="helper-reset-row" flexDirection="row">
        <Button key="helper-reset" plain dimColor onPress={() => void editHelpers($, { tiers: { ...D.helpers.tiers } })}>
          Reset to default order
        </Button>
      </Box>
    ) : null
    const runRow = settingRow(
      'run',
      'Run helpers',
      `Herdr when this chat is in a Herdr terminal, else directly. Now: ${helperMode() === 'none' ? 'cannot run' : helperMode()}.`,
      pick(
        'helpers-run',
        set.helpers.run,
        [
          { value: 'auto', label: 'Herdr, else direct' },
          { value: 'herdr', label: 'Herdr only' },
          { value: 'direct', label: 'direct only' },
        ],
        v => void editHelpers($, { run: v === 'herdr' || v === 'direct' ? v : 'auto' }),
      ),
      differs.run,
    )
    if (!helpersOn) {
      return [
        <Box key="helper-checks" flexDirection="column" rowGap="xs">
          {settingsChecks() as never}
          {checksOpen && (
            <Box flexDirection="row">
              <Button key="checks-hide" plain dimColor onPress={() => void update($, showChecks, () => false)}>
                Hide passing checks
              </Button>
            </Box>
          )}
        </Box>,
        runRow,
        <Box key="helpers-none" flexDirection="column" rowGap="xs">
          {hs.status === 'unknown' && <Text dimColor size="footnote">Not read yet.</Text>}
          {hs.status === 'error' && <Text color="warning" size="footnote" wrap="wrap">{hs.message ?? 'helpers.py did not answer.'}</Text>}
          {hs.status === 'ready' && noHelperCli() && (
            <Text key="helpers-no-cli" color="warning" size="footnote" wrap="wrap">No helper CLI is installed: install at least one (Kiro, Copilot, Codex, Antigravity, or another Claude account), then look again. Until then helpers are off and the rules do not mention them.</Text>
          )}
          {(hs.status === 'missing' || hs.status === 'nohc') && (
            <Box key="helpers-how" flexDirection="column">
              <Text size="footnote" wrap="wrap">
                {hs.status === 'nohc'
                  ? "Helpers run through Herdr's hc, which was not found on your PATH, or directly (herdr-delegate 0.15+). Model-router works without them: every step runs as a Claude agent."
                  : 'Helpers are agents on other subscriptions or accounts. They are optional: model-router works without them, running every step as a Claude agent.'}
              </Text>
              <Text dimColor size="footnote" wrap="wrap">To enable them:</Text>
              {hs.status === 'missing' && (
                <Text dimColor size="footnote" wrap="wrap">{`1. Install herdr-delegate from the same marketplace: /plugin install herdr-delegate@${hs.marketplace ?? 'horef-claude-plugins'}`}</Text>
              )}
              <Text dimColor size="footnote" wrap="wrap">{`${hs.status === 'missing' ? '2' : '1'}. Install Herdr's hc and put it on your PATH.`}</Text>
              <Text dimColor size="footnote" wrap="wrap">{`${hs.status === 'missing' ? '3' : '2'}. Install at least one helper CLI: Kiro, Copilot, Codex, Antigravity, or another Claude account.`}</Text>
            </Box>
          )}
        </Box>,
        pathRow,
      ]
    }

    return [
      <Box key="helper-checks" flexDirection="column" rowGap="xs">
          {settingsChecks() as never}
          {checksOpen && (
            <Box flexDirection="row">
              <Button key="checks-hide" plain dimColor onPress={() => void update($, showChecks, () => false)}>
                Hide passing checks
              </Button>
            </Box>
          )}
        </Box>,
      runRow,
      settingRow(
        'fusion',
        'Copilot Fusion',
        "GitHub's router across Claude and GPT models, tried before Copilot's own pick (details in the README).",
        pick(
          'helpers-fusion',
          set.helpers.fusion,
          [
            { value: 'off', label: 'off' },
            { value: 'deep', label: 'Max for deep' },
            { value: 'both', label: 'High + Max' },
          ],
          v => void editHelpers($, { fusion: v === 'deep' || v === 'both' ? v : 'off' }),
        ),
        differs.fusion,
      ),
      // Order: one line a level; Edit swaps that line for its ↑ ↓ off / + controls, one level at a time.
      <Box key="helper-order" flexDirection="column" rowGap="xs">
        {settingRow(
          'order',
          'Order',
          'Per level, the first usable helper runs the step.',
          // Only when an order was changed: a reset with nothing to reset is noise. The terminal puts it under the lines.
          tty ? null : orderReset,
        )}
        {TIER_ORDER.map(t => {
          const items = helperItems(set, t)
          const off = helpersOff(set, t)
          const short = (name: string) => name.split(`-${t}`).join('')
          const editing = orderEdit === t

          return (
            <Box key={`helper-order:${t}`} flexDirection="column">
              <Box flexDirection="row" columnGap="xs" alignItems="flex-start">
                <Box flexShrink={0}>
                  <Text color={TIER_COLOR[t]} weight="semibold" size="footnote">{`${t}:`}</Text>
                </Box>
                {/* The order wraps inside its own column, so the level's name and Edit stay on the first line. */}
                {!editing && (
                  <Box flexShrink={1}>
                    <Text size="footnote" wrap="wrap">{helperList(set, t).map(n => orderName(n, t)).join(' → ') || 'none'}</Text>
                  </Box>
                )}
                {dot(`order:${t}`, orderDiffers(t))}
                <Box flexShrink={0}>
                  <Button key={`order-edit:${t}`} plain dimColor={!editing} onPress={() => void update($, editOrder, v => (v === t ? '' : t))}>
                    {editing ? 'Done' : 'Edit'}
                  </Button>
                </Box>
              </Box>
              {editing &&
                items.map((name, i) => (
                  <Box key={`helper:${t}:${name}`} flexDirection="row" flexWrap="wrap" columnGap="xs" alignItems="center" paddingLeft={2}>
                    <Text size="footnote">{`${i + 1}. ${orderName(name, t)}`}</Text>
                    {i > 0 && (
                      <Button key={`helper-up:${t}:${name}`} plain onPress={() => void editHelperOrder($, t, l => moveHelper(l, i, -1))}>
                        ↑
                      </Button>
                    )}
                    {i < items.length - 1 && (
                      <Button key={`helper-down:${t}:${name}`} plain onPress={() => void editHelperOrder($, t, l => moveHelper(l, i, 1))}>
                        ↓
                      </Button>
                    )}
                    <Button key={`helper-off:${t}:${name}`} plain dimColor onPress={() => void editHelperOrder($, t, l => l.filter(x => x !== name).join(','))}>
                      off
                    </Button>
                  </Box>
                ))}
              {editing && off.length > 0 && (
                <Box flexDirection="row" flexWrap="wrap" columnGap="xs" alignItems="center" paddingLeft={2}>
                  <Text dimColor size="footnote">off:</Text>
                  {off.map(name => (
                    <Button key={`helper-on:${t}:${name}`} plain dimColor onPress={() => void editHelperOrder($, t, l => [...l, name].join(','))}>
                      {`+ ${orderName(name, t)}`}
                    </Button>
                  ))}
                </Box>
              )}
            </Box>
          )
        })}
        {tty ? orderReset : null}
      </Box>,
      // Helper models: only what differs from herdr-delegate's defaults; Change… opens the full grid.
      <Box key="helper-models" flexDirection="column" rowGap="xs">
        {settingRow(
          'helper-models',
          'Helper models',
          'Kept in herdr-delegate; listed here where you changed them.',
          // The terminal puts the check under the list, beside Change…, so the name stands alone on its line.
          tty ? null : <Box key="helper-models-check" flexDirection="row" flexWrap="wrap" columnGap="xs" rowGap="xs" alignItems="center">
            {hs.status === 'ready' && (
              <Text dimColor size="footnote">{modelsChecked(hs.models) ? `checked ${modelsChecked(hs.models)}` : 'not checked yet'}</Text>
            )}
            {hs.status === 'ready' && (
              <Button key="helpers-check" plain onPress={() => void checkModels($)}>
                {hs.busy ? 'Checking…' : 'Check models'}
              </Button>
            )}
          </Box>,
        )}
        {hs.message && hs.status === 'ready' && <Text color="warning" size="footnote" wrap="wrap">{hs.message}</Text>}
        {hs.warnings.map((w, i) => (
          <Text key={`helper-warning:${i}`} color="warning" size="footnote" wrap="wrap">{w}</Text>
        ))}
        {!gridOpen &&
          hcfg &&
          (helperTiersDiffering.length === 0 ? (
            <Text key="helper-models-default" dimColor size="footnote">All at herdr-delegate's defaults.</Text>
          ) : (
            // One line a provider: its changed levels side by side, the level names in their colours.
            [...new Set(helperTiersDiffering.map(d => d.provider))].map(provider => (
              <Box key={`helper-differs:${provider}`} flexDirection="row" flexWrap="wrap" columnGap="xs" alignItems="center">
                <Text size="footnote">{`${hcfg.providers[provider]?.label ?? provider}:`}</Text>
                {helperTiersDiffering
                  .filter(d => d.provider === provider)
                  .map(({ tier }, i) => {
                    const r = helperTierRung(hcfg, provider, tier)!

                    return (
                      <Box key={`helper-differs:${provider}:${tier}`} flexDirection="row" columnGap="xs">
                        {i > 0 ? <Text dimColor size="footnote">·</Text> : null}
                        <Text size="footnote" color={isTier(tier) ? TIER_COLOR[tier] : undefined} dimColor={!isTier(tier)}>{tier}</Text>
                        <Text size="footnote">{`${r.model} ${r.effort}`}</Text>
                      </Box>
                    )
                  })}
                {dot(`helper-differs:${provider}`, true)}
              </Box>
            ))
          ))}
        {(hcfg || (tty && hs.status === 'ready')) && (
          <Box flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
            {hcfg && (
              <Button key="helper-grid" plain onPress={() => void (async () => { await update($, picking, () => ''); await update($, showHelperGrid, v => !v) })()}>
                {gridOpen ? 'Hide the list' : 'Change…'}
              </Button>
            )}
            {tty && hs.status === 'ready' && hcfg ? <Text dimColor size="footnote">·</Text> : null}
            {tty && hs.status === 'ready' && (
              <Button key="helpers-check" plain onPress={() => void checkModels($)}>
                {hs.busy ? 'Checking…' : 'Check models'}
              </Button>
            )}
            {tty && hs.status === 'ready' && (
              <Text dimColor size="footnote">{modelsChecked(hs.models) ? `· checked ${modelsChecked(hs.models)}` : '· not checked yet'}</Text>
            )}
          </Box>
        )}
        {gridOpen &&
          hcfg &&
          helperProviders(hcfg, set).map(provider => {
            const prov = hcfg.providers[provider]!
            const tiers = helperTierNames(hcfg, provider)
            if (tiers.length === 0) return null

            return (
              <Box key={`helper-provider:${provider}`} flexDirection="column">
                <Text weight="semibold" size="footnote">{prov.label ?? provider}</Text>
                {tiers.map(tier => {
                  const r = helperTierRung(hcfg, provider, tier)!
                  const d = helperDiffers(provider, tier)

                  const efforts = modelEfforts(hcfg, hs.models, provider, r.model)

                  return (
                    <Box key={`helper-tier:${provider}:${tier}`} flexDirection="column" paddingLeft={2}>
                    <Box flexDirection="row" flexWrap="wrap" columnGap="xs" rowGap="xs" alignItems="center">
                      <Text color={isTier(tier) ? TIER_COLOR[tier] : undefined} size="footnote">{tier}</Text>
                      {pick(
                        `helper-model:${provider}:${tier}`,
                        r.model,
                        offeredModels(hcfg, hs.models, provider).map(x => ({ value: x, label: x })),
                        // A model that lacks the tier's level takes its nearest one (agy's gpt-oss-120b: medium only).
                        v => void changeHelperTier($, provider, tier, { model: v, effort: fitEffort(hcfg, hs.models, provider, v, r.effort) }),
                      )}
                      {dot(`helper-model:${provider}:${tier}`, d.model)}
                      {pick(
                        `helper-effort:${provider}:${tier}`,
                        r.effort,
                        // The levels this model comes at (agy lists them per model), and the current one if it is not among them.
                        (efforts.includes(r.effort) ? efforts : [...efforts, r.effort]).map(x => ({ value: x, label: `${x} effort` })),
                        v => void changeHelperTier($, provider, tier, { effort: v }),
                      )}
                      {dot(`helper-effort:${provider}:${tier}`, d.effort)}
                    </Box>
                    {/* A change helpers.py refused: said under the row that asked for it, not only at the top of the group. */}
                    {hs.message && hs.messageAt === `${provider}:${tier}` ? (
                      <Text key={`helper-tier-error:${provider}:${tier}`} color="warning" size="footnote" wrap="wrap">{hs.message}</Text>
                    ) : null}
                    </Box>
                  )
                })}
              </Box>
            )
          })}
        {Object.entries(set.helpers.kinds).map(([kind, c]) => (
          <Box key={`helper-kind:${kind}`} flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" columnGap="sm">
            <Box flexDirection="row" columnGap="xs" flexShrink={1}>
              <Text mono size="footnote" wrap="truncate">{kind}</Text>
              <Text size="footnote">{`→ ${c.provider} ${helperRungLabel(c)}`}</Text>
              {dot(`helper-kind:${kind}`, true)}
            </Box>
            <Button
              key={`helper-kind-reset:${kind}`}
              plain
              dimColor
              onPress={() =>
                void (async () => {
                  await editSettings($, x => {
                    const kinds = { ...x.helpers.kinds }
                    delete kinds[kind]

                    return { ...x, helpers: { ...x.helpers, kinds } }
                  })
                  await resolveHelperPicks($)
                })()
              }
            >
              reset
            </Button>
          </Box>
        ))}
      </Box>,
      pathRow,
    ]
  }

  const settingsPanel = (
    <Box key="section:settings" flexDirection="column" rowGap="sm">
      <Box flexDirection="row" justifyContent="space-between" alignItems="center">
        <Text size="heading" weight="semibold">Settings</Text>
        <Button key="settings-done" variant="primary" onPress={() => void (async () => { await update($, picking, () => ''); await update($, mirrorNote, () => ''); await update($, showSettings, () => false) })()}>
          Done
        </Button>
      </Box>
      {anyDiffers && (
        <Text dimColor size="footnote">
          • differs from the default
        </Text>
      )}
      {mirrorSaid ? (
        <Text key="mirror-note" color={mirrorSaid.startsWith('Read') ? 'success' : 'warning'} size="footnote" wrap="wrap">
          {mirrorSaid}
        </Text>
      ) : null}

      {switchRow('auto', 'Ask me before a plan runs', 'Off: plans run at once, without the "Run it?" question, and gates the lead set are approved when their step starts. Gates you add in the pane still wait for you.', !auto, () => void setAuto($, !auto), differs.auto)}
      {switchRow('always', 'Plan every message', 'Plan before any message that needs tools, not only multi-step tasks.', always, () => void setAlways($, !always), differs.always)}
      {settingRow(
        'helpers',
        'Other subscriptions',
        'Send self-contained steps to your other subscriptions (Copilot, Codex, Kiro…).',
        pick(
          'helpers',
          set.helpers.enabled ? set.helpers.use : 'off',
          [
            { value: 'off', label: 'Off' },
            { value: 'long', label: 'Long steps' },
            { value: 'all', label: 'All steps' },
          ],
          v => void editHelpers($, v === 'off' ? { enabled: false } : { enabled: true, use: v === 'all' ? 'all' : 'long' }),
        ),
        differs.helpers || differs.use,
        set.helpers.enabled && helperFails ? (
          <Text key="helpers-state" size="footnote" color={helperFails ? 'warning' : undefined} dimColor={!helperFails} wrap="wrap">
            {helperState}
          </Text>
        ) : null,
      )}
      {settingRow(
        'spend',
        'Spend',
        'The models and effort the three levels of step run on.',
        pick('spend', preset, PRESET_OPTIONS, v =>
          void (v === 'custom' ? openGroup('models') : editSettings($, s => applyPreset(s, v))),
        ),
        preset !== 'balanced',
      )}
      {switchRow('open-pane', 'Open the pane in new chats', 'No need to type /router when a chat starts.', set.openPane, () =>
        void editSettings($, s => ({ ...s, openPane: !s.openPane })),
        differs.openPane,
      )}

      <Box key="settings-groups" flexDirection="column" rowGap="xs" marginTop={1}>
        {settingsGroup('models', 'Models per level', tiersSummary(set), { custom: groupDiffers.models }, () => [
          ...TIER_ORDER.map(t => {
            const ts = set.tiers[t]
            const edit = (patch: Partial<typeof ts>) => void editSettings($, s => ({ ...s, tiers: { ...s.tiers, [t]: { ...s.tiers[t], ...patch } } }))

            return (
              <Box key={`tierset:${t}`} flexDirection="column">
                <Box flexDirection="row" flexWrap="wrap" columnGap="xs" rowGap="xs" alignItems="center">
                  <Text color={TIER_COLOR[t]} weight="semibold">{t}</Text>
                  {pick(`set-model:${t}`, ts.model, models.map(x => ({ value: x, label: x })), v => edit({ model: v as typeof ts.model }))}
                  {dot(`model:${t}`, tierDiffers(t).model)}
                  {pick(`set-effort:${t}`, ts.effort, EFFORTS.map(x => ({ value: x, label: `${x} effort` })), v => edit({ effort: v as typeof ts.effort }))}
                  {dot(`effort:${t}`, tierDiffers(t).effort)}
                  {outsideBounds(ts, set) ? <Text key={`tier-outside:${t}`} dimColor size="footnote">outside the ladder (Learning)</Text> : null}
                </Box>
                <Text dimColor size="footnote" wrap="wrap">{TIER_USE[t]}</Text>
              </Box>
            )
          }),
          <Text key="tiers-note" dimColor size="footnote" wrap="wrap">
            For steps run by a Claude agent. Steps done in this chat use this chat's model.
          </Text>,
        ])}

        {settingsGroup('helpers', 'Other subscriptions', !set.helpers.enabled ? 'off' : helperFails ? helperState : `${liveProviders(set).join(', ') || 'none'} · ${helperState.replace(/^ready · /, '')}`, { fail: helperFails, custom: groupDiffers.helpers }, helpersBody)}

        {settingsGroup('learning', 'Learning', `auto ${set.autoRoute ? 'on' : 'off'} · ${kindsTuned ? `${kindsTuned} kind${kindsTuned === 1 ? '' : 's'} tuned` : 'no kinds tuned'}${set.ladder ? ` · ladder ${ladderOf(set).filter(r => isAllowedRung(r, set)).length} of ${ladderOf(set).length} rungs` : ''}`, { custom: groupDiffers.learning }, () => [
          switchRow(
            'auto-route',
            'Auto mode',
            `A kind with enough history runs on the cheapest model that did it well (ok in ${set.autoOkPercent}% of ${set.autoMinRuns}+ runs), and one that kept coming out weak runs a rung higher${helpersLive(set) ? '; helpers learn the first part too' : ''}. Your own picks win.`,
            set.autoRoute,
            () =>
              void (async () => {
                await editSettings($, s => ({ ...s, autoRoute: !s.autoRoute }))
                await resolveHelperPicks($)
              })(),
            differs.autoRoute,
          ),
          switchRow(
            'auto-explore',
            'Try a cheaper rung now and then',
            'With auto mode on: after 4 runs on a kind\'s learned rung, the next tries the rung below; it takes over once it does as well, and one weak run stops the tries.',
            set.autoExplore,
            () => void editSettings($, s => ({ ...s, autoExplore: !s.autoExplore })),
            differs.autoExplore,
          ),
          <Box key="auto-thresholds" flexDirection="row" flexWrap="wrap" alignItems="center" columnGap="xs" rowGap="xs">
            <Text dimColor size="footnote">Auto picks a rung with at least</Text>
            {pick('auto-min-runs', String(set.autoMinRuns), withCurrent(AUTO_RUNS, set.autoMinRuns).map(n => ({ value: String(n), label: `${n} runs` })), v =>
              void editSettings($, s => ({ ...s, autoMinRuns: Number(v) })).then(() => resolveHelperPicks($)),
            )}
            {dot('auto-min-runs', differs.autoMinRuns)}
            <Text dimColor size="footnote">and</Text>
            {pick('auto-ok-percent', String(set.autoOkPercent), withCurrent(AUTO_OK, set.autoOkPercent).map(n => ({ value: String(n), label: `${n}% ok` })), v =>
              void editSettings($, s => ({ ...s, autoOkPercent: Number(v) })).then(() => resolveHelperPicks($)),
            )}
            {dot('auto-ok-percent', differs.autoOkPercent)}
          </Box>,
          <Box key="auto-confidence" flexDirection="row" flexWrap="wrap" alignItems="center" columnGap="xs" rowGap="xs">
            <Text dimColor size="footnote">A kind moves up a rung when it is weak there with</Text>
            {pick('auto-confidence', String(set.autoConfidence), withCurrent(AUTO_CONFIDENCE, set.autoConfidence).map(n => ({ value: String(n), label: `${n}% confidence` })), v =>
              void editSettings($, s => ({ ...s, autoConfidence: Number(v) })),
            )}
            {dot('auto-confidence', differs.autoConfidence)}
          </Box>,
          ladderRow(),
          ...Object.entries(set.kinds).map(([kind, r]) => (
            <Box key={`kind-default:${kind}`} flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" columnGap="sm">
              <Box flexDirection="row" columnGap="xs" flexShrink={1}>
                <Text mono size="footnote" wrap="truncate">{kind}</Text>
                <Text size="footnote">{`→ ${rungLabel(r)}`}</Text>
                {dot(`kind:${kind}`, true)}
              </Box>
              <Button
                key={`kind-reset:${kind}`}
                plain
                dimColor
                onPress={() =>
                  void editSettings($, s => {
                    const kinds = { ...s.kinds }
                    delete kinds[kind]
                    return { ...s, kinds }
                  })
                }
              >
                reset
              </Button>
            </Box>
          )),
          kindsTuned === 0 ? (
            <Text key="kinds-none" dimColor size="footnote" wrap="wrap">No kind has a default of its own yet: applying the history's advice (under the cost) sets one.</Text>
          ) : null,
          // Layer 2 inside the group: one handle that says what is behind it; the lines wrap on every surface.
          <Box key="map-row" flexDirection="row" flexWrap="wrap" alignItems="center" columnGap="sm" rowGap="xs">
            <Button key="model-map-toggle" plain onPress={() => void update($, showModelMap, v => !v)}>
              {mapOpen ? 'Strengths and model map ▾' : 'Strengths and model map ▸'}
            </Button>
            <Text key="map-summary" dimColor size="footnote">
              {`${mapKinds.length} kind${mapKinds.length === 1 ? '' : 's'} · ${notesCount} model${notesCount === 1 ? '' : 's'}${tagsEditedCount ? ` · ${tagsEditedCount} edited` : ''}`}
            </Text>
          </Box>,
          ...(mapOpen
            ? [
                <Text key="map-help" dimColor size="footnote" wrap="wrap">
                  Strengths pick the models suggested for a kind (Try, under the cost); never applied by themselves. Under each kind: what runs it now.
                </Text>,
                mapKinds.length === 0 ? <Text key="map-none" dimColor size="footnote" wrap="wrap">No kinds yet: they appear once steps carry a kind.</Text> : null,
                ...mapKinds.map(kind => {
                  const tags = tagsOfKind(kind, set)
                  const edited = kindTagsEdited(kind, set)
                  const tier = tierOfKind(past, kind, planTiers)
                  const now = tier ? runsNow(kind, tier, { set, learned, learnedHelpers: learnedHelp, cfg: hcfg, helpersOn }) : []

                  return (
                    <Box key={`map-kind:${kind}`} flexDirection="column">
                      <Box flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" columnGap="sm">
                        <Box flexDirection="row" columnGap="xs" flexShrink={1} flexWrap="wrap">
                          <Text mono size="footnote" wrap="truncate">{kind}</Text>
                          <Text key={`kind-tags:${kind}`} size="footnote" wrap="wrap" dimColor={tags.length === 0}>{tags.join(' · ') || 'no strengths'}</Text>
                          {dot(`kind-tags:${kind}`, edited)}
                        </Box>
                        <Box flexDirection="row" columnGap="sm">
                          <Button key={`kind-tags-edit:${kind}`} plain onPress={() => void update($, editKindTags, v => (v === kind ? '' : kind))}>
                            {tagEdit === kind ? 'done' : 'edit'}
                          </Button>
                          {edited && (
                            <Button key={`kind-tags-reset:${kind}`} plain dimColor onPress={() => void editSettings($, s => withKindTags(s, kind, defaultKindTags(kind)))}>
                              reset
                            </Button>
                          )}
                        </Box>
                      </Box>
                      {tagEdit === kind && (
                        <Box key={`kind-tags-pick:${kind}`} flexDirection="row" flexWrap="wrap" columnGap="xs" rowGap="xs">
                          {TAGS.map(t => (
                            <Button key={`tag:${kind}:${t}`} variant={tags.includes(t) ? 'primary' : 'secondary'} onPress={() => void editSettings($, s => withKindTags(s, kind, toggleTag(tagsOfKind(kind, s), t)))}>
                              {t}
                            </Button>
                          ))}
                        </Box>
                      )}
                      <Text key={`map-run:${kind}`} dimColor size="footnote" wrap="wrap">{now.length ? now.map(runsNowText).join(' · ') : 'no runs yet: it runs on its tier'}</Text>
                    </Box>
                  )
                }),
                <Text key="map-models-head" size="footnote" weight="medium">Models with notes</Text>,
                ...Object.values(allNotes)
                  .sort((a, b) => a.name.localeCompare(b.name))
                  .map(n => <Text key={`map-note:${n.id}`} dimColor size="footnote" wrap="wrap">{noteMapLine(n)}</Text>),
              ]
            : []),
        ])}

        {settingsGroup(
          'prices',
          'Models and prices',
          `${models.length} models${noPrice ? ` · ${noPrice} without price` : ''} · ${notesCount} note${notesCount === 1 ? '' : 's'}`,
          { fail: noPrice > 0, custom: groupDiffers.prices },
          () => [
            <Text key="prices-help" dimColor size="footnote" wrap="wrap">
              Dollars per million tokens. A model with no price shows its cost as "?" and is left out of savings.
            </Text>,
            ...models.map(x => {
              const p = priceOf(x, set)
              const extra = !MODELS.includes(x)

              return (
                <Box key={`model-row:${x}`} flexDirection="column">
                  <Box flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" columnGap="sm">
                    <Box flexDirection="row" columnGap="xs" flexShrink={1}>
                      <Text mono size="footnote" wrap="truncate">{x}</Text>
                      <Text dimColor={!!p} color={p ? undefined : 'warning'} size="footnote">
                        {p ? `$${p.input} in · $${p.output} out` : 'no price'}
                      </Text>
                      {dot(`model:${x}`, extra || priceDiffers(x))}
                    </Box>
                    {extra && (
                      <Button
                        key={`model-remove:${x}`}
                        plain
                        dimColor
                        onPress={() =>
                          void editSettings($, s => {
                            const prices = { ...s.prices }
                            delete prices[x]
                            return { ...s, models: s.models.filter(y => y !== x), prices }
                          })
                        }
                      >
                        remove
                      </Button>
                    )}
                  </Box>
                  {Input && (
                    <Input
                      key={`price:${x}`}
                      placeholder={`Price for ${x}: input output, e.g. 2 10 (empty: ${PRICES[x] ? 'the default' : 'none'})`}
                      submitLabel="Set"
                      onSubmit={v => {
                        const text = v.trim()
                        const price = parsePrice(text)
                        if (text && !price) return refuse(`price:${x}`, 'Not taken: two numbers, dollars per million input and output tokens, e.g. 2 10.')
                        accept()
                        {
                          void editSettings($, s => {
                            const prices = { ...s.prices }
                            if (price) prices[x] = price
                            else delete prices[x]
                            return { ...s, prices }
                          })
                        }
                      }}
                    />
                  )}
                  {noteFor(`price:${x}`)}
                </Box>
              )
            }),
            Input ? (
              <Input
                key="add-model"
                placeholder="Add a model by name, e.g. nova"
                submitLabel="Add"
                onSubmit={v => {
                  const typed = v.trim().toLowerCase()
                  const name = modelOf(typed)
                  if (!typed) return
                  // A name holding a known family ("opus-fast") would count as that family, so it cannot be a model of its own.
                  if (!name) return refuse('add-model', 'Not taken: letters, digits and . _ : / - only.')
                  if (name !== typed) return refuse('add-model', `Not taken: "${typed}" counts as ${name}, which is known already.`)
                  accept()
                  void editSettings($, s => (knownModels(s).includes(name) ? s : { ...s, models: [...s.models, name] }))
                }}
              />
            ) : null,
            noteFor('add-model'),
            <Box key="model-notes-row" flexDirection="row" flexWrap="wrap" alignItems="center" columnGap="sm" rowGap="xs">
              <Text size="footnote">{`Model notes (${notesCount}) · checked ${reportChecked(hs.report) ?? modelsChecked(hs.models) ?? 'never'}`}</Text>
              {hs.status === 'ready' && (
                <Button key="model-notes-check" plain onPress={() => void checkModels($)}>
                  {hs.busy ? 'Checking…' : 'Check now'}
                </Button>
              )}
              <Button key="model-notes-toggle" plain onPress={() => void update($, showAllNotes, v => !v)}>
                {allNotesOpen ? 'List ▾' : 'List ▸'}
              </Button>
            </Box>,
            ...(allNotesOpen
              ? Object.values(allNotes)
                  .sort((a, b) => a.name.localeCompare(b.name))
                  .map(n => <Text key={`model-note:${n.id}`} size="footnote" wrap="wrap">{`${n.name} · ${n.tags.join(', ') || 'no tags'} · ${n.summary} · ${n.by} ${n.checked}`}</Text>)
              : []),
          ],
        )}

        {settingsGroup('skills', 'Skills', mapped.length ? `${mapped.length} mapped` : 'none mapped', { custom: groupDiffers.skills }, () => [
          <Text key="skills-help" dimColor size="footnote" wrap="wrap">
            A skill set to a level runs as a Claude agent on that level's model instead of in this chat.
          </Text>,
          mapped.length + unmapped.length === 0 ? (
            <Text key="skills-none" dimColor size="footnote" wrap="wrap">None yet. Skills you use in a chat appear here, or add one by name.</Text>
          ) : null,
          ...[...mapped.map(([n]) => n), ...unmapped].map(name => (
            <Box key={`skill:${name}`} flexDirection="row" flexWrap="wrap" justifyContent="space-between" alignItems="center" columnGap="sm" rowGap="xs">
              <Box flexShrink={1} flexDirection="row" columnGap="xs">
                <Text mono size="footnote" wrap="truncate">{name}</Text>
                {dot(`skill:${name}`, name in set.skills)}
              </Box>
              {pick(
                `skill-tier:${name}`,
                set.skills[name] ?? 'off',
                [{ value: 'off', label: 'in this chat' }, ...TIER_ORDER.map(t => ({ value: t, label: t }))],
                v =>
                  void editSettings($, s => {
                    const skills = { ...s.skills }
                    if (isTier(v)) skills[name] = v
                    else delete skills[name]
                    return { ...s, skills }
                  }),
              )}
            </Box>
          )),
          Input ? (
            <Input
              key="add-skill"
              placeholder="Skill name, e.g. scientific-figures"
              submitLabel="Add"
              onSubmit={v => {
                const name = v.trim()
                if (name) void editSettings($, s => ({ ...s, skills: { ...s.skills, [name]: s.skills[name] ?? 'standard' } }))
              }}
            />
          ) : null,
        ])}

        {jobsGroupShown &&
          settingsGroup(
            'jobs',
            'Cluster jobs',
            `${jobSource === 'off' ? 'checks off' : `${jobSource === 'project' ? 'this project' : 'all projects'} · ${everyText(jobCheckCfg.intervalSec)}`}${jobsWaiting.length ? ' · a command waits for your OK' : ''}${jobsLeadText ? ' · set by the lead' : ''}`,
            { custom: groupDiffers.jobs },
            () => {
              const own = scope === 'project' ? set.jobCheckByProject?.[projectInfo.key] : set.jobCheck
              const shownCmd = own?.command ?? ''
              const every = own?.intervalSec ?? jobCheckCfg.intervalSec
              const timeout = own?.timeoutMs ?? jobCheckCfg.timeoutMs
              const everyOpts = [0, 300, 600, 1800, 3600]
              const timeoutOpts = [5000, 15_000, 30_000, 60_000]
              const edit = (patch: Parameters<typeof withJobCheck>[3]) =>
                void (async () => {
                  await update($, jobsLead, () => '')
                  await editSettings($, x => withJobCheck(x, scope, projectInfo.key, patch))
                  await watchJobs($)
                })()
              const projectName = projectInfo.key.replace(/-[0-9a-f]{8}$/, '') || 'this project'

              return [
                <Text key="jobs-help" dimColor size="footnote" wrap="wrap">
                  Checks the jobs named in plan steps' links with one command for all of them: on demand (↻ Jobs), or every few minutes while jobs run.
                </Text>,
                jobsLeadText ? (
                  <Text key="jobs-lead" color="warning" size="footnote" wrap="wrap">
                    {jobsLeadText}
                  </Text>
                ) : null,
                // 0.45: what the lead set waits here, shown in full, until the person allows or discards it; it never runs before.
                ...jobsWaiting.map(w => (
                  <Box key={`jobs-wait:${w.sk}`} flexDirection="column">
                    <Text key={`jobs-wait-head:${w.sk}`} color="warning" size="footnote" wrap="wrap">
                      {`Waits for your OK (${w.scope === 'project' ? 'this project' : 'all projects'}): the lead set this command; it has not run.`}
                    </Text>
                    <Text key={`jobs-wait-cmd:${w.sk}`} mono size="footnote" wrap="wrap">{w.command}</Text>
                    <Box flexDirection="row" columnGap="sm">
                      <Button key={`jobs-allow:${w.sk}`} onPress={() => void approvePendingJob($, w.sk)}>
                        Allow
                      </Button>
                      <Button key={`jobs-discard:${w.sk}`} plain onPress={() => void discardPendingJob($, w.sk)}>
                        Discard
                      </Button>
                    </Box>
                  </Box>
                )),
                settingRow(
                  'jobs-scope',
                  'Applies to',
                  scope === 'project' ? `Only ${projectName} (all its worktrees); empty fields use the default for all projects.` : 'Every project without its own setting.',
                  pick('jobs-scope', scope, [
                    { value: 'project', label: `This project (${projectName})` },
                    { value: 'all', label: 'All projects' },
                  ], v => void update($, jobScope, () => v)),
                ),
                settingRow(
                  'jobs-command',
                  'Command',
                  '{ids} becomes the job ids, comma-separated (at the end without it). Empty turns checks off.',
                  null,
                  !!shownCmd,
                  Input ? (
                    <Input
                      key="jobs-command"
                      value={shownCmd}
                      placeholder={`ssh cluster "squeue -h -j {ids} -o '%i %T %M %R'"`}
                      submitLabel="Save"
                      onSubmit={v => edit({ command: v })}
                    />
                  ) : (
                    <Text key="jobs-command-text" mono size="footnote" wrap="wrap">{shownCmd || 'none'}</Text>
                  ),
                ),
                <Text key="jobs-now" dimColor size="footnote" wrap="wrap">
                  {jobSource === 'off'
                    ? 'Now: off for this project.'
                    : `Now: ${jobCheckCfg.command} (${jobSource === 'project' ? 'this project' : 'all projects'})`}
                </Text>,
                jobSource !== 'off' && set.jobApprovedBy?.[jobScopeKey(jobSource, projectInfo.key)] ? (
                  <Text key="jobs-approved-by" dimColor size="footnote" wrap="wrap">
                    {`The command was ${approvalText(set.jobApprovedBy[jobScopeKey(jobSource, projectInfo.key)])}.`}
                  </Text>
                ) : null,
                settingRow(
                  'jobs-every',
                  'Check every',
                  'Only while the plan has jobs that have not ended; off means only ↻ Jobs.',
                  pick(
                    'jobs-every',
                    String(every),
                    [...new Set([...everyOpts, every])].sort((a, b) => a - b).map(n => ({ value: String(n), label: n === 0 ? 'off' : everyText(n).replace(/^every /, '') })),
                    v => edit({ intervalSec: Number(v) }),
                  ),
                ),
                settingRow(
                  'jobs-timeout',
                  'Give up after',
                  'A check that takes longer counts as failed.',
                  pick(
                    'jobs-timeout',
                    String(timeout),
                    [...new Set([...timeoutOpts, timeout])].sort((a, b) => a - b).map(n => ({ value: String(n), label: `${Math.round(n / 1000)} s` })),
                    v => edit({ timeoutMs: Number(v) }),
                  ),
                ),
                switchRow(
                  'jobs-wake',
                  'Wake the chat when jobs end',
                  'When every job of a step has ended, a turn starts that tells the chat (as a note at its next turn while it is busy).',
                  set.jobWake !== false,
                  () => void (async () => {
                    await update($, jobsLead, () => '')
                    await editSettings($, x => ({ ...x, jobWake: x.jobWake === false }))
                  })(),
                  set.jobWake === false,
                ),
                <Box key="jobs-test-row" flexDirection="row" flexWrap="wrap" columnGap="sm" alignItems="center">
                  {jobIds.length > 0 ? (
                    <Button key="jobs-test" onPress={() => (jobTestState.running ? undefined : testJobCheck($))}>
                      {`Test on the plan's ${jobIds.length} job${jobIds.length === 1 ? '' : 's'}`}
                    </Button>
                  ) : null}
                  {Input ? <Input key="jobs-test-ids" placeholder="Job ids to test, e.g. 482910 482911" submitLabel="Test" onSubmit={v => testJobCheck($, v)} /> : null}
                </Box>,
                jobTestState.text ? (
                  <Text key="jobs-test-result" color={jobTestState.running ? undefined : jobTestState.ok ? 'success' : 'error'} size="footnote" wrap="wrap">
                    {jobTestState.text}
                  </Text>
                ) : null,
                jobTestState.ran ? <Text key="jobs-test-ran" dimColor size="footnote" wrap="wrap">{`Ran: ${jobTestState.ran}`}</Text> : null,
                jobTestState.raw ? <Text key="jobs-test-raw" dimColor size="footnote" wrap="wrap">{`First line: ${jobTestState.raw}`}</Text> : null,
              ]
            },
          )}

        {settingsGroup('diagnostics', 'Diagnostics', `log ${set.log ? 'on' : 'off'} · Herdr view ${set.herdrView ? 'on' : 'off'}`, { custom: groupDiffers.diagnostics }, () => [
          switchRow('log', 'Keep a log', 'One file a day in ~/.config/model-router/log/, kept 14 days; no prompts or contents.', set.log, () => void editSettings($, s => ({ ...s, log: !s.log })), differs.log),
          switchRow(
            'share-settings',
            'Same settings in all Claude accounts',
            'Shared through ~/.config/model-router/settings.json with the other Claude accounts on this computer; helper orders, per-kind helpers and helpers.py\'s path stay this account\'s own. Off: this account keeps its own file.',
            shareOn,
            () => void setSharing($, !shareOn),
            !shareOn,
          ),
          reportRow('settings-report'),
          switchRow(
            'update-check',
            'Check for updates',
            'Once a day, a quiet look at GitHub for a newer version. Never installs anything; CLAUDE_PLUGINS_NO_UPDATE_CHECK=1 turns it off too.',
            set.updateCheck,
            () => void editSettings($, s => ({ ...s, updateCheck: !s.updateCheck })),
            differs.updateCheck,
          ),
          switchRow(
            'herdr-view',
            'Show in Herdr',
            'The plan in a Herdr sidebar (read-only), for plans too long for this pane.',
            set.herdrView,
            () => void editSettings($, s => ({ ...s, herdrView: !s.herdrView })),
            differs.herdrView,
          ),
        ])}

        {settingsGroup(
          'advanced',
          'Advanced',
          `experiment ${set.hereEffort.enabled ? 'on' : 'off'} · scope notes ${scopeOn.length ? `on for ${scopeOn.join(', ')}` : 'off'}`,
          { custom: groupDiffers.advanced },
          () => [
            switchRow(
              'here-effort',
              'Experiment: effort of steps done in this chat',
              "While a step runs in this chat, use its level's effort. Each switch rewrites the cache, so only under the limit below.",
              set.hereEffort.enabled,
              () => void editHereEffort($, { enabled: !set.hereEffort.enabled }),
              differs.hereEffort,
            ),
            set.hereEffort.enabled ? (
              <Box key="here-effort-limit-row" flexDirection="row" flexWrap="wrap" alignItems="center" columnGap="sm">
                <Text dimColor size="footnote">Switch only while the chat is under</Text>
                {dot('here-effort-limit', differs.hereLimit)}
                {pick(
                  'here-effort-limit',
                  String(set.hereEffort.maxContext),
                  EFFORT_LIMITS.map(n => ({ value: String(n), label: `${kTok(n)} tokens` })),
                  v => void editHereEffort($, { maxContext: Number(v) }),
                )}
              </Box>
            ) : null,
            switches.length > 0 ? (
              <Text key="effort-switches" dimColor size="footnote" wrap="wrap">
                {`${switches.length} switch${switches.length === 1 ? '' : 'es'} so far: ${kTok(switches.reduce((n, x) => n + x.cacheWrite, 0))} tokens written to the cache, ${kTok(switches.reduce((n, x) => n + x.cacheRead, 0))} read on the request after each switch. Mostly written means the switch cost a cache rewrite.`}
              </Text>
            ) : null,
            <Box key="scope-notes" flexDirection="column" rowGap="xs">
              <Text weight="medium">Scope notes</Text>
              <Text dimColor size="footnote" wrap="wrap">
                One line added to a level's briefs, asking the Claude agent to stay on its task and not start sessions or load extra tools.
              </Text>
              <Box flexDirection="row" flexWrap="wrap" columnGap="sm" rowGap="xs" alignItems="center">
                {TIER_ORDER.map(t => (
                  <Box key={`scope:${t}`} flexDirection="row" columnGap="xs" alignItems="center">
                    <Button
                      key={`set-scope:${t}`}
                      plain
                      dimColor={!set.tiers[t].scopeNote}
                      onPress={() => void editSettings($, s => ({ ...s, tiers: { ...s.tiers, [t]: { ...s.tiers[t], scopeNote: !s.tiers[t].scopeNote } } }))}
                    >
                      {`${set.tiers[t].scopeNote ? '✓' : '○'} ${t}`}
                    </Button>
                    {dot(`scope:${t}`, tierDiffers(t).scope)}
                  </Box>
                ))}
              </Box>
            </Box>,
            <Box key="resets" flexDirection="column" rowGap="xs">
              {resetRows}
              {resetText ? <Text key="reset-note" color="success" size="footnote">{resetText}</Text> : null}
            </Box>,
          ],
        )}
      </Box>
    </Box>
  )

  // Glance: on a short terminal, inline and not focused, the frame fits a few lines (the plan's progress and
  // the step at work), so the inline pane does not take the rows the band above the prompt needs. Focusing it
  // (ctrl+x tab) or its Show all button (a tap on a phone, where ctrl+x is awkward) draws the full pane, scrollable
  // as always; Show less returns to the glance.
  const toggleGlance = () =>
    void (async () => {
      await update($, glanceOpen, v => !v)
      await update($, glancePage, () => 0)
    })()
  const showLess = (key: string) =>
    shortInline && allShown ? (
      <Button key={key} plain onPress={toggleGlance}>
        <Text dimColor>Show less ▴</Text>
      </Button>
    ) : null
  if (shortInline && !site.isFocused && !isSettingsOpen && !allShown) {
    const atWork = work.filter(s => s.status === 'running')
    const gatedStep = work.find(isGated)
    const badJob = Object.values(jobsState.jobs).find(j => j.bad)
    const routeDown = jobIds.length > 0 && jobsState.routeDown ? `✗ jobs: ${routeDownText(jobsState, nowT)}` : ''
    const alert = gatedStep ? `◇ ${gatedStep.id} gate: ${gatePrompt(gatedStep.gate)}` : badJob ? `✗ job ${badJob.id} ${badJob.badge}` : routeDown
    const shown = (atWork.length > 0 ? atWork : work.filter(s => s.status === 'planned').slice(0, 1)).slice(0, alert ? 1 : 2)
    const head =
      list.length === 0
        ? 'Router on · no plan yet'
        : activePlanName
          ? `Plan: ${activePlanName} · ${done}/${work.length}`
          : `Plan · ${done} of ${work.length} done`
    return (
      <Box flexDirection="column">
        <Box key="glance-head" flexDirection="row" columnGap="sm">
          <Text key="glance-plan" weight={list.length > 0 ? 'semibold' : undefined} wrap="truncate">
            {head}
            {status === 'pending' ? <Text color="warning">{' · awaiting approval'}</Text> : null}
          </Text>
        </Box>
        {!health.ok && <Text key="glance-health" color="warning" size="footnote" wrap="truncate">{health.text}</Text>}
        {alert ? <Text key="glance-alert" color={badJob && !gatedStep ? 'error' : 'warning'} size="footnote" wrap="truncate">{alert}</Text> : null}
        {shown.map(s => (
          <Box key={`glance:${s.id}`} flexDirection="row" columnGap="sm">
            <Text color={STATUS_COLOR[s.status]}>{STATUS_GLYPH[s.status]}</Text>
            <Box flexShrink={0}><Text color={TIER_COLOR[s.tier]} mono size="footnote">{s.id}</Text></Box>
            <Box flexShrink={1}><Text wrap="truncate">{s.title}</Text></Box>
          </Box>
        ))}
        <Box key="glance-foot" flexDirection="row" columnGap="sm">
          <Button key="glance-open" plain onPress={toggleGlance}>
            <Text>Show all ▾</Text>
          </Button>
          <Text dimColor size="caption" wrap="truncate">or ctrl+x tab</Text>
        </Box>
      </Box>
    )
  }

  const body = (
    <Box flexDirection="column" rowGap={tty ? 'sm' : 'md'} padding={tty ? undefined : 'sm'} flexShrink={0}>
      {paged ? (
        <Box key="page-nav" flexDirection="row" columnGap="sm" alignItems="center">
          {showLess('glance-close')}
          <Button key="page-up" plain dimColor={page === 0} onPress={() => void update($, glancePage, v => Math.max(0, Math.min(v, pageCount - 1) - 1))}>
            ▲ Up
          </Button>
          <Button key="page-down" plain dimColor={page >= pageCount - 1} onPress={() => void update($, glancePage, v => Math.min(pageCount - 1, v + 1))}>
            ▼ Down
          </Button>
          <Text key="page-at" dimColor size="caption">{`${page + 1}/${pageCount}`}</Text>
        </Box>
      ) : (
        showLess('glance-close')
      )}
      {page === 0 && healthRow}
      {page === 0 && modelsCard}
      {page === 0 && tty && !paged && (
        <Text dimColor size="caption" wrap="wrap">
          {site.isFocused
            ? '↑↓ scroll · Tab buttons · Esc back to the prompt'
            : `${(site.scroll?.offset ?? 0) > 0 ? '↑ scrolled · ' : ''}ctrl+x tab, then ↑↓ to scroll${status === 'pending' ? ' (after answering the plan question)' : ''}`}
        </Text>
      )}
      {isSettingsOpen ? settingsPanel : planSection}
      {isSettingsOpen || !costShown ? null : costSection}
      {isSettingsOpen ? null : footer}
      {showLess('glance-close-end')}
    </Box>
  )

  // Paged: a frame of fixed height clips the page's tail; the page keeps its own height (flexShrink 0) so its rows
  // are cut, not squeezed over each other. A step's details (▸) are asked for and have no other way to scroll: while
  // one is open the frame is left off and the pane takes up to the third, the band waiting until it is closed.
  return paged && !list.some(isOpen) ? (
    <Box key="page-frame" flexDirection="column" height={pagedBodyRows(e.viewport?.rows ?? GLANCE_BELOW_ROWS)} overflow="hidden">
      {body}
    </Box>
  ) : (
    body
  )
}

// --- Welcome, guide and update check ------------------------------------------------------

const MOD = 'model-router'

/** The first-use welcome is over (Got it, or a plan was posted): remembered in the store, per account. */
async function markWelcomed($: EngineInterface) {
  if (await read($, welcomeSeen)) return
  await update($, welcomeSeen, () => true)
  if (await ready($)) await $.store.set(STORE.welcome, true)
}

const LADDER_USAGE = 'Usage: /router ladder, /router ladder floor|ceiling <rung|none>, /router ladder off|on <rung>, /router ladder add|remove <rung> (a rung is model/effort, e.g. opus/medium).'

const HELP = [
  'Model router plans multi-step tasks and runs each step on the cheapest model that does it well.',
  'To start:',
  '  1. Ask for something with several steps ("In three steps: find the five largest files here, summarize each, and pick the one most worth cleaning up").',
  '  2. Approve the plan in the question that appears.',
  '  3. Watch the steps, models and cost in the pane.',
  '  /router                 open the pane',
  '  /router report          write a diagnostics report to send',
  '  /router update          check for a newer version and update it from here',
  '  /router plans           saved plans; plans drop: drop the plan from this chat (a hand-off carries it over)',
  '  /router ladder          the lowest and highest rung automatic moves may use, rungs switched off, and rungs you add',
].join('\n')

/** The installed version, read from this plugin's own plugin.json (undefined when it cannot be read). */
async function installedVersion($: EngineInterface): Promise<string | undefined> {
  try {
    const v = (JSON.parse(String(await $.fs.read(`${$.plugin.root}/.claude-plugin/plugin.json`))) as { version?: unknown }).version

    return typeof v === 'string' ? v : undefined
  } catch {
    return undefined
  }
}

/** The version to show a person: the manifest's (VERSION is only what this code was last bumped to). */
const shownVersion = async ($: EngineInterface) => (await read($, updates)).installed ?? VERSION

/** A checkout or --plugin-dir never checks and never offers an update; CLAUDE_PLUGINS_UPDATE_CHECK_FORCE=1 lets the tests act as a cache install. */
async function isDev($: EngineInterface) {
  return isDevInstall($.plugin.root) && (await $.env.get('CLAUDE_PLUGINS_UPDATE_CHECK_FORCE')) !== '1'
}

const loadUpdate = async ($: EngineInterface): Promise<UpdateState> => {
  const s = await $.store.get(STORE.update)

  return s && typeof s === 'object' ? (s as UpdateState) : {}
}

async function saveUpdate($: EngineInterface, state: UpdateState) {
  await $.store.set(STORE.update, state)
  await update($, updates, u => ({ ...u, state }))
}

/** What this chat knows of its install and of the last check, read at the start. */
async function startUpdates($: EngineInterface) {
  const installed = await installedVersion($)
  const dev = await isDev($)
  const envOff = (await $.env.get('CLAUDE_PLUGINS_NO_UPDATE_CHECK')) === '1'
  await update($, updates, () => ({ installed, dev, envOff, state: {} }))
  await update($, updateNote, () => '')
  const state = await loadUpdate($).catch(() => ({}))
  await update($, updates, u => ({ ...u, state }))
}

/** The version to announce in the pane: newer than the installed one, not dismissed; nothing for a checkout or an opt-out. */
const noticeOf = (u: { installed?: string; dev: boolean; envOff?: boolean; state: UpdateState }, set: Settings) =>
  !u.dev && !u.envOff && set.updateCheck && u.state.latest && isNewer(u.state.latest, u.installed) && u.state.dismissed !== u.state.latest ? u.state.latest : undefined

/** The version in the published manifest; undefined on any failure or after 5 s (never throws). */
async function fetchLatest($: EngineInterface): Promise<string | undefined> {
  try {
    const res = await Promise.race([$.http.fetch(manifestUrl(MOD)), $.clock.sleep(CHECK_TIMEOUT_MS).then(() => undefined)])

    return res && res.ok ? versionOfManifest(res.text) : undefined
  } catch {
    return undefined
  }
}

/**
 * Asks GitHub for the latest version and stores the answer. Unless `force`, only when the check is on, due and this is a
 * cache install. The stamp is written before the request (as a failure), so chats starting together make one request,
 * and stays that way when the request fails: that is the back-off.
 */
async function runCheck($: EngineInterface, force: boolean) {
  const u = await read($, updates)
  const state = await loadUpdate($).catch(() => ({}) as UpdateState)
  if (u.dev) return { state, ran: false }
  const off = u.envOff || (await read($, settings)).updateCheck === false
  if (!force && (!u.installed || off || !dueForCheck(await $.clock.now(), state))) return { state, ran: false }
  await saveUpdate($, afterCheck(state, await $.clock.now(), undefined))
  const latest = await fetchLatest($)
  const next = afterCheck(await loadUpdate($), await $.clock.now(), latest) // others' changes since (a dismissal) are kept
  await saveUpdate($, next)

  return { state: next, ran: true }
}

/** After session.start, never awaited, never loud: a failure leaves no trace beyond the back-off stamp. */
async function backgroundCheck($: EngineInterface) {
  try {
    await ready($)
    await runCheck($, false)
  } catch {
    // silent by design
  }
}

/** The update request goes into the prompt box; false when the box would not take it (a dialog holds the keys). */
async function fillUpdateRequest($: EngineInterface) {
  const filled = await $.prompt.fill({ text: updateRequest(MOD), mode: 'replace' }).catch(() => undefined)

  return filled?.isFilled === true
}

async function dismissUpdate($: EngineInterface) {
  const state = await loadUpdate($).catch(() => ({}) as UpdateState)
  if (!state.latest) return
  await saveUpdate($, { ...state, dismissed: state.latest })
}

async function updateCommand($: EngineInterface, sub: string): Promise<string> {
  if (sub !== '' && sub !== 'dismiss') return 'Usage: /router update (check now, and fill the prompt with an update request) or /router update dismiss (stop announcing the latest version).'
  const u = await read($, updates)
  if (u.dev) return `${MOD} runs from a folder here (a checkout or --plugin-dir), not from the plugin cache, so it does not update itself: update the folder with git. How updating works: ${UPDATING_URL}`
  if (sub === 'dismiss') {
    const state = await loadUpdate($).catch(() => ({}) as UpdateState)
    if (!state.latest || !isNewer(state.latest, u.installed)) return 'No newer version is known, so there is nothing to dismiss.'
    await dismissUpdate($)

    return `Dismissed ${state.latest}: it is not announced again; a later version is. /router update still offers it.`
  }
  await ready($)
  const { state } = await runCheck($, true)
  const have = u.installed ?? 'unknown'
  if (state.lastOk === false) return `${MOD} ${have} is installed. Could not read the latest version from GitHub (offline, or blocked here); try again later. How updating works: ${UPDATING_URL}`
  if (!isNewer(state.latest, u.installed)) return `${MOD} ${have} is installed; the latest is ${state.latest}: up to date.`

  return [
    `${MOD} ${have} is installed; the latest is ${state.latest}.`,
    (await fillUpdateRequest($)) ? 'The update request is in your prompt box: press Enter and Claude does the rest.' : `Send this to Claude to update: ${updateRequest(MOD)}`,
    `What's new: ${changelogUrl(MOD)}`,
    `How updating works: ${UPDATING_URL}`,
  ].join('\n')
}

/**
 * What a chat starts with: its state, the project's plans, the helper config and the plan tool. Run at session.start and
 * again after a swap that starts or resumes another conversation in this process (/clear, /resume, a fork), which
 * raises no session.start yet gives the chat a new session's state (0.47.2: after /clear, Settings said hc and direct
 * mode were missing, read from an empty helper config). `swapped` leaves out what belongs to the process, not the chat.
 */
async function beginChat($: EngineInterface, e: { cwd?: string; sessionId?: unknown; surface?: string | null }, swapped: boolean) {
  jobTimer?.cancel()
  jobTimer = undefined
  leadBusy = false
  loading = undefined
  loggedHealth = ''
  accountTagCache = undefined
  helperChat = await isHelperChat($)
  if (!swapped) surfaceNow = e.surface ?? undefined
  await ready($)
  await logEvent($, swapped ? 'swap' : 'start', { version: VERSION, surface: surfaceNow, model: (await read($, main)).model })
  await pruneLogs($)
  await startState($, e as { cwd?: string; sessionId?: unknown })
  projectInfo.key = ''
  projectInfo.root = ''
  await resolveProject($, e.cwd)
  await discoverProjectPlans($)
  // A plan carried over a swap (session.load) replaces what the project's open plan loaded.
  if (swapped) await takeCarry($)
  // The kinds the rules list are those of the history now, so the rules stay the same all chat.
  const kinds = kindsOf(await read($, history))
  await update($, ruleKinds, () => kinds)
  await seedChatTotals($)
  if (!swapped) await $.command.register({ name: 'router', description: 'Show the model-router pane; help: first steps; report: write a diagnostics report; update [dismiss]: check for a newer version; jobs: cluster job checks; plans: saved plans, plans drop' })
  setHelperConfig(undefined)
  planToolHelpers = undefined
  modelsBackground = false
  await update($, modelFeedback, () => ({}))
  await loadModelNotes($)
  await loadHelperConfig($)
  await modelsStartup($)
  await registerPlanTool($)
  // The plan and settings are loaded: watch its jobs again while the chat is idle (the timer was cancelled above).
  await watchJobs($).catch(() => undefined)
  await refreshStatus($)
  if (swapped) return
  if ((await read($, settings)).openPane) void $.ui.open({ id: PANE, title: 'Model router' })
  await startUpdates($)
  void backgroundCheck($)

}

export const register: Register = (on, options) => {
  composeHooksOn = options?.composeHooks !== false
  composeLooked = false
  on('session.start', async ($, e, next) => {
    await beginChat($, e as never, false)

    return next(e)
  })

  // A new conversation in this process (/clear, /resume, a fork) has a new session's state but raises no session.start:
  // Claude Code's own SessionStart hook says so (source clear, resume or fork); begin the chat again once it is bound.
  on('classic.SessionStart', async ($, e, next) => {
    const r = await next(e)
    if ((e.source === 'clear' || e.source === 'resume' || e.source === 'fork') && !e.agent_id) {
      try {
        await beginChat($, { cwd: e.cwd || state.cwd || undefined, sessionId: e.session_id, surface: surfaceNow }, true)
      } catch (err) {
        await fault($, 'session-swap', err)
      }
    }

    return r
  })

  // A swap to a NEW session leaves the plan with the old session, whose atoms are not this one's. A hand-off (a plugin's
  // load without an id) or a branch continues the work, so the unfinished plan comes along and the model's later done
  // and start calls land (O19); /clear starts clean, and /resume and a rewind keep their own (carriesPlan). Where Claude
  // Code skips this hook, the plan tool answers loudly about ids the plan lacks instead.
  on('session.load', async ($, e, next) => {
    if (helperChat || !carriesPlan(e, next.origin.plugin)) return next(e)
    carryPending = undefined
    try {
      const doc = await captureCarry($)
      if (doc) carryPending = { doc, from: String(await $.session.id().catch(() => '')) }
    } catch (err) {
      await fault($, 'carry-capture', err)
    }
    let done: Awaited<ReturnType<typeof next>>
    try {
      done = await next(e)
    } catch (err) {
      carryPending = undefined
      throw err
    }
    // A swap that did not happen (a veto, a refusal) carries nothing; a bound one that SessionStart did not already serve is served here.
    if (done.id !== undefined) await takeCarry($)
    else carryPending = undefined

    return done
  })

  on('command.run', { command: 'router' }, async ($, e) => {
    const arg = (e.args ?? '').trim().toLowerCase()
    if (arg === 'help') return { text: `${HELP}\nGuide: ${guideUrl(MOD)}\nVersion ${await shownVersion($)}.` }
    if (arg === 'update' || arg.startsWith('update ')) return { text: await updateCommand($, arg.slice(6).trim()) }
    if (arg === 'report') {
      const path = await writeReport($)

      return { text: path ? `Model router report written: ${path}. Send this file.` : `Model router report not written: ${await read($, reportNote)}` }
    }
    if (arg === 'jobs') {
      await $.ui.open({ id: PANE, title: 'Model router' })
      await openJobSettings($)
      const set = await read($, settings)
      const cfg = effectiveJobCheck(set, projectInfo.key)
      const src = jobCheckSource(set, projectInfo.key)
      const now =
        src === 'off'
          ? 'Cluster job checks are off for this project.'
          : `Cluster job checks (${src === 'project' ? 'this project' : 'all projects'}): ${cfg.command} · ${everyText(cfg.intervalSec)}.`

      const waits = pendingJobs(set, projectInfo.key).map(w => `A command the lead set waits for your OK (${w.scope === 'project' ? 'this project' : 'all projects'}): ${w.command}`)

      return { text: [now, ...waits, `Change and test it in the pane: Settings → Cluster jobs (opened).`].join('\n') }
    }
    const ladderCmd = /^ladder(?:\s+(floor|ceiling|lowest|highest|off|on|add|remove)\s+(\S+))?$/.exec(arg)
    if (ladderCmd) {
      const [, what, value] = ladderCmd as unknown as [string, string | undefined, string | undefined]
      if (what && value) {
        const set = await read($, settings)
        const rung = parseRung(value)
        const onLadder = rung && ladderOf(set).some(r => rungLabel(r) === rungLabel(rung))
        const bound = what === 'floor' || what === 'lowest' ? 'floor' : what === 'ceiling' || what === 'highest' ? 'ceiling' : undefined
        if (what === 'add' || what === 'remove') {
          const label = rung ? rungLabel(rung) : value
          const priced = !!rung && ladderOf({ ...set, ladder: { add: [label] } }).some(r => rungLabel(r) === label)
          const problem = !rung
            ? `Not a rung: ${value}. Give one as model/effort, e.g. opus/medium (efforts: ${EFFORTS.join(', ')}).`
            : what === 'add'
              ? onLadder
                ? `${label} is already on the ladder.`
                : priced
                  ? undefined
                  : `Cannot add ${label}: ${rung.model} is not a known model with a price. Give it a price in Settings → Models first.`
              : addedLabels(set).includes(label)
                ? undefined
                : onLadder
                  ? `${label} is a default rung: it cannot be removed, only switched off (/router ladder off ${label}).`
                  : `${label} is not an added rung.`
          if (problem) return { text: `${problem}\n${ladderText(set)}` }
          await editSettings($, s => (what === 'add' ? addRung(s, label) : removeRung(s, label)))
        } else {
          if (!(bound && value === 'none') && !onLadder) {
            return { text: `Not a rung on the ladder: ${value}. Give one as model/effort, e.g. opus/xhigh.\n${ladderText(set)}` }
          }
          if (bound) await editSettings($, s => withLadder(s, { ...s.ladder, [bound]: value === 'none' ? undefined : rungLabel(rung!) }))
          else {
            const label = rungLabel(rung!)
            const isOff = !!set.ladder?.off?.includes(label)
            if (isOff !== (what === 'off')) await editSettings($, s => toggleRungOff(s, label))
          }
        }
      } else if (arg !== 'ladder') {
        return { text: LADDER_USAGE }
      }

      return { text: `${ladderText(await read($, settings))}\nChange it in the pane: Settings → Learning → Ladder.` }
    }
    if (arg.startsWith('ladder')) {
      return { text: LADDER_USAGE }
    }
    if (arg === 'plans drop') {
      const name = await read($, planName)
      if ((await read($, steps)).length === 0) return { text: 'This chat has no plan to drop.' }
      await clearPlan($)
      await update($, notes, n => [...n, `The person dropped the plan from this chat${name ? ` (the saved plan "${name}" stays saved and open)` : ''}: there is no plan in force now.`])

      return { text: name ? `Dropped the plan from this chat. The saved plan "${name}" stays open in the project; /router plans close ${name} closes it.` : 'Dropped the plan from this chat.' }
    }
    const plansCmd = /^plans\s+(open|close|save)(?:\s+(\S+))?$/.exec(arg)
    if (plansCmd) {
      const [, act, name] = plansCmd as unknown as [string, 'open' | 'close' | 'save', string | undefined]
      if (!name && act !== 'close') return { text: `Usage: /router plans ${act} <name>` }
      const res = await planActionFromPerson($, act, name ?? (await read($, planName)))
      await refreshOpenPlans($)

      return { text: res.text }
    }
    if (arg === 'plans') {
      const all = await listProjectPlans($)
      if (all.length === 0) return { text: 'No saved plans in this project.' }
      const lines = all.map(p => {
        const s = planSummaryOf(p)
        return `- ${s.name} [${s.status}] ${s.done}/${s.total} done (updated ${s.updatedAt.slice(0, 10)})`
      })
      return { text: `Saved plans in this project:\n${lines.join('\n')}\n/router plans open|close|save <name>, or Plans ▾ in the pane.` }
    }
    await $.ui.open({ id: PANE, title: 'Model router' })

    return { text: 'Model router pane opened.' }
  })

  on('tool.call', { tool: PLAN_TOOL }, async ($, e) => {
    const input = e as unknown as PlanInput
    // A hand edit of settings.json made during the chat is read before this call looks at the settings (0.43).
    await refreshShared($)
    const set = await read($, settings)
    let ask: string | undefined
    let modelsText: string | undefined
    let jobsText: string | undefined
    let lost: string | undefined
    // What the agent is handed here is the plan as it stands, so it knows every step now.
    const withNotes = async (body: string) => {
      await watchJobs($)
      // Never an empty answer: a call that said nothing shows the plan as it stands (or that there is none).
      const text = [body, lost, ask, modelsText, jobsText].filter(Boolean).join('\n\n') || (await shown())
      const helperChange = await helperNote($)
      const pending = [...(await read($, notes)), ...(helperChange ? [helperChange] : [])]
      await update($, notes, () => [])
      if (helperChange) await helpersTold($)
      await tellSteps($)
      return { result: pending.length ? `${text}\n\nRouter notes:\n${pending.map(n => `- ${n}`).join('\n')}` : text }
    }
    const shown = async () => {
      await resolveHelperPicks($)
      const pName = await read($, planName)
      const list = await read($, steps)
      if (list.length === 0) return NO_PLAN
      const body = planText(list, await read($, settings), (await read($, main)).model, await learnedOf($))

      return pName ? `Plan "${pName}":\n${body}` : body
    }

    if (input.status) {
      const st = await read($, helperCfg)
      const dir = await logDir($).catch(() => undefined)
      const report = {
        version: await shownVersion($),
        delivery: await read($, delivery),
        rulesSentTo: (await read($, policySent)).model ?? null,
        alwaysPlan: await read($, alwaysPlan),
        autoApprove: await read($, autoApprove),
        steps: (await read($, steps)).length,
        helperMode: helperMode(),
        helperStatus: st.status,
        ...(st.message ? { helperMessage: st.message } : {}),
        checks: (await checksNow($)).map(c => `${c.state} ${c.id}: ${c.text}`),
        log: set.log && dir ? `${dir}/${logFileName(new Date())}` : 'off',
        history: (await read($, history)).length,
        ...(await modelStatus($)),
        ...diag,
      }
      return { result: `model-router status: ${JSON.stringify(report)}` }
    }
    // Notes and proposals about models work on their own, or beside steps.
    if (input.models !== undefined) {
      modelsText = await acceptModels($, input.models)
      if (!input.steps && !input.done && !input.start && !input.update && !input.plan && !input.checkJobs && input.jobs === undefined) return { result: modelsText }
    }
    if (input.jobs !== undefined) {
      jobsText = await applyJobsRequest($, input.jobs)
      if (!input.steps && !input.done && !input.start && !input.update && !input.plan && !input.checkJobs) return withNotes('')
    }
    if (input.checkJobs) {
      const checked = await runJobCheck($, true)
      if (!input.steps && !input.done && !input.start && !input.update && !input.plan) return withNotes(checked.text)
    }
    if (input.plan && typeof input.plan === 'object') {
      const act = input.plan.action
      if (act === 'list') {
        const all = await listProjectPlans($)
        if (all.length === 0) return withNotes('No saved plans in this project.')
        const lines = all.map(p => {
          const s = planSummaryOf(p)
          return `- ${s.name} (${s.status}): ${s.done}/${s.total} done, updated ${s.updatedAt}`
        })
        return withNotes(`Saved plans:\n${lines.join('\n')}`)
      }
      if (act === 'open') {
        const res = await openNamedPlan($, input.plan.name ?? '', input.plan.discard === true)
        return withNotes(res.ok ? `${res.text}\n${await shown()}` : res.text)
      }
      if (act === 'close') {
        const res = await closeNamedPlan($, input.plan.name)
        return withNotes(res.text)
      }
      if (act === 'save') {
        const res = await saveNamedPlan($, input.plan.name)
        return withNotes(res.ok ? `${res.text}\n${await shown()}` : res.text)
      }
    }
    // Ids the plan lacks are answered, not skipped: a chat that lost its plan (a new session, /clear) would go on unseen (O19).
    const held = await read($, steps)
    const updates = (Array.isArray(input.update) ? input.update : []).filter(u => typeof u?.id === 'string' && u.id)
    const done = refs(input.done)
    const started = refs(input.start)
    const postedIds = new Set(input.steps ? flattenPlan(input.steps).steps.map(x => x.id) : [])
    lost = unknownIdsText(
      held,
      [
        ...updates.map(u => ({ id: u.id!, verb: 'update' as const })),
        ...done.map(d => ({ id: d.id, verb: 'done' as const })),
        ...started.map(d => ({ id: d.id, verb: 'start' as const })),
      ],
      postedIds,
    )
    const knownRef = <T extends { id: string }>(x: T) => held.some(h => h.id === x.id)
    const knownUpdates = updates.filter(u => held.some(h => h.id === u.id))
    if (knownUpdates.length) await applyUpdates($, knownUpdates)
    const doneKnown = done.filter(knownRef)
    if (doneKnown.length) await markDone($, doneKnown)
    const startedKnown = started.filter(knownRef)
    if (startedKnown.length) await markStarted($, startedKnown)
    if (knownUpdates.length || doneKnown.length || startedKnown.length) await saveActivePlan($)
    ask = await verdictsMissing($, doneKnown.map(d => d.id))
    await refreshStatus($)
    if (!input.steps) return withNotes(await shown())

    const old = await read($, steps)
    const flat = flattenPlan(input.steps)
    // A plan posted anew: edits not yet sent were made to the old one.
    await update($, draft, () => ({}))
    // Which plan these steps revise, if any (0.45). A call that names the plan in force revises it; one that names another
    // OPEN saved plan revises that plan (its saved steps keep their state); otherwise `isPlanRevision` decides between a
    // revision of the plan in force and a new plan: shared ids alone are not enough once the plan has a name or progress
    // (ids AND titles must largely match). A new plan inherits no status and never writes into the old plan's file; a
    // closed saved plan of the name given is written over, never merged in (`fresh`).
    const activeName = await read($, planName)
    const namedSlug = input.name !== undefined ? normPlanName(input.name) : undefined
    const other = namedSlug && namedSlug !== activeName ? await readPlanDoc($, namedSlug) : undefined
    const intoOther = other?.status === 'open'
    const fresh = other?.status === 'closed'
    const base: Step[] = intoOther ? settleGroups(other!.steps) : old
    const revision = intoOther || (namedSlug && namedSlug === activeName ? old.length > 0 : isPlanRevision(old, flat.steps, !!activeName))
    // A new plan (or a switch to another saved plan) starts its own cost count and its own steps.
    const isNewPlan = !revision || intoOther
    if (isNewPlan) {
      const mainCost = (await read($, main)).cost
      await update($, planBase, () => ({ mainCost, at: new Date().toISOString() }))
      // Ids repeat across plans: steps opened one by one in the last plan close again.
      await update($, paneView, v => ({ ...v, toggled: {} }))
    }
    if (intoOther) observeStamp(newestStamp(other!.steps, other!.removed, other!.statusAt))
    let depWarnings: string[] = []
    const keptGates: string[] = []
    await update($, steps, list => {
      keptGates.length = 0
      const built = flat.steps.map(s => {
        const was = revision ? base.find(o => o.id === s.id) : undefined
        // With Helpers off, a helper step is a normal subagent step.
        const where: Where = s.where === 'helper' && !helpersLive(set) ? 'agent' : s.where
        // A gate the person put on is not removed by a plan posted without it (0.45): only an update with their words removes it.
        const keep = !s.gate && !!was?.gate && was.gateBy === 'person'
        if (keep) keptGates.push(s.id)
        const gate = keep ? was!.gate : s.gate
        const sameGate = !!gate && was?.gate === gate
        const shape = {
          parent: s.parent,
          group: s.group || undefined,
          count: s.count,
          kind: s.kind,
          dependsOn: s.dependsOn,
          gate,
          gateApproved: sameGate ? was!.gateApproved : undefined,
          gateApprovedBy: sameGate ? was!.gateApprovedBy : undefined,
          // A gate the person put on stays theirs when the lead posts the plan again.
          gateBy: gate ? (was?.gate && was.gateBy === 'person' ? ('person' as const) : ('lead' as const)) : undefined,
          links: s.links ?? was?.links,
        }

        return { ...(was ? { ...was, title: s.title, tier: s.tier, where } : newStep(s.id, s.title, s.tier, where)), ...shape }
      })
      const checked = validateDeps(built)
      depWarnings = checked.warnings

      // Stamped against the steps they revise, so a step posted again unchanged keeps its stamp.
      return stampChanged(revision ? base : list, settleGroups(checked.steps), stampNow)
    })
    if (depWarnings.length) await update($, notes, n => [...n, ...depWarnings])
    if (keptGates.length) {
      await update($, notes, n => [
        ...n,
        `Kept the gate${keptGates.length > 1 ? 's' : ''} the person put on ${keptGates.map(id => `[${id}]`).join(', ')}: a plan posted without a gate does not remove theirs. Remove one only when they ask: update {id, gate: false, approvedBy: "<their words>"}.`,
      ])
    }
    // Steps the revision dropped get tombstones, so a copy of them in another chat or in the file does not bring them back.
    const posted = new Set(flat.steps.map(s => s.id))
    const now = revision ? Object.fromEntries(base.filter(s => !posted.has(s.id)).map(s => [s.id, stampNow()] as const)) : {}
    if (namedSlug && namedSlug !== activeName) {
      await update($, planRevision, () => (intoOther ? other!.revision : 0))
      await update($, planStatusAt, () => (intoOther ? (other!.statusAt ?? 0) : 0))
      await update($, planRemoved, () => ({ ...(intoOther ? (other!.removed ?? {}) : {}), ...now }))
      await update($, planName, () => namedSlug)
    } else if (!revision && !namedSlug) {
      await update($, planName, () => '')
      await update($, planRevision, () => 0)
      await update($, planRemoved, () => ({}))
      await update($, planStatusAt, () => 0)
    } else {
      await update($, planRemoved, r => ({ ...r, ...now }))
    }
    await logEvent($, 'plan', { new: isNewPlan, steps: flat.steps.map(x => ({ id: x.id, tier: x.tier, where: x.where, ...(x.kind ? { kind: x.kind } : {}), ...(x.group ? { group: true } : {}) })) })
    if (flat.dropped.length) {
      await update($, notes, n => [...n, `These step ids came up twice in the plan and the repeats were ignored: ${flat.dropped.join(', ')}. Every id must be unique.`])
    }
    void $.ui.open({ id: PANE, title: 'Model router' })
    await markWelcomed($)

    if (await read($, autoApprove)) {
      if (isNewPlan) await editLifetime($, l => ({ ...l, plans: l.plans + 1 }))
      await update($, planStatus, () => 'approved')
      await saveActivePlan($, { status: 'open', fresh })
      await refreshStatus($)
      return withNotes(`Plan auto-approved:\n${await shown()}`)
    }

    await update($, planStatus, () => 'pending')
    await refreshStatus($)
    let answer: string
    try {
      answer = await $.ui.ask(
        'Run this plan? Edits you make in the Model router pane (tier, where, model, thinking) are kept either way. To add, drop, split or reword steps, pick "Change the steps", or type what to change under Other.',
        {
          header: 'Plan',
          options: [APPROVE, APPROVE_AUTO, REVISE],
        },
      )
    } catch {
      await update($, planStatus, () => 'none')
      await refreshStatus($)
      return { result: 'The user dismissed the plan. Ask them how to proceed before delegating anything.' }
    }

    if (answer === APPROVE || answer === APPROVE_AUTO) {
      if (answer === APPROVE_AUTO) await setAuto($, true)
      if (isNewPlan) await editLifetime($, l => ({ ...l, plans: l.plans + 1 }))
      await update($, planStatus, () => 'approved')
      await saveActivePlan($, { status: 'open', fresh })
      await refreshStatus($)
      return withNotes(
        `Plan approved by the user (follow these tiers and places; they may differ from what you proposed. A "here" step's tier is a rating: do it in this chat as usual):\n${await shown()}`,
      )
    }
    await update($, planStatus, () => 'none')
    await refreshStatus($)
    await resolveHelperPicks($)
    const note = answer === REVISE ? 'They gave no details yet: ask them what to change before anything else.' : `What they want changed: ${answer}`
    const kept = planText(await read($, steps), await read($, settings), undefined, await learnedOf($))
    await tellSteps($)

    return {
      result: `The user wants the steps changed before anything runs. ${note}\nTheir pane edits so far are in this version; keep a step's id when you keep the step, so its edits carry over:\n${kept}\nThen call ${PLAN_TOOL} again with the revised steps.`,
    }
  }).catch(async ($, _e, next) => {
    await fault($, 'plan-tool', next.error)

    return { deny: 'model-router: the plan tool failed; continue without routing.' }
  })

  // Skills mapped to a tier run in a subagent; the main chat is told how.
  on('tool.call', { tool: 'Skill' }, async ($, e, next) => {
    const name = e.skill
    await update($, seenSkills, list => (list.includes(name) ? list : [...list, name].slice(-50)))
    const tier = (await read($, settings)).skills[name]
    if (!tier || (e as { agentId?: string }).agentId) return next(e)

    return {
      deny: `model-router: the user runs the skill "${name}" on the ${tier} tier. Delegate it with the Agent tool, description "[${SKILL_TAG}${name}] <a few words>", and a brief that tells the subagent to invoke the Skill tool with skill "${name}"${e.args ? ` and args ${JSON.stringify(e.args)}` : ''}, plus everything it needs from this conversation.`,
    }
  }).catch(async ($, e, next) => {
    await fault($, 'skill-route', next.error)

    return next(e)
  })

  on('tool.call', { tool: 'Agent' }, async ($, e, next) => {
    const tag = STEP_TAG.exec(e.description)?.[1]
    if (!tag || e.subagent_type === 'fork') return next(e)
    const set = await read($, settings)

    if (tag.startsWith(SKILL_TAG)) {
      const tier = set.skills[tag.slice(SKILL_TAG.length)]
      if (!tier) return next(e)
      const exists = (await read($, steps)).some(s => s.id === tag)
      if (!exists) {
        // A skill-routed step's kind is the skill's name.
        const kind = normKind(tag.slice(SKILL_TAG.length))
        await setSteps($, list => [...list, { ...newStep(tag, `Skill ${tag.slice(SKILL_TAG.length)}`, tier, 'agent'), ...(kind ? { kind } : {}) }])
      }
    }
    // Choosing a step's rung and marking it running happen one Agent call at a time, so parallel calls of one kind see each
    // other's tries one rung below. The lock alone is not enough: every read of one dispatch sees the moment it started, so
    // the try is decided inside the write itself, on the steps as they stand (update retries on a newer version).
    const routed = await locked('route', async () => {
      const allSteps = await read($, steps)
      let step = allSteps.find(s => s.id === tag)
      if (!step) return undefined
      if (step.group) {
        const parts = allSteps.filter(s => s.parent === step!.id).map(s => `[${s.id}]`)
        return { deny: `model-router: step [${step.id}] has parts. Delegate each part under its own id (${parts.join(', ')}), not the group.` }
      }
      // Auto-approve lets a lead's gate through, but the approval is recorded only once the call went through
      // (its subagent starts, or the call returns unrefused): a refused call leaves the gate waiting (0.45).
      let autoGate = false
      if (isLeadGate(step) && (await read($, autoApprove))) {
        autoGate = true
        pendingAutoGates.add(step.id)
        step = { ...step, gateApproved: true, gateApprovedBy: AUTO_APPROVER }
      }
      if (step.gate && !step.gateApproved) {
        return { deny: `model-router: step [${step.id}] is gated (${gatePrompt(step.gate)}). Ask the person or have them click Approve in the pane before delegating.` }
      }
      const unmet = unmetDeps(allSteps, step)
      if (unmet.length) {
        await update($, notes, n => [...n, `Note: step [${step!.id}] delegated while waiting on ${unmet.join(', ')}.`])
      }
      // The router itself moved the step's rung (a try ended, or began): the agent's record of it follows, so no "the user changed" note.
      let moved = false
      // A finished step delegated again is a rerun: a fact the history counts as weak. One whose last run was cut short is not.
      if (step.status === 'done') {
        const key = step.historyKey
        if (key && step.verdict !== 'cut-short') await editHistory($, h => h.map(x => (x.key === key ? { ...x, rerun: true } : x)))
        moved = !!step.explored
        await editStep($, step.id, freshRun)
        step = (await read($, steps)).find(s => s.id === tag)!
      }
      // A helper step run through the Agent tool is the fallback: it is a subagent step now, and no helper ran it.
      if (step.where === 'helper') {
        await recordFallback($, step.id, 'no reason given')
        step = (await read($, steps)).find(s => s.id === tag)!
      }

      const learnedNow = await learnedOf($)
      const base = baseRung(step, set, learnedNow)
      const past = set.autoExplore && learnedNow ? await read($, history) : undefined
      const at = new Date().toISOString()
      // The run starts with its first Agent call (N calls for a counted step). A try one rung below is decided on a run's first
      // call, for a step with no pick of its own and one agent (never N), and pinned in the same write, so it is busy at once:
      // its cost, its history entry and a rerun all see the rung it really ran on.
      const tried: { rung?: Rung } = {}
      await setSteps($, list =>
        list.map(s => {
          if (s.id !== step!.id) return s
          const t = past && learnedNow && !s.model && !s.effort && (s.count ?? 1) <= 1 && s.status !== 'running' ? baseRung(s, set, exploreRungs(past, set, learnedNow, exploreBusy(list))) : undefined
          tried.rung = t?.source === 'auto' && t.explore ? { model: t.model, effort: t.effort } : undefined

          return { ...s, ...(tried.rung ? { ...tried.rung, explored: tried.rung } : {}), status: 'running', startedAt: s.status === 'running' && s.startedAt ? s.startedAt : at }
        }),
      )
      await refreshStatus($)
      const exploring = !!tried.rung
      const { model, effort } = tried.rung ?? runsOn(step, set, learnedNow)
      await logEvent($, 'route', { id: step.id, model, effort, source: exploring ? 'explore' : step.model || step.effort ? 'step' : base.source })
      if (exploring || moved) await tellSteps($, [step.id])

      return { step, model, effort, autoGate }
    })
    if (!routed) return next(e)
    if (routed.deny !== undefined) return { deny: routed.deny }
    const { step, model, effort, autoGate } = routed
    // The call goes on exactly as the model wrote it: auto mode judged that call, and refuses one a hook changed after
    // its review (O8). The rung reaches the subagent at agent.spawn (model, scope note) and at its turn.step (effort).
    routedRung.set(step.id, { model, effort })
    let ran: Awaited<ReturnType<typeof next>>
    try {
      ran = await next(e)
    } catch (err) {
      if (autoGate) pendingAutoGates.delete(step.id)
      throw err
    }
    if (ran.deny !== undefined) {
      if (autoGate) pendingAutoGates.delete(step.id)
      return ran
    }
    if (autoGate) await settleAutoGate($, step.id)
    const resolved = (ran.result as { resolvedModel?: string } | undefined)?.resolvedModel
    if (resolved) await editStep($, step.id, s => ({ ...s, resolvedModel: resolved }))
    // The step runs now (and may be on a rung tried below): other chats with this plan see it (0.45).
    await saveActivePlan($)

    return ran
  }).catch(async ($, e, next) => {
    await fault($, 'agent-route', next.error)

    return next(e)
  })

  // A routed step's subagent starts on its rung: the model, and the scope note when its tier asks for one. Set here, not on
  // the Agent call, which auto mode has already reviewed as the model wrote it (O8).
  on('agent.spawn', async ($, e, next) => {
    const tag = STEP_TAG.exec(e.description)?.[1]
    if (!tag || e.fork || e.resume || e.workflow || e.isTeammate) return next(e)
    // The Agent call went through: a lead's gate auto-approve let pass is approved now.
    await settleAutoGate($, tag)
    const step = (await read($, steps)).find(s => s.id === tag)
    if (!step || step.group || step.where !== 'agent' || step.status !== 'running') return next(e)
    const set = await read($, settings)
    const { model } = await rungOfStep($, step, set)
    const prompt = set.tiers[step.tier].scopeNote ? `${e.prompt}\n\n${SCOPE_NOTE}` : e.prompt
    const ran = await next({ ...e, model, prompt })
    if (ran.deny === undefined && ran.agentId) stepByAgent.set(ran.agentId, step.id)
    // The step's subagent runs: other chats with this plan see it running (0.45).
    if (ran.deny === undefined) await saveActivePlan($)

    return ran
  }).catch(async ($, e, next) => {
    await fault($, 'agent-spawn', next.error)

    return next(e)
  })

  // Money is counted per model response, as it arrives, so every view moves together.
  on('turn.step', async function* ($, e, next) {
    if (e.agentId) {
      // A routed subagent thinks at its rung's level: set on each request, since the Agent call itself is left unchanged (O8).
      const step = e.effort === undefined ? undefined : await stepOfAgent($, e.agentId)
      const effort = step?.where === 'agent' ? (await rungOfStep($, step, await read($, settings))).effort : undefined
      const r = yield* next(effort && effort !== e.effort ? { ...e, effort } : e)
      if (r.usage) await account($, usageOf(r.usage), r.usage.model, e.agentId)
      return r
    }
    // The main chat: with here-step effort on, a started here step may lower the level.
    const set = await read($, settings)
    const before = await read($, lastMain)
    let effort = e.effort
    let step: Step | undefined
    if (set.hereEffort.enabled) {
      step = (await read($, steps)).filter(s => s.where === 'here' && s.status === 'running').at(-1)
      const chosen = hereEffortFor(set, step, e.effort, before.context)
      effort = chosen.effort
      if (step && chosen.note !== step.effortNote) await editStep($, step.id, s => ({ ...s, effortNote: chosen.note }))
    }
    const r = yield* next(effort === e.effort ? e : { ...e, effort })
    if (!r.usage) return r
    const used = usageOf(r.usage)
    await account($, used, r.usage.model, undefined)
    // Evidence for the experiment: what the request after a change of level read and wrote.
    if (set.hereEffort.enabled && before.effort !== undefined && effort !== undefined && effort !== before.effort) {
      await logSwitch($, {
        at: new Date().toISOString(),
        from: before.effort,
        to: effort,
        ...(step ? { step: step.id } : {}),
        context: before.context,
        cacheWrite: used.cacheWrite,
        cacheRead: used.cacheRead,
      })
    }
    await update($, lastMain, () => ({ effort, context: used.input + used.cacheWrite + used.cacheRead }))

    return r
  })

  // A subagent's run ending finishes its step: status, history, the start-up check.
  // A counted step (N identical agents) is done when its Nth run ends.
  on('turn.complete', async ($, e, next) => {
    const ran = await next(e)
    if (!e.agentId) leadBusy = false
    if (!e.agentId) await composeBypassed($)
    if (!e.agentId) return ran
    const step = await stepOfAgent($, e.agentId)
    if (!step) return ran

    const set = await read($, settings)
    const total = step.count ?? 1
    // An agent ending twice is one run; only a counted step has to tell its agents apart.
    const again = total > 1 && finishedAgents.has(e.agentId)
    if (total > 1) finishedAgents.add(e.agentId)
    const runs = (step.runs ?? 0) + (again ? 0 : 1)
    if (runs < total) {
      await editStep($, step.id, s => ({ ...s, runs, status: s.status === 'done' ? 'done' : 'running', resolvedModel: s.resolvedModel ?? e.usage?.model }))
      await saveActivePlan($)
      return ran
    }
    const learned = await learnedOf($)
    const ranOn = { model: modelOf(e.usage?.model, set) ?? runsOn(step, set, learned).model, effort: runsOn(step, set, learned).effort }
    // Setting-up is judged per run: N runs add up N times the reading.
    const heavy = isSetupHeavy({ input: step.usage.input / total, cacheWrite: step.usage.cacheWrite / total, cacheRead: step.usage.cacheRead / total, output: step.usage.output / total })
    const at = new Date().toISOString()
    const key = `${at}:${step.id}`
    const output = Math.round((step.usage.output - (step.priorOutput ?? 0)) / total)
    const ms = step.startedAt ? Date.parse(at) - Date.parse(step.startedAt) : 0
    const isFirstFinish = step.status !== 'done'
    if (isFirstFinish) {
      await update($, chatTotals, t => ({ ...t, steps: t.steps + 1 }))
      await editLifetime($, l => ({ ...l, steps: l.steps + 1, byTier: { ...l.byTier, [step.tier]: l.byTier[step.tier] + 1 } }))
    }
    await editStep($, step.id, s => ({
      ...s,
      runs,
      status: 'done',
      resolvedModel: s.resolvedModel ?? e.usage?.model,
      setupHeavy: heavy,
      historyKey: key,
    }))
    await editHistory($, h => [
      ...h,
      {
        key,
        tier: step.tier,
        where: 'agent',
        ...ranOn,
        ...(step.kind ? { kind: step.kind } : {}),
        cost: step.cost / total,
        setupHeavy: heavy,
        rerun: false,
        reruns: step.reruns,
        output,
        ...(ms > 0 ? { ms } : {}),
        // A verdict given before the agent ended belongs to this run.
        ...(step.verdict ? { verdict: step.verdict, ...(step.why ? { why: step.why } : {}) } : {}),
        at,
      },
    ])
    // Done, with its history entry: other chats with this plan see it, and do not set it back (0.45).
    await saveActivePlan($)
    if (heavy) {
      await update($, notes, n => [
        ...n,
        `Step ${step.id} was mostly subagent start-up cost (${step.usage.input + step.usage.cacheWrite + step.usage.cacheRead} tokens read, ${step.usage.output} written): steps this small are cheaper done here.`,
      ])
    }

    return ran
  })

  // Typed prompts carry the Always-plan reminder and any pending router notes, unseen by the person.
  // Each main-loop turn starts with a hidden note the model reads (a meta row in the
  // conversation): the rules when none are in the chat (the system prompt cannot be
  // relied on: the desktop app supplies its own), the plan again after a summarization,
  // the Always-plan reminder and router notes. Written straight into the chat, it
  // does not depend on how the prompt arrived.
  on('turn.start', async ($, e, next) => {
    if (e.agentId) return next(e)
    leadBusy = true
    diag.turns += 1
    // Settings another session changed since this one last looked.
    await refreshShared($)
    await syncActivePlan($)
    // Passive link capture from Herdr <hc from="tXX"> helper messages (O13), every block of the message. Plan-file I/O
    // never throws out of this hook: the rules and notes below must still go out.
    const turnText = (e as { text?: unknown }).text
    if (!helperChat && typeof turnText === 'string' && turnText.includes('<hc ')) {
      try {
        const hits = extractHcLinks(turnText, await read($, steps)).filter(h => h.changed)
        for (const hit of hits) {
          await editStep($, hit.stepId, s => ({ ...s, links: hit.links, linkFrom: capturedFields(s.links, hit.links, hit.from, s.linkFrom) }))
          await logEvent($, 'link-from-hc', { id: hit.stepId, from: hit.from })
        }
        if (hits.length) await saveActivePlan($)
      } catch (err) {
        await fault($, 'hc-capture', err)
      }
    }
    // Optional periodic cluster job health check (fire-and-forget, never blocks the turn).
    void runJobCheck($, false).catch(() => undefined)
    const extra: string[] = []
    // Rules the chat no longer holds go out again. A compaction is told by session.compact, but on a Team or
    // Enterprise account Claude Code's sec-default sends that event past every person's mod: the row that
    // carried the rules is the check that holds everywhere (a cleared, rewound or compacted row is denied).
    await checkRulesRow($)
    const how = await read($, delivery)
    const set = await read($, settings)
    const script = (await read($, helperCfg)).script
    // A helper chat works to its brief, which says not to plan: no rules (a one-line note says why, once).
    if (!how.inChat && !helperChat) extra.push(policy(set, await read($, ruleKinds), script))
    if (!how.inChat && helperChat) extra.push(HELPER_CHAT_NOTE)
    const list = await read($, steps)
    const replan = how.planDue && list.length > 0
    if (replan) {
      extra.push(
        `Model router: the conversation was summarized. The current plan (${await read($, planStatus)}), from the router's own record:\n${planText(list, set, undefined, await learnedOf($))}`,
      )
    }
    if ((await read($, alwaysPlan)) && !helperChat) extra.push(REMINDER)
    // A step the user changed since the agent last knew it: one note, the final value.
    const changes = replan ? [] : await stepChanges($)
    const pending = await read($, notes)
    // What the chat knows of helpers changed since the rules: one note with the whole helper rule (none when the rules go now).
    const helperChange = how.inChat ? await helperNote($) : undefined
    // Delegated steps that finished without a verdict: the plan tool is often not called again after the last step, so ask here (once per step).
    const unjudged = await stepsMissingVerdict($, [])
    const all = [...pending, ...(helperChange ? [helperChange] : []), ...changes.map(c => c.note), ...(unjudged.length ? [verdictRequest(unjudged)] : [])]
    if (all.length) extra.push(`Model router notes:\n${all.map(n => `- ${n}`).join('\n')}`)

    if (extra.length > 0) {
      try {
        const row = await $.session.append({ message: { type: 'user', content: [{ type: 'text', text: extra.join('\n\n') }] } })
        if (row.deny) throw new Error(`append refused: ${row.deny}`)
        diag.appends += 1
        await update($, delivery, d => ({ ...d, inChat: true, planDue: false, rulesRow: how.inChat ? d.rulesRow : row.uuid }))
        await update($, notes, () => [])
        if (unjudged.length) {
          await markAsked($, unjudged)
          await logEvent($, 'verdicts-asked', { ids: unjudged.map(s => s.id) })
        }
        if (!how.inChat || helperChange) await helpersTold($)
        if (!how.inChat) await logEvent($, 'rules', { delivered: true, via: how.via ?? 'message', helpers: helperMode() })
        await tellSteps($, replan ? undefined : changes.map(c => c.id))
        await logHealth($)
      } catch (err) {
        await fault($, 'append', err)
      }
    }
    // Which model has the rules, for the status line: prompt.compose says so where it runs; where sec-default
    // sends it past the mods, the turn says it.
    await noteRulesModel($)

    return next(e)
  }).catch(async ($, e, next) => {
    // Nothing the router does at a turn's start may stop the turn (0.45: plan-file I/O threw out of this hook).
    await fault($, 'turn-start', next.error)

    return next(e)
  })

  // A summarization of the main chat drops the rules and the plan from the
  // history: the next typed message brings them back.
  // Not registered when switched off: on a Team account sec-default sends both events past every person's mod and
  // Claude Code shows a notice for each skipped hook; the router does without them (0.29.3).
  if (composeHooksOn) on('session.compact', async ($, e, next) => {
    const done = await next(e)
    if (e.agentId || 'skip' in done) return done
    await update($, delivery, d => ({ ...d, inChat: false, planDue: true }))
    await refreshStatus($)

    return done
  })

  if (composeHooksOn) on('prompt.compose', async ($, e, next) => {
    diag.composeSeen += 1
    const composed = await next(e)
    if (!e.tools.includes(PLAN_TOOL) || !e.tools.includes('Agent')) return composed
    diag.composes += 1
    // Under the SDK's preset (the desktop app) session sections ride the chat's first
    // message, which an open chat sent long ago: the rules go with a typed message instead.
    const isSystem = !e.traits.includes('sdk-preset')
    await update($, delivery, d => ({ ...d, via: isSystem ? 'system' : 'message' }))
    // A host with its own system prompt drops added sections without a trace, so only
    // rules written into the chat count as delivered.
    const hasRules = (await read($, delivery)).inChat
    const model = hasRules ? modelOf(e.model) : undefined
    if ((await read($, policySent)).model !== model) {
      await update($, policySent, () => ({ model, sentAt: new Date().toISOString() }))
      await refreshStatus($)
    }
    if (!isSystem || helperChat) return composed

    // Only the settings shape this text, so it stays stable and the prompt cache holds.
    return {
      sections: [...composed.sections, { id: 'model-router:policy', text: policy(await read($, settings), await read($, ruleKinds), (await read($, helperCfg)).script), scope: 'session' as const }],
    }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, renderPane)
  // An open terminal list: ↑ ↓ walk its options (and back up to its button) while the ring is on one of them.
  on('ui.focus', { component: 'Pane', requestId: PANE }, ($, e, next) => {
    pickNav.focused = e.element ?? ''

    return next(e)
  })
  on('ui.scroll', { component: 'Pane', requestId: PANE }, async ($, e, next) => {
    const at = pickNav.keys.indexOf(pickNav.focused)
    if (e.origin.kind !== 'person' || e.pointer || Math.abs(e.by) !== 1 || at < 0) return next(e)
    const to = pickNav.keys[Math.min(Math.max(at + e.by, 0), pickNav.keys.length - 1)]!
    if (to !== pickNav.focused && !(await $.ui.focus({ requestId: PANE, key: to }).catch(() => ({ deny: 'failed' }))).deny) pickNav.focused = to

    return {}
  })
}
