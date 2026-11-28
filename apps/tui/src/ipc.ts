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

export class Ipc {
  private id = 0
  private process
  private pending = new Map<number, { resolve: (value: unknown) => void; reject: (error: Error) => void }>()

  constructor(notify: Notification, python = process.env.OPENPILOT_PYTHON ?? "python3") {
    this.process = Bun.spawn([python, "-m", "openpilot.ipc"], {
      stdin: "pipe", stdout: "pipe", stderr: "inherit",
    })
    void this.read(notify).catch(() => this.fail())
    void this.process.exited.then(() => {
      this.fail()
      notify("ipc.closed", {})
    })
  }

  private fail() {
    for (const { reject } of this.pending.values()) reject(new Error("Agent connection closed."))
    this.pending.clear()
  }

  private async read(notify: Notification) {
    let buffer = ""
    for await (const chunk of this.process.stdout.pipeThrough(new TextDecoderStream())) {
      buffer += chunk
      if (buffer.length > 20_000_000) throw new Error("Oversized IPC frame")
      let newline = buffer.indexOf("\n")
      while (newline !== -1) {
        const message = JSON.parse(buffer.slice(0, newline)) as Reply
        buffer = buffer.slice(newline + 1)
        newline = buffer.indexOf("\n")
        if (message.version !== 1 || message.jsonrpc !== "2.0") throw new Error("Unsupported IPC version")
        if (message.method) notify(message.method, message.params ?? {})
        if (typeof message.id !== "number") continue
        const handlers = this.pending.get(message.id)
        if (!handlers) continue
        this.pending.delete(message.id)
        if (message.error) handlers.reject(new Error(message.error.message))
        else handlers.resolve(message.result)
      }
    }
  }

  call<T = unknown>(method: string, params: Record<string, unknown> = {}): Promise<T> {
    const id = ++this.id
    return new Promise<T>((resolve, reject) => {
      this.pending.set(id, { resolve: value => resolve(value as T), reject })
      try {
        const stdin = this.process.stdin
        stdin.write(JSON.stringify({ version: 1, jsonrpc: "2.0", id, method, params }) + "\n")
        stdin.flush()
      } catch {
        this.pending.delete(id)
        reject(new Error("Agent connection closed."))
      }
    })
  }

  async close() {
    this.process.stdin.end()
    const timeout = setTimeout(() => this.process.kill(), 3000)
    await this.process.exited
    clearTimeout(timeout)
  }
}
