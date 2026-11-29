import {
  BoxRenderable, type KeyEvent, ScrollBoxRenderable, TextareaRenderable, TextRenderable,
  createCliRenderer,
} from "@opentui/core"
import { CommandRegistry } from "./commands"
import { Ipc } from "./ipc"
import { localSetup } from "./local-setup"
import { registerModelCommands } from "./model-center"

interface Status {
  version: string
  provider: string
  model: string
  language: "it" | "en"
  busy: boolean
  browser_opening: boolean
  initializing: boolean
  surface: Surface
  tokens: number
  verification: string
  verbose: string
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

const color = {
  canvas: "#000000", panel: "#111111", input: "#1E1E20",
  text: "#F5F5F5", muted: "#A5A5A9", accent: "#DEDEE1", error: "#FFAB9C",
}
const stateLabels: Record<string, [string, string]> = {
  OBSERVING: ["Osservo", "Observing"], PLANNING: ["Scelgo l’azione", "Choosing action"],
  EXECUTING: ["In corso", "Working"], VERIFYING: ["Verifico", "Verifying"],
  RECOVERING: ["Recupero", "Recovering"], REPLANNING: ["Aggiorno il piano", "Replanning"],
  WAITING_CONFIRMATION: ["Attendo conferma", "Waiting for approval"],
  BLOCKED: ["Bloccato", "Blocked"], PAUSED: ["In pausa", "Paused"], COMPLETED: ["Completato", "Completed"],
  STOPPED: ["Interrotto", "Stopped"], FAILED: ["Interrotto", "Failed"],
}
const renderer = await createCliRenderer({ exitOnCtrlC: false, useMouse: true, backgroundColor: color.canvas })
const ipc = new Ipc(notify)
const commands = new CommandRegistry()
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
  root.add(header)
  text(header, renderer.width < 58 ? "openpilot." : `openpilot.  ${status?.version ?? ""}`, color.accent)
  const model = status?.model ? `${status.provider} / ${safe(status.model)}` : t("Scegli modello", "Choose model")
  modelDisplay = text(header, `${model.slice(0, Math.max(12, renderer.width - 24))}  ⌃O`, color.muted)
  modelDisplay.onMouseDown = () => interact(selectModel())

