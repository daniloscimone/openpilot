import {
  ASCIIFontRenderable, BoxRenderable, createCliRenderer, createTimeline, getTimelineEngine, EmbeddedTerminalRenderable, ImageRenderable, MarkdownRenderable,
  ScrollBoxRenderable, SyntaxStyle, TextRenderable, TextareaRenderable, type KeyEvent,
} from "@opentui/core"
import { CommandRegistry, type Command } from "./commands"
import { Ipc } from "./ipc"
import { localSetup } from "./local-setup"
import { formatDashboard, periods, type Period, type Stats } from "./dashboard"
import { PilotCore, type Motion } from "./pilot-core"
import { tokens } from "../../../packages/design-system"

interface Status {
  version: string
  provider: string
  model: string
  state: string
  busy: boolean
  selected?: string
  language: string
  theme: keyof Pick<typeof tokens, "dark" | "light" | "contrast"> | "system"
  motion: Motion
  tokens: number
  rules: Record<string, string>
  scope: {
    mode: string
    level: string
    window?: number
    monitor?: number
    workspace?: string
    browser_url?: string
    cloud_context: boolean
    auto_execute: boolean
  }
}

type Overlay = {
  title: string
  body: string
  next?: (value: string) => Promise<void>
  secret?: boolean
  value?: string
}

const palettes = (theme: typeof tokens.dark) => ({
  bg: theme.background, pane: theme.surface, fg: theme.textPrimary, dim: theme.textSecondary,
  border: theme.border, accent: theme.accent, warn: theme.warning,
})
let colors = palettes(tokens.dark)
let theme = tokens.dark
let intro = false
let introView: TextRenderable | undefined
let introTimeline: ReturnType<typeof createTimeline> | undefined
let currentVisual = "IDLE"
let dashboardPeriod: Period | undefined
let dashboardFlight = 0
let status: Status
let context: Record<string, unknown> = {}
let screen: Uint8Array | undefined
let confirmation: Record<string, unknown> | undefined
let overlay: Overlay | undefined
let palette: { query: string; index: number } | undefined
let sidebar = true
let terminalVisible = false
let manual = false
let manualFocus = false
let manualFrames: Uint8Array[] = []
let embedded: EmbeddedTerminalRenderable | undefined
let terminalOutput = ""
let activity: string[] = []
let conversation: string[] = []
let recentSessions = ""
let permissionStatus = ""
let draft = ""
let closing = false
let browserOpening = false

const renderer = await createCliRenderer({ exitOnCtrlC: false, useMouse: true, backgroundColor: colors.bg })
const syntax = SyntaxStyle.fromStyles({
  keyword: { fg: "#a9a4f8" }, string: { fg: "#79c6a1" }, comment: { fg: "#859bbb" },
  number: { fg: "#d4a675" },
}, renderer.nativeScene)
const pilot = new PilotCore(renderer)
const registry = new CommandRegistry()
const customNames: string[] = []
const ipc = new Ipc(notify)
let panel: BoxRenderable | undefined
let edit: TextareaRenderable | undefined
let scroll: ScrollBoxRenderable | undefined
let timeline: TextRenderable | undefined
let terminalText: TextRenderable | undefined
let terminalScroll: ScrollBoxRenderable | undefined
let topStatus: TextRenderable | undefined
let sideDetails: TextRenderable | undefined

function safe(value: unknown) {
  // oxlint-disable-next-line eslint/no-control-regex -- strip controls from untrusted UI text.
  return String(value ?? "").replace(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g, "")
}
function pretty(value: unknown) { return JSON.stringify(value, null, 2) }
function t(it: string, en: string) { return status?.language === "en" ? en : it }

function log(message: unknown) {
  activity = [...activity, safe(message)].slice(-80)
  if (timeline) timeline.content = activity.slice(-9).join("\n")
}
function message(value: unknown) {
  conversation = [...conversation, safe(value)].slice(-50)
  draw()
  scroll?.scrollBy(100000)
}
function prompt(title: string, body: string, next?: Overlay["next"], secret = false) {
  if (confirmation) throw new Error(t("Risolvi la conferma in corso.", "Resolve the pending approval."))
  overlay = { title, body, next, secret, value: "" }
  draw()
}
function text(parent: BoxRenderable | ScrollBoxRenderable, value: string, fg = colors.fg) {
  const view = new TextRenderable(renderer, { content: value, fg, width: "100%", wrapMode: "word" })
  parent.add(view)
  return view
}
function section(parent: BoxRenderable, title: string, grow = 0) {
  const box = new BoxRenderable(renderer, {
    title, titleAlignment: "left", borderStyle: "rounded", borderColor: colors.border,
    paddingX: 1, backgroundColor: colors.pane, flexDirection: "column", flexGrow: grow, minHeight: 0,
  })
  parent.add(box)
  return box
}

function details() {
  if (!status) return ""
  const files = Array.isArray(context.files) ? context.files.slice(0, 5).join(" · ") : ""
  return [`${t("Modalità", "Mode")}  ${status.scope.mode}`,
    `${t("Permessi", "Permissions")}  ${status.scope.level === "full" ? "FULL ACCESS" : status.scope.level}`,
    `${t("Sorgenti", "Sources")}  ${Array.isArray(context.sources) ? context.sources.join(", ") : "—"}`,
    `${t("Finestra", "Window")}  ${context.title || status.scope.window || "—"}`,
    `${t("Browser", "Browser")}  ${context.url || status.scope.browser_url || "—"}`,
    `Workspace  ${status.scope.workspace || "—"}`, files, permissionStatus,
    recentSessions ? `\n${t("Sessioni recenti", "Recent sessions")}\n${recentSessions}` : "",
  ].filter(Boolean).join("\n")
}
function updateStatus() {
  if (!status) return
  if (topStatus) {
    const visual = tokens.states[currentVisual as keyof typeof tokens.states]
    const stateLabel = visual ? visual[status.language === "en" ? 0 : 1] : status.state
    topStatus.content = ` openpilot.  ${status.version}   ${stateLabel}   ${status.provider}/${status.model || "—"}   ${status.scope.mode}   ${status.scope.level === "full" ? "FULL ACCESS" : status.scope.level}   ${status.tokens} tokens`
  }
  if (sideDetails) sideDetails.content = details()
}

