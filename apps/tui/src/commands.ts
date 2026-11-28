export interface Command {
  name: string
  aliases?: string[]
  description: string
  category: "Agent" | "Computer" | "Models" | "Sessions" | "Interface"
  usage?: string
  run(args: string): Promise<void> | void
}

export class CommandRegistry {
  private entries = new Map<string, Command>()
  readonly recent: string[] = []

  register(command: Command) {
    for (const name of [command.name, ...(command.aliases ?? [])]) {
      if (this.entries.has(name)) throw new Error(`Duplicate command /${name}`)
      this.entries.set(name, command)
    }
  }

  remove(name: string) {
    const command = this.entries.get(name)
    if (command) for (const key of [command.name, ...(command.aliases ?? [])]) this.entries.delete(key)
  }

  has(name: string) { return this.entries.has(name) }

  search(input: string) {
    const query = input.toLowerCase().replace(/^\//, "")
    return [...new Set(this.entries.values())].map(command => {
      const labels = [command.name, ...(command.aliases ?? [])]
      const score = Math.min(...labels.map(name => fuzzy(query, name)))
      return { command, score }
    }).filter(item => Number.isFinite(item.score)).sort((a, b) =>
      a.score - b.score || a.command.name.localeCompare(b.command.name)).map(item => item.command)
  }

  async execute(line: string) {
    const [, name, args = ""] = /^\/(\S+)(?:\s+([\s\S]+))?$/.exec(line) ?? []
    const command = this.entries.get(name)
    if (!command) throw new Error("Unknown command. Use /help.")
    const position = this.recent.indexOf(command.name)
    if (position >= 0) this.recent.splice(position, 1)
    this.recent.unshift(command.name)
    await command.run(args.trim())
  }
}

function fuzzy(query: string, name: string) {
  if (name === query || name.startsWith(query)) return 0
  let from = 0
  let score = 1
  for (const char of query) {
    const index = name.indexOf(char, from)
    if (index < 0) return Infinity
    score += index - from
    from = index + 1
  }
  return score
}
