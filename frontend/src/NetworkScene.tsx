import { useContext, useEffect, useRef, useState } from 'react'
import { Icon } from './Icon'
import { ReducedMotion } from './motionPreference'
import type { mountReliefNetwork, NetworkFocus } from './reliefNetworkScene'

export function NetworkScene({centres, shelters, deliveries}: {centres: number; shelters: number; deliveries: number}) {
  const reduced = useContext(ReducedMotion)
  const host = useRef<HTMLDivElement>(null)
  const scene = useRef<ReturnType<typeof mountReliefNetwork> | undefined>(undefined)
  const selected = useRef<NetworkFocus>('network')
  const [focus, setFocus] = useState<NetworkFocus>('network')

  useEffect(() => {
    const surface = host.current
    const stage = surface?.parentElement
    if (!surface || !stage || reduced) return
    const media = window.matchMedia('(hover:hover) and (pointer:fine)')
    if (!media.matches || !('IntersectionObserver' in window)) return
    let cancelled = false
    let canvas: HTMLCanvasElement | null = null
    const fallback = () => { delete stage.dataset.renderer }
    const observe = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return
      observe.disconnect()
      void import('./reliefNetworkScene').then(({ mountReliefNetwork }) => {
        if (cancelled) return
        scene.current = mountReliefNetwork(surface)
        canvas = surface.querySelector('canvas')
        canvas?.addEventListener('webglcontextlost', fallback)
        scene.current.focus(selected.current)
        stage.dataset.renderer = 'webgl'
      }).catch(fallback)
    })
    observe.observe(stage)
    return () => {
      cancelled = true
      observe.disconnect()
      canvas?.removeEventListener('webglcontextlost', fallback)
      scene.current?.dispose()
      scene.current = undefined
      fallback()
    }
  }, [reduced])

  function choose(value: NetworkFocus) {
    const next = selected.current === value ? 'network' : value
    selected.current = next
    setFocus(next)
    scene.current?.focus(next)
  }

  return <figure className="relief-network" data-network-focus={focus}>
    <div className="relief-network-stage" aria-hidden="true" onPointerMove={event => {
      if (!scene.current || event.pointerType !== 'mouse') return
      const rect = event.currentTarget.getBoundingClientRect()
      scene.current.move((event.clientX - rect.left) / rect.width - .5, (event.clientY - rect.top) / rect.height - .5)
    }} onPointerLeave={() => scene.current?.move(0,0)}>
      <div ref={host} className="relief-network-webgl"/>
      <div className="relief-network-plane">
        <div className="relief-network-grid"/>
        <svg viewBox="0 0 520 300" preserveAspectRatio="none" className="relief-network-links">
          <path pathLength="1" d="M104 84 265 203 423 102"/>
          <path pathLength="1" d="M104 84 423 102"/>
        </svg>
        <div className="relief-network-point centre"><i/><span><Icon name="centres"/>Centre</span></div>
        <div className="relief-network-point transport"><i/><span><Icon name="truck"/>Delivery</span></div>
        <div className="relief-network-point shelter"><i/><span><Icon name="shelters"/>Shelter</span></div>
      </div>
    </div>
    <div className="relief-network-options" role="group" aria-label="Relief network views">
      {([['centre', 'Centres', centres], ['shelter', 'Shelters', shelters], ['delivery', 'Active deliveries', deliveries]] as const)
        .map(([key, label, value]) => <button key={key} type="button" onClick={() => choose(key)}
          aria-pressed={focus === key}>{label}<strong>{value.toLocaleString('en-IN')}</strong></button>)}
    </div>
    <figcaption>Illustrative relief network</figcaption>
  </figure>
}