function draw() {
  if (closing) return
  if (edit && !overlay && !palette && !confirmation) draft = edit.plainText
  pilot.mount(undefined, theme, status?.motion)
  if (panel) panel.destroyRecursively()
  introView = undefined
  timeline = terminalText = topStatus = sideDetails = undefined
  embedded = undefined
  scroll = terminalScroll = undefined
  panel = new BoxRenderable(renderer, {
    width: "100%", height: "100%", backgroundColor: colors.bg, paddingX: 1, paddingY: 1,
    gap: 1, flexDirection: "column",
  })
  renderer.root.add(panel)
  topStatus = text(panel, " openpilot.", colors.accent)
  const main = new BoxRenderable(renderer, { flexGrow: 1, flexDirection: "row", gap: 1, minHeight: 0 })
  panel.add(main)
  const left = new BoxRenderable(renderer, { flexGrow: 1, flexBasis: 0, flexDirection: "column", minHeight: 0, gap: 1 })
  main.add(left)
  const chat = section(left, confirmation ? t("Conferma richiesta", "Approval required") : "openpilot.", 1)
  scroll = new ScrollBoxRenderable(renderer, { flexGrow: 1, minHeight: 0, stickyScroll: true,
    stickyStart: "bottom", scrollbarOptions: { visible: true } })
  chat.add(scroll)
  if (confirmation) {
    const action = confirmation.action as Record<string, unknown>
    const data = confirmation.details as Record<string, unknown>
    text(scroll, `${safe(action.kind)} · ${safe(action.risk)}\n${safe(action.reason)}\n\n${t("Target", "Target")}\n${pretty(action.target)}\n\n${t("Risultato atteso", "Expected result")}\n${pretty(action.expected)}`, colors.warn)
    if (Array.isArray(data.argv)) text(scroll, `\nARGV\n${data.argv.map(part => pretty(part)).join("\n")}\n\nCWD  ${safe(data.cwd)}\n${safe(data.effects)}`)
    if (data.diff) text(scroll, `\n${safe(data.diff)}`)
    if (action.text && !data.diff) text(scroll, `\n${t("Testo", "Text")}\n${safe(action.text)}`)
    if (Array.isArray(action.keys) && action.keys.length) text(scroll, `\n${pretty(action.keys)}`)
    if (action.destination) text(scroll, `\n${t("Destinazione", "Destination")}\n${pretty(action.destination)}`)
    scroll.scrollTo(0)
  } else if (overlay) {
    text(scroll, overlay.title, colors.accent)
    text(scroll, overlay.body)
  } else if (palette) {
    const matches = registry.search(palette.query).slice(0, 12)
    text(scroll, t("Comandi", "Commands"), colors.accent)
    matches.forEach((item, index) => text(scroll!,
      `${index === palette?.index ? "›" : " "} /${item.name}${item.usage ? " " + item.usage : ""}  ·  ${item.description}`,
      index === palette?.index ? colors.accent : colors.fg))
    if (!matches.length) text(scroll, t("Nessun comando.", "No matching command."))
  } else {
    if (!conversation.length) {
      if (intro) introView = text(scroll, "┌───┐\n  ◇\n└───┘", colors.accent)
      else if (renderer.width > 68 && !process.env.OPENPILOT_ASCII) scroll.add(new ASCIIFontRenderable(renderer, { text: "openpilot.", font: "tiny", color: colors.accent }))
      else text(scroll, "openpilot.", colors.accent)
      text(scroll, "Your computer. Your agent.")
      text(scroll, t("\nScrivi «Apri il browser» o «Visita example.org».\nUsa /local per Ollama o /provider per un’API.", "\nType “Open the browser” or “Visit example.org”.\nUse /local for Ollama or /provider for an API."), colors.dim)
    }
    conversation.forEach(item => text(scroll!, item))
    if (screen && !process.env.OPENPILOT_ASCII) scroll.add(new ImageRenderable(renderer, {
      source: screen, width: "100%", height: 16, fit: "fit", protocol: "auto",
      onError: () => log(t("Anteprima non disponibile.", "Preview unavailable.")),
    }))
  }

  if (manual && !overlay && !palette && !confirmation) {
    const term = section(left, t("Terminale manuale", "Manual terminal"), 2)
    embedded = new EmbeddedTerminalRenderable(renderer, {
      flexGrow: 1, width: "100%", minHeight: 0, maxScrollback: 800, selectable: true,
      onData: (data, source) => {
        if (source === "input") interaction(ipc.call("terminal.pty.write", { bytes: Buffer.from(data).toString("base64") }))
      },
      onTerminalResize: (columns, rows) => {
        interaction(ipc.call("terminal.pty.resize", { columns, rows }))
      },
    })
    term.add(embedded)
    manualFrames.forEach(frame => embedded?.write(frame))
  } else if (terminalVisible && !confirmation) {
    const term = section(left, t("Processi", "Processes"), 1)
    terminalScroll = new ScrollBoxRenderable(renderer, { flexGrow: 1, minHeight: 0, stickyScroll: true, stickyStart: "bottom" })
    term.add(terminalScroll)
    terminalText = text(terminalScroll, terminalOutput || t("Nessun processo in questa sessione.", "No process in this session."))
  }
  if (sidebar && renderer.width >= 80) {
    const right = new BoxRenderable(renderer, { width: renderer.width >= 120 ? 36 : 28, flexDirection: "column", gap: 1, minHeight: 0 })
    main.add(right)
    if (status?.motion.pilot && !confirmation && !overlay && !palette && renderer.height >= 24) {
      const core = section(right, "Pilot Core")
      core.height = 7
      pilot.mount(text(core, "", colors.accent), theme, status.motion)
    }
    sideDetails = text(section(right, t("Contesto", "Context"), 1), details(), colors.dim)
    timeline = text(section(right, t("Attività", "Activity"), 1), activity.slice(-9).join("\n"), colors.dim)
  }
  edit = undefined
  const entry = section(panel, confirmation ? t("Decisione", "Decision") : overlay?.title ?? t("Istruzioni", "Instructions"))
  entry.height = confirmation || overlay || palette || manualFocus ? 3 : 5
  if (manualFocus && embedded) {
    text(entry, t("Ctrl+T torna alle istruzioni   Ctrl+Shift+C chiude il terminale", "Ctrl+T returns to instructions   Ctrl+Shift+C closes the terminal"), colors.dim)
    embedded.focus()
  } else if (confirmation) {
    text(entry, t("Shift+A approva una volta   D rifiuta   Esc ferma la task   PgUp/PgDn scorri", "Shift+A allow once   D deny   Esc stop task   PgUp/PgDn scroll"), colors.warn)
  } else if (overlay?.secret) {
    text(entry, overlay.value?.length ? "•".repeat(Math.min(overlay.value.length, 80)) : t("Chiave API oppure Invio per saltare", "API key or Enter to skip"))
  } else {
    const initialValue = palette ? palette.query : overlay ? overlay.value ?? "" : draft
    edit = new TextareaRenderable(renderer, {
      initialValue, height: overlay || palette ? 1 : 3, width: "100%",
      placeholder: palette ? t("Cerca un comando", "Find a command") : overlay ? "" : "Tell me what to do with your computer...",
      backgroundColor: colors.pane, focusedBackgroundColor: colors.pane, textColor: colors.fg,
      focusedTextColor: colors.fg, placeholderColor: colors.dim,
      onContentChange: () => {
        if (palette && edit && edit.plainText !== palette.query) {
          palette.query = edit.plainText
          palette.index = 0
          queueMicrotask(draw)
        }
      },
    })
    entry.add(edit)
    edit.focus()
    edit.gotoBufferEnd()
  }
  text(panel, t("Ctrl+P Comandi   Invio Invia   Ctrl+T Processi   Ctrl+B Contesto   Ctrl+C Stop",
    "Ctrl+P Commands   Enter Send   Ctrl+T Processes   Ctrl+B Context   Ctrl+C Stop"), colors.dim)
  updateStatus()
}

