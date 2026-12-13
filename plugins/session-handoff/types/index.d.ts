// The state contract of session-handoff: what one hand-off records, and the link a new chat keeps to the chat it came from.

/** Where a hand-off stands. */
export type HandoffState =
  /** Armed: the switch happens when the main loop's turn ends and the session is idle. */
  | 'pending'
  /** The turn was interrupted: kept, waiting for `/handoff resume` or `/handoff cancel`. */
  | 'held'
  /** The new session was opened and the brief sent as its first prompt. */
  | 'switched'
  /** The new session was opened but the brief could not be sent (`/handoff resume` there sends it). */
  | 'unsent'
  /** Claude Code refused the switch (outside the terminal, a dialog, a hook's veto): `reason` says why. */
  | 'refused'
  /** The person cancelled it, or a newer brief from the same chat replaced it. */
  | 'cancelled'

/** One hand-off: the brief the model wrote and where it came from and went. */
export type Handoff = {
  /** `<from>:<at>`: names the record in `/handoff list`. */
  id: string
  /** The approval mode in force when the model called the tool. */
  mode: 'ask' | 'auto'
  /** The old session's id. */
  from: string
  /** The new session's id, once switched. */
  to?: string
  /** The brief, verbatim. */
  brief: string
  /** The old session's working directory, model and transcript file. */
  cwd: string
  model: string
  transcript: string
  /** When the model called the tool (epoch ms). */
  at: number
  state: HandoffState
  /** Why it was refused, held, cancelled or not sent. */
  reason?: string
}

/** The chat a session was handed off from: the default of the previous_session tool. Kept with the conversation. */
export type Previous = { id: string; transcript: string; at: number }

declare module 'claude-code' {
  interface PluginState {
    'session-handoff': { previous: Previous | null }
  }
}
