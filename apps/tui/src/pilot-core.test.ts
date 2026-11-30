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

test("activity is compact, stable in width, and never renders a fake progress bar", () => {
  for (const state of ["THINKING", "RESPONDING", "VERIFYING", "UPDATING", "COMPLETED", "IDLE"] as const) {
    for (const phase of [0, .25, .5, .75, 1, NaN]) {
      const frame = coreFrame(state, phase)
      expect(frame.length).toBe(7)
      expect(frame).not.toContain("\n")
      expect(coreFrame(state, phase, true)).toMatch(/^[ -~]{7}$/)
    }
  }
  expect(coreFrame("THINKING", 0)).not.toEqual(coreFrame("THINKING", .35))
  expect(coreFrame("RESPONDING", 0)).not.toEqual(coreFrame("RESPONDING", .75))
  expect(coreFrame("COMPLETED", 1)).toBe("   ✓   ")
})
