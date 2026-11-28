import { AnimatePresence, MotionConfig, motion, useReducedMotion } from "motion/react"
import { useEffect, useState, type CSSProperties, type FormEvent } from "react"
import { createRoot } from "react-dom/client"
import { tokens } from "../../../packages/design-system"
import { Dashboard } from "./dashboard"
import { PilotCore } from "./pilot-core"
import type { Bridge, Period, Snapshot } from "./types"
import { StepIcon } from "./vendor/kokonut-step"
import { Wordmark } from "./wordmark"
import "./styles.css"

function App() {
  const [view, setView] = useState<Snapshot>({})
  const [bridge, setBridge] = useState<Bridge>()
  const [goal, setGoal] = useState("")
  const [period, setPeriod] = useState<Period>("today")
  const [visible, setVisible] = useState(!document.hidden)
  const osReduced = useReducedMotion()
  useEffect(() => {
    window.openpilotReceive = setView
    if (window.qt && window.QWebChannel)
      new window.QWebChannel(window.qt.webChannelTransport, channel => setBridge(channel.objects.frontend))
    const onVisibility = () => setVisible(!document.hidden)
    document.addEventListener("visibilitychange", onVisibility)
    return () => {
      delete window.openpilotReceive
      document.removeEventListener("visibilitychange", onVisibility)
    }
  }, [])
  useEffect(() => { bridge?.period(period) }, [bridge, period])

  const motionState = view.motion
  const visualOnly = !motionState || motionState.profile === "off" || motionState.reduced || osReduced || !visible
  const t = (it: string, en: string) => view.language === "en" ? en : it
  const themeName = view.theme === "system" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : view.theme
  const theme = themeName === "light" || themeName === "contrast" ? tokens[themeName] : tokens.dark
  const styles = Object.fromEntries(Object.entries(theme).map(([key, value]) => ["--" + key, value])) as CSSProperties
  const state = view.state ?? "IDLE"
  const label = view.version ? tokens.states[state][view.language === "en" ? 0 : 1] : t("Connessione all’agente…", "Connecting to the agent…")
  const speed = motionState?.speed || 1
  const scope = view.scope
  const target = view.context?.title || view.context?.application || scope?.browser_url || (scope?.workspace ? t("Workspace autorizzato", "Authorized workspace") : "")
  const canSubmit = Boolean(bridge && !view.busy && view.model && goal.trim() && scope &&
    (scope.window || scope.workspace || scope.browser_url || view.attachments || view.database))
  function submit(event?: FormEvent) {
    event?.preventDefault()
    if (!canSubmit) return
    bridge?.submit(goal.trim())
    setGoal("")
  }

  return <MotionConfig reducedMotion={visualOnly ? "always" : "never"} transition={{ duration: visualOnly ? 0 : tokens.motion.standardTransition / 1000 / speed }}>
    <main style={styles} className={`shell theme-${themeName ?? "dark"}`} data-state={state}>
      <header className="masthead">
        <div className="signature"><span className="signature-mark" aria-hidden="true"/> <b>openpilot.</b>{view.version && <span className="version">{view.version}</span>}</div>
        <div className="mast-controls">
          <span className={`live-status tone-${tokens.states[state][2]}`} role="status"><i aria-hidden="true"/>{label}</span>
          {bridge && <button type="button" onClick={() => bridge.palette()}>{t("Comandi", "Commands")}</button>}
        </div>
      </header>
      <div className="content">
        <div className={`overview ${motionState?.pilot === false ? "overview-simple" : ""}`}>
          <section className="intro" aria-label="openpilot.">
            <Wordmark enabled={Boolean(motionState?.startup && !visualOnly)} speed={speed} skip={t("Salta", "Skip")} label="openpilot."/>
            <h1>Your computer. Your agent.</h1>
            <div className="scope-block">
              <span>{t("Modello", "Model")} <b>{view.model || t("Da configurare", "Setup required")}</b></span>
              <span>{t("Modalità", "Mode")} <b>{scope?.mode || "—"}</b></span>
              <span>{t("Permessi", "Permissions")} <b className={scope?.level === "full" ? "tone-warning" : undefined}>{scope?.level === "full" ? "FULL ACCESS" : scope?.level || "—"}</b></span>
            </div>
            <p className="target" title={target}>{t("Target", "Target")} <b>{target || t("Nessun ambiente autorizzato", "No authorized target")}</b></p>
          </section>
          {motionState?.pilot !== false && <PilotCore state={state} label={label} speed={speed}
            cinematic={motionState?.profile === "cinematic"} animated={!visualOnly}/>}
        </div>
        <div className="workspace-row">
          <form className="composer" onSubmit={submit}>
            <label htmlFor="goal">{t("Istruzioni", "Instructions")}</label>
            <textarea id="goal" rows={2} maxLength={12000} value={goal} onChange={event => setGoal(event.target.value)}
              onKeyDown={event => { if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); submit() } }}
              placeholder={t("Cosa vuoi fare con il computer?", "Tell me what to do with your computer...")}/>
            <div className="composer-actions">
              {bridge && <button type="button" onClick={() => bridge.workspace()}>{t("Area di lavoro", "Workspace")}</button>}
              <motion.button type="submit" disabled={!canSubmit} whileTap={visualOnly ? undefined : { scale: .98 }}>
                {t("Avvia", "Start")}
              </motion.button>
              {bridge && view.busy && <button type="button" className="tone-danger" onClick={() => bridge.stop()}>Stop</button>}
            </div>
          </form>
          <section className="operations" aria-labelledby="ops-title">
            <h2 id="ops-title">{t("Operazioni recenti", "Recent operations")}</h2>
            {view.steps?.length ? <motion.ol layout={!visualOnly} aria-live="polite">
              <AnimatePresence initial={false}>
                {view.steps.slice(-4).map(step => <motion.li key={step.id} initial={visualOnly ? false : { opacity: 0 }}
                  animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
                  <StepIcon status={step.status} reduced={Boolean(visualOnly)}/>
                  <div><b>{step.title}</b>{step.detail && <small>{step.detail}</small>}</div>
                </motion.li>)}
              </AnimatePresence>
            </motion.ol> : <p>{t("Le azioni appaiono qui quando l’agente le esegue.", "Actions appear here as the agent runs them.")}</p>}
          </section>
        </div>
        <Dashboard period={period} select={setPeriod} stats={view.stats?.period === period ? view.stats : undefined}
          animated={!visualOnly && Boolean(motionState?.dashboard)} t={t}/>
      </div>
    </main>
  </MotionConfig>
}
const root = document.getElementById("root")
if (root) createRoot(root).render(<App/>)
