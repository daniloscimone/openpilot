import {
  BoxRenderable, type KeyEvent, ScrollBoxRenderable, TextareaRenderable, TextRenderable,
  createCliRenderer,
} from "@opentui/core"
import { writeFile } from "node:fs/promises"
import { isAbsolute } from "node:path"
import { tokens as design } from "../../../packages/design-system"
import { CommandRegistry } from "./commands"
import { InputHistory } from "./input-history"
import { Ipc } from "./ipc"
import { localSetup } from "./local-setup"
import { registerModelCommands } from "./model-center"
import { type Motion, PilotCore } from "./pilot-core"
import { ShortcutManager } from "./shortcuts"
import { registerSurfaceCommands } from "./surface-commands"

interface Status {
  version: string
  provider: string
  model: string
  language: "it" | "en"
  theme: "system" | "dark" | "light" | "contrast"
  busy: boolean
  browser_opening: boolean
  initializing: boolean
  surface: Surface
  tokens: number
  verification: string
  verbose: string
  motion: Motion
  browser_preference: string
  native_browser: string | null
  updates: { enabled: boolean; auto_install: boolean; channel: string; offline: boolean }
  history: { persistent: boolean; limit: number }
  native_pointer: boolean
}
interface Dialog {
  title: string
  body: string
  next?: (value: string) => Promise<void>
  secret: boolean
  value: string
  confirmation?: string
}
interface Entry { text: string; tone: string }
type Surface = "auto" | "browser" | "screen"

const darkColor = {
  canvas: "#000000", panel: "#111111", input: "#1E1E20",
  text: "#F5F5F5", muted: "#A5A5A9", accent: "#DEDEE1", error: "#FFAB9C",
}
let color = { ...darkColor }
const stateLabels: Record<string, [string, string]> = {
  OBSERVING: ["Osservo", "Observing"], PLANNING: ["Scelgo l’azione", "Choosing action"],
  EXECUTING: ["In corso", "Working"], VERIFYING: ["Verifico", "Verifying"],
  RECOVERING: ["Recupero", "Recovering"], REPLANNING: ["Aggiorno il piano", "Replanning"],
  WAITING_CONFIRMATION: ["Attendo conferma", "Waiting for approval"],
  WAITING_USER: ["Attendo il tuo intervento", "Waiting for you"],
  BLOCKED: ["Bloccato", "Blocked"], PAUSED: ["In pausa", "Paused"], COMPLETED: ["Completato", "Completed"],
  STOPPED: ["Interrotto", "Stopped"], FAILED: ["Interrotto", "Failed"],
}
const renderer = await createCliRenderer({ exitOnCtrlC: false, useMouse: true, backgroundColor: color.canvas })
const ipc = new Ipc(notify)
const commands = new CommandRegistry()
const history = new InputHistory()
const shortcuts = new ShortcutManager(process.env.OPENPILOT_KEYBINDS)
const core = new PilotCore(renderer)
const entries: Entry[] = []
let renderedEntries: TextRenderable[] = []
let welcome: TextRenderable[] = []
let status: Status | undefined
let root: BoxRenderable | undefined
let scroll: ScrollBoxRenderable | undefined
let input: TextareaRenderable | undefined
let progress: TextRenderable | undefined
let modelDisplay: TextRenderable | undefined
let dialog: Dialog | undefined
let draft = ""
let phase = ""
let target = ""
let action = ""
let surface: Surface = "auto"
let tokens: number | undefined
let telemetry = ""
let started = 0
let active = false
let closing = false
let closed = false
let completing: { names: string[]; index: number } | undefined
let maintenance: { kill(): void } | undefined
let terminal = false
let terminalOutput = ""
let handoffPending = false

function t(it: string, en: string) { return status?.language === "en" ? en : it }

function safe(value: unknown) {
  // Terminal output must drop control and bidi characters from observations.
  // oxlint-disable-next-line no-control-regex
  return String(value ?? "").replace(/[\x00-\x09\x0B-\x1F\x7F-\x9F\u202A-\u202E\u2066-\u2069]/g, "").slice(0, 12000)
}

function text(parent: BoxRenderable | ScrollBoxRenderable, content: string, fg = color.text) {
  const element = new TextRenderable(renderer, { content, fg, wrapMode: "word", flexShrink: 0 })
  parent.add(element)
  return element
}

function message(value: string, tone = color.text) {
  if (closing) return
  const entry = { text: safe(value), tone }
  entries.push(entry)
  if (entries.length > 80) entries.shift()
  if (!dialog && scroll) {
    for (const line of welcome) line.destroyRecursively()
    welcome = []
    renderedEntries.push(text(scroll, entry.text, entry.tone))
    if (renderedEntries.length > 80) renderedEntries.shift()?.destroyRecursively()
  }
  updateProgress()
}

function prompt(title: string, body: string, next?: Dialog["next"], secret = false) {
  dialog = { title, body, next, secret, value: "" }
  draw()
}

function updateProgress() {
  if (closing) return
  const label = phase || t("Pronto", "Ready")
  const elapsed = active && started ? `${Math.floor((performance.now() - started) / 1000)} s` : ""
  if (progress) progress.content = [label, target, action, telemetry, tokens == null ? "" : `${tokens} tok`, elapsed]
    .filter(Boolean).join("  ·  ")
}

