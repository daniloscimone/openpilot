import type { KeyEvent } from "@opentui/core"

const defaults = {
  stop: "ctrl+c", quit: "ctrl+q", palette: "ctrl+p", model: "ctrl+o", session: "ctrl+n",
  history: "ctrl+r", terminal: "ctrl+t", context: "ctrl+b", clear: "ctrl+l", screen: "ctrl+d",
  quick: "ctrl+k", find: "ctrl+f", export: "ctrl+s", escape: "escape", up: "up", down: "down",
  earlier: "pageup", later: "pagedown", complete: "tab", reverse: "shift+tab", submit: "return",
  newline: "shift+return",
}
export type Shortcut = keyof typeof defaults

export class ShortcutManager {
  private bindings = new Map<string, Shortcut>()

  constructor(config = "") {
    for (const [action, keys] of Object.entries(defaults)) this.bindings.set(keys, action as Shortcut)
    this.bindings.set("meta+return", "newline")
    this.bindings.set("meta+p", "palette")
    this.bindings.set("meta+s", "export")
    if (!config) return
    let custom: unknown
    try { custom = JSON.parse(config) } catch { return }
    if (!custom || typeof custom !== "object") return
    for (const [keys, action] of Object.entries(custom)) {
      if (Object.hasOwn(defaults, action) && !["ctrl+c", "escape", "return"].includes(keys)
        && /^(?:(?:ctrl|meta|shift)\+)+(?:[a-z]|return)$/.test(keys)) {
        this.bindings.set(keys, action as Shortcut)
      }
    }
  }

  action(key: KeyEvent) {
    const name = key.name === "enter" ? "return" : key.name
    const keys = [key.ctrl ? "ctrl" : "", key.meta || key.option ? "meta" : "", key.shift ? "shift" : "", name]
      .filter(Boolean).join("+")
    return this.bindings.get(keys)
  }

  list() { return [...this.bindings.entries()].map(([key, action]) => `${key}  ${action}`) }
}
