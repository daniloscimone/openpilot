// Adapted from Kokonut UI AI Loading State, commit 01e2206261ffa08a94f42db46fa41551b63820d5 (MIT).
import { AnimatePresence, motion } from "motion/react"

export type StepStatus = "pending" | "running" | "done" | "error"

export function StepIcon({ status, reduced }: { status: StepStatus; reduced: boolean }) {
  return <span className={`step-icon step-${status}`} aria-hidden="true">
    <AnimatePresence initial={false} mode="popLayout">
      <motion.span className="step-symbol" key={status}
        initial={reduced ? false : { opacity: 0, scale: 0.86 }} animate={{ opacity: 1, scale: 1 }}
        exit={{ opacity: 0 }} transition={{ duration: reduced ? 0 : 0.18 }}>
        <svg viewBox="0 0 16 16" fill="none">
          {status === "pending" && <circle cx="8" cy="8" r="2.4" fill="currentColor" />}
          {status === "running" && <>
            <circle cx="8" cy="8" r="6.25" opacity=".28" stroke="currentColor" strokeWidth="1.5" />
            <path d="M8 1.75a6.25 6.25 0 0 1 6.25 6.25" stroke="currentColor" strokeLinecap="round" strokeWidth="1.5" />
          </>}
          {status === "done" && <motion.path d="M3.5 8.5 6.5 11.5 12.5 4.5"
            initial={reduced ? false : { pathLength: 0 }} animate={{ pathLength: 1 }}
            stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.75" />}
          {status === "error" && <path d="M4.5 4.5l7 7m0-7-7 7" stroke="currentColor" strokeLinecap="round" strokeWidth="1.75" />}
        </svg>
      </motion.span>
    </AnimatePresence>
  </span>
}
