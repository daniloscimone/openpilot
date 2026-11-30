interface Reply {
  jsonrpc: "2.0"
  version: 1
  id?: number
  result?: unknown
  error?: { message: string }
  method?: string
  params?: Record<string, unknown>
}

export type Notification = (method: string, params: Record<string, unknown>) => void

const frameLimit = 24 * 1024 * 1024
const timeouts: Record<string, number> = {
  "local.install": 30 * 60_000, "local.pull": 30 * 60_000, "model.install": 30 * 60_000,
  "provider.test": 10 * 60_000, "provider.benchmark": 15 * 60_000,
  "objective.submit": 4 * 60_000, "model.benchmark": 12 * 60_000,
  "system.update": 15 * 60_000,
}

export class Ipc {
  private id = 0
  private process
  private closed = false
  private pending = new Map<number, {
    resolve: (value: unknown) => void; reject: (error: Error) => void; timer: ReturnType<typeof setTimeout>
  }>()

  constructor(notify: Notification, command: string | string[] = process.env.OPENPILOT_PYTHON ?? "python3") {
    this.process = Bun.spawn(typeof command === "string" ? [command, "-m", "openpilot.ipc"] : command, {
      stdin: "pipe", stdout: "pipe", stderr: "inherit",
    })
    void this.read(notify).catch(() => {
      this.fail("Invalid response from the agent. Restart pilot.")
      this.process.stdin.end()
    })
    void this.process.exited.then(() => {
      this.fail()
      this.signal(notify, "ipc.closed", {})
    })
  }

  private fail(reason = "Agent connection closed. Restart pilot.") {
    this.closed = true
    for (const { reject, timer } of this.pending.values()) {
      clearTimeout(timer)
      reject(new Error(reason))
    }
    this.pending.clear()
  }

  private signal(notify: Notification, method: string, params: Record<string, unknown>) {
    try { notify(method, params) } catch {
      // A failed view update must leave the reply reader running.
    }
  }

  private async read(notify: Notification) {
    let buffer = ""
    for await (const chunk of this.process.stdout.pipeThrough(new TextDecoderStream())) {
      buffer += chunk
      let newline = buffer.indexOf("\n")
      while (newline !== -1) {
        if (newline > frameLimit) throw new Error("Oversized IPC frame")
        const message = JSON.parse(buffer.slice(0, newline)) as Reply
        buffer = buffer.slice(newline + 1)
        newline = buffer.indexOf("\n")
        if (message.version !== 1 || message.jsonrpc !== "2.0") throw new Error("Unsupported IPC version")
        if (message.method) this.signal(notify, message.method, message.params ?? {})
        if (typeof message.id !== "number") continue
        const handlers = this.pending.get(message.id)
        if (!handlers) continue
        this.pending.delete(message.id)
        clearTimeout(handlers.timer)
        if (message.error) handlers.reject(new Error(message.error.message))
        else handlers.resolve(message.result)
      }
      if (buffer.length > frameLimit) throw new Error("Oversized IPC frame")
    }
    this.fail()
  }

  call<T = unknown>(method: string, params: Record<string, unknown> = {}): Promise<T> {
    if (this.closed) return Promise.reject(new Error("Agent connection closed. Restart pilot."))
    const id = ++this.id
    return new Promise<T>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id)
        reject(new Error("The agent took too long to reply. Press Ctrl+C to stop the task."))
      }, timeouts[method] ?? 90_000)
      this.pending.set(id, { resolve: value => resolve(value as T), reject, timer })
      try {
        const stdin = this.process.stdin
        stdin.write(JSON.stringify({ version: 1, jsonrpc: "2.0", id, method, params }) + "\n")
        stdin.flush()
      } catch {
        this.pending.delete(id)
        clearTimeout(timer)
        reject(new Error("Agent connection closed."))
      }
    })
  }

  async close() {
    this.process.stdin.end()
    const timeout = setTimeout(() => this.process.kill(), 7500)
    await this.process.exited
    clearTimeout(timeout)
  }
}
