import { motion } from "motion/react"
import { tokens } from "../../../packages/design-system"
import { buildSparklineAreaPath, buildSparklineLinePath, computeSparklineDomain, computeSparklineLayout } from "./vendor/bklit-sparkline"
import type { Period, Stats } from "./types"

type Translate = (it: string, en: string) => string
export const ranges: [Period, string, string][] = [
  ["session", "Sessione", "Session"], ["today", "Oggi", "Today"], ["week", "7 giorni", "7 days"],
  ["month", "30 giorni", "30 days"], ["all", "Sempre", "All time"],
]
function Trend({ stats, animated, t }: { stats: Stats; animated: boolean; t: Translate }) {
  const values = stats.series.map(day => day.actions)
  const layout = computeSparklineLayout(values, {
    width: 620, height: 148, padding: { top: 13, right: 10, bottom: 14, left: 10 },
    kind: "point", domain: computeSparklineDomain(values, { includeZero: true }),
  })
  const line = buildSparklineLinePath(layout.points, "linear")
  const area = buildSparklineAreaPath(layout.points, "linear", layout.baselineY)
  return <div className="trend">
    <svg role="img" aria-label={t("Azioni per giorno", "Actions by day")} viewBox="0 0 620 148" preserveAspectRatio="none">
      {[14, 54, 94, 134].map(y => <path key={y} d={`M0 ${y}H620`} stroke="var(--border)"/>)}
      <motion.path d={area ?? ""} fill="var(--accent)" initial={false} animate={{ opacity: 0.08 }}/>
      <motion.path d={line ?? ""} fill="none" stroke="var(--accent)" strokeWidth="2" vectorEffect="non-scaling-stroke"
        initial={animated ? { pathLength: 0 } : false} animate={{ pathLength: 1 }}
        transition={{ duration: animated ? tokens.motion.complexTransition / 1000 : 0 }}/>
      {layout.points.map((point, index) =>
        <circle key={stats.series[index].date} cx={point.x} cy={point.y} r={values.length === 1 ? "4" : "2"} fill="var(--accent)">
          <title>{stats.series[index].date} · {point.value}</title>
        </circle>)}
    </svg>
    <div className="trend-axis"><span>{stats.series[0]?.date}</span><span>{stats.series.at(-1)?.date}</span></div>
  </div>
}

export function Dashboard({ stats, period, select, animated, t }: {
  stats?: Stats; period: Period; select: (period: Period) => void; animated: boolean; t: Translate
}) {
  const number = new Intl.NumberFormat(t("it-IT", "en-US"))
  const metrics = stats ? [
    [t("Sessioni", "Sessions"), stats.sessions], [t("Completate", "Completed"), stats.completed],
    [t("Fallite", "Failed"), stats.failed], [t("Azioni verificate", "Verified actions"), stats.verified],
    [t("Token riportati", "Reported tokens"), stats.tokens],
  ] as const : []
  return <section className="dashboard" aria-labelledby="activity-title">
    <header className="activity-header">
      <div><h2 id="activity-title">{t("Attività", "Activity")}</h2><p>{t("Dati delle sessioni locali", "Local session data")}</p></div>
      <label>{t("Periodo", "Period")} <select value={period} onChange={event => select(event.target.value as Period)}>
        {ranges.map(([id, it, en]) => <option value={id} key={id}>{t(it, en)}</option>)}
      </select></label>
    </header>
    {!stats ? <p className="empty" role="status">{t("Caricamento delle sessioni…", "Loading sessions…")}</p>
      : !stats.sessions ? <p className="empty">{t("Nessuna sessione nel periodo.", "No sessions in this period.")}</p>
      : <>
        <motion.div className="metrics" layout={animated}>
          {metrics.map(([label, value]) => <div key={label} className="metric"><span>{label}</span><strong>{number.format(value)}</strong></div>)}
        </motion.div>
        <div className="data-panels">
          <div className="data-card"><h3>{t("Azioni per giorno", "Actions by day")}</h3>
            <Trend stats={stats} animated={animated} t={t}/>
            <details><summary>{t("Mostra dati", "Show data")}</summary>
              <table><thead><tr><th>{t("Data", "Date")}</th><th>{t("Azioni", "Actions")}</th><th>Token</th></tr></thead>
                <tbody>{stats.series.map(row => <tr key={row.date}><td>{row.date}</td><td>{row.actions}</td><td>{row.tokens}</td></tr>)}</tbody></table>
            </details>
          </div>
          <div className="data-card"><h3>{t("Strumenti", "Tools")}</h3>
            {stats.tools.length ? <ul className="tool-list">{stats.tools.slice(0, 6).map(row =>
              <li key={row.tool + row.route}><span>{row.tool}</span><b>{row.total}</b></li>)}</ul> :
              <p>{t("Nessuna azione registrata.", "No recorded actions.")}</p>}
            {stats.duration_seconds != null && <p>{t("Durata media", "Mean duration")}: {stats.duration_seconds.toFixed(1)} s</p>}
            <p>{stats.cost == null ? t("Costo API non disponibile", "API cost unavailable") : `API: ${stats.cost}`}</p>
          </div>
        </div>
      </>}
  </section>
}