function draw() {
  if (closing) return
  const theme = status?.theme === "light" ? design.light : status?.theme === "contrast" ? design.contrast : design.dark
  color = theme === design.dark ? darkColor : {
    canvas: theme.background, panel: theme.surface, input: theme.surfaceSecondary, text: theme.textPrimary,
    muted: theme.textSecondary, accent: theme.accent, error: theme.danger,
  }
  root?.destroyRecursively()
  renderedEntries = []
  welcome = []
  input = undefined
  root = new BoxRenderable(renderer, {
    width: "100%", height: "100%", flexDirection: "column", gap: 1,
    paddingTop: 1, paddingX: renderer.width >= 92 ? 3 : 1, backgroundColor: color.canvas,
  })
  renderer.root.add(root)

  const header = new BoxRenderable(renderer, { flexDirection: "row", justifyContent: "space-between", height: 1 })
  const brand = new BoxRenderable(renderer, { flexDirection: "column", alignItems: "center", gap: 0, flexShrink: 0 })
  root.add(brand)
  const wordmark = text(brand, "OPENPILOT.", color.accent)
  if (renderer.height >= 20) text(brand, "Your computer. Your agent.", color.muted)
  root.add(header)
  text(header, [status?.version, renderer.width >= 64 && (status?.native_browser || status?.browser_preference)]
    .filter(Boolean).join(" · "), color.accent)
  const model = status?.model ? `${status.provider} / ${safe(status.model)}` : t("Scegli modello", "Choose model")
  modelDisplay = text(header, `${model.slice(0, Math.max(12, renderer.width - 24))}  ⌃O`, color.muted)
  modelDisplay.onMouseDown = () => interact(selectModel())

  const work = new BoxRenderable(renderer, {
    backgroundColor: color.panel, flexGrow: 1, minHeight: 0, flexDirection: "column", paddingX: 2, paddingY: 1,
  })
  root.add(work)
  const scene = new BoxRenderable(renderer, { flexDirection: "row", alignItems: "center", gap: 2, minHeight: 1 })
  work.add(scene)
  const coreView = renderer.height >= 23 && renderer.width >= 70 && status?.motion.pilot
    ? text(scene, "", color.muted) : undefined
  core.mount(coreView, theme, status?.motion, wordmark)
  progress = text(scene, "", color.accent)
  progress.flexShrink = 1
  updateProgress()
  scroll = new ScrollBoxRenderable(renderer, {
    flexGrow: 1, minHeight: 0, paddingTop: 1, stickyScroll: !dialog,
    stickyStart: dialog ? undefined : "bottom", scrollbarOptions: { visible: false },
  })
  work.add(scroll)
  if (dialog) {
    text(scroll, dialog.title, color.accent)
    text(scroll, `\n${dialog.body}`)
  } else if (entries.length) {
    for (const entry of entries) renderedEntries.push(text(scroll, entry.text, entry.tone))
  } else {
    welcome.push(text(scroll, t("Prova «Apri il browser» oppure «Visita https://example.org».",
      "Try “Open the browser” or “Visit https://example.org”."), color.muted))
  }

  const composer = new BoxRenderable(renderer, {
    flexDirection: "column", backgroundColor: color.input, paddingX: 2, paddingY: 1,
    height: dialog || renderer.height < 18 ? 3 : 5, flexShrink: 0,
  })
  root.add(composer)
  if (dialog?.secret) {
    text(composer, dialog.value ? "•".repeat(Math.min(50, dialog.value.length)) : "API key", color.muted)
  } else if (!dialog || dialog.next) {
    input = new TextareaRenderable(renderer, {
      initialValue: dialog?.value ?? draft, flexGrow: 1, minHeight: 1, width: "100%",
      backgroundColor: color.input, focusedBackgroundColor: color.input,
      textColor: color.text, focusedTextColor: color.text, placeholderColor: color.muted,
      placeholder: dialog ? t("Risposta", "Answer") : t("Scrivi un’attività…", "Enter a task…"),
      onContentChange: () => {
        if (!input) return
        if (dialog) dialog.value = input.plainText
        else draft = input.plainText
      },
    })
    composer.add(input)
    input.focus()
    input.gotoBufferEnd()
  } else {
    text(composer, t("Esc per tornare all’attività", "Esc to return to the task"), color.muted)
  }

  const hints = dialog ? t("Invio Seleziona    Esc Indietro", "Enter Select    Esc Back")
    : t(`Invio ${status?.surface ?? "auto"}   Ctrl+D Schermo   Ctrl+O Modello   Ctrl+P Comandi   Ctrl+C Stop`,
        `Enter ${status?.surface ?? "auto"}   Ctrl+D Screen   Ctrl+O Model   Ctrl+P Commands   Ctrl+C Stop`)
  text(root, hints, color.muted)
}

