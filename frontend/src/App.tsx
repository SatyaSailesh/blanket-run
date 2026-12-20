import { lazy, Suspense, useEffect, useState } from 'react'
import { ReducedMotion, useMotionPreference } from './motionPreference'
import { useResource } from './useResource'
import { cancelSessionRequests, connectedDemo, connectLocal, disconnectLocal, get, localEntityId, mock, readOnly, shelterDemo, watchLocalSession } from './api'
import { Icon } from './Icon'
import { Overview } from './Overview'
import { Landing } from './Landing'
import { ShelterRequestForm } from './ShelterRequest'
import { CentreRegistration, ShelterRegistration } from './FacilityRegistration'
import { ApplicationQueue, VolunteerApplication, VolunteerAvailability } from './VolunteerManagement'
import type { Volunteer } from './blanket-run-contract/types'
import { atCallback, finishHostedSignIn, hasHostedSession, hostedEnabled, shouldRestoreHostedSession, signInHosted, signOutHosted, watchHostedSession } from './hostedSession'
import { NetworkAccess } from './NetworkAccess'
import { InternalEffects } from './InternalEffects'
import { datasetCentreId, datasetVolunteerId, pagesFor, readHostedWorkspace, roleNames, startPage, workspacePages as pages, type Page, type Role } from './workspaceAccess'
import './App.css'
import './Workspace.css'
import './WorkspaceCinema.css'
import './InternalEffects.css'
import { WorkspaceSkeleton } from './WorkspaceVisuals'
import { DemoConsole } from './DemoConsole'
import { demoActor, demoStore, explicitSecure, publicDemo, secureEntry, selectDemoActor } from './demoSession'
import type { DemoActor } from './publicDemo'

const Directory = lazy(async () => ({default:(await import('./Directory')).Directory}))

const Allocation = lazy(() => import('./Allocation'))
const Deliveries = lazy(() => import('./Deliveries'))
const Donations = lazy(() => import('./Donations'))
const OperationsMap = lazy(() => import('./OperationsMap'))
const Analytics = lazy(() => import('./Analytics'))
const routes = { dashboard: 'dashboard', centres: 'listCentres', shelters: 'listShelters', volunteers: 'listVolunteers' } as const
type Route = Page | 'home' | 'signin' | 'join' | 'workspace' | 'unknown'
const demoRoleKey = 'blanket-run:dataset-role'

function storedDemoRole(): Role | undefined {
  if (!mock) return undefined
  try {
    const role = sessionStorage.getItem(demoRoleKey)
    if (role !== null && Object.hasOwn(roleNames, role)) return role as Role
  } catch { /* Role selection still works in memory when tab storage is unavailable. */ }
}

function rememberDemoRole(role?: Role) {
  try {
    if (role) sessionStorage.setItem(demoRoleKey, role)
    else sessionStorage.removeItem(demoRoleKey)
  } catch { /* Dataset-only navigation preference. */ }
}

