import { createTimeline, stagger } from "animejs"
import { useEffect, useRef } from "react"
import logo from "../../../assets/branding/OPlogo.png?inline"

export function Wordmark({ enabled, speed, skip, label }: { enabled: boolean; speed: number; skip: string; label: string }) {
  const root = useRef<HTMLDivElement>(null)
  const stop = useRef<() => void>(() => undefined)
  useEffect(() => {
    const stage = root.current
    if (!stage || !enabled) return
    const lines = stage.querySelectorAll<SVGPathElement>("[data-guide]")
    const image = stage.querySelector("img")
    if (!image || !lines.length) return
    const finish = () => {
      lines.forEach(line => { line.style.strokeDashoffset = "0" })
      if (image) image.style.opacity = "1"
      stage.dataset.playing = "false"
    }
    stage.dataset.playing = "true"
    const time = createTimeline({ defaults: { ease: "outQuad" }, onComplete: finish })
    time.add(lines, {
      strokeDashoffset: [100, 0], duration: 320 / speed, delay: stagger(28 / speed),
    }).add(image, { opacity: [0.15, 1], duration: 280 / speed }, 120 / speed)
    stop.current = () => { time.cancel(); finish() }
    return stop.current
  }, [enabled, speed])
  return <div className="wordmark" ref={root} onPointerDown={() => stop.current()}>
    <img src={logo} alt={label} />
    <svg viewBox="0 0 640 150" preserveAspectRatio="none" aria-hidden="true">
      <path data-guide="true" pathLength="100" d="M12 12v21m0-21h46m570 0v21m0-21h-46M12 138v-21m0 21h46m570 0v-21m0 21h-46"/>
      <path data-guide="true" pathLength="100" d="M72 124C226 144 414 144 568 124"/>
      <path data-guide="true" pathLength="100" d="M312 106h16m-8-8v16M503 10h70m-45 0v20"/>
    </svg>
    <button type="button" className="skip-brand" onClick={() => stop.current()}>{skip}</button>
  </div>
}