function notify(method: string, data: Record<string, unknown>) {
  if (closing) return
  switch (method) {
    case "task.phase": {
      const phases: Record<string, [string, string]> = {
        understanding: ["Comprendo la richiesta", "Understanding the request"],
        resolving: ["Cerco la destinazione", "Resolving the destination"],
        initializing: ["Avvio la superficie", "Starting the surface"],
        login: ["Cerco l’accesso", "Finding sign-in"],
      }
      phase = phases[String(data.phase)]?.[status?.language === "en" ? 1 : 0] ?? ""
      core.update(data.phase === "initializing" ? "STARTING" : "PLANNING")
      if (data.surface === "screen" || data.surface === "browser") surface = data.surface
      updateProgress()
      break
    }
    case "model.request": {
      const stages: Record<string, [string, string]> = {
        waiting: ["Attendo il modello", "Waiting for model"],
        generating: ["Generazione", "Generating"],
        retrying: ["Provo un formato compatibile", "Trying a compatible format"],
        benchmark: ["Verifica modello", "Model test"],
      }
      telemetry = stages[String(data.phase)]?.[status?.language === "en" ? 1 : 0] ?? ""
      if (data.phase === "waiting" || data.phase === "generating") core.update("THINKING")
      if (data.phase === "retrying") core.update("RECOVERING")
      if (data.model && modelDisplay) {
        modelDisplay.content = `${safe(data.provider || status?.provider)} / ${safe(data.model)}  ⌃O`
      }
      if (data.phase === "complete" && typeof data.input_tokens === "number"
          && typeof data.output_tokens === "number") {
        tokens = (tokens ?? 0) + data.input_tokens + data.output_tokens
      }
      updateProgress()
      break
    }
    case "browser.state":
      phase = data.opening ? t("Apro il browser", "Opening browser") : ""
      core.update(data.opening ? "BROWSER_CONTROL" : "IDLE")
      updateProgress()
      break
    case "agent.context": {
      try {
        target = data.url ? new URL(String(data.url)).hostname : safe(data.application || data.title)
      } catch {
        target = ""
      }
      updateProgress()
      break
    }
    case "agent.action":
      action = safe(data.reason).split("\n")[0]
      core.update(data.route === "desktop" ? "DESKTOP_CONTROL" : data.route === "browser" ? "BROWSER_CONTROL" : "EXECUTING")
      updateProgress()
      break
    case "agent.confirmation": {
      const id = safe(data.id)
      prompt(t("Conferma azione", "Confirm action"),
        [safe(data.tool), safe(data.action), target, safe(data.reason)].filter(Boolean).join(" · ") + "\n" +
        (data.details && Object.keys(data.details).length ? `${JSON.stringify(data.details, null, 2)}\n` : "") +
        t("Scrivi sì per autorizzare. Invio rifiuta.", "Type yes to approve. Enter declines."),
        async value => {
          await ipc.call("agent.approve", { id, allow: ["sì", "yes"].includes(value.toLowerCase()) })
        },
      )
      if (dialog) dialog.confirmation = id
      break
    }
    case "agent.confirmation_closed":
      if (dialog?.confirmation === data.id) {
        dialog = undefined
        draw()
      }
      break
    case "agent.activity": {
      if (status?.verbose === "off") break
      const event = String(data.event)
      const detail = (data.metadata || {}) as Record<string, unknown>
      const tool = [detail.tool, detail.action].filter(Boolean).map(safe).join(" · ")
      let label = ""
      if (event === "action.started") label = t("Eseguo", "Executing")
      else if (event === "verification.started") {
        label = t("Riesamino l’azione", "Reviewing the action")
        core.update("REVIEWING")
      }
      else if (event === "recovery.started") label = t("Recupero", "Recovering")
      else if (event === "action.completed" && data.status === "verified") label = t("Risultato verificato", "Result verified")
      else if (event === "verification.completed" && data.status === "returned") label = t("Azione da correggere", "Action needs revision")
      else if (status?.verbose === "detailed" && event !== "task.finished") label = event
      if (label) {
        const more = detail.code ? [safe(detail.code), `#${safe(detail.attempt)}`] : []
        message(`  ${[label, tool, ...more, `${safe(data.elapsed)}s`].filter(Boolean).join(" · ")}`, color.muted)
      }
      break
    }
    case "agent.state": {
      const state = String(data.state)
      phase = stateLabels[state]?.[status?.language === "en" ? 1 : 0] ?? ""
      core.update(state === "REPLANNING" ? "PLANNING" : state === "BLOCKED" ? "ERROR" : state)
      if (typeof data.tokens === "number" && data.tokens > 0) tokens = Math.max(tokens ?? 0, data.tokens)
      if (state === "EXECUTING" || state === "VERIFYING") telemetry = ""
      if (["FAILED", "BLOCKED", "COMPLETED", "STOPPED"].includes(state)) {
        active = false
        handoffPending = false
        action = ""
        const counts = [
          t(`Tentativi ${safe(data.actions)}`, `Attempts ${safe(data.actions)}`),
          t(`verificati ${safe(data.verified ?? 0)}`, `verified ${safe(data.verified ?? 0)}`),
          t(`recuperi ${safe(data.recoveries ?? 0)}`, `recoveries ${safe(data.recoveries ?? 0)}`),
        ].join(" · ")
        message(`  ${safe(data.report)}\n  ${counts}\n`, ["FAILED", "BLOCKED"].includes(state) ? color.error : color.text)
      } else if (state === "WAITING_USER") {
        handoffPending = true
        telemetry = ""
        action = ""
        message(safe(data.report), color.accent)
      } else updateProgress()
      break
    }
    case "computer.pointer":
      if (surface === "browser" && !action) {
        action = t("Puntatore attivo", "Pointer active")
        updateProgress()
      }
      break
    case "local.progress":
    case "model.download":
      phase = safe(data.status ?? data.phase ?? t("Scarico il modello", "Downloading model"))
      core.update(data.phase === "starting" ? "CONNECTING" : data.phase === "ready" ? "IDLE" : "LOADING_MODEL")
      updateProgress()
      break
    case "update.progress": {
      const stages: Record<string, [string, string]> = {
        checking: ["Cerco aggiornamenti", "Checking for updates"], downloading: ["Scarico la release", "Downloading release"],
        verifying: ["Verifico i checksum", "Verifying checksums"], installing: ["Installo la release", "Installing release"],
        health_checks: ["Verifico il runtime", "Running health checks"], switching: ["Attivo la release", "Activating the release"],
        complete: ["Aggiornamento completato", "Update complete"],
      }
      phase = stages[String(data.phase)]?.[status?.language === "en" ? 1 : 0] ?? ""
      telemetry = typeof data.received === "number" && typeof data.total === "number" && data.total > 0
        ? `${Math.floor(data.received / data.total * 100)}% · ${safe(data.asset)}` : ""
      core.update(data.phase === "complete" ? "COMPLETED" : "UPDATING")
      updateProgress()
      break
    }
    case "pty.output": {
      const chunk = Buffer.from(String(data.bytes ?? ""), "base64").toString("utf8")
      // The manual shell is untrusted terminal output. Render the printable transcript.
      // oxlint-disable-next-line no-control-regex
      terminalOutput = (terminalOutput + safe(chunk.replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, ""))).slice(-12000)
      if (terminal && dialog?.title === "Terminal") {
        dialog.body = terminalOutput
        draw()
      }
      break
    }
    case "pty.finished":
      terminal = false
      if (dialog?.title === "Terminal") {
        dialog = undefined
        draw()
      }
      break
    case "ipc.closed":
      closed = true
      active = false
      if (!closing) showError(new Error(t("Connessione chiusa. Riavvia openpilot.", "Connection closed. Restart openpilot.")))
      break
  }
}

