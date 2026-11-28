import { expect, test } from "bun:test"
import { CommandRegistry } from "./commands"

test("palette matches aliases and dispatches arguments", async () => {
  const registry = new CommandRegistry()
  let selected = ""
  registry.register({
    name: "resume", aliases: ["continue"], description: "Resume session", category: "Sessions",
    run: value => { selected = value },
  })
  expect(registry.search("/ctn")[0].name).toBe("resume")
  await registry.execute("/continue example-session")
  expect(selected).toBe("example-session")
  expect(registry.recent).toEqual(["resume"])
  await expect(registry.execute("/unknown")).rejects.toThrow("Unknown command")
})
