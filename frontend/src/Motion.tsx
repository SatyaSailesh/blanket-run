import { ReducedMotion } from './motionPreference'
import { useContext, useEffect, useRef, type ReactNode } from 'react'

const format = new Intl.NumberFormat('en-IN',{maximumFractionDigits:4})

export function Counter({value}: {value:number}) {
  const reduced = useContext(ReducedMotion)
  const ref = useRef<HTMLSpanElement>(null)
  const previous = useRef(0)
  const label = format.format(value)
  useEffect(() => {
    const el = ref.current!

    const from = previous.current
    if (reduced || from === value) {
      previous.current = value
      el.textContent = label
      return
    }
    let frame = 0
    const start = performance.now()
    function tick(time:number) {
      const t = Math.min(1,Math.max(0,(time-start)/560))
      const displayed = from+(value-from)*(1-(1-t)**3)
      const next = t === 1 ? value : Number.isInteger(value) ? Math.round(displayed) : Math.round(displayed*100)/100
      if (t === 1 || next !== previous.current) {
        el.textContent = t === 1 ? label : format.format(next)
        previous.current = next
      }
      if (t<1) frame=requestAnimationFrame(tick)
    }
    frame=requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  },[value,label,reduced])
  return <><span className="sr-only">{label}</span><span aria-hidden="true" ref={ref}>{label}</span></>
}

export function Reveal({children}: {children:ReactNode}) {
  const reduced = useContext(ReducedMotion)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = ref.current!
    if (reduced || !('IntersectionObserver' in window)) return
    let animation: Animation | undefined
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        animation = el.animate([{opacity:0,transform:'translateY(14px)'},{opacity:1,transform:'none'}],
          {duration:440,easing:'ease-out'})
        observer.disconnect()
      }
    })
    observer.observe(el)
    return () => {observer.disconnect(); animation?.cancel()}
  },[reduced])
  return <div ref={ref}>{children}</div>
}