async function refresh() {
  status = await ipc.call<Status>("agent.status")
  draw()
}

async function selectModel() {
  if (active) {
    message(t("Interrompi l’attività prima di cambiare modello.", "Stop the task before changing model."), color.error)
    return
  }
  prompt(t("Modello", "Model"), t("1  Locale · Ollama\n2  API · Provider o endpoint compatibile",
    "1  Local · Ollama\n2  API · Provider or compatible endpoint"), async value => {
    if (value === "1") await localSetup(ipc, prompt, message, refresh, t)
    else if (value === "2") apiModel()
    else throw new Error(t("Scegli 1 o 2.", "Choose 1 or 2."))
  })
}

function apiModel() {
  const providers = ["openai", "anthropic", "gemini", "openrouter", "groq", "xai", "compatible"]
  prompt(t("Provider API", "API provider"), providers.map((provider, i) => `${i + 1}  ${provider}`).join("\n"),
    async value => {
      const provider = providers[Number(value) - 1] ?? value.toLowerCase()
      if (!providers.includes(provider)) throw new Error(t("Scegli un provider dell’elenco.", "Choose a listed provider."))
      if (provider === "compatible") {
        prompt(t("Endpoint API", "API endpoint"), t("Inserisci l’URL base, ad esempio https://host.example/v1.",
          "Enter the base URL, for example https://host.example/v1."), async endpoint => chooseId(provider, endpoint))
      } else chooseId(provider, "")
    })
}

function chooseId(provider: string, endpoint: string) {
  const current = status?.provider === provider ? status.model : ""
  prompt(t("ID del modello", "Model ID"), current
    ? t(`Invio riusa ${current}.`, `Enter reuses ${current}.`)
    : t("Inserisci l’ID del modello del provider.", "Enter the provider’s model ID."), async value => {
    const model = value || current
    if (!model) throw new Error(t("Inserisci un ID modello.", "Enter a model ID."))
    prompt(t("Chiave API", "API key"),
      t(`Invio seleziona ${model}. Richieste e osservazioni della superficie scelta saranno inviate all’API.\nLa chiave resta nel portachiavi. Lascia vuoto per riusare quella salvata.`,
        `Enter selects ${model}. Task requests and observations from the chosen surface will be sent to the API.\nThe key stays in the keyring. Leave it blank to reuse a saved key.`),
      async secret => {
        await ipc.call("computer.model.set", { config: { provider, model, endpoint }, secret, share_context: true })
        await refresh()
        message(t(`Modello API selezionato · ${model}`, `API model selected · ${model}`), color.accent)
      }, true)
  })
}

async function submit(value: string, destination: Surface) {
  if (active || closed) return
  if (handoffPending) throw new Error(t("Completa l’accesso e usa /resume.", "Finish authentication and use /resume."))
  surface = destination
  active = true
  phase = t("Avvio", "Starting")
  started = performance.now()
  tokens = undefined
  telemetry = ""
  action = target = ""
  message(`› ${value}`, color.accent)
  history.remember(value)
  if (status?.history.persistent) interact(ipc.call("history.remember", { value }))
  try {
    const result = await ipc.call<{ handled?: string; browser_warning?: string; browser_message?: string;
      application?: string; handoff?: boolean }>("objective.submit",
      { objective: value, surface })
    if (result.handled === "browser" || result.handled === "application") {
      active = false
      phase = ""
      handoffPending = Boolean(result.handoff)
      target = safe(result.application)
      core.update(result.handoff ? "WAITING_USER" : result.browser_warning ? "ERROR" : "COMPLETED")
      message(result.browser_warning || result.browser_message || t("  Browser aperto.\n", "  Browser opened.\n"),
        result.browser_warning ? color.error : color.text)
    }
    if (result.handled === "stopped") {
      active = false
      phase = t("Interrotto", "Stopped")
      telemetry = ""
      updateProgress()
    }
  } catch (error) {
    active = false
    phase = ""
    throw error
  }
}

async function stop() {
  if (maintenance) maintenance.kill()
  const current = await ipc.call<Status>("agent.stop")
  if (closing) return
  if (!current.busy && !current.browser_opening && !current.initializing) {
    active = false
    handoffPending = false
    telemetry = ""
    updateProgress()
  }
}

async function close() {
  if (closing) return
  closing = true
  clearInterval(ticking)
  core.dispose()
  if (maintenance) maintenance.kill()
  renderer.destroy()
  await ipc.close()
}

function showError(error: unknown) {
  message(error instanceof Error ? error.message : String(error), color.error)
}

function interact(result: Promise<unknown>) { void result.catch(showError) }
function consume(key: KeyEvent) { key.preventDefault(); key.stopPropagation() }

registerModelCommands(commands, {
  ipc, prompt, t, choose: selectModel, refresh,
  local: () => localSetup(ipc, prompt, message, refresh, t),
})
registerSurfaceCommands(commands, ipc, prompt, message, refresh)
for (const mode of ["auto", "screen"] as const) {
  commands.register({ name: mode, category: "Computer", description: t("Imposta superficie", "Set surface"),
    async run(args) {
      if (args) return submit(args, mode)
      status = await ipc.call<Status>("computer.preferences", { computer_surface: mode })
      draw()
    } })
}
for (const [name, method] of [["context", "computer.context"], ["status", "agent.status"], ["doctor", "system.doctor"],
  ["sessions", "sessions.list"], ["skills", "skills.list"], ["mcp", "mcp.list"]] as const) {
  commands.register({ name, category: "Agent", description: method, async run() {
    prompt(name, JSON.stringify(await ipc.call(method), null, 2))
  } })
}
commands.register({ name: "resume", aliases: ["retry"], category: "Sessions", description: t("Riprendi un’attività", "Resume a task"),
  async run(id) {
    active = true
    started = performance.now()
    try {
      const result = await ipc.call<{ handled?: string; browser_message?: string }>("computer.resume", { id: id || undefined })
      handoffPending = false
      if (result.handled) {
        active = false
        core.update("COMPLETED")
        if (result.browser_message) message(result.browser_message)
      }
    } catch (error) {
      active = false
      updateProgress()
      throw error
    }
  } })
