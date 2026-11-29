import {
  BoxRenderable, type KeyEvent, ScrollBoxRenderable, TextareaRenderable, TextRenderable,
  createCliRenderer,
} from "@opentui/core"
import { Ipc } from "./ipc"
import { localSetup } from "./local-setup"

interface Status {
  version: string
  provider: string
  model: string
  language: "it" | "en"
  busy: boolean
  browser_opening: boolean
}
interface Dialog {
  title: string
  body: string
  next?: (value: string) => Promise<void>
  secret: boolean
  value: string
}
interface Entry { text: string; tone: string }
type Surface = "browser" | "screen"

const color = {
  canvas: "#101719", panel: "#192428", input: "#223136",
  text: "#EDF4F0", muted: "#A4B9B7", accent: "#7AFFC9", error: "#FFAB9C",
}
const stateLabels: Record<string, [string, string]> = {
  OBSERVING: ["Osservo", "Observing"], PLANNING: ["Scelgo l’azione", "Choosing action"],
  EXECUTING: ["In corso", "Working"], VERIFYING: ["Verifico", "Verifying"],
  RECOVERING: ["Riprovo", "Retrying"], COMPLETED: ["Completato", "Completed"],
  STOPPED: ["Interrotto", "Stopped"], FAILED: ["Interrotto", "Failed"],
}
const renderer = await createCliRenderer({ exitOnCtrlC: false, useMouse: true, backgroundColor: color.canvas })
const ipc = new Ipc(notify)
const entries: Entry[] = []
let status: Status | undefined
let root: BoxRenderable | undefined
let scroll: ScrollBoxRenderable | undefined
let input: TextareaRenderable | undefined
let progress: TextRenderable | undefined
let dialog: Dialog | undefined
let draft = ""
let phase = ""
let target = ""
let action = ""
let surface: Surface = "browser"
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
  entries.push({ text: safe(value), tone })
  if (entries.length > 80) entries.shift()
  draw()
}

function prompt(title: string, body: string, next?: Dialog["next"], secret = false) {
  dialog = { title, body, next, secret, value: "" }
  draw()
}

function updateProgress() {
  if (active && surface === "screen") {
    if (progress) progress.content = t("Schermo · In corso", "Screen · Working")
    return
  }
  const label = phase || t("Pronto", "Ready")
  if (progress) progress.content = [label, target, action].filter(Boolean).join("  ·  ")
}

function draw() {
  if (closing) return
  root?.destroyRecursively()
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
  const modelLabel = text(header, `${model.slice(0, Math.max(12, renderer.width - 24))}  ⌃O`, color.muted)
  modelLabel.onMouseDown = () => interact(selectModel())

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
    for (const entry of entries) text(scroll, entry.text, entry.tone)
  } else {
    text(scroll, t("Che cosa vuoi aprire o fare?", "What would you like to open or do?"))
    text(scroll, t("Prova «Apri NetAcad» oppure «Visita https://example.org».",
      "Try “Open NetAcad” or “Visit https://example.org”."), color.muted)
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
    : t("Invio Browser   Ctrl+D Schermo   Ctrl+O Modello   Ctrl+C Stop   Ctrl+Q Esci",
        "Enter Browser   Ctrl+D Screen   Ctrl+O Model   Ctrl+C Stop   Ctrl+Q Quit")
  text(root, hints, color.muted)
}

function notify(method: string, data: Record<string, unknown>) {
  switch (method) {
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
    case "agent.state": {
      const state = String(data.state)
      phase = stateLabels[state]?.[status?.language === "en" ? 1 : 0] ?? ""
      if (["FAILED", "COMPLETED", "STOPPED"].includes(state)) {
        active = false
        action = ""
        message(`  ${safe(data.report)}\n`, state === "FAILED" ? color.error : color.text)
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
  action = target = ""
  message(`› ${value}`, color.accent)
  try {
    const result = await ipc.call<{ handled?: string; browser_warning?: string }>("objective.submit",
      { objective: value, surface })
    if (result.handled === "browser") {
      active = false
      phase = ""
      message(result.browser_warning || t("  Browser aperto.\n", "  Browser opened.\n"),
        result.browser_warning ? color.error : color.text)
    }
  } catch (error) {
    active = false
    phase = ""
    throw error
  }
}

async function stop() {
  if (active) {
    const current = await ipc.call<Status>("agent.stop")
    if (!current.busy && !current.browser_opening) {
      active = false
      updateProgress()
    }
  }
}

async function close() {
  if (closing) return
  closing = true
  renderer.destroy()
  await ipc.close()
}

function showError(error: unknown) {
  message(error instanceof Error ? error.message : String(error), color.error)
}

function interact(result: Promise<unknown>) { void result.catch(showError) }
function consume(key: KeyEvent) { key.preventDefault(); key.stopPropagation() }

renderer.keyInput.on("keypress", key => {
  if (key.ctrl && ["c", "o", "q"].includes(key.name)) {
    consume(key)
    if (key.name === "c") interact(stop())
    else if (key.name === "o") interact(selectModel())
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
  if (!value || active || closed) return
  draft = ""
  if (value === "/exit") interact(close())
  else if (value === "/model") interact(selectModel())
  else interact(submit(value, screen ? "screen" : "browser"))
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
