import { useEffect, useRef } from 'react'

const buttonSelector = 'button:not(:disabled), .action, .network-primary, summary'
const cardSelector = '.network-card, .workspace-metrics .metric, .records:not(.carousel) > .panel, .analytics-metrics > div'
const pressFrames = Array.from({length: 13}, (_, index) => {
  const time = index / 12
  const intensity = 1 - .13 * Math.exp(-4.8 * time) * Math.cos(16 * time)
  return {offset: time, filter: index === 12 ? 'none' : `brightness(${intensity})`}
})

export function InternalEffects({reduced}: {reduced: boolean}) {
  const marker = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    const surface = marker.current?.parentElement
    if (!surface || reduced) return
    const fine = window.matchMedia('(hover:hover) and (pointer:fine)')
    let active: HTMLElement[] = []
    let queued: PointerEvent | undefined
    let frame = 0
    let release: Animation | undefined

    const clear = (element: HTMLElement) => {
      delete element.dataset.reliefHover
      for (const property of ['--relief-x', '--relief-y', '--relief-dx', '--relief-dy']) {
        element.style.removeProperty(property)
      }
    }
    const reset = () => {
      cancelAnimationFrame(frame)
      frame = 0
      queued = undefined
      active.forEach(clear)
      active = []
    }
    const paint = () => {
      frame = 0
      const event = queued
      if (!event || !(event.target instanceof Element)) return
      const next = [
        event.target.closest<HTMLElement>(buttonSelector),
        event.target.closest<HTMLElement>(cardSelector),
      ].filter((element): element is HTMLElement => element !== null && surface.contains(element))
      const bounds = next.map(element => ({
        element,
        rect: element.getBoundingClientRect(),
      }))
      active.filter(element => !next.includes(element)).forEach(clear)
      active = next
      for (const {element, rect} of bounds) {
        if (!rect.width || !rect.height) continue
        const x = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
        const y = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height))
        element.dataset.reliefHover = ''
        element.style.setProperty('--relief-x', (x * 100).toFixed(1) + '%')
        element.style.setProperty('--relief-y', (y * 100).toFixed(1) + '%')
        element.style.setProperty('--relief-dx', (x - .5).toFixed(3))
        element.style.setProperty('--relief-dy', (y - .5).toFixed(3))
      }
    }
    const move = (event: PointerEvent) => {
      if (!fine.matches || event.pointerType !== 'mouse') return
      queued = event
      if (!frame) frame = requestAnimationFrame(paint)
    }
    const press = (event: Event) => {
      if (!(event.target instanceof Element)) return
      const control = event.target.closest<HTMLElement>(buttonSelector)
      if (!control || !surface.contains(control) || !control.animate || control.matches(':disabled')) return
      release?.cancel()
      // Illuminate the surface while leaving the native button's hit area and focus stationary.
      release = control.animate(pressFrames, {duration: 300})
    }
    surface.addEventListener('pointermove', move, {passive: true})
    surface.addEventListener('pointerleave', reset)
    surface.addEventListener('click', press)
    fine.addEventListener('change', reset)
    return () => {
      surface.removeEventListener('pointermove', move)
      surface.removeEventListener('pointerleave', reset)
      surface.removeEventListener('click', press)
      fine.removeEventListener('change', reset)
      release?.cancel()
      reset()
    }
  }, [reduced])

  return <span ref={marker} hidden/>
}