commands.register({ name: "trace", aliases: ["activity", "timeline", "progress", "logs", "debug", "recap", "review"],
  category: "Agent", description: t("Apri la traccia operativa", "Open the activity trace"),
  async run(id) {
    const report = await ipc.call<{ status?: string; activity: Record<string, unknown>[] }>(
      "computer.trace", { id: id || undefined },
    )
    prompt(t("Traccia", "Trace"), [safe(report.status), ...report.activity.map(item =>
      `${safe(item.elapsed)}s · ${safe(item.event)} · ${safe(item.status)} · ${JSON.stringify(item.metadata)}`,
    )].filter(Boolean).join("\n") || t("Nessuna attività registrata.", "No activity recorded."))
  },
})
commands.register({ name: "verify", category: "Agent", usage: "[auto|fast|balanced|thorough]",
  description: t("Configura la revisione", "Set review depth"),
  async run(value) {
    if (value) status = await ipc.call<Status>("computer.preferences", { verification: value })
    message(`  ${t("Profilo di verifica", "Verification profile")} · ${status?.verification || "balanced"}`)
  },
})
commands.register({ name: "verbose", category: "Agent", usage: "[off|normal|detailed]",
  description: t("Imposta i dettagli della traccia in chat", "Set chat activity detail"),
  async run(value) {
    if (value) status = await ipc.call<Status>("computer.preferences", { verbose: value })
    message(`  ${t("Dettagli", "Detail")} · ${status?.verbose || "normal"}`)
  },
})
commands.register({ name: "recheck", category: "Agent", description: t("Ricontrolla l’ultima prova", "Recheck the last evidence"),
  async run() {
    const result = await ipc.call<{ evidence: string; verified: boolean }>("computer.recheck")
    message(`  ${result.verified ? t("Prova confermata", "Evidence confirmed")
      : t("Prova assente", "Evidence missing")} · ${safe(result.evidence)}`)
  },
})
commands.register({ name: "stop", category: "Agent", description: t("Interrompi l’attività", "Stop the task"), run: stop })
commands.register({ name: "pause", category: "Agent", description: "Pause the current task",
  run: async () => { await ipc.call("agent.pause") } })
commands.register({ name: "handoff", category: "Agent", description: "Take control of a browser task", async run() {
  await ipc.call("computer.handoff")
  handoffPending = true
  core.update("WAITING_USER")
  message(t("Accesso richiesto.\nCompleta l’autenticazione nel browser.\nPoi usa /resume.",
    "Login required.\nComplete authentication in your browser.\nPress Resume when ready."))
} })
commands.register({ name: "permissions", category: "Agent", usage: "[readonly|ask|auto|full]", description: "Set session permissions",
  async run(level) {
    const apply = async (confirm?: string) => {
      const rule = await ipc.call<{ level: string }>("computer.permissions", level ? { level, confirm } : {})
      message(`${t("Permessi", "Permissions")} · ${rule.level}`)
    }
    if (level === "full") {
      prompt("Full Access", t("Digita FULL ACCESS per questa sessione.", "Type FULL ACCESS to authorize this session."), apply)
    } else await apply()
  } })
commands.register({ name: "animations", aliases: ["motion"], category: "Interface", usage: "[off|minimal|balanced|cinematic]",
  description: "Set motion profile", async run(profile) {
    const config = profile === "reduce" || profile === "restore" ? { reduced_motion: profile === "reduce" }
      : profile ? { animations: profile } : {}
    status = await ipc.call<Status>("settings.motion", config)
    draw()
    message(`${t("Animazioni", "Animations")} · ${status.motion.profile}`)
  } })
commands.register({ name: "theme", category: "Interface", usage: "[dark|light|contrast|system]", description: "Set the terminal theme",
  async run(theme) {
    if (theme) status = await ipc.call<Status>("settings.motion", { theme })
    draw()
    message(`${t("Tema", "Theme")} · ${status?.theme ?? "dark"}`)
  } })
commands.register({ name: "control", category: "Computer", usage: "[auto|browser|screen]", description: "Select the default task surface",
  async run(value) {
    if (value) status = await ipc.call<Status>("computer.preferences", { computer_surface: value })
    message(`${t("Superficie", "Surface")} · ${status?.surface ?? "auto"}`)
  } })
commands.register({ name: "pointer", category: "Computer", usage: "[on|off]", description: "Use smooth motion in selected Mac windows",
  async run(value) {
    if (value && value !== "on" && value !== "off") throw new Error("Use /pointer on or /pointer off.")
    if (value) status = await ipc.call<Status>("settings.motion", { native_pointer: value === "on" })
    message(`${t("Puntatore", "Pointer")} · ${status?.native_pointer ? "on" : "off"}`)
  } })
commands.register({ name: "speed", category: "Interface", usage: "[0.25–2]", description: "Set motion speed",
  async run(value) {
    if (value) status = await ipc.call<Status>("settings.motion", { motion_speed: Number(value) })
    draw()
    message(`${t("Velocità", "Speed")} · ×${status?.motion.speed ?? 1}`)
  } })
commands.register({ name: "shortcuts", aliases: ["keybinds"], category: "Interface", description: "Show keyboard shortcuts",
  run: () => prompt(t("Scorciatoie", "Shortcuts"), shortcuts.list().join("\n")) })
