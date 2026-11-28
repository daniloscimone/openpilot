import { motion } from "motion/react"
import { tokens } from "../../../packages/design-system"
import { symbol } from "../../../packages/design-system/branding"
import type { State } from "./types"

const active = new Set<State>([
  "OBSERVING", "ANALYZING", "PLANNING", "EXECUTING", "TYPING",
  "NAVIGATING", "TERMINAL_RUNNING", "VERIFYING", "RECOVERING",
])
const terminal = new Set<State>(["COMPLETED", "FAILED", "STOPPED", "PAUSED", "WAITING_CONFIRMATION", "WAITING_PERMISSION"])

export function PilotCore({ state, label, animated, speed, cinematic }: {
  state: State; label: string; animated: boolean; speed: number; cinematic: boolean
}) {
  const move = animated && active.has(state)
  const semantic = tokens.states[state][2]
  const duration = (state === "VERIFYING" ? 1.8 : 1.25) / speed
  return <section className={`core-panel core-${state.toLowerCase()}`} aria-labelledby="pilot-heading">
    <div className="core-header"><span id="pilot-heading">Pilot Core</span><span aria-live="polite" className={`tone-${semantic}`}>{label}</span></div>
    <svg className="core-geometry" viewBox="0 0 340 230" aria-hidden="true">
      <defs><pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
        <path d="M20 0H0V20" fill="none" stroke="var(--border)" strokeWidth=".6"/>
      </pattern></defs>
      <rect x="0" y="0" width="340" height="230" fill="url(#grid)" opacity=".6"/>
      <path d="M18 42V20h22m260 0h22v22M18 188v22h22m260 0h22v-22M170 24v182M49 115h242"
        stroke="var(--border)" vectorEffect="non-scaling-stroke" fill="none"/>
      <circle cx="170" cy="115" r="69" fill="none" stroke="var(--border)"/>
      <motion.circle cx="170" cy="115" r="58" fill="none" stroke="currentColor" opacity=".44"
        strokeDasharray="3 7" initial={false} animate={move ? { rotate: [0, 55, 120] } : { rotate: 0 }}
        style={{ transformOrigin: "170px 115px" }} transition={{ duration: move ? duration : 0, repeat: move ? Infinity : 0, ease: "linear" }}/>
      <motion.g initial={false} animate={move && ["ANALYZING", "EXECUTING"].includes(state) ? { scale: [1, 1.08, 1] } : { scale: 1 }}
        style={{ transformOrigin: "170px 115px" }} transition={{ duration, repeat: move ? Infinity : 0 }}>
        <path d={symbol} transform="translate(138 83)" fill="none" stroke="currentColor" strokeWidth="1.5"/>
      </motion.g>
      {state === "OBSERVING" && <motion.path d="M87 73h166" stroke="currentColor" opacity=".75"
        animate={move ? { y: [0, 85, 0] } : { y: 41 }} transition={{ duration, repeat: move ? Infinity : 0 }}/>}
      {state === "PLANNING" && <motion.path d="M58 159h35l24-19h35l18-25 34-25h56" fill="none" stroke="currentColor"
        initial={false} animate={move ? { pathLength: [0.1, 1] } : { pathLength: 1 }} transition={{ duration, repeat: move ? Infinity : 0 }}/>}
      {["NAVIGATING", "TYPING", "TERMINAL_RUNNING", "RECOVERING"].includes(state) &&
        <motion.path d={state === "RECOVERING" ? "M96 162l26-21 33 20 29-25 51 16" : "M90 163h158"}
          fill="none" stroke="currentColor" strokeDasharray="6 7" strokeWidth="1.5"
          animate={move ? { strokeDashoffset: [0, -78] } : { strokeDashoffset: 0 }} transition={{ duration, repeat: move ? Infinity : 0 }}/>}
      {state === "VERIFYING" && <motion.path d="m113 158 8 7 12-13m21 6 8 7 12-13m20 6 8 7 12-13" fill="none" stroke="currentColor"
        animate={move ? { opacity: [.38, 1] } : { opacity: 1 }} transition={{ duration, repeat: move ? Infinity : 0 }}/>}
      {cinematic && move && <path d="M70 115h9m182 0h9M170 44v9m0 124v9" stroke="currentColor"/>}
      {terminal.has(state) && <path d={state === "COMPLETED" ? "m270 176 7 7 14-15" : "M272 178h18m-9-8v16"} fill="none" stroke="currentColor"/>}
    </svg>
  </section>
}