function updateTerminal(value: string) {
  terminalOutput = (terminalOutput + safe(value)).slice(-65536)
  if (terminalText) terminalText.content = terminalOutput
}

function transferProgress(line: string) {
  if (topStatus) topStatus.content = ` openpilot.  ${line}`
  log(line)
}

function notify(method: string, data: Record<string, unknown>) {
  switch (method) {
    case "browser.state":
      browserOpening = data.opening === true
      if (browserOpening) transferProgress(t("Apertura del browser… · Ctrl+C per annullare", "Opening browser… · Ctrl+C to cancel"))
      else updateStatus()
      break
    case "local.progress":
      transferProgress(`Ollama · ${Math.round(Number(data.received) / Number(data.total) * 100)}%`)
      break
    case "model.download": {
      const total = Number(data.total)
      const progress = total > 0 ? ` · ${Math.round(Number(data.completed ?? 0) / total * 100)}%` : ""
      transferProgress(`${safe(data.model)} · ${safe(data.status)}${progress}`)
      break
    }
    case "model.routed":
      log(`${safe(data.role)} · ${safe(data.provider)}/${safe(data.model)}`)
      break
    case "agent.visual":
      currentVisual = safe(data.state)
      pilot.update(currentVisual)
      updateStatus()
      break
    case "agent.state":
      if (status) {
        status.state = safe(data.state)
        status.tokens = Number(data.tokens)
        status.busy = !["COMPLETED", "FAILED", "STOPPED", "IDLE"].includes(status.state)
        status.selected = safe(data.session)
      }
      updateStatus()
      if (data.report && ["COMPLETED", "FAILED", "STOPPED"].includes(safe(data.state))) message(data.report)
      if (dashboardPeriod) void showDashboard(dashboardPeriod).catch(reportError)

      break
    case "agent.context":
      context = data
      if (sideDetails) sideDetails.content = details()
      break
    case "agent.notice":
      message(data.text)
      break
    case "agent.action":
      log(`${safe(data.kind)} · ${safe(data.reason)}`)
      break
    case "action.result":
      log(data.verified ? t("Azione verificata.", "Action verified.") : safe(data.detail))
      break
    case "agent.plan": {
      const content = (Array.isArray(data.steps) ? data.steps : []).map((step, index) => `${index + 1}. ${safe(step)}`).join("\n")
      draw()
      scroll?.add(new MarkdownRenderable(renderer, { content, syntaxStyle: syntax, fg: colors.fg }))
      scroll?.scrollBy(100000)
      break
    }
    case "agent.confirmation":
      if (edit) draft = edit.plainText
      confirmation = data
      overlay = palette = undefined
      draw()
      break
    case "agent.confirmation_closed":
      confirmation = undefined
      draw()
      break
    case "pty.started":
      manual = manualFocus = true
      manualFrames = []
      draw()
      break
    case "pty.output": {
      const dataBytes = new Uint8Array(Buffer.from(safe(data.bytes), "base64"))
      manualFrames = [...manualFrames, dataBytes].slice(-256)
      embedded?.write(dataBytes)
      break
    }
    case "pty.finished":
      manual = manualFocus = false
      manualFrames = []
      message(`Terminal · exit ${safe(data.exit_code)}`)
      break
    case "terminal.started":
      updateTerminal(`\n${pretty(data.argv)}\n${safe(data.cwd)} · ${safe(data.permission)}\n`)
      break
    case "terminal.output":
      updateTerminal(safe(data.text))
      break
    case "terminal.finished":
      updateTerminal(`\n[${data.timed_out ? "timeout" : "exit " + safe(data.exit_code)} · ${safe(data.duration)}s]\n`)
      break
    case "ipc.closed":
      if (!closing) message(t("Connessione all’agente chiusa. Riavvia pilot.", "Agent connection closed. Restart pilot."))
  }
}