commands.register({ name: "new", category: "Sessions", description: "Start a new session", async run() {
    status = await ipc.call<Status>("sessions.new")
    history.clear(true)
    entries.length = 0
    phase = target = action = telemetry = draft = ""
    core.update("IDLE")
    draw()
  } })
commands.register({ name: "history", category: "Sessions", usage: "[session|on|off|limit N|clear|QUERY]",
  description: "Search submitted requests", async run(value) {
    if (value === "on" || value === "off" || /^limit \d+$/.test(value)) {
      status = await ipc.call<Status>("history.settings", value.startsWith("limit ")
        ? { history_limit: Number(value.slice(6)) } : { persistent_history: value === "on" })
      await loadHistory()
      message(`${t("Cronologia persistente", "Persistent history")} · ${status.history.persistent ? "on" : "off"} · ${status.history.limit}`)
    } else if (value === "clear") {
      prompt(t("Cancella cronologia", "Clear history"), "CLEAR HISTORY", async confirm => {
        await ipc.call("history.clear", { confirm })
        history.clear()
        message(t("Cronologia input cancellata.", "Input history cleared."))
      })
    } else if (!value) {
      prompt(t("Cerca nella cronologia", "Search input history"), t("Digita una parola o premi Invio per mostrare le richieste.",
        "Enter a search term or press Enter to list requests."), async query => {
        showHistory(history.entries().filter(entry => entry.toLowerCase().includes(query.toLowerCase())))
      })
    } else showHistory(history.entries(value === "session").filter(entry => value === "session" || entry.toLowerCase().includes(value.toLowerCase())))
  } })
function showHistory(items: string[]) {
  prompt(t("Cronologia", "History"), items.map((item, index) => `${index + 1}. ${item}`).join("\n") || t("Nessuna richiesta.", "No requests."), async value => {
    if (!value) return
    const request = items[Number(value) - 1]
    if (request === undefined) throw new Error(t("Scegli il numero di una richiesta.", "Choose a request number."))
    draft = request
    draw()
  })
}
async function loadHistory() {
  const values = await ipc.call<{ entries: string[]; limit: number }>("history.list")
  history.replace(values.entries, values.limit)
}
commands.register({ name: "find", category: "Interface", description: "Find text in the conversation", async run(value) {
  const find = async (query: string) => prompt(t("Risultati", "Matches"), entries.filter(entry =>
    entry.text.toLowerCase().includes(query.toLowerCase())).map(entry => entry.text).join("\n") || "—")
  if (value) await find(value)
  else prompt(t("Cerca nella conversazione", "Find in conversation"), "", find)
} })
commands.register({ name: "export", category: "Sessions", description: "Save the selected session as JSON", async run() {
  const data = await ipc.call("sessions.export")
  prompt(t("Esporta sessione", "Export session"), t("Inserisci il percorso assoluto di un nuovo file .json.",
    "Enter an absolute path for a new .json file."), async path => {
    if (!isAbsolute(path) || !path.endsWith(".json")) throw new Error("Enter an absolute .json path.")
    await writeFile(path, JSON.stringify(data, null, 2) + "\n", { flag: "wx", mode: 0o600 })
    message(path)
  })
} })
commands.register({ name: "fork", category: "Sessions", description: "Fork a recorded session", async run(id) {
  const fork = await ipc.call<{ id: string }>("sessions.fork", { id: id || undefined })
  message(`${t("Sessione", "Session")} · ${fork.id}`)
} })
commands.register({ name: "delete", category: "Sessions", usage: "ID", description: "Delete one session", run(id) {
  if (!id) throw new Error("Choose a session ID from /sessions.")
  prompt(t("Elimina sessione", "Delete session"), `${t("Digita", "Type")} ${id}`, async confirm => {
    const result = await ipc.call<{ deleted: string }>("sessions.delete", { id, confirm })
    message(`${t("Sessione eliminata", "Deleted session")} · ${result.deleted}`)
  })
} })
commands.register({ name: "version", category: "Interface", description: "Show the running version",
  run: () => message(`openpilot. ${status?.version ?? ""}`) })
commands.register({ name: "terminal", category: "Computer", usage: "[ABSOLUTE_PATH]",
  description: "Open a manual POSIX shell", async run(value) {
    if (terminal) return terminalDialog()
    const path = value || process.cwd()
    prompt(t("Apri terminale", "Open terminal"), `${path}\n${t("Digita il percorso per aprire la shell.",
      "Type the path to open the shell.")}`, async confirm => {
      if (confirm !== path) return
      terminalOutput = ""
      await ipc.call("terminal.manual.open", { path, confirm })
      terminal = true
      terminalDialog()
    })
  } })
function terminalDialog() {
  prompt("Terminal", terminalOutput, async value => {
    if (!terminal) return
    await ipc.call("terminal.manual.write", { bytes: Buffer.from(value + "\n").toString("base64") })
    terminalDialog()
  })
}
commands.register({ name: "workspace", category: "Computer", usage: "ABSOLUTE_PATH", description: "Authorize a project directory",
  run(path) {
    if (!isAbsolute(path)) throw new Error("Enter an absolute project directory.")
    prompt("Workspace", `${path}\n${t("Ripeti il percorso per autorizzarlo.", "Repeat the path to authorize this directory.")}`,
      async confirm => {
        if (confirm !== path) return
        const result = await ipc.call<{ workspace: string }>("workspace.select", { path, confirm })
        message(result.workspace)
      })
  } })
commands.register({ name: "engineer", category: "Agent", usage: "TASK", description: "Run a task in the authorized workspace or database",
  async run(objective) {
    if (!objective || active) throw new Error("Enter a task when the agent is idle.")
    active = true
    started = performance.now()
    phase = t("Avvio", "Starting")
    core.update("STARTING")
    message(`› ${objective}`, color.accent)
    try { await ipc.call("engineering.submit", { objective }) }
    catch (error) { active = false; core.update("ERROR"); throw error }
  } })