  const work = new BoxRenderable(renderer, {
    backgroundColor: color.panel, flexGrow: 1, minHeight: 0, flexDirection: "column", paddingX: 2, paddingY: 1,
  })
  root.add(work)
  progress = text(work, "", color.accent)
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
    welcome.push(text(scroll, "Your computer. Your agent."))
    welcome.push(text(scroll, t("Prova «Apri NetAcad» oppure «Visita https://example.org».",
      "Try “Open NetAcad” or “Visit https://example.org”."), color.muted))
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
      updateProgress()
      break
    case "agent.confirmation": {
      const id = safe(data.id)
      prompt(t("Conferma azione", "Confirm action"),
        `${safe(data.tool)} · ${safe(data.action)} · ${target}\n` +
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
      else if (event === "verification.started") label = t("Riesamino l’azione", "Reviewing the action")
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
      if (typeof data.tokens === "number" && data.tokens > 0) tokens = Math.max(tokens ?? 0, data.tokens)
      if (state === "EXECUTING" || state === "VERIFYING") telemetry = ""
      if (["FAILED", "BLOCKED", "COMPLETED", "STOPPED"].includes(state)) {
        active = false
        action = ""
        const counts = [
          t(`Tentativi ${safe(data.actions)}`, `Attempts ${safe(data.actions)}`),
          t(`verificati ${safe(data.verified ?? 0)}`, `verified ${safe(data.verified ?? 0)}`),
          t(`recuperi ${safe(data.recoveries ?? 0)}`, `recoveries ${safe(data.recoveries ?? 0)}`),
        ].join(" · ")
        message(`  ${safe(data.report)}\n  ${counts}\n`, ["FAILED", "BLOCKED"].includes(state) ? color.error : color.text)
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
      updateProgress()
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
  surface = destination
  active = true
  phase = t("Avvio", "Starting")
  started = performance.now()
  tokens = undefined
  telemetry = ""
  action = target = ""
  message(`› ${value}`, color.accent)
  try {
    const result = await ipc.call<{ handled?: string; browser_warning?: string; browser_message?: string }>("objective.submit",
      { objective: value, surface })
    if (result.handled === "browser") {
      active = false
      phase = ""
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
  const current = await ipc.call<Status>("agent.stop")
  if (closing) return
  if (!current.busy && !current.browser_opening && !current.initializing) {
    active = false
    telemetry = ""
    updateProgress()
  }
}

async function close() {
  if (closing) return
  closing = true
  clearInterval(ticking)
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
for (const mode of ["auto", "browser", "screen"] as const) {
  commands.register({ name: mode, category: "Computer", description: t("Imposta superficie", "Set surface"),
    async run(args) {
      if (args) return submit(args, mode)
      status = await ipc.call<Status>("computer.preferences", { computer_surface: mode })
      draw()
    } })
}
for (const [name, method] of [["context", "computer.context"], ["status", "agent.status"], ["doctor", "system.doctor"],
  ["repair", "system.doctor"], ["update", "system.update"], ["sessions", "sessions.list"]] as const) {
  commands.register({ name, category: "Agent", description: method, async run() {
    prompt(name, JSON.stringify(await ipc.call(method), null, 2))
  } })
}
commands.register({ name: "resume", aliases: ["retry"], category: "Sessions", description: t("Riprendi un’attività", "Resume a task"),
  async run(id) {
    active = true
    started = performance.now()
    try {
      await ipc.call("computer.resume", { id: id || undefined })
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
commands.register({ name: "web", category: "Computer", description: t("Cerca siti pubblici", "Search for public sites"),
  async run(args) {
    if (!["on", "off"].includes(args)) throw new Error("Use /web on or /web off.")
    status = await ipc.call<Status>("computer.preferences", { web_search: args === "on" })
    message(t("Preferenza ricerca aggiornata.", "Search preference updated."))
  } })
commands.register({ name: "exit", category: "Interface", description: t("Esci", "Quit"), run: close })
commands.register({ name: "help", category: "Interface", description: t("Comandi", "Commands"), run: () =>
  prompt(t("Comandi", "Commands"), commands.search("").map(item =>
    `/${item.name} ${item.usage ?? ""}  ${item.description}`).join("\n")) })
const ticking = setInterval(() => { if (active) updateProgress() }, 1000)
ticking.unref?.()

renderer.keyInput.on("keypress", key => {
  if (key.ctrl && ["c", "o", "q", "p"].includes(key.name)) {
    consume(key)
    if (key.name === "c") interact(stop())
    else if (key.name === "o") interact(selectModel())
    else if (key.name === "p") interact(commands.execute("/help"))
    else interact(close())
    return
  }
  if (key.name === "escape" && dialog) {
    consume(key)
    dialog = undefined
    draw()
    return
  }
  if (dialog?.secret && key.name !== "return") {
    consume(key)
    if (key.name === "backspace") dialog.value = dialog.value.slice(0, -1)
    else if (!key.ctrl && !key.meta && !key.option && key.sequence.length === 1) {
      dialog.value = (dialog.value + key.sequence).slice(0, 4096)
    }
    draw()
    return
  }
  if (["pageup", "pagedown"].includes(key.name)) {
    consume(key)
    scroll?.scrollBy(key.name === "pageup" ? -8 : 8)
    return
  }
  const screen = key.ctrl && key.name === "d" && !dialog
  if (!screen && (key.name !== "return" || key.shift)) return
  consume(key)
  if (dialog) {
    const { next } = dialog
    const value = dialog.secret ? dialog.value : input?.plainText ?? dialog.value
    dialog = undefined
    draw()
    if (next) interact(next(value.trim()))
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
if (process.env.OPENPILOT_START_LOCAL === "1") await localSetup(ipc, prompt, message, refresh, t).catch(showError)