async function refresh() {
  status = await ipc.call<Status>("agent.status")
  theme = tokens[status.theme === "system" ? (renderer.themeMode === "light" ? "light" : "dark") : status.theme]
  colors = palettes(theme)
  renderer.setBackgroundColor(colors.bg)
  for (const item of customNames.splice(0)) registry.remove(item)
  const custom = await ipc.call<{ name: string; description: string }[]>("custom.list")
  for (const item of custom) {
    if (registry.has(item.name)) continue
    customNames.push(item.name)
    command(item.name, item.description, "Agent", async args => {
      const { instructions } = await ipc.call<{ instructions: string }>("custom.preview", { name: item.name, args })
      prompt("/" + item.name, instructions + "\n\n" + t("Digita RUN per eseguire.", "Type RUN to execute."), async value => {
        if (value === "RUN") await ipc.call("custom.run", { name: item.name, args, confirmed_text: instructions })
      })
    }, "[arguments]")
  }
  draw()
}
async function call(method: string, params: Record<string, unknown> = {}, title = method) {
  const result = await ipc.call(method, params)
  prompt(title, pretty(result))
  return result
}
async function scope(values: Record<string, unknown>) {
  await ipc.call("scope.set", values)
  context = {}
  await refresh()
}
function required(value: string, usage: string) {
  if (!value.trim()) throw new Error(`Usage: ${usage}`)
  return value.trim()
}
function command(name: string, description: string, category: Command["category"], run: Command["run"],
                 usage?: string, aliases?: string[]) {
  registry.register({ name, description, category, run, usage, aliases })
}

command("help", "Help and shortcuts", "Interface", () => prompt("openpilot.",
  registry.search("").map(c => `/${c.name} ${c.usage ?? ""}   ${c.description}`).join("\n")), undefined, ["commands"])
command("update", "Check official GitHub releases", "Interface", async () => { await call("system.update") })
command("doctor", "Check runtime and permissions", "Interface", async () => { await call("system.doctor") })
command("version", "Show the version", "Interface", () => message(`openpilot. ${status.version}`))
command("exit", "Close OpenPilot", "Interface", close)
command("clear", "Clear this view", "Interface", () => { conversation = []; screen = undefined; draw() })
command("theme", "Set the theme", "Interface", async value => {
  await ipc.call("settings.set", { theme: required(value, "/theme light|dark|contrast|system") }); await refresh()
}, "light|dark|contrast|system")
function finishIntro() {
  if (introTimeline) {
    introTimeline.pause()
    getTimelineEngine(renderer).unregister(introTimeline)
    introTimeline = undefined
  }
  if (intro) { intro = false; draw() }
}

function animateIntro() {
  const config = status.motion
  if (!config.startup || config.reduced || config.profile === "off" || process.env.OPENPILOT_ASCII) return
  intro = true
  draw()
  const render = { reveal: 0 }
  const duration = tokens.motion.startup / config.speed
  introTimeline = createTimeline({ duration, autoplay: false, frameRate: 16, onComplete: finishIntro }, renderer)
  introTimeline.add(render, {
    reveal: 9, duration, ease: "outQuad",
    onUpdate: () => {
      if (introView) introView.content = "┌───┐  " + "openpilot".slice(0, Math.floor(render.reveal)) + "\n  ◇\n└───┘"
    },
  }, 0)
  introTimeline.play()
}

async function showDashboard(period: Period) {
  const request = ++dashboardFlight
  const stats = await ipc.call<Stats>("dashboard.stats", { period })
  if (request !== dashboardFlight || confirmation || dashboardPeriod !== period) return
  prompt("Dashboard", formatDashboard(stats, status.language !== "en", Boolean(process.env.OPENPILOT_ASCII)))
}

command("dashboard", "Chart recorded session activity", "Interface", async arg => {
  const period = (arg || "today") as Period
  if (!periods.includes(period)) throw new Error("Usage: /dashboard session|today|week|month|all")
  dashboardPeriod = period
  await showDashboard(period)
}, "[session|today|week|month|all]", ["stats"])
command("animations", "Set the motion profile", "Interface", async value => {
  if (!value) return prompt(t("Animazioni", "Animations"), pretty(status.motion))
  const [key, setting] = value.split(/\s+/)
  const toggles: Record<string, string> = { startup: "startup_animation", pilot: "pilot_core", dashboard: "dashboard_animation" }
  if (toggles[key]) {
    if (!["on", "off"].includes(setting)) throw new Error("Choose on or off.")
    await ipc.call("settings.set", { [toggles[key]]: setting === "on" })
  } else if (key === "speed" || key === "fps") {
    await ipc.call("settings.set", { [key === "speed" ? "motion_speed" : "terminal_fps"]: Number(setting) })
  } else {
    await ipc.call("settings.set", { animations: key })
  }
  await refresh()
}, "[minimal|balanced|cinematic|off|speed|fps|startup|pilot|dashboard]")
command("motion", "Apply reduced motion", "Interface", async value => {
  if (!["reduce", "normal"].includes(value)) throw new Error("Usage: /motion reduce|normal")
  await ipc.call("settings.set", { reduced_motion: value === "reduce" })
  await refresh()
}, "reduce|normal")
command("language", "Set the language", "Interface", async value => {
  await ipc.call("settings.set", { language: required(value, "/language it|en") }); await refresh()
}, "it|en")
command("keybinds", "Show shortcuts and configure Emergency Stop", "Interface", async value => {
  if (value) {
    await ipc.call("settings.set", { emergency_modifiers: value })
    await refresh()
    return
  }
  const settings = await ipc.call<{ emergency_modifiers: string }>("settings.get")
  prompt(t("Scorciatoie", "Shortcuts"), "Ctrl+P palette · Ctrl+N new · Ctrl+L clear · Ctrl+O models\nCtrl+T terminal · Ctrl+B sidebar · Ctrl+R sessions\nEnter send · Shift+Enter newline · Ctrl+C stop\nEmergency Stop: " + settings.emergency_modifiers + "+Esc")
}, "[cmd-alt-shift|ctrl-alt-shift]")
command("settings", "Inspect settings", "Interface", async () => { await call("settings.get") })
command("logs", "Show activity", "Interface", () => prompt(t("Attività", "Activity"), activity.join("\n")))
command("status", "Show agent state", "Agent", async () => { await call("agent.status") }, undefined, ["tasks"])
command("tools", "List available tools", "Agent", async () => { await call("tools.list") })
command("pause", "Pause the agent", "Agent", async () => { await ipc.call("agent.pause"); await refresh() })
command("stop", "Stop the agent and its process", "Agent", async () => { await ipc.call("agent.stop"); await refresh() })
command("cost", "Show reported AI usage", "Agent", async () => { await call("agent.cost") }, undefined, ["tokens"])
command("plan", "Prepare a read-only plan", "Agent", async value => {
  await start(required(value, "/plan <goal>"), "agent.plan")
}, "<goal>")
command("execute", "Run the reviewed plan", "Agent", () => prompt(t("Esegui piano", "Run plan"),
  t("Digita ESEGUI per avviare la task.", "Type RUN to start the task."), async value => {
    if (value === t("ESEGUI", "RUN")) await ipc.call("agent.execute")
  }))