commands.register({ name: "database", category: "Computer", usage: "[status|playground|schema|disconnect|connect PATH]",
  description: "Inspect a read-only SQLite database", async run(value) {
    const operation = value.split(/\s+/, 1)[0] || "status"
    if (operation === "connect") {
      const path = value.slice(operation.length).trim()
      if (!isAbsolute(path)) throw new Error("Enter an absolute SQLite file path.")
      prompt("SQLite", `${path}\n${t("Ripeti il percorso per autorizzarlo.", "Repeat the path to authorize this file.")}`,
        async confirm => {
          if (confirm === path) prompt("SQLite", JSON.stringify(await ipc.call("database.local", { operation, path, confirm }), null, 2))
        })
    } else prompt("SQLite", JSON.stringify(await ipc.call("database.local", { operation }), null, 2))
  } })
commands.register({ name: "agents", category: "Agent", description: "Show model roles and routing",
  run: async () => prompt("Model roles", JSON.stringify(await ipc.call("routing.get"), null, 2)) })

interface ReleaseOffer {
  installed: string; published_release: string | null; update_available: boolean
  compatible_artifacts?: boolean; changelog?: string; release_url?: string
}
async function applyUpdate(tag: string) {
  if (active || maintenance) return
  active = true
  started = performance.now()
  try {
    const installed = await ipc.call<{ cancelled?: boolean; previous: string; version: string }>("system.update", { confirm: tag })
    if (!installed.cancelled) message(`${installed.previous} → ${installed.version}\n${t("Riavvia con pilot.", "Restart with pilot.")}`)
  } catch (error) {
    phase = t("Aggiornamento interrotto", "Update stopped")
    core.update("ERROR")
    throw error
  } finally {
    active = false
    updateProgress()
  }
}
commands.register({ name: "update", aliases: ["release", "changelog"], category: "Agent",
  usage: "[check|stable|beta|nightly|on|off|offline|online|auto-on|auto-off]",
  description: "Check official releases", async run(value) {
    if (value === "auto-on") {
      prompt(t("Aggiornamenti automatici", "Automatic updates"), `AUTO UPDATE · ${status?.updates.channel ?? "stable"}`,
        async confirm => {
          if (confirm !== "AUTO UPDATE") return
          status = await ipc.call<Status>("settings.updates", { automatic_updates: true, confirm })
          message(t("Installazione automatica attiva.", "Automatic installation enabled."))
        })
      return
    }
    if (value === "auto-off") {
      status = await ipc.call<Status>("settings.updates", { automatic_updates: false })
      message(t("Installazione automatica disattivata.", "Automatic installation disabled."))
      return
    }
    if (["on", "off", "offline", "online", "stable", "beta", "nightly"].includes(value)) {
      const settings = value === "offline" || value === "online" ? { offline: value === "offline" }
        : value === "on" || value === "off" ? { update_checks: value === "on" } : { update_channel: value }
      status = await ipc.call<Status>("settings.updates", settings)
      message(JSON.stringify(status.updates))
      return
    }
    const offer = await ipc.call<ReleaseOffer>("system.update")
    const tag = offer.published_release
    const body = [`${offer.installed} → ${tag ?? "—"}`, offer.changelog, offer.release_url].filter(Boolean).join("\n\n")
    if (value === "check" || !offer.update_available || !offer.compatible_artifacts || !tag) {
      prompt(t("Release ufficiale", "Official release"), body)
      return
    }
    prompt(t("Aggiornamento", "Update"), `${body}\n\n${t("Digita", "Type")} ${tag}`, async confirm => {
      if (confirm === tag) await applyUpdate(tag)
    })
  } })
for (const operation of ["install", "setup", "repair", "uninstall"]) {
  commands.register({ name: operation, category: "Agent", usage: "[lightweight|native|full|developer|cloud-only]",
    description: "Manage the local installation", async run(value) {
      if (active || maintenance) throw new Error("Stop the current task first.")
      const profile = value || "lightweight"
      if (!["lightweight", "native", "full", "developer", "cloud-only"].includes(profile)) throw new Error("Choose an installation profile.")
      const command = [process.env.OPENPILOT_PYTHON ?? "python3", "-m", "openpilot.cli", operation, "--profile", profile]
      const plan = Bun.spawn(command, { stdout: "pipe", stderr: "pipe" })
      const [body, error, code] = await Promise.all([new Response(plan.stdout).text(), new Response(plan.stderr).text(), plan.exited])
      if (code !== 0) throw new Error(safe(error))
      const data = JSON.parse(body) as { activation_link?: string; version?: string; mode?: string }
      const confirmation = operation === "uninstall" ? data.activation_link
        ? `REMOVE ${data.mode} ${data.version}` : `REMOVE ${profile}` : "INSTALL"
      prompt(operation, `${body}\n${t("Digita", "Type")} ${confirmation}`, async value => {
        if (value !== confirmation || active || maintenance) return
        const worker = Bun.spawn([...command, "--apply", "--confirm", value], { stdout: "pipe", stderr: "pipe" })
        maintenance = worker
        active = true
        started = performance.now()
        phase = operation
        core.update("INSTALLING")
        updateProgress()
        try {
          const [output, error, code] = await Promise.all([
            new Response(worker.stdout).text(), new Response(worker.stderr).text(), worker.exited,
          ])
          if (code !== 0) throw new Error(safe(error) || `${operation}: ${code}`)
          core.update("COMPLETED")
          message(safe(output), color.muted)
        } finally {
          maintenance = undefined
          active = false
          phase = ""
          updateProgress()
        }
      })
    } })
}
commands.register({ name: "web", category: "Computer", description: t("Cerca siti pubblici", "Search for public sites"),
  async run(args) {
    if (!["on", "off"].includes(args)) throw new Error("Use /web on or /web off.")
    status = await ipc.call<Status>("computer.preferences", { web_search: args === "on" })
    message(t("Preferenza ricerca aggiornata.", "Search preference updated."))
  } })
