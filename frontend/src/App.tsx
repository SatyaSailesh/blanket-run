import { lazy, Suspense, useEffect, useState } from 'react'
import { ReducedMotion, useMotionPreference } from './motionPreference'
import { useResource } from './useResource'
import { connectLocal, get, localEntityId, mock, readOnly } from './api'
import { Icon } from './Icon'
import { Overview } from './Overview'
import { Landing } from './Landing'
import { ShelterRequestForm } from './ShelterRequest'
import { CentreRegistration, ShelterRegistration } from './FacilityRegistration'
import { ApplicationQueue, VolunteerApplication, VolunteerAvailability } from './VolunteerManagement'
import type { Volunteer } from './blanket-run-contract/types'
import { atCallback, finishHostedSignIn, hasHostedSession, hostedEnabled, signInHosted, signOutHosted, watchHostedSession } from './hostedSession'
import './App.css'
import './Workspace.css'
import './WorkspaceCinema.css'
import { WorkspaceSkeleton } from './WorkspaceVisuals'
import { DemoConsole } from './DemoConsole'
import { demoActor, explicitSecure, publicDemo, secureEntry, selectDemoActor } from './demoSession'
import type { DemoActor } from './publicDemo'

const Directory = lazy(async () => ({default:(await import('./Directory')).Directory}))

const Allocation = lazy(() => import('./Allocation'))
const Deliveries = lazy(() => import('./Deliveries'))
const Donations = lazy(() => import('./Donations'))
const OperationsMap = lazy(() => import('./OperationsMap'))
const Analytics = lazy(() => import('./Analytics'))
const pages = {
  map: 'Operations Map', analytics: 'Analytics',
  requests: 'Shelter requests',
  allocations: 'Allocation', deliveries: 'Deliveries', donations: 'Donations',
  dashboard: 'Dashboard', centres: 'Collection centres', shelters: 'Shelters', volunteers: 'Volunteers'
}
type Page = keyof typeof pages
const routes = { dashboard: 'dashboard', centres: 'listCentres', shelters: 'listShelters', volunteers: 'listVolunteers' } as const
const links: Page[] = ['dashboard','centres','shelters','requests','volunteers','donations','allocations','deliveries','map','analytics']
function current(): Page | 'home' {
  if (!location.hash || location.hash === '#home' || location.hash.startsWith('#journey')) return 'home'
  return links.find(key => location.hash.split('?')[0] === '#' + key) ?? 'dashboard'
}
function Content({page,admin,hosted,role}: {admin:boolean; hosted:boolean; role:string; page:keyof typeof routes}) {
  const readDirectory = page !== 'volunteers' || admin || (publicDemo && role === 'volunteer')
  const {data,error,refreshing,refresh} = useResource(routes[page], get, readDirectory)
  const warning = error && <p className="panel text-red-800" role="alert">
    {data && 'Showing the last successful update. '}{error}
  </p>
  if (data && !Array.isArray(data)) {
    return <main><Overview admin={admin} data={data} refresh={refresh} refreshing={refreshing} warning={warning}/></main>
  }
  return <main className="wrap directory grid gap-5">
    <div className="toolbar banner">
      <h1>{pages[page]}</h1>
      {readDirectory && <button disabled={refreshing} onClick={refresh}><Icon name="refresh"/>
        {error ? 'Retry' : 'Refresh'}
      </button>}
    </div>
    {!data && refreshing && <><p className="loading" role="status">Loading {pages[page].toLowerCase()}…</p><WorkspaceSkeleton/></>}
    {warning}
    {!mock && !readOnly && page === 'centres' && admin && <CentreRegistration refresh={refresh}/>}
    {!mock && !readOnly && page === 'shelters' && (admin || role === 'shelter') &&
      <ShelterRegistration admin={admin} hosted={hosted} refresh={refresh}/>}
    {page === 'volunteers' && (mock ?
      <p>Admin demo · Volunteer registration and management require a connected API.</p> : <>
        {!readOnly && <VolunteerApplication/>}
        {!readOnly && (admin || role === 'volunteer') && <VolunteerAvailability
          admin={admin} entityId={hosted ? '' : localEntityId()}
          volunteers={admin && Array.isArray(data) && !error ? data.filter((row): row is Volunteer => 'volunteer_id' in row) : undefined}
          refresh={admin ? refresh : undefined}/>}
        {admin && <ApplicationQueue allowReview={!readOnly}/>}
      </>)}
    {hosted && admin && page === 'shelters' && Array.isArray(data) && data.length > 0 && !error &&
      <a className="action" href="#requests">Open shelter requests</a>}
    {page!=='dashboard' && Array.isArray(data) &&
      <Suspense fallback={<p role="status" className="loading">Loading directory…</p>}>
        <Directory items={data} kind={page} donationHistory={admin || role === 'centre'}/>
      </Suspense>}
  </main>
}