command("mode", "Set the operation mode", "Agent", async value => { await scope({ mode: required(value, "/mode hybrid|browser|desktop|coding") }) }, "hybrid|browser|desktop|coding")
command("auto", "Set automatic execution", "Agent", async value => {
  if (!["on", "off"].includes(value)) throw new Error("Usage: /auto on|off")
  await scope({ auto_execute: value === "on" })
}, "on|off")
command("permissions", "Inspect, grant or revoke scope", "Agent", async value => {
  if (!value) return prompt(t("Permessi", "Permissions"), pretty({ scope: status.scope, rules: status.rules }))
  if (value.startsWith("rule ")) {
    const [, tool, decision] = value.split(/\s+/)
    if (!tool || !decision) throw new Error("Usage: /permissions rule <tool> <allow|ask|deny|clear>")
    await ipc.call("scope.rule", { tool, decision })
    return refresh()
  }
  if (value === "revoke") { await ipc.call("scope.revoke"); return refresh() }
  if (value === "full") {
    const data = await ipc.call<{ challenge: string; scope: unknown }>("scope.full")
    return prompt("Full Access", `Type FULL ACCESS to apply it to this scope.\n${pretty(data.scope)}`, async confirmation => {
      await ipc.call("scope.full", { confirmation, challenge: data.challenge })
      await refresh()
    })
  }
  if (value === "cloud") {
    return prompt(t("Contesto cloud", "Cloud context"), t("Digita CLOUD per inviare il contesto autorizzato al modello.", "Type CLOUD to send authorized context to the model."), async value => {
      if (value === "CLOUD") await scope({ cloud_context: true })
    })
  }
  await scope({ level: value })
}, "readonly|ask|auto|full|cloud|revoke")
command("context", "Inspect current context", "Computer", async () => { await call("context.get") })
command("screen", "Capture the authorized source", "Computer", async () => {
  const { png, ...snapshot } = await ipc.call<{ png: string }>("context.screen")
  screen = new Uint8Array(Buffer.from(png, "base64"))
  context = snapshot
  message(t("Schermata acquisita.", "Screenshot captured."))
})
command("windows", "List or authorize a window", "Computer", async value => {
  if (value) await scope({ window: Number(value), monitor: null })
  else await call("desktop.windows")
}, "[id]", ["apps"])
command("app", "Select a window by application", "Computer", async value => {
  const name = required(value, "/app <application>")
  const list = await ipc.call<{ id: number; app: string; title: string }[]>("desktop.windows")
  const matches = list.filter(item => item.app.toLowerCase() === name.toLowerCase())
  if (matches.length !== 1) return prompt(name, pretty(matches))
  await scope({ window: matches[0].id, monitor: null })
}, "<application>")
command("monitor", "List or authorize a monitor", "Computer", async value => {
  if (value) await scope({ monitor: Number(value), window: null })
  else await call("desktop.monitors")
}, "[id]")
command("browser", "Open the browser or select a tab", "Computer", async value => {
  if (value === "close") await ipc.call("browser.close")
  else if (value === "tabs") {
    const tabs = await ipc.call<{ id: number; url: string; selected: boolean }[]>("browser.tabs")
    prompt(t("Schede del browser", "Browser tabs"),
      tabs.map(tab => `${tab.id}. ${tab.selected ? "• " : ""}${safe(tab.url)}`).join("\n")
      + "\n\n" + t("Digita il numero della scheda da affidare all’agente.", "Enter the tab number to give the agent control."),
      async input => {
        if (!input) return
        await ipc.call("browser.use", { tab: Number(input) })
        await refresh()
      })
    return
  } else if (value.startsWith("use ")) {
    await ipc.call("browser.use", { tab: Number(value.slice(4).trim()) })
  } else {
    const result = await ipc.call<{ browser_warning?: string }>("browser.open", {
      url: required(value, "/browser <url>|tabs|use <id>|close"),
    })
    if (result.browser_warning)
      message(t("La pagina non si è caricata. Il browser è aperto. Riprova o apri il sito a mano.", result.browser_warning))
  }
  await refresh()
}, "<url>|tabs|use <id>|close")
command("workspace", "Authorize an absolute directory", "Computer", async value => { await scope({ workspace: required(value, "/workspace <absolute path>") }) }, "<path>")
command("files", "Browse authorized files", "Computer", async value => { await call("workspace.list", { path: value || "." }) }, "[path]")
command("terminal", "Toggle process output or open a manual shell", "Computer", async args => {
  if (!args) {
    if (manual) manualFocus = !manualFocus
    else terminalVisible = !terminalVisible
    draw()
    return
  }
  if (args === "close") { await ipc.call("terminal.pty.close"); return }
  const [operation, shell = "default"] = args.split(/\s+/)
  if (operation !== "open") throw new Error("Usage: /terminal open [default|bash|zsh|fish]")
  prompt(t("Apri terminale manuale", "Open manual terminal"),
    t("La shell avrà i permessi del tuo utente. Digita OPEN per aprirla.", "The shell runs with your OS user's access. Type OPEN to open it."), async confirm => {
      await ipc.call("terminal.pty.open", { confirm, shell })
    })
}, "[open [shell]|close]")
command("local", "Set up local AI", "Models", () => localSetup(ipc, prompt, message, refresh, t))