function current(): Route {
  const route = location.hash.slice(1).split('?')[0]
  if (!route || route === 'home' || route === 'journey') return 'home'
  if (route === 'signin' || route === 'join' || route === 'workspace') return route
  return Object.hasOwn(pages, route) ? route as Page : 'unknown'
}
function Content({page,admin,hosted,role}: {admin:boolean; hosted:boolean; role:string; page:keyof typeof routes}) {
  const readDirectory = page !== 'volunteers' || admin || (publicDemo && role === 'volunteer')
  const {data,error,refreshing,refresh} = useResource(routes[page], mock && page === 'shelters' && role === 'shelter' ? shelterDemo.get : get, readDirectory)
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
    {!readOnly && page === 'centres' && admin && <CentreRegistration refresh={refresh}/>}
    {!readOnly && page === 'shelters' && (admin || role === 'shelter') &&
      <ShelterRegistration admin={admin} hosted={hosted} refresh={refresh}/>}
    {page === 'volunteers' && <>
        {!readOnly && <VolunteerApplication/>}
        {!readOnly && (admin || role === 'volunteer') && <VolunteerAvailability
          admin={admin} entityId={mock && role === 'volunteer' ? datasetVolunteerId : hosted ? '' : localEntityId()}
          volunteers={admin && Array.isArray(data) && !error ? data.filter((row): row is Volunteer => 'volunteer_id' in row) : undefined}
          refresh={admin ? refresh : undefined}/>}
        {admin && (mock ? <p>Application review is available in a connected administrator workspace.</p> : <ApplicationQueue allowReview={!readOnly}/>)}
      </>}
    {hosted && admin && page === 'shelters' && Array.isArray(data) && data.length > 0 && !error &&
      <a className="action" href="#requests">Open shelter requests</a>}
    {page!=='dashboard' && Array.isArray(data) &&
      <Suspense fallback={<p role="status" className="loading">Loading directory…</p>}>
        <Directory items={mock && role === 'centre' ? data.filter(row => 'centre_id' in row && row.centre_id === datasetCentreId) : data} kind={page} donationHistory={admin || role === 'centre'}/>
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
  const [practiceActor, setPracticeActor] = useState(demoActor)
  const [demoRole, setDemoRole] = useState(storedDemoRole)
  const [localRole, setLocalRole] = useState<Role>()
  const [hostedRole, setHostedRole] = useState<Role>()
  const [signedIn, setSignedIn] = useState(hasHostedSession)
  const [authError, setAuthError] = useState('')
  const [authBusy, setAuthBusy] = useState(!publicDemo && !mock && !connectedDemo && hostedEnabled && atCallback)
  const [accessError, setAccessError] = useState('')
  const [accessAttempt, retryAccess] = useState(0)
  const [navigationCollapsed, setNavigationCollapsed] = useState(false)
  const hosted = !publicDemo && !mock && !connectedDemo && hostedEnabled
  const local = !publicDemo && !explicitSecure && !mock && !connectedDemo && !hosted && import.meta.env.DEV
  const role = publicDemo ? practiceActor.role : mock ? demoRole : hosted ? (signedIn ? hostedRole : undefined) : localRole
  const admin = role === 'admin'
  const visible = publicDemo && role === 'donor' ? (['dashboard', 'centres', 'donations', 'volunteers'] as const)
    : publicDemo && (role === 'centre' || role === 'shelter') ? pagesFor(role).filter(key => key !== 'volunteers')
    : role ? pagesFor(role) : []
  const accessPage = page === 'signin' || page === 'join'
  const active = (page === 'workspace' || page === 'unknown' || accessPage || page === 'home')
    ? (role ? startPage[role] : 'dashboard') : page
  const restricted = !visible.some(key => key === active)

  useEffect(() => {
    if (!local) return
    return watchLocalSession(() => setLocalRole(undefined))
  }, [local])

  useEffect(() => {
    if (!hosted) return
    const unsubscribe = watchHostedSession(() => {
      const active = hasHostedSession()
      setSignedIn(active)
      if (!active) {
        cancelSessionRequests()
        setHostedRole(undefined)
        setAccessError('')
        setAuthError('Sign in again to open your workspace.')
      }
    })
    if (atCallback) {
      void finishHostedSignIn().catch(() => setAuthError('Sign-in could not be completed. Try again.'))
        .finally(() => {
          navigate(current())
          setRouteQuery(location.hash.split('?')[1] ?? '')
          setAuthBusy(false)
        })
    } else if (current() !== 'home' && current() !== 'join' && current() !== 'signin' &&
        shouldRestoreHostedSession() && !hasHostedSession()) {
      void signInHosted(location.hash).catch(() => setAuthError('Session restoration could not start. Sign in again.'))
    }
    return unsubscribe
  }, [hosted])

  useEffect(() => {
    if (!hosted || !signedIn) return
    const controller = new AbortController()
    void readHostedWorkspace(controller.signal).then(result => {
      if (controller.signal.aborted) return
      if (result) setHostedRole(result)
      else setAccessError('The API could not identify a supported workspace for this account.')
    }).catch(error => {
      if (!controller.signal.aborted) setAccessError(error instanceof Error ? error.message : 'Unable to check workspace access.')
    })
    return () => controller.abort()
  }, [hosted, signedIn, accessAttempt])

  async function beginHostedSignIn() {
    if (authBusy) return
    setAuthError('')
    setAuthBusy(true)
    try { await signInHosted(accessPage ? '#workspace' : location.hash) }
    catch {
      setAuthError('Sign-in could not start. Check the hosted sign-in configuration.')
      setAuthBusy(false)
    }
  }

  async function beginLocalSignIn(value: string) {
    setAuthError('')
    setAuthBusy(true)
    try {
      setLocalRole(await connectLocal(value) as Role)
      if (accessPage || page === 'unknown') location.hash = 'workspace'
    } catch {
      setAuthError('Unable to connect. Check that the local API is running and the development JWT is valid.')
    } finally {
      setAuthBusy(false)
    }
  }

  async function enterDemo(chosen: Role) {
    setAuthError('')
    if (publicDemo) {
      try {
        const store = await demoStore()
        changeDemoActor({role: chosen, entity: store.suggested(chosen)})
      } catch {
        setAuthError('The local demo fixtures could not be loaded. Reload to retry.')
      }
      return
    }
    if (mock) {
      setDemoRole(chosen)
      rememberDemoRole(chosen)
      // Keep the page and query string when a bookmarked route belongs to the selected role.
      if (!Object.hasOwn(pages, page) || !pagesFor(chosen).includes(page as Page)) location.hash = 'workspace'
      return
    }
    if (!connectedDemo) return
    setAuthBusy(true)
    try {
      const status = await get('health', AbortSignal.timeout(12000))
      if (status.status !== 'ok' || !status.contract_version) throw new Error('Unexpected health response.')
      setAuthError('The API health check passed. Workspace access requires an approved demo identity from the backend team.')
    } catch {
      setAuthError('The configured API health check failed. Verify the isolated API URL and browser CORS settings.')
    } finally {
      setAuthBusy(false)
    }
  }

  function leave() {
    setAuthError('')
    location.hash = 'signin'
    if (mock) {
      setDemoRole(undefined)
      rememberDemoRole()
    }
    else if (hosted) {
      setAuthBusy(true)
      void signOutHosted().catch(() => setAuthError('Cognito sign-out could not be completed.'))
        .finally(() => setAuthBusy(false))
    } else disconnectLocal()
  }
  function changeDemoActor(actor: DemoActor, defaultPage = true) {
    selectDemoActor(actor)
    setPracticeActor(actor)
    if (defaultPage) location.hash = 'dashboard'
  }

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
    if (publicDemo || page === 'home' || accessPage || !role) return
    const controller = new AbortController()
    get('health',controller.signal).then(data => report('API '+ data.contract_version+' · '+data.status))
      .catch(() => { if (!controller.signal.aborted) report('Health check failed') })
    return () => controller.abort()
  },[page, accessPage, role])
  if (page === 'home' && !authBusy) return <ReducedMotion.Provider value={reduced}>
    <Landing reduced={reduced} system={system} toggle={toggle} role={role ?? ''} hosted={hosted}/>
  </ReducedMotion.Provider>
  if (accessPage || !role || authBusy) return <NetworkAccess key={page === 'join' ? 'join' : 'access'}
    reduced={reduced} joining={page === 'join'}
    mock={mock || publicDemo} connectedDemo={connectedDemo && !publicDemo} publicDemo={publicDemo} enterDemo={chosen => void enterDemo(chosen)} hosted={hosted} local={local} busy={authBusy || (signedIn && !role && !accessError)}
    error={authError || accessError} signIn={() => void beginHostedSignIn()} connect={beginLocalSignIn}
    leave={leave} active={!publicDemo && !mock && (Boolean(role) || signedIn)} ready={Boolean(role)}
    retry={signedIn && accessError ? () => {
      setAccessError('')
      retryAccess(value => value + 1)
    } : undefined}/>
  const shownRole = role
  return <ReducedMotion.Provider value={reduced}><div className="operations" data-motion={reduced ? 'reduced' : 'full'}
    data-workspace-page={active} data-demo-workspace={mock || publicDemo ? role : undefined} data-navigation={navigationCollapsed ? 'collapsed' : 'expanded'}>
    <InternalEffects reduced={reduced}/>
    <a className="workspace-skip" href="#workspace-content" onClick={event => {
      event.preventDefault()
      document.getElementById('workspace-content')?.focus()
    }}>Skip to content</a>
    <header className="workspace-sidebar">
      <a href="#home" className="brand workspace-brand" title="Blanket Run"><img src="/mark.svg" width="38" alt=""/><span>Blanket Run</span></a>
      <nav id="workspace-navigation" aria-label="Operations">{visible.map(key => <a key={key} aria-current={!restricted && active===key ? 'page' : undefined}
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
          <span className="workspace-context">{roleNames[role]} workspace</span>
        </div>
        <div className="settings">
          <span className="mode">{publicDemo ? 'Public Demo' : mock ? 'Dataset demo' : hosted ? 'Connected API' : 'Local API'}</span>
          {publicDemo && <a href={secureEntry}>Secure Operations Login</a>}
          {readOnly && <span className="mode">Read-only</span>}
          {!publicDemo && <button onClick={leave}>{mock ? 'Change demo role' : 'Sign out'}</button>}
          <button type="button" className="motion-switch" aria-pressed={reduced}
            disabled={system} aria-label="Reduce motion" onClick={toggle}
            title={system ? 'Motion reduced by device settings' : reduced ? 'Enable animations' : 'Reduce motion'}>
            <Icon name={reduced ? 'play' : 'pause'}/>
          </button>
        </div>
      </div>
      {publicDemo && <DemoConsole actor={practiceActor} onActor={changeDemoActor}/>}
      {mock && <p className="wrap workspace-demo-notice">Synthetic records from the local dataset preview.</p>}
      {authError && <p className="wrap" role="alert">{authError}</p>}
    <Suspense key={publicDemo ? JSON.stringify(practiceActor) : 'secure'} fallback={<section className="wrap"><p role="status">Loading workspace…</p><WorkspaceSkeleton/></section>}>
      {restricted ? <main className="wrap directory">
        <section className="panel grid gap-3"><h1>{pages[active]}</h1><p role="status">{active === 'map' || active === 'analytics' ? 'Administrator access is required.' : 'This page is unavailable for your account.'}</p>
          <a className="underline" href="#workspace">Return to my workspace</a>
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
