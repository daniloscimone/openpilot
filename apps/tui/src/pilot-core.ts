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
])
const FIXED: Partial<Record<PilotState, string>> = {
  IDLE: "·", WAITING_PERMISSION: "!", WAITING_CONFIRMATION: "?", PAUSED: "Ⅱ",
  COMPLETED: "✓", FAILED: "×", STOPPED: "■",
}
const ASCII: Record<string, string> = {
  "©": "o", "·": ".", "•": "*", "┌": "+", "┐": "+", "└": "+", "┘": "+",
  "─": "-", "│": "|", "◆": "@", "◇": "o", "✓": "+", "×": "x", "Ⅱ": "=", "■": "#",
  "⠂": ".", "⡀": ".", "⠐": ".", "⠄": ".", "╱": "/", "╲": "\\",
}

export function coreFrame(state: PilotState, fraction: number, ascii = false): string {
  const frame = Math.max(0, Math.min(19, Math.floor(fraction * 20)))
  const rows = Array.from({ length: 5 }, () => Array<string>(17).fill(" "))
  const set = (x: number, y: number, char: string) => {
    if (x > 0 && x < 16 && y >= 0 && y < 5) rows[y][x] = char
  }
  rows[0][0] = "┌"; rows[0][16] = "┐"; rows[4][0] = "└"; rows[4][16] = "┘"
  for (const x of [3, 8, 13]) { set(x, 0, "·"); set(x, 4, "·") }
  set(8, 2, FIXED[state] ?? "◇")
  switch (state) {
    case "OBSERVING":
      for (let row = 0; row < 5; row++) set(2 + frame % 13, row, row === 2 ? "◆" : "│")
      break
    case "ANALYZING":
      for (let n = 0; n < 6; n++) set(2 + (n * 2 + frame) % 13, 1 + n % 3, n % 2 ? "⡀" : "◇")
      break
    case "PLANNING":
      for (let n = 0; n < 1 + frame % 12; n++) set(2 + n, n < 6 ? 3 : 1, n === 5 ? "╱" : "─")
      set(8, 2, "◆")
      break
    case "EXECUTING":
      for (let n = 0; n < 4; n++) set(3 + (frame + n * 3) % 12, n % 2 + 2, n % 2 ? "◆" : "•")
      break
    case "TYPING":
      for (let n = 0; n <= (frame % 11); n++) set(3 + n, 3, n === frame % 11 ? "│" : "─")
      break
    case "NAVIGATING":
      set(2 + frame % 13, 2, "◆"); set(3 + frame % 13, 2, "•")
      break
    case "TERMINAL_RUNNING":
      for (let n = 0; n < 3; n++) set(4 + (frame + n * 2) % 9, n + 1, n ? "─" : ">")
      break
    case "VERIFYING":
      set(4, 2, "✓"); set(8, 2, frame > 5 ? "✓" : "·"); set(12, 2, frame > 12 ? "✓" : "·")
      break
    case "RECOVERING":
      set(6, 1, "╱"); set(10, 3, "╲"); set(4 + frame % 9, 2, "!")
      break
  }
  return rows.map(row => row.map(char => ascii ? ASCII[char] ?? char : char).join("")).join("\n")
}

export class PilotCore {
  private timeline?: Timeline
  private view?: TextRenderable
  private theme: Theme = tokens.dark
  private state: PilotState = "IDLE"
  private settings?: Motion
  private visible = true

  constructor(private readonly renderer: CliRenderer, private readonly ascii = Boolean(process.env.OPENPILOT_ASCII) || process.env.TERM === "dumb") {}

  mount(view: TextRenderable | undefined, theme: Theme, settings: Motion | undefined) {
    this.view = view
    this.theme = theme
    this.settings = settings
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
    if (!this.view || this.view.isDestroyed) return
    this.view.content = coreFrame(this.state, progress, this.ascii)
    this.view.fg = this.theme[tokens.states[this.state][2] as keyof Theme]
  }

  private sync() {
    this.dispose()
    this.paint(0)
    const config = this.settings
    if (!this.view || !this.visible || !config?.pilot || config.reduced || !ACTIVE.has(this.state)) return
    const profile = tokens.profiles[config.profile]
    if (!profile.fps) return
    const duration = 1500 / (profile.tempo * config.speed)
    const cursor = { step: 0 }
    this.timeline = createTimeline({
      duration, autoplay: false, loop: true,
      frameRate: Math.min(profile.fps, config.terminal_fps, tokens.motion.terminalMaxFps),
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
  }
}