command("provider", "Configure a provider", "Models", value => {
  const [provider, model, endpoint = ""] = value.split(/\s+/)
  if (!provider || !model) return prompt(t("Provider AI", "AI provider"),
    "ollama · openai (chatgpt) · anthropic (claude) · gemini\ngroq · xai (grok) · openrouter · compatible\n/provider <provider> <model> [endpoint]\n/models · /model test")
  const save = async (secret: string) => {
    await ipc.call("provider.set", { config: { provider, model, endpoint }, secret })
    await refresh()
    message(t("Provider salvato. Usa /model test per provare la connessione.", "Provider saved. Use /model test to check the connection."))
  }
  if (provider === "ollama" && !endpoint) return save("")
  prompt(t("Chiave API", "API key"), `${provider} · ${model}`, save, true)
}, "<provider> <model> [endpoint]", ["connect"])
command("models", "List provider models", "Models", async () => { await call("provider.models") })
command("model", "Select or test the model", "Models", async value => {
  if (!value) {
    const models = await ipc.call<string[]>("provider.models")
    return prompt(t("Modelli", "Models"), models.join("\n") + "\n\n/model <name>")
  }
  if (value.startsWith("install ") || value.startsWith("remove ")) {
    const [operation, model] = value.split(/\s+/)
    const preview = operation === "install" ? await ipc.call("model.install.plan", { model }) : { model }
    return prompt("Ollama", pretty(preview) + "\n\nType the model tag to confirm.", async confirm => {
      await call("model." + operation, { model, confirm })
    })
  }
  if (value === "info" || value === "benchmark") { await call("provider." + value); return }
  if (value === "test" || value === "test vision") { await call("provider.test", { image: value.endsWith("vision") }); return }
  const settings = await ipc.call<{ reasoning: Record<string, unknown> }>("settings.get")
  await ipc.call("provider.set", { config: { ...settings.reasoning, model: value } })
  await refresh()
}, "[name|test|test vision|info|benchmark|install <tag>|remove <tag>]")
command("attach", "Attach a local file to the session", "Computer", async path => {
  await call("attachments.add", { path: required(path, "/attach <path>") })
  await refresh()
}, "<path>")
command("images", "List session attachments", "Computer", async () => { await call("attachments.list") }, undefined, ["documents", "media"])
command("formats", "List supported file handlers", "Computer", async () => { await call("formats.list") })
command("preview", "Open a preview window", "Computer", async value => {
  const id = required(value, "/preview <id|name|screen>")
  await ipc.call("preview.open", id === "screen" ? { source: "screen" } : { id })
  message(t("Finestra di anteprima aperta.", "Preview window opened."))
}, "<id|name|screen>", ["image"])
command("detach", "Remove a session attachment", "Computer", async id => {
  await call("attachments.remove", { id: required(id, "/detach <id|name>") })
  screen = undefined
  await refresh()
}, "<id|name>")
command("ocr", "Read text in an image", "Computer", async id => { await call("attachments.ocr", { id: required(id, "/ocr <id|name>") }) }, "<id|name>")
command("compare", "Compare normalized image previews", "Computer", async value => {
  const [first, second] = value.split(/\s+/)
  if (!first || !second) throw new Error("Usage: /compare <first-id> <second-id>")
  await call("attachments.compare", { first, second })
}, "<first-id> <second-id>")
command("convert", "Save a converted copy in the workspace", "Computer", value => {
  const match = /^(\S+)\s+(.+)$/.exec(value)
  if (!match) throw new Error("Usage: /convert <id> <new relative path>")
  const [, id, path] = match
  prompt(t("Converti immagine", "Convert image"), `Output: ${path}\nType the path to confirm.`, async confirm => {
    await call("attachments.convert", { id, path, confirm })
  })
}, "<id> <new path>")
command("vision", "Test the selected vision model", "Models", async value => {
  await call("provider.test", value ? { profile: value, image: true } : { image: true })
}, "[profile]")
command("hardware", "Inspect hardware and local tools", "Computer", async () => { await call("hardware.get") }, undefined, ["system", "resources", "performance", "dependencies"])
command("routing", "Choose local and cloud model policy", "Models", async value => {
  if (!value) return void await call("routing.get")
  if (value.startsWith("profile ")) return void await call("routing.set", { resource_profile: value.slice(8).trim() })
  await call("routing.set", { routing_policy: value })
}, "[automatic|local-only|local-first|cloud-only|manual|profile]", ["router", "model-router"])
command("offline", "Use only loopback AI endpoints", "Models", async () => {
  await call("routing.set", { routing_policy: "local-only" })
})
command("providers", "Manage named provider profiles", "Models", async value => {
  if (!value || value === "list") return void await call("routing.get")
  const [action, name, provider, model, endpoint = ""] = value.split(/\s+/)
  if (action === "role" && provider) return void await call("provider.profile", { name, role: provider })
  if (action === "test") return void await call("provider.test", { profile: name, image: provider === "vision" })
  if (action === "remove" && name) {
    return prompt("Provider", "Type the profile name to remove it.", async remove => {
      await call("provider.profile", { name, remove })
    })
  }
  if (action !== "add" || !name || !provider || !model)
    throw new Error("Usage: /providers add <name> <provider> <model> [endpoint]")
  const save = async (secret: string) => { await call("provider.profile", { name, config: { provider, model, endpoint }, secret }) }
  if (provider === "ollama") return save("")
  prompt(t("Chiave API", "API key"), name, save, true)
}, "[list|add|remove|role|test]")
command("db", "Connect a read-only database", "Computer", async value => {
  if (value === "playground") return void await call("database.playground")
  if (value === "adapters") return void await call("database.adapters")
  if (!value) return void await call("database.status")
  await call("database.connect", { path: value })
  await refresh()
}, "[path|playground|adapters]", ["database", "connect-db", "connections", "db-health"])
command("disconnect-db", "Close the database connection", "Computer", async () => { await call("database.disconnect") })
command("db-playground", "Open a temporary SQLite fixture", "Computer", async () => { await call("database.playground") })
command("schema", "Inspect SQLite tables, columns and relations", "Computer", async () => {
  await call("database.schema")
}, undefined, ["tables", "indexes", "relations"])
command("query", "Run one read-only SQLite query", "Computer", async sql => {
  const result = await ipc.call<{ columns: string[]; rows: unknown[][]; truncated: boolean; elapsed_seconds: number }>(
    "database.query", { sql: required(sql, "/query <SQL>") },
  )
  const cells = result.rows.map(row => row.map(item => safe(item ?? "NULL").replaceAll("\n", " ").slice(0, 36)))
  const widths = result.columns.map((column, index) => Math.min(36, Math.max(column.length, ...cells.map(row => row[index].length))))
  const header = result.columns.map((column, i) => column.slice(0, widths[i]).padEnd(widths[i])).join(" │ ")
  const table = [header, widths.map(width => "─".repeat(width)).join("─┼─"),
    ...cells.map(row => row.map((cell, i) => cell.padEnd(widths[i])).join(" │ "))].join("\n")
  prompt("SQLite", table + `\n\n${result.rows.length}${result.truncated ? "+" : ""} rows · ${result.elapsed_seconds}s`)
}, "<SQL>", ["sql"])
command("explain", "Show a SQLite query plan", "Computer", async sql => {
  await call("database.explain", { sql: required(sql, "/explain <SQL>") })
}, "<SQL>")
command("cancel-query", "Cancel the active database query", "Computer", async () => { await call("database.cancel") })
command("mcp", "Manage explicitly configured MCP servers", "Computer", async input => {
  const [operation, name, tool, ...parts] = input.split(/\s+/)
  if (!operation || operation === "list" || operation === "status") return void await call("mcp.list")
  if (operation === "add") {
    const config = JSON.parse(required(input.slice(3).trim(), "/mcp add <JSON>"))
    const preview = await ipc.call<{ name: string }>("mcp.add", { config })
    return prompt("MCP", pretty(preview) + "\n\nType the server name to save.", async confirm => {
      await call("mcp.add", { config, confirm })
    })
  }
  const server = required(name ?? "", "/mcp <operation> <server>")
  if (operation === "tools" || operation === "reconnect") return void await call("mcp.tools", { name: server })
  if (operation === "disable") return void await call("mcp.disable", { name: server })
  if (operation === "enable" || operation === "remove") {
    const preview = await ipc.call<{ name: string }[]>("mcp.list")
    const details = preview.find(item => item.name === server)
    if (!details) throw new Error("MCP server not found.")
    return prompt("MCP", pretty(details) + "\n\n" + (operation === "enable" ?
      "The process runs with your OS user's access. Type the server name to enable." :
      "Type the server name to remove."), async confirm => {
      await call("mcp." + operation, { name: server, confirm })
    })
  }
  if (operation === "call") {
    const selected = required(tool ?? "", "/mcp call <server> <tool> [JSON]")
    const args = JSON.parse(parts.join(" ") || "{}")
    return prompt("MCP", pretty({ server, tool: selected, arguments: args }) + "\n\nType the tool name to call.", async confirm => {
      await call("mcp.call", { name: server, tool: selected, arguments: args, confirm })
    })
  }
  throw new Error("Usage: /mcp list|add|enable|disable|remove|tools|call")
}, "[list|add|enable|disable|remove|tools|call]")
command("skills", "Browse or install local skills", "Interface", async value => {
  const [operation, ...parts] = value.split(/\s+/)
  const arg = parts.join(" ")
  if (!operation || operation === "list" || operation === "search")
    return void await call("skills.list", { query: arg })
  if (operation === "info") return void await call("skills.info", { name: required(arg, "/skills info <name>") })
  if (operation !== "install") throw new Error("Usage: /skills list|search|info|install")
  const path = required(arg, "/skills install <absolute directory>")
  const preview = await ipc.call<{ name: string }>("skills.install", { path })
  prompt(t("Installa skill", "Install skill"), pretty(preview) + "\n\n" + t("Digita il nome per installare.", "Type the name to install."), async confirm => {
    await call("skills.install", { path, confirm })
  })
}, "[list|search|info|install]")
command("skill", "Select a skill for the next task", "Agent", async name => {
  await call("skills.select", { name: required(name, "/skill <name>") })
}, "<name>")
command("compact", "Summarize recorded evidence for resume", "Sessions", async id => {
  await call("sessions.compact", { id })
}, "[id]")
command("new", "Start a new session", "Sessions", async () => {
  await ipc.call("sessions.new"); conversation = []; terminalOutput = ""; await refresh()
})
command("sessions", "List or search sessions", "Sessions", async query => { await call("sessions.list", { query }) }, "[query]", ["history"])
command("resume", "Resume a paused or saved session", "Sessions", async id => {
  await ipc.call("agent.resume", id ? { id } : {}); await refresh()
}, "[id]", ["continue"])
command("fork", "Fork a saved session", "Sessions", async id => { await call("sessions.fork", { id }); await refresh() }, "[id]")
command("delete", "Delete a session after confirmation", "Sessions", id => {
  const target = required(id || status.selected || "", "/delete <id>")
  prompt(t("Elimina sessione", "Delete session"), `Type ${target} to delete this session.`, async confirm => {
    await call("sessions.delete", { id: target, confirm })
  })
}, "[id]")
command("rename", "Rename the selected session", "Sessions", async title => {
  await call("sessions.rename", { title: required(title, "/rename <title>") })
}, "<title>")
command("recap", "Inspect a saved session", "Sessions", async id => { await call("sessions.recap", { id }) }, "[id]")
command("export", "Show a session as JSON", "Sessions", async id => { await call("sessions.export", { id }) }, "[id]")
for (const name of ["undo", "redo"]) {
  command(name, `${name === "undo" ? "Undo" : "Redo"} a file checkpoint`, "Sessions", async id => {
    const preview = await ipc.call<{ checkpoint: number; diff: string }>(`sessions.${name}`, { id })
    prompt(name, `${preview.diff}\n\nType ${name} to apply.`, async consent => {
      if (consent === name) await call(`sessions.${name}`, { id, confirm: preview.checkpoint })
    })
  }, "[id]")
}

