export const periods = ["session", "today", "week", "month", "all"] as const
export type Period = typeof periods[number]

export interface Stats {
  sessions: number
  completed: number
  failed: number
  stopped: number
  tokens: number
  actions: number
  verified: number
  cost: number | null
  duration_seconds: number | null
  period: Period
  series: { date: string; sessions: number; tokens: number; actions: number }[]
  tools: { tool: string; route: string | null; total: number; verified: number }[]
}

export function sparkline(values: number[], ascii = false) {
  const glyphs = ascii ? ".:-=+*#@" : "▁▂▃▄▅▆▇█"
  const max = Math.max(1, ...values)
  return values.map(n => glyphs[Math.round(n / max * 7)]).join("")
}

export function formatDashboard(stats: Stats, italian: boolean, ascii: boolean): string {
  const t = (it: string, en: string) => italian ? it : en
  const title = t("Sessioni", "Sessions") + "  " + stats.sessions
  if (!stats.sessions) return title + "\n\n" + t("Nessuna sessione nel periodo.", "No sessions in this period.")
  const labels: [string, number][] = [
    [t("Completate", "Completed"), stats.completed], [t("Fallite", "Failed"), stats.failed],
    [t("Interrotte", "Stopped"), stats.stopped], [t("Azioni", "Actions"), stats.actions],
    [t("Azioni verificate", "Verified actions"), stats.verified], [t("Token riportati", "Reported tokens"), stats.tokens],
  ]
  const trend = stats.series.map(row => row.actions)
  const tools = stats.tools.slice(0, 8).map(tool => `${tool.tool.padEnd(22)} ${tool.total}  (${tool.verified} ${t("verif.", "verified")})`)
  return [
    title, ...labels.map(([label, value]) => `${label.padEnd(20)} ${value}`),
    stats.duration_seconds == null ? "" : `${t("Durata media", "Mean duration")}  ${stats.duration_seconds.toFixed(1)} s`,
    stats.cost == null ? t("Costo API non disponibile", "API cost unavailable") : `API  ${stats.cost}`,
    "", t("Attività giornaliera", "Daily activity"), sparkline(trend, ascii),
    ...tools,
  ].join("\n")
}
