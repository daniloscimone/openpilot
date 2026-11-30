/** Recall sent requests while preserving the draft at the end of history. */
export class InputHistory {
  private recent: string[] = []
  private saved: string[] = []
  private index = -1
  private draft = ""

  constructor(public limit = 100) {}

  replace(entries: string[], limit: number) {
    this.limit = limit
    this.saved = entries.slice(0, limit)
    this.recent = this.recent.slice(0, limit)
    this.reset()
  }

  remember(value: string) {
    this.reset()
    // Dialogs and slash commands never reach this method. Keep likely secrets out of recall.
    if (!value || /\b(password|passphrase|passwd|token|secret|credential\w*|api[-_ ]?key|chiave api|otp|bearer)\b/i.test(value)
      || /https?:\/\/\S*[?&#=@]|\b[A-Za-z0-9_/+=-]{24,}\b/.test(value)
      || (/^\S+$/.test(value) && !/^(?:https?:\/\/)?[\w-]+\.[a-z.]{2,}(?:\/[\w/.-]*)?$/i.test(value))) return
    this.recent = [value, ...this.recent.filter(item => item !== value)].slice(0, this.limit)
  }

  entries(session = false) {
    return [...new Set(session ? this.recent : [...this.recent, ...this.saved])].slice(0, this.limit)
  }

  recall(direction: -1 | 1, current: string): string | undefined {
    const entries = this.entries()
    const next = this.index + direction
    if (next < -1 || next >= entries.length) return
    if (this.index === -1) this.draft = current
    this.index = next
    return next === -1 ? this.draft : entries[next]
  }

  reset() { this.index = -1; this.draft = "" }

  clear(session = false) {
    this.recent = []
    if (!session) this.saved = []
    this.reset()
  }
}