async function start(objective: string, method = "objective.submit") {
  const result = await ipc.call<{ handled?: string; browser_warning?: string; continuation_error?: string }>(method, { objective })
  message(`› ${objective}`)
  if (result.handled === "browser") {
    context = {}
    message(result.browser_warning || t("Browser aperto.", "Browser opened."))
    if (result.continuation_error) message(result.continuation_error)
  }
  await refresh()
}
function reportError(error: unknown) {
  overlay = palette = undefined
  message(error instanceof Error ? error.message : safe(error))
}
function interaction(action: Promise<unknown>) { void action.catch(reportError) }
async function close() {
  if (closing) return
  closing = true
  finishIntro()
  pilot.dispose()
  syntax.destroy()
  renderer.destroy()
  await ipc.close()
}
function consume(key: KeyEvent) { key.preventDefault(); key.stopPropagation() }
renderer.keyInput.on("keypress", key => {
  if (intro) finishIntro()
  if (manualFocus && embedded) {
    if (key.ctrl && key.name === "t") {
      consume(key); manualFocus = false; draw()
    } else if (key.ctrl && key.shift && key.name === "c") {
      consume(key); interaction(ipc.call("terminal.pty.close"))
    }
    return
  }
  if (["pageup", "pagedown"].includes(key.name)) {
    consume(key); (terminalVisible && !confirmation ? terminalScroll : scroll)?.scrollBy(key.name === "pageup" ? -8 : 8); return
  }
  if (key.ctrl && key.name === "c") {
    consume(key)
    if (confirmation || status?.busy || browserOpening) interaction(ipc.call("agent.stop"))
    else message(t("Nessuna attività in corso. Usa /exit per uscire.", "No task is running. Use /exit to quit."))
    return
  }
  if (confirmation) {
    if (!key.ctrl && !key.meta && !key.option &&
        (key.name === "escape" || key.name === "d" || (key.name === "a" && key.shift))) {
      consume(key)
      interaction(key.name === "escape" ? ipc.call("agent.stop") : ipc.call("agent.approve", {
        id: confirmation.id, allow: key.name === "a",
      }))
    }
    return
  }
  if (key.name === "escape") {
    consume(key); dashboardPeriod = undefined; overlay = palette = undefined; draw(); return
  }
  if (overlay?.secret) {
    consume(key)
    if (key.name === "return") {
      const { next, value = "" } = overlay
      overlay = undefined
      if (next) interaction(next(value))
      draw()
    } else if (key.name === "backspace") {
      overlay.value = overlay.value?.slice(0, -1)
      draw()
    } else if (!key.ctrl && !key.meta && !key.option && key.sequence.length === 1) {
      overlay.value = (overlay.value ?? "").concat(key.sequence).slice(0, 4096)
      draw()
    }
    return
  }
  if (palette && ["up", "down", "tab"].includes(key.name)) {
    consume(key)
    const matches = registry.search(palette.query).slice(0, 12)
    if (key.name === "tab" && matches[palette.index]) palette.query = matches[palette.index].name
    else palette.index = Math.max(0, Math.min(matches.length - 1, palette.index + (key.name === "up" ? -1 : 1)))
    draw(); return
  }
  if (key.ctrl && ["p", "n", "l", "o", "t", "b", "r"].includes(key.name)) {
    consume(key)
    if (key.name === "p") {
      if (edit && !overlay && !palette) draft = edit.plainText
      overlay = undefined
      palette = palette ? undefined : { query: "", index: 0 }
      draw()
    } else if (key.name === "b") { sidebar = !sidebar; draw() }
    else {
      const commands: Record<string, string> = { n: "/new", l: "/clear", o: "/model", t: "/terminal", r: "/sessions" }
      interaction(registry.execute(commands[key.name]))
    }
    return
  }
  if (key.name !== "return" || (key.shift && !overlay && !palette)) return
  consume(key)
  const value = edit?.plainText.trim() ?? ""
  if (palette) {
    const choice = registry.search(palette.query)[palette.index]
    palette = undefined
    if (choice?.usage) { draft = `/${choice.name} `; if (edit) edit.setText(draft); draw() }
    else if (choice) { draw(); interaction(registry.execute(`/${choice.name}`)) }
    else draw()
  } else if (overlay) {
    const next = overlay.next
    dashboardPeriod = undefined
    overlay = undefined
    if (edit) edit.setText(draft)
    draw()
    if (next) interaction(next(value))
  } else if (value) {
    draft = ""
    edit?.setText("")
    interaction(value.startsWith("/") ? registry.execute(value) : start(value))
  }
})
renderer.on("resize", draw)
renderer.on("blur", () => pilot.focus(false))
renderer.on("focus", () => pilot.focus(true))
renderer.keyInput.on("paste", event => {
  if (!overlay?.secret) return
  event.preventDefault()
  event.stopPropagation()
  const value = new TextDecoder().decode(event.bytes)
  overlay.value = ((overlay.value ?? "") + value.replace(/[\r\n]/g, "")).slice(0, 4096)
  draw()
})
process.on("SIGTERM", () => interaction(close()))
draw()
try {
  await refresh()
  animateIntro()
  const diagnostics = await ipc.call<{ macos_permissions: { screen: boolean; accessibility: boolean } }>("system.doctor")
  permissionStatus = `Screen ${diagnostics.macos_permissions.screen ? "✓" : "—"}  AX ${diagnostics.macos_permissions.accessibility ? "✓" : "—"}`
  const recent = await ipc.call<{ id: string; title: string }[]>("sessions.list")
  recentSessions = recent.slice(0, 3).map(item => `${item.id} ${safe(item.title)}`).join("\n")
  updateStatus()
  if (process.env.OPENPILOT_START_LOCAL === "1")
    await registry.execute("/local")
} catch (error) {
  reportError(error)
}