export default function App() {
  const {reduced,system,toggle} = useMotionPreference()
  const [page, navigate] = useState(current)
  const [routeQuery, setRouteQuery] = useState(() => location.hash.split('?')[1] ?? '')
  const query = new URLSearchParams(routeQuery)
  const centreHistory = query.get('centre') ?? ''
  const deliveryId = query.get('delivery') ?? ''
  const [role, setRole] = useState(mock ? 'admin' : '')
  const [practiceActor, setPracticeActor] = useState(demoActor)
  const shownRole = publicDemo ? practiceActor.role : role
  const [invalid, setInvalid] = useState(false)
  const [signedIn, setSignedIn] = useState(hasHostedSession)
  const [authError, setAuthError] = useState('')
  const [authBusy, setAuthBusy] = useState(!publicDemo && !mock && hostedEnabled && atCallback)
  const [hostedAdmin, setHostedAdmin] = useState(false)
  const [navigationCollapsed, setNavigationCollapsed] = useState(false)
  const hosted = !publicDemo && !mock && (hostedEnabled || explicitSecure)
  useEffect(() => {
    if (!hosted) return
    const unsubscribe = watchHostedSession(() => {
      const active = hasHostedSession()
      setSignedIn(active)
      if (!active) setHostedAdmin(false)
    })
    if (atCallback) {
      void finishHostedSignIn().catch(() => setAuthError('Sign-in could not be completed. Try again.'))
        .finally(() => { navigate(current()); setAuthBusy(false) })
    }
    return unsubscribe
  }, [hosted])
  useEffect(() => {
    if (!hosted || !signedIn) return
    const controller = new AbortController()
    // Hosted tokens omit app roles. A successful admin-only API read enables
    // admin controls. The backend still authorizes every read and mutation.
    void get('listApplications', controller.signal).then(() => {
      if (!controller.signal.aborted) setHostedAdmin(true)
    }).catch(() => {})
    return () => controller.abort()
  }, [hosted, signedIn])
  async function beginHostedSignIn() {
    if (authBusy) return
    setAuthError('')
    setAuthBusy(true)
    try { await signInHosted() }
    catch {
      setAuthError('Sign-in could not start. Check the hosted sign-in configuration.')
      setAuthBusy(false)
    }
  }
  const admin = hosted ? hostedAdmin : shownRole === 'admin'
  const visible = links.filter(key => {
    if (key === 'map' || key === 'analytics') return admin
    if (hosted) return admin || key === 'dashboard' || key === 'centres' || key === 'shelters' ||
      (key === 'volunteers' && !readOnly)
    if (publicDemo) {
      if (admin || key === 'dashboard') return true
      if (shownRole === 'donor') return key === 'centres' || key === 'donations'
      if (shownRole === 'centre') return ['centres','donations','deliveries'].includes(key)
      if (shownRole === 'shelter') return ['shelters','requests','allocations','deliveries'].includes(key)
      return key === 'volunteers' || key === 'deliveries'
    }
    if (key === 'requests') return role === 'admin' || role === 'shelter'
    if (key === 'allocations') return role === 'admin' || role === 'shelter'
    if (key === 'deliveries') return role && role !== 'donor'
    if (key === 'donations') return ['admin', 'centre', 'donor'].includes(role)
    if (key === 'centres' && role === 'centre') return true
    if (key === 'shelters' && role === 'shelter') return true
    if (key === 'volunteers') return Boolean(role)
    return key === 'dashboard' || role === 'admin' || !role
  })
  const active = page !== 'home' && visible.includes(page) ? page : 'dashboard'
  const restricted = (page === 'map' || page === 'analytics') && !admin
  const [health, report] = useState('Checking service…')
  useEffect(() => {
    const change = () => {
      navigate(current())
      setRouteQuery(location.hash.split('?')[1] ?? '')
      if (!location.hash.startsWith('#journey')) window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange',change)
    return () => window.removeEventListener('hashchange',change)
  },[])
  useEffect(() => {
    if (page === 'home') return
    const controller = new AbortController()
    get('health',controller.signal).then(data => report('API '+ data.contract_version+' · '+data.status))
      .catch(() => { if (!controller.signal.aborted) report('Health check failed') })
    return () => controller.abort()
  },[page])
  const showHostedAccess = hosted && (authBusy || (!signedIn && page !== 'home'))
  if (page === 'home' || showHostedAccess) return <ReducedMotion.Provider value={reduced}>
    <Landing reduced={reduced} system={system} toggle={toggle} role={role}
      hosted={hosted} signedIn={signedIn} signIn={() => { location.hash = 'dashboard' }}
      access={showHostedAccess ? { busy: authBusy, error: authError, start: () => void beginHostedSignIn() } : undefined}
      connect={value => setRole(connectLocal(value))}/>
  </ReducedMotion.Provider>
  if (!publicDemo && !hosted && import.meta.env.DEV && !role) return <main className="wrap directory">
    <form className="panel grid gap-4 justify-items-start" onSubmit={event => {
      event.preventDefault()
      try { setRole(connectLocal(String(new FormData(event.currentTarget).get('token')).trim())) }
      catch { setInvalid(true) }
    }}>
      <a className="brand" href="#home">Blanket Run</a>
      <h1>Connect to operations</h1>
      <p>Local API. Paste a development JWT for this tab. Reload to disconnect.</p>
      <input required type="password" name="token" aria-label="Development JWT" autoComplete="off"/>
      {invalid && <p role="alert">Check the token and its role.</p>}
      <button>Connect</button>
    </form>
  </main>
  function changeDemoActor(actor: DemoActor, defaultPage = true) {
    selectDemoActor(actor)
    setPracticeActor(actor)
    if (defaultPage) location.hash = 'dashboard'
  }
  return <ReducedMotion.Provider value={reduced}><div className="operations" data-motion={reduced ? 'reduced' : 'full'}
    data-workspace-page={active} data-navigation={navigationCollapsed ? 'collapsed' : 'expanded'}>
    <a className="workspace-skip" href="#workspace-content" onClick={event => {
      event.preventDefault()
      document.getElementById('workspace-content')?.focus()
    }}>Skip to content</a>
    <header className="workspace-sidebar">
      <a href="#home" className="brand workspace-brand" title="Blanket Run"><img src="/mark.svg" width="38" alt=""/><span>Blanket Run</span></a>
      <nav id="workspace-navigation" aria-label="Operations">{visible.map(key => <a key={key} aria-current={active===key ? 'page' : undefined}
        title={pages[key]} href={'#'+key}>
        <Icon name={key==='allocations'||key==='requests'?'pending':key==='deliveries'?'truck':key==='donations'?'heart':
          key==='map'?'location':key==='analytics'?'chart':key}/><span>{pages[key]}</span>
      </a>)}</nav>
      <a className="workspace-journey" href="#journey" title="Winter journey"><span>Winter journey</span> <Icon name="arrow"/></a>
    </header>
    <div className="workspace-body" id="workspace-content" tabIndex={-1}>
      <div className="workspace-top wrap">
        <div className="workspace-context-group">
          <button type="button" className="workspace-navigation-toggle" aria-controls="workspace-navigation"
            aria-expanded={!navigationCollapsed} aria-label={navigationCollapsed ? 'Expand navigation' : 'Collapse navigation'}
            onClick={() => setNavigationCollapsed(value => !value)}>
            <Icon name="sidebar"/>
          </button>
          <span className="workspace-context">Relief operations</span>
        </div>
        <div className="settings">
          <span className="mode">{publicDemo ? 'Public Demo' : mock ? 'Dataset demo' : hosted ? 'Connected API' : 'Local API'}</span>
          {publicDemo && <a href={secureEntry}>Secure Operations Login</a>}
          {readOnly && <span className="mode">Read-only</span>}
          {hosted && <button onClick={() => {
            void signOutHosted().catch(() => setAuthError('Sign-out could not be completed.'))
          }}>Sign out</button>}
          <button type="button" className="motion-switch" aria-pressed={reduced}
            disabled={system} aria-label="Reduce motion" onClick={toggle}
            title={system ? 'Motion reduced by device settings' : reduced ? 'Enable animations' : 'Reduce motion'}>
            <Icon name={reduced ? 'play' : 'pause'}/>
          </button>
        </div>
      </div>
      {publicDemo && <DemoConsole actor={practiceActor} onActor={changeDemoActor}/>}
      {authError && <p className="wrap" role="alert">{authError}</p>}
    <Suspense key={publicDemo ? JSON.stringify(practiceActor) : 'secure'} fallback={<section className="wrap"><p role="status">Loading workspace…</p><WorkspaceSkeleton/></section>}>
      {restricted ? <main className="wrap directory">
        <section className="panel grid gap-3"><h1>{pages[page]}</h1><p role="status">Administrator access is required.</p>
          <a className="underline" href="#dashboard">Return to dashboard</a>
        </section>
      </main> : active === 'map' ? <OperationsMap/> : active === 'analytics' ? <Analytics/> :
        active === 'requests' ? <main className="wrap directory grid gap-5">
        <div className="toolbar banner"><h1>Shelter requests</h1></div>
        <section className="panel grid gap-3">
          <ShelterRequestForm inWorkspace scope={hosted ? 'hosted' : admin ? 'admin' : 'shelter'}/>
        </section>
      </main> : active === 'allocations' ? <Allocation admin={admin && !readOnly}/> :
        active === 'donations' ? <Donations key={centreHistory} role={shownRole === 'admin' || admin ? 'admin' : shownRole} centreFilter={centreHistory}/> :
        active === 'deliveries' ? <Deliveries key={deliveryId} role={admin ? 'admin' : shownRole} initialId={deliveryId}/> :
        <Content admin={admin} hosted={hosted} role={shownRole} page={active} key={active}/>}
    </Suspense>
    <footer className="wrap workspace-footer">{publicDemo ? 'Local simulation · Synthetic records, simulated routes and weather.' :
      <>{mock ? 'Mock ' : ''}{health}{mock && ' · Synthetic records, simulated locations and weather.'}</>}</footer>
    </div>
  </div></ReducedMotion.Provider>
}
