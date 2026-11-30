import type { CommandRegistry } from "./commands"
import type { Ipc } from "./ipc"

type Prompt = (title: string, body: string, next?: (value: string) => Promise<void>) => void

export function registerSurfaceCommands(commands: CommandRegistry, ipc: Ipc, prompt: Prompt,
                                        message: (value: string) => void, refresh: () => Promise<void>) {
  async function show(title: string, method: string, params = {}) {
    prompt(title, JSON.stringify(await ipc.call(method, params), null, 2))
  }
  commands.register({ name: "browser", category: "Computer",
    usage: "[list|auto|default|native|testing|safari|chrome|firefox|brave|opera|opera-gx|edge|chromium]",
    description: "Choose a browser",
    async run(value) {
      if (!value || value === "list") return show("Browsers", "browser.inventory")
      const result = await ipc.call<{ preferred: string }>("browser.preference", { browser: value })
      await refresh()
      message(`Browser · ${result.preferred}`)
    } })
  commands.register({ name: "tabs", category: "Computer", usage: "[use ID]", description: "Select a testing browser tab",
    async run(value) {
      if (!value) return show("Tabs", "browser.tabs")
      const id = /^use\s+(\d+)$/.exec(value)?.[1]
      if (!id) throw new Error("Use /tabs or /tabs use ID.")
      const tab = await ipc.call<{ url: string }>("browser.select_tab", { id: Number(id) })
      message(tab.url)
    } })
  commands.register({ name: "windows", category: "Computer", usage: "[use|inspect|focus ID|move ID X Y WIDTH HEIGHT]",
    description: "Select an open window",
    async run(value) {
      if (!value) return show("Windows", "native.windows")
      const move = /^move\s+(\d+)\s+(-?\d+)\s+(-?\d+)\s+(\d+)\s+(\d+)$/.exec(value)
      if (move) return show("Window", "native.window", { operation: "move", id: Number(move[1]),
        bounds: move.slice(2).map(Number) })
      const [, operation, id] = /^(use|inspect|focus)\s+(\d+)$/.exec(value) ?? []
      if (!id) throw new Error("Use /windows to list visible windows.")
      return show("Window", "native.window", { operation, id: Number(id) })
    } })
  commands.register({ name: "apps", category: "Computer", description: "List installed applications",
    run: () => show("Applications", "native.applications") })
  commands.register({ name: "app", category: "Computer", usage: "[open|switch|inspect|quit NAME]", description: "Manage an application",
    async run(value) {
      if (!value) return commands.execute("/apps")
      const [, operation, name] = /^(open|switch|inspect|quit)\s+(.+)$/.exec(value) ?? []
      if (!name) throw new Error("Use /app open NAME, /app switch NAME or /app inspect NAME.")
      if (operation === "inspect") return show(name, "native.application", { name, operation })
      if (operation === "quit") {
        const app = await ipc.call<{ name: string; pids?: number[] }>("native.application", { name, operation: "inspect" })
        if (app.pids?.length !== 1) throw new Error("Choose an application with one verified running process.")
        const pid = app.pids[0]
        prompt(app.name, `Type QUIT ${pid} to request a normal quit.`, async confirm => {
          if (confirm === `QUIT ${pid}`) return show(app.name, "native.application", { name, operation, pid, confirm })
        })
        return
      }
      const result = await ipc.call<{ browser_message: string }>("native.application", { name, operation })
      message(result.browser_message)
    } })
}
