import { createTimeline, getTimelineEngine, TextRenderable, type CliRenderer, type Timeline } from "@opentui/core"
import { tokens } from "../../../packages/design-system"

export type PilotState = keyof typeof tokens.states
export type Theme = typeof tokens.dark
export type Motion = {
  profile: keyof typeof tokens.profiles
  reduced: boolean
  startup: boolean
  pilot: boolean
  speed: number
  terminal_fps: number
  dashboard: boolean
}

const ACTIVE = new Set<PilotState>([
  "OBSERVING", "ANALYZING", "PLANNING", "EXECUTING", "TYPING",
  "NAVIGATING", "TERMINAL_RUNNING", "VERIFYING", "RECOVERING",
  "STARTING", "CONNECTING", "LOADING_MODEL", "THINKING", "REVIEWING", "RESPONDING",
  "BROWSER_CONTROL", "DESKTOP_CONTROL", "INSTALLING", "UPDATING",
])
// Compact motion signatures. All frames occupy seven terminal cells and one line.
// Loops signal activity, never a percentage or an inferred model reasoning phase.
const FIXED: Partial<Record<PilotState, string>> = {
  IDLE: "·", WAITING_PERMISSION: "!", WAITING_CONFIRMATION: "?", PAUSED: "Ⅱ",
  COMPLETED: "✓", FAILED: "×", STOPPED: "■", WAITING_USER: "?", ERROR: "×",
}
const ASCII: Record<string, string> = {
  "·": ".", "•": "*", "●": "o", "─": "-", "━": "=", "▏": "|", "▎": "|",
  "▌": "|", "│": "|", "✓": "+", "×": "x", "Ⅱ": "=", "■": "#", "›": ">",
}

export function coreFrame(state: PilotState, fraction: number, ascii = false): string {
  const phase = Number.isFinite(fraction) ? Math.max(0, Math.min(1, fraction)) : 0
  const frame = Math.min(19, Math.floor(phase * 20))
  const cells = Array<string>(7).fill(" ")
  const sweep = frame % 12
  const position = sweep <= 6 ? sweep : 12 - sweep
  const fixed = FIXED[state]
  if (fixed) {
    cells[3] = fixed
    // A single, short completion accent; no repeating celebration.
    if (state === "COMPLETED" && phase > .1 && phase < .75) {
      cells[1] = "·"
      cells[5] = "·"
    }
  } else {
    switch (state) {
      case "OBSERVING": case "STARTING": case "CONNECTING": case "LOADING_MODEL":
        cells.fill("─")
        cells[position] = "│"
        break
      case "THINKING": case "ANALYZING": case "PLANNING":
        for (const index of [1, 3, 5]) cells[index] = "·"
        cells[1 + 2 * (Math.floor(frame / 3) % 3)] = "●"
        break
      case "REVIEWING": case "VERIFYING":
        cells[1] = frame < 5 ? "·" : "✓"
        cells[3] = frame < 10 ? "·" : "✓"
        cells[5] = "·"
        cells[5 - 2 * (Math.floor(frame / 5) % 3)] = "●"
        break
      case "RESPONDING": case "TYPING":
        cells[1] = "─"; cells[2] = "─"; cells[3] = "─"
        cells[4] = frame < 10 ? "▌" : "▏"
        break
      case "RECOVERING":
        cells[1] = "·"; cells[3] = frame < 10 ? "!" : "·"; cells[5] = "·"
        break
      default:
        cells.fill("·")
        cells[position] = "━"
        if (position > 0) cells[position - 1] = "─"
        break
    }
  }
  return cells.map(char => ascii ? ASCII[char] ?? char : char).join("")
}

export class PilotCore {
  private timeline?: Timeline
  private view?: TextRenderable
  private wordmark?: TextRenderable
  private theme: Theme = tokens.dark
  private state: PilotState = "IDLE"
  private settings?: Motion
  private visible = true
  private progress = 0
  private signature = ""

  constructor(private readonly renderer: CliRenderer, private readonly ascii = Boolean(process.env.OPENPILOT_ASCII) || process.env.TERM === "dumb") {}

  mount(view: TextRenderable | undefined, theme: Theme, settings: Motion | undefined, wordmark?: TextRenderable) {
    this.view = view
    this.wordmark = wordmark
    this.theme = theme
    this.settings = settings
    // Layout redraws replace renderables, not the underlying animation clock.
    this.sync()
  }

  update(value: unknown) {
    const state = typeof value === "string" && Object.hasOwn(tokens.states, value) ? value as PilotState : "IDLE"
    if (state !== this.state) { this.state = state; this.sync() }
  }

  focus(visible: boolean) {
    this.visible = visible
    this.sync()
  }

  private paint(progress: number) {
    this.progress = progress
    if (this.wordmark && !this.wordmark.isDestroyed) {
      this.wordmark.fg = this.state === "COMPLETED" && progress > 0.1 && progress < 0.75
        ? this.theme.textPrimary : this.theme.accent
    }
    if (!this.view || this.view.isDestroyed) return
    this.view.content = coreFrame(this.state, progress, this.ascii)
    this.view.fg = this.theme[FIXED[this.state] ? tokens.states[this.state][2] as keyof Theme : "accent"]
  }

  private sync() {
    const config = this.settings
    const completion = this.state === "COMPLETED"
    const signature = JSON.stringify([this.state, this.visible, Boolean(this.view), config])
    if (signature === this.signature) {
      this.paint(this.progress)
      return
    }
    this.dispose()
    this.signature = signature
    this.paint(0)
    if ((!this.view && !(completion && this.wordmark)) || !this.visible || !config?.pilot || config.reduced
      || (!ACTIVE.has(this.state) && !completion)) return
    const profile = tokens.profiles[config.profile]
    if (!profile.fps) return
    const duration = (completion ? 360 : 1900) / (profile.tempo * config.speed)
    const cursor = { step: 0 }
    this.timeline = createTimeline({
      duration, autoplay: false, loop: !completion,
      frameRate: Math.min(profile.fps, config.terminal_fps, tokens.motion.terminalMaxFps, 12),
    }, this.renderer)
    this.timeline.add(cursor, { step: 1, duration, ease: "linear", onUpdate: () => this.paint(cursor.step) }, 0)
    this.timeline.play()
  }

  dispose() {
    if (this.timeline) {
      this.timeline.pause()
      getTimelineEngine(this.renderer).unregister(this.timeline)
      this.timeline = undefined
    }
    this.signature = ""
  }
}
