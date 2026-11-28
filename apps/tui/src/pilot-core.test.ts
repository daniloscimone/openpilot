import { expect, test } from "bun:test"
import { formatDashboard, sparkline, type Stats } from "./dashboard"
import { coreFrame } from "./pilot-core"

test("pilot states animate only through state frames and have ASCII fallbacks", () => {
  expect(coreFrame("OBSERVING", 0)).not.toEqual(coreFrame("OBSERVING", .7))
  expect(coreFrame("PAUSED", 0)).toEqual(coreFrame("PAUSED", .7))
  expect(coreFrame("COMPLETED", 1, true)).not.toContain("✓")
})

test("dashboard renders recorded values and an explicit empty state", () => {
  const stats: Stats = {
    sessions: 0, completed: 0, failed: 0, stopped: 0, tokens: 0, actions: 0, verified: 0,
    duration_seconds: null, cost: null, period: "today", series: [], tools: [],
  }
  expect(formatDashboard(stats, false, true)).toContain("No sessions")
  expect(sparkline([0, 2], true)).toBe(".@")
  expect(formatDashboard({ ...stats, sessions: 1, tokens: 74 }, true, false)).toContain("74")
})
