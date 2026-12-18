// The state contract of session-status-line: layout, running stats and the usage figures mirrored from Claude Code.
/** Running totals this mod accumulates from the session's events. */
export type Stats = {
  /** Completed main-loop turns and compactions. */
  turns: number
  compactions: number
  /** Wall-clock length of the most recent main-loop turn, in ms. */
  lastTurnMs: number | null
  /** Distinct files touched by Edit / Write / NotebookEdit (capped list). */
  files: string[]
  /** The session model as `$.session.model()` reports it, and the one before a switch. */
  model: string | null
  prevModel: string | null
  /** The model id the API last reported answering with (fallback for display). */
  apiModel: string | null
  /** Thinking effort of the last main-loop request (`high`, or a token budget). */
  effort: string | number | null
  /** `turns` at the moment the model switched, or null if it never did. */
  switchedAtTurn: number | null
}

/** `auto`: one line when everything fits, else rows (Claude, helpers, the rest); `one` / `rows` force it. */
export type Layout = 'auto' | 'one' | 'rows'

/** One account rate-limit window (`five_hour`, `seven_day`, ...). */
export type Limit = { kind: string; percentUsed: number; resetsAt?: string }

/** The engine's own status-line figures, mirrored from `session.measure`. */
export type Usage = {
  tokens?: number
  window?: number
  percent?: number
  costUsd?: number
  startedAt?: number
  /** Rate-limit windows; empty off a subscription or before the first reading. */
  limits?: Limit[]
}

/** One rate-limit window of an account or of Codex: share used, when it resets, and its label (`5h`, `7d`, `30d`). */
export type Win = { label: string; percent: number; resetsAt?: string }

/**
 * One outside budget read by the mod itself: Kiro credits, Copilot premium
 * credits, Codex windows, Antigravity's 5h and weekly limits, or Claude's extra usage (the paid credits used past the 5h / weekly limits).
 */
export type Quota = {
  id: 'kiro' | 'copilot' | 'codex' | 'agy' | 'extra'
  /** What the segment is called (`Kiro`, `Copilot`, `Codex`). */
  label?: string
  /** Share of the period's allowance used; may pass 100 (overage). */
  percent?: number
  /** When the allowance resets (ISO). */
  resetsAt?: string
  /** Money spent past the allowance (Kiro overage charges, Claude extra usage), in `currency`. */
  spent?: number
  /** Claude extra usage: the monthly cap, in `currency`. */
  cap?: number
  currency?: string
  /** Codex: its rate-limit windows (5h and weekly on paid plans, a monthly one on the free plan). */
  windows?: Win[]
  /** Antigravity: per model group, the share used (percent) of its 5h and weekly limits, and when each resets. */
  groups?: { name: string; five?: number; week?: number; fiveResetsAt?: string; weekResetsAt?: string }[]
  /** The service's login has gone stale: ask the person to log in again. */
  login?: boolean
  /** When this reading was taken (epoch ms). */
  at: number
}

/** Another Claude account on this machine, as its own sessions last reported it (or a live read). */
export type Account = { key: string; label: string; plan?: string; at: number; five?: Win; week?: Win }

/** The last readings, and whether the mod reads them at all (`/status-line quotas on|off`). */
export type Quotas = { on: boolean; at: number; items: Quota[]; accounts: Account[] }

/**
 * The cache warmer: while on, a side request over the main conversation (`$.model.fork`, never added to
 * the transcript) re-reads its prompt cache `everyMs` after the last main-loop request or warm, so the cache
 * (1 h on a subscription) does not lapse while the chat waits for background work.
 */
export type Warm = {
  on: boolean
  /** Wait after the last main-loop request (or the last warm) before warming, when `everySet`. */
  everyMs: number
  /**
   * The person chose `everyMs` (a value other than the default). Otherwise the wait is the current default,
   * so a new version's default reaches a running chat. Absent in state from before 0.10.2.
   */
  everySet?: boolean
  /**
   * The cache's lifetime as the last main-loop cache write reported it (1 h or 5 min); absent until one is
   * seen (then 1 h is assumed, a subscription's).
   */
  ttlMs?: number
  /** The band's warmer row with its option buttons is open. */
  open?: boolean
  /** Stop at this time (epoch ms); null: until switched off. */
  until: number | null
  /** When the main loop last sent a request (epoch ms); tracked whether or not the warmer is on. */
  lastReqAt: number | null
  /** When the warmer last sent one. */
  lastWarmAt: number | null
  /** After a failed warm: not before this time. */
  retryAt: number | null
  /** Warms sent since it was switched on. */
  count: number
  /** The last warm: tokens the cache served and wrote, or why it did not answer. */
  last?: { at: number; read: number; wrote: number; out?: number; reason?: string }
  /** When the mod declined Claude Code's idle compaction, in the latest quiet stretch (at most 10). */
  declines?: number[]
  /**
   * An idle compaction due in this quiet stretch: one Claude Code tried and the mod declined, or the mod's own
   * (the "Idle compaction" option). It runs before the cache lapses once the warmer no longer keeps the cache.
   */
  owesCompact?: boolean
  /** Switched on by the "Every chat" option, not by the person: it stops warming 12 h after the last message. */
  auto?: boolean
  /**
   * Switched on by the "Helper chats" option in a helper chat (MODEL_ROUTER_HELPER set by herdr-delegate): it
   * never rests and warms until the helper is closed. Absent before 0.16.0.
   */
  helperAuto?: boolean
  /** The person switched the warmer off in this chat: "Every chat" and "Helper chats" leave it off. */
  optedOut?: boolean
  /** When the warmer last switched itself off (an error, a lapse): "Every chat" waits for the next message. */
  stoppedAt?: number | null
}

/** Options that hold for every chat, kept in the mod's store and read again each minute. */
export type Prefs = {
  /** Every chat's warmer is on (until `everyChatFor` after its last message) unless switched off in that chat. */
  everyChat: boolean
  /** How long after a chat's last message an "Every chat" warmer rests, in ms; 0 = never (absent: 12 h). */
  everyChatFor?: number
  /** The mod compacts a quiet chat before its cache lapses, in place of Claude Code's idle compaction. */
  idleCompact: boolean
  /** Helper chats' warmers are on until the helper is closed (absent: true, the default). */
  helperChats?: boolean
  /** This chat is a helper started by herdr-delegate for a lead (MODEL_ROUTER_HELPER set). */
  helperChat?: boolean
  /** Claude Code's own `idleCompaction` setting is on (absent: true): it compacts whatever the mod says. */
  ccIdle?: boolean
}

/**
 * What the unasked budget reminders (`/status-line nudge`) know about this chat: the helper templates it launched
 * (the budgets it used) and, per budget window, where the last reminder left off.
 */
export type Nudge = {
  /** Templates this chat started (`copilot-standard`), only those whose provider maps to a budget. */
  launched: string[]
  /** By budget window (`own:five_hour`, `codex:5h`): the window's reset then (epoch ms), the projected time left at the last pace reminder (null: none yet), and whether "used up" was said. */
  seen: Record<string, { resetsAt?: number; left: number | null; out: boolean }>
}

declare module 'claude-code' {
  interface PluginState {
    'session-status-line': { enabled: boolean; layout: Layout; stats: Stats; usage: Usage; tick: number; quotas: Quotas; warm: Warm; prefs: Prefs; nudge: Nudge }
  }
}
