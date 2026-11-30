import { expect, test } from "bun:test"
import { InputHistory } from "./input-history"
import { ShortcutManager } from "./shortcuts"

test("recall restores the multiline draft, deduplicates and skips credentials", () => {
  const history = new InputHistory(4)
  history.replace(["Visit example.org"], 4)
  history.remember("Open Finder")
  history.remember("Use password = a-private-value")
  history.remember("Open Finder")
  expect(history.recall(1, "First line\nDraft")).toBe("Open Finder")
  expect(history.recall(1, "Open Finder")).toBe("Visit example.org")
  expect(history.recall(1, "Visit example.org")).toBeUndefined()
  expect(history.recall(-1, "Visit example.org")).toBe("Open Finder")
  expect(history.recall(-1, "Open Finder")).toBe("First line\nDraft")
  expect(history.entries(true)).toEqual(["Open Finder"])
})

test("custom shortcuts preserve emergency stop and expose terminal fallbacks", () => {
  const shortcuts = new ShortcutManager('{"ctrl+c":"quit","ctrl+j":"model"}')
  expect(shortcuts.list()).toContain("ctrl+c  stop")
  expect(shortcuts.list()).toContain("ctrl+j  model")
  expect(shortcuts.list()).toContain("meta+return  newline")
})
