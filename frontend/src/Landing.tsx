import { useEffect, useRef, useState } from 'react'
import { Icon } from './Icon'
import { mock } from './api'
import { LocalTokenForm, ShelterRequestForm } from './ShelterRequest'
import type { CargoPhase } from './requestCargo'
import { demoEntry, publicDemo, secureEntry } from './demoSession'
import './Landing.css'

const chapters = [
  { title: 'Every mile has a purpose.', label: 'On the road', text: 'Shelters report what they need. Coordinators review priority, stock and volunteer capacity before assigning a delivery.' },
  { title: 'Warmth starts here.', label: 'Collection and allocation', text: 'Collection teams verify donations. Once blankets are reserved for a shelter, a volunteer collects them for delivery.' },
  { title: 'Warmth reaches the door.', label: 'Delivery', text: 'Volunteers collect the reserved blankets and bring them to the shelter, where receipt is verified.' },
  { title: 'Coordinate relief.', label: 'Operations', text: 'Open the operations workspace to review stock, allocations and delivery status.' },
]

export function Landing({ reduced, system, toggle, role, connect, hosted, signedIn, signIn, access }: {
  reduced: boolean; system: boolean; toggle: () => void; role: string; connect: (value: string) => void
  hosted: boolean; signedIn: boolean; signIn: () => void
  access?: { busy: boolean; error: string; start: () => void }
}) {
  const journey = useRef<HTMLElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const accessHeading = useRef<HTMLHeadingElement>(null)
  const phase = useRef<CargoPhase>('idle')
  const [rendering, setRendering] = useState(false)
  const [opened, setOpened] = useState(false)
  const [visited, setVisited] = useState(false)
  const [busy, setBusy] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  const [formVersion, setFormVersion] = useState(0)
  const allowed = mock || role === 'shelter' || (hosted && signedIn)
  const showingAccess = Boolean(access)

  // Keep the raycast callback independent of auth renders so login doesn't reset the stage.
  function openRequest() {
    if (accessHeading.current) return
    const panel = dialog.current
    if (!panel || panel.open) return
    panel.showModal()
    setOpened(true)
    setVisited(true)
  }

  useEffect(() => {
    phase.current = opened && allowed ? confirmed ? 'confirmed' : 'open' : 'idle'
  }, [opened, allowed, confirmed])

  useEffect(() => {
    if (location.hash === '#journey') document.getElementById('journey')?.scrollIntoView()
  }, [])

  useEffect(() => {
    if (showingAccess) {
      dialog.current?.close()
      accessHeading.current?.focus({preventScroll: true})
    }
  }, [showingAccess])

  useEffect(() => {
    const section = journey.current
    const surface = canvas.current
    if (reduced || !section || !surface) return
    const controller = new AbortController()
    let dispose: (() => void) | undefined
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return
      observer.disconnect()
      void import('./winterJourney').then(async ({ mountWinterJourney }) => {
        if (controller.signal.aborted) return
        const cleanup = await mountWinterJourney(surface, section, setRendering, controller.signal, {
          activate: openRequest, phase: () => phase.current,
        })
        if (controller.signal.aborted) cleanup?.()
        else dispose = cleanup
      }).catch(() => {
        if (!controller.signal.aborted) setRendering(false)
      })
    }, { rootMargin: '220px' })
    observer.observe(section)
    return () => {
      controller.abort()
      observer.disconnect()
      dispose?.()
    }
  }, [reduced])

  return <div className="winter-site" data-motion={reduced ? 'reduced' : 'full'}>
    <a className="winter-skip" href={access ? '#dashboard' : '#journey'}
      onClick={access ? event => { event.preventDefault(); accessHeading.current?.focus() } : undefined}>
      {access ? 'Skip to sign-in' : 'Skip to the journey'}
    </a>
    <header className="winter-header">
      <div className="winter-wrap">
        <a href="#home" className="winter-brand"><img src="/mark.svg" alt="" width="38" height="38"/>Blanket Run</a>
        <nav aria-label="Main navigation">
          <a href="#journey">The journey</a>
          <a href="#dashboard" className="winter-header-link" aria-current={access ? 'page' : undefined}>
            Operations <span aria-hidden="true">↗</span>
          </a>
          <button type="button" aria-label="Reduce motion" title="Reduce motion" className="winter-motion"
            aria-pressed={reduced} disabled={system} onClick={() => {
              if (!reduced) setRendering(false)
              toggle()
            }}>
            <Icon name={reduced ? 'play' : 'pause'}/>
          </button>
        </nav>
      </div>
    </header>
    <main ref={journey} className="winter-journey">
      <div className="winter-stage">
        <canvas aria-hidden="true" ref={canvas} className={!reduced && rendering ? 'winter-canvas is-ready' : 'winter-canvas'}/>
        <p className="winter-caption">Illustrative journey</p>
      </div>
      {access ? <section className="winter-hero winter-access" aria-labelledby="winter-title">
        <div className="winter-wrap winter-hero-content">
          <p className="winter-kicker"><span/> Relief operations</p>
          <h1 id="winter-title" ref={accessHeading} tabIndex={-1}>Sign in to<br/><em>operations.</em></h1>
          <p className="winter-intro">Use your approved Blanket Run account to access the relief workspace.</p>
          <div className="winter-actions">
            <button className="winter-button" type="button" disabled={access.busy} onClick={access.start}>
              Continue to hosted sign-in <span aria-hidden="true">↗</span>
            </button>
            <a className="winter-text-link" href="#home">Back to the journey</a>
          </div>
          {access.busy && <p className="winter-access-message" role="status">Opening your secure session…</p>}
          {access.error && <p className="winter-access-message" role="alert">{access.error}</p>}
        </div>
      </section> : <section className="winter-hero" aria-labelledby="winter-title">
        <div className="winter-wrap winter-hero-content">
          <p className="winter-kicker"><span/> Winter relief network</p>
          <h1 id="winter-title">Warmth goes<br/><em>the distance.</em></h1>
          <p className="winter-intro">Blanket Run connects donors, volunteers and shelters to get blankets where they’re needed most.</p>
          <div className="winter-actions">
            <a className="winter-button" href={publicDemo ? '#dashboard' : demoEntry}>Explore Demo <span aria-hidden="true">↗</span></a>
            <a className="winter-text-link" href={secureEntry}>Secure Operations Login <span aria-hidden="true">↗</span></a>
          </div>
        </div>
      </section>}
      {!access && <section id="journey" tabIndex={-1} className="winter-chapters" aria-label="How Blanket Run works">
          {chapters.map(({ title, label, text }, index) => <article className="winter-chapter" key={label}>
            <div className="winter-chapter-copy">
              <p className="winter-kicker"><span/> {label}</p>
              <h2>{title}</h2>
              <p>{text}</p>
              {index === 2 && <button type="button" className="winter-button" aria-haspopup="dialog" onClick={openRequest}>
                {mock ? 'Try a shelter request' : 'Request blankets'} <span aria-hidden="true">↗</span>
              </button>}
              {(index === 0 || index === chapters.length - 1) &&
                <a className="winter-button" href="#dashboard">Open dashboard <span aria-hidden="true">↗</span></a>}
            </div>
          </article>)}
      </section>}
    </main>
    <dialog ref={dialog} className="winter-request" aria-labelledby="request-title"
      onCancel={event => { if (busy) event.preventDefault() }}
      onClose={() => {
        setOpened(false)
        if (confirmed) {
          setConfirmed(false)
          setFormVersion(version => version + 1)
        }
      }}>
      <button type="button" className="request-close" aria-label="Close blanket request" disabled={busy}
        onClick={() => dialog.current?.close()}>×</button>
      <h2 id="request-title">Request blankets</h2>
      {allowed ? visited && <ShelterRequestForm key={formVersion} onBusy={setBusy} scope={hosted ? 'hosted' : 'shelter'}
        onConfirmed={() => setConfirmed(true)} showOperationsLinks={!hosted}/> :
        role === 'admin' ? <a className="winter-button" href="#requests">Open shelter requests</a> :
        role ? <><p>Blanket requests are available to shelter and admin accounts.</p>
          <a className="winter-button" href="#dashboard">Open operations</a></> :
          <><p>Connect a shelter account to request blankets.</p>
            {hosted ? <button onClick={signIn}>Open secure sign-in</button> :
              import.meta.env.DEV ? <LocalTokenForm connect={connect} className="request-fields"/> :
              <p>Shelter sign-in is unavailable in this preview.</p>}</>}
    </dialog>
    <footer className="winter-wrap winter-footer">
      <a href="#home" className="winter-brand"><img src="/mark.svg" width="32" height="32" alt=""/>Blanket Run</a>
      <a href="/winter-credits.txt" className="winter-credits">Asset credits</a>
      <a className="winter-text-link" href="#dashboard">Operations <span aria-hidden="true">↗</span></a>
    </footer>
  </div>
}
