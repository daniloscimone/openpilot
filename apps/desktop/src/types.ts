import type { tokens } from "../../../packages/design-system"

export type State = keyof typeof tokens.states
export type Period = "session" | "today" | "week" | "month" | "all"
export type Stats = {
  sessions: number; completed: number; failed: number; stopped: number
  actions: number; tokens: number; verified: number; duration_seconds: number | null; cost: number | null
  period: Period
  tools: { tool: string; route: string | null; total: number; verified: number }[]
  series: { date: string; sessions: number; completed: number; actions: number; tokens: number }[]
  models: { provider: string; model: string; sessions: number; tokens: number }[]
}
export type Snapshot = {
  version?: string; provider?: string; model?: string; language?: string; theme?: string
  state?: State; busy?: boolean; attachments?: number; database?: { name: string }
  scope?: { mode: string; level: string; workspace?: string; window?: number; browser_url?: string }
  context?: { application?: string; title?: string; cursor?: [number, number]; sources?: string[] }
  motion?: { profile: string; reduced: boolean; startup: boolean; pilot: boolean; speed: number; dashboard: boolean }
  steps?: { id: number; title: string; status: "pending" | "running" | "done" | "error"; detail?: string }[]
  stats?: Stats
}

export type Bridge = {
  period(value: Period): void
  workspace(): void
  submit(value: string): void
  stop(): void
  palette(): void
}
declare global {
  interface Window {
    openpilotReceive?: (view: Snapshot) => void
    qt?: { webChannelTransport: object }
    QWebChannel?: new (transport: object, bind: (channel: { objects: { frontend: Bridge } }) => void) => void
  }
}