commands.register({ name: "exit", category: "Interface", description: t("Esci", "Quit"), run: close })
commands.register({ name: "palette", category: "Interface", description: "Find a slash command", run() {
  prompt(t("Comandi", "Command palette"), t("Cerca un comando o premi Invio per elencarli.",
    "Search for a command or press Enter to list them."), async query => {
    const results = commands.search(query)
    prompt(t("Comandi", "Commands"), results.map((item, index) => `${index + 1}. /${item.name} ${item.usage ?? ""}`)
      .join("\n") || "—", async choice => {
      const item = results[Number(choice) - 1]
      if (item) { draft = `/${item.name} `; draw() }
    })
  })
} })
commands.register({ name: "help", category: "Interface", description: t("Comandi", "Commands"), run: () =>
  prompt(t("Comandi", "Commands"), commands.search("").map(item =>
    `/${item.name} ${item.usage ?? ""}  ${item.description}`).join("\n")) })
const ticking = setInterval(() => { if (active) updateProgress() }, 1000)
ticking.unref?.()

renderer.keyInput.on("keypress", key => {
  const shortcut = shortcuts.action(key)
  if (shortcut !== "complete" && shortcut !== "reverse") completing = undefined
  if (shortcut === "stop" || shortcut === "quit") {
    consume(key)
    interact(shortcut === "stop" ? stop() : close())
    return
  }
  if (shortcut === "escape" && dialog) {
    consume(key)
    dialog = undefined
    draw()
    return
  }
  if (dialog?.secret && shortcut !== "submit") {
    consume(key)
    if (key.name === "backspace") dialog.value = dialog.value.slice(0, -1)
    else if (!key.ctrl && !key.meta && !key.option && key.sequence.length === 1) {
      dialog.value = (dialog.value + key.sequence).slice(0, 4096)
    }
    draw()
    return
  }
  if (shortcut === "earlier" || shortcut === "later") {
    consume(key)
    scroll?.scrollBy(shortcut === "earlier" ? -8 : 8)
    return
  }
  if (!dialog) {
    const actions = {
      palette: "/palette", model: "/model", session: "/new", history: "/history", terminal: "/terminal",
      context: "/context", quick: process.env.OPENPILOT_QUICK_COMMAND || "/palette", find: "/find", export: "/export",
    }
    if (shortcut && Object.hasOwn(actions, shortcut)) {
      consume(key)
      interact(commands.execute(actions[shortcut as keyof typeof actions]))
      return
    }
    if (shortcut === "clear") {
      consume(key)
      entries.length = 0
      draw()
      return
    }
    if (input && ((shortcut === "up" && input.logicalCursor.row === 0)
      || (shortcut === "down" && input.logicalCursor.row === input.lineCount - 1))) {
      const recalled = history.recall(shortcut === "up" ? 1 : -1, input.plainText)
      if (recalled !== undefined) {
        consume(key)
        draft = recalled
        input.setText(draft)
        input.gotoBufferEnd()
        return
      }
    }
    if (input && (shortcut === "complete" || shortcut === "reverse") && /^\/[^\s]*$/.test(input.plainText)) {
      consume(key)
      const direction = shortcut === "complete" ? 1 : -1
      if (!completing) completing = { names: commands.search(input.plainText).map(item => item.name), index: -direction }
      const { names } = completing
      if (names.length) {
        completing.index = (completing.index + direction + names.length) % names.length
        draft = `/${names[completing.index]}`
        input.setText(draft)
        input.gotoBufferEnd()
      }
      return
    }
  }
  if (shortcut === "newline" && input) {
    consume(key)
    input.insertText("\n")
    return
  }
  const screen = shortcut === "screen" && !dialog
  if (!screen && shortcut !== "submit") return
  consume(key)
  if (dialog) {
    const { next } = dialog
    const dialogTerminal = dialog.title === "Terminal"
    const value = dialog.secret ? dialog.value : input?.plainText ?? dialog.value
    dialog = undefined
    draw()
    if (next) interact(next(dialogTerminal ? value : value.trim()))
    return
  }
  const value = (input?.plainText ?? draft).trim()
  if (!value || closed || (active && !value.startsWith("/"))) return
  draft = ""
  input?.setText("")
  if (value.startsWith("/")) interact(commands.execute(value))
  else interact(submit(value, screen ? "screen" : status?.surface ?? "auto"))
})

renderer.keyInput.on("paste", event => {
  if (!dialog?.secret) return
  event.preventDefault()
  event.stopPropagation()
  dialog.value = (dialog.value + new TextDecoder().decode(event.bytes).replace(/[\r\n]/g, "")).slice(0, 4096)
  draw()
})
renderer.on("resize", draw)
process.on("SIGTERM", () => interact(close()))
draw()
await refresh().catch(showError)
await loadHistory().catch(showError)
if (status?.updates.enabled && !status.updates.offline) {
  void ipc.call<ReleaseOffer>("system.update").then(offer => {
    if (offer.update_available) message(t(
      `Aggiornamento disponibile · ${offer.installed} → ${offer.published_release}\nUsa /update.`,
      `Update available · ${offer.installed} → ${offer.published_release}\nRun /update.`,
    ), color.muted)
    if (offer.update_available && offer.compatible_artifacts && offer.published_release
      && status?.updates.auto_install && !status.updates.offline && !dialog) interact(applyUpdate(offer.published_release))
  }).catch(() => undefined)
}
if (process.env.OPENPILOT_START_LOCAL === "1") await localSetup(ipc, prompt, message, refresh, t).catch(showError)
