// Which helper templates a chat launched, read from the tool calls the mod already sees: pure functions, no engine.
// A launch is a hint, never an input: what is not recognised gives nothing, and nothing is ever an error.

/** Shell words of a command line: split on blanks and on `; & | ( )`, one pair of quotes around a word dropped. */
const words = (command: string): string[] =>
  command.split(/[\s;&|()]+/).map(w => w.replace(/^(["'])(.*)\1$/, '$2')).filter(Boolean)

/** The first word after `from` that is not a flag (or a flag's value, for those in `valueFlags`), or undefined. */
const firstOperand = (ws: string[], from: number, valueFlags: string[]): string | undefined => {
  for (let i = from; i < ws.length; i++) {
    const w = ws[i]
    if (w.startsWith('-')) {
      if (valueFlags.includes(w)) i++ // `--name x`; `--name=x` is one word
      continue
    }
    return w
  }
  return undefined
}

/**
 * Templates (or programs) a Bash command starts through herdr-delegate: `helpers.py run <template> ...` and
 * `hc run [flags] <template> ...`, however many the line chains. `valueFlags`: the flags of `hc run` that take a value.
 */
export const templatesInCommand = (command: string, valueFlags: string[]): string[] => {
  const ws = words(command)
  const out: string[] = []
  ws.forEach((w, i) => {
    const base = w.split('/').pop() ?? w
    if (ws[i + 1] !== 'run' || (base !== 'hc' && base !== 'helpers.py')) return
    const t = firstOperand(ws, i + 2, base === 'hc' ? valueFlags : [])
    if (t) out.push(t)
  })
  return out
}

/** The helper templates a model-router plan call starts: `start: [{ id, helper }]`. */
export const templatesInPlan = (input: unknown): string[] => {
  const start = (input as { start?: unknown } | null)?.start
  if (!Array.isArray(start)) return []
  return start.map(s => (s as { helper?: unknown } | null)?.helper).filter((h): h is string => typeof h === 'string' && h.trim() !== '').map(h => h.trim())
}

/** The provider a template belongs to: its name before the first dash (`copilot-standard` → `copilot`). */
export const providerOf = (template: string): string => template.toLowerCase().split('-')[0]
