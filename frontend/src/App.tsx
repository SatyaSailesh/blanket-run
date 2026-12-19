import { useEffect, useState } from 'react'
import type { Centre, Shelter, Volunteer, Dashboard, Operations } from './blanket-run-contract/types'
import { get, mock } from './api'
import { Icon } from './Icon'
import './App.css'

const pages = {
  dashboard: 'Dashboard', centres: 'Collection centres', shelters: 'Shelters', volunteers: 'Volunteers'
}
type Page = keyof typeof pages
const routes = { dashboard: 'dashboard', centres: 'listCentres', shelters: 'listShelters', volunteers: 'listVolunteers' } as const
const links = Object.keys(pages) as Page[]
function current() {
  return links.find(key => location.hash === '#' + key) ?? 'dashboard'
}
function format(value: number) {
  return value.toLocaleString('en-IN')
}

function Overview({data: d}: {data: Dashboard}) {
  const physical = d.available_blankets + d.reserved_blankets
  const metrics = [
    ['heart', 'Blankets delivered', d.delivered_blankets],
    ['truck', 'Active deliveries', d.active_deliveries],
    ['pending', 'Pending requests', d.pending_requests],
    ['emergency', 'Emergency requests', d.emergency_requests],
  ] as const
  return <>
    <section className="hero">
      <p className="flex items-center gap-2 text-sm font-semibold"><Icon name="centres"/> Available blankets</p>
      <strong className="block text-6xl font-bold tracking-tight my-3">{format(d.available_blankets)}</strong>
      <a href="#centres" className="action">View inventory <Icon name="arrow"/></a>
      <small>{d.data_mode} data</small>
    </section>
    <section className="grid grid-cols-2 lg:grid-cols-4 gap-3 md:gap-5">
      {metrics.map(([icon,label,value]) => <article key={label} className={'panel metric ' + icon}>
        <span className="symbol"><Icon name={icon}/></span>
        <div><h2>{label}</h2><b>{format(value)}</b></div>
      </article>)}
    </section>
    <div className="grid md:grid-cols-2 gap-5">
      <section className="panel">
        <h2>Blanket inventory</h2>
        <div className="flex justify-between mt-5">Physical stock at centres <b>{format(physical)}</b></div>
        <div className="flex rounded-full bg-stone-100 overflow-hidden h-3 my-4" aria-hidden="true">
          <div className="bg-emerald-700" style={{flex: d.available_blankets}}/>
          <div className="bg-amber-400" style={{flex: d.reserved_blankets}}/>
        </div>
        <div className="flex flex-wrap gap-5 pb-4">
          <span>🟢 Available <b>{format(d.available_blankets)}</b></span>
          <span>🟡 Reserved <b>{format(d.reserved_blankets)}</b></span>
        </div>
        <p className="row">In transit <b>{format(d.in_transit_blankets)}</b></p>
        <p className="row">Unmet shelter demand <b>{format(d.unmet_demand)}</b></p>
      </section>
      <section className="panel">
        <h2 className="mb-3">Relief network</h2>
        {(['centres','shelters','volunteers'] as const).map(key =>
          <a key={key} href={'#'+key} className="row gap-4 hover:text-emerald-700">
            <span className="symbol"><Icon name={key}/></span>{pages[key]}
            <b className="ml-auto text-lg">{format(d[key])}</b><Icon name="arrow"/>
          </a>)}
      </section>
    </div>
  </>
}

type RecordItem = Centre | Shelter | Volunteer
function identifier(item: RecordItem) {
  return 'centre_id' in item ? item.centre_id : 'shelter_id' in item ? item.shelter_id : item.volunteer_id
}
function facts(item: RecordItem) {
  if ('centre_id' in item) return {Physical: item.physical_stock, Available: item.available_blankets, Reserved: item.reserved_blankets}
  if ('shelter_id' in item) return {Residents: item.population.total, Existing: item.existing_blankets, Required: item.required_blankets, Committed: item.committed_blankets, Unallocated: item.unallocated_demand}
  return {Vehicle: item.vehicle_type, 'Blanket capacity': item.capacity_blankets, Verification: item.verification_status.replaceAll('_',' ')}
}
function Directory({items}: {items: RecordItem[]}) {
  const [query, search] = useState('')
  const filtered = items.filter(item => [item.name, identifier(item), item.status.replaceAll('_',' '), 'address' in item ? item.address : item.vehicle_type].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  if (!items.length) return <p role="status">No records available.</p>
  return <>
    <div className="flex flex-wrap items-center gap-4 justify-between">
      <input type="search" aria-label="Search directory" placeholder="Search by name, ID or status" value={query} onChange={e => search(e.target.value)} />
      <span role="status">{filtered.length} of {items.length} {mock ? 'sample records' : 'records'}</span>
    </div>
    {!filtered.length && <p>No matches. <button onClick={() => search('')}>Clear search</button></p>}
    {filtered.map(item => <article className="panel" key={identifier(item)}>
      <div className="flex justify-between gap-3 flex-wrap">
        <h2>{item.name}</h2><span className="badge">{item.status.replaceAll('_',' ')}</span>
      </div>
      <p>{identifier(item)} {'address' in item && ' · '+item.address}</p>
      <dl className="flex flex-wrap gap-x-12 gap-y-3 my-5">
        {Object.entries(facts(item)).map(([name,value]) => <div key={name}><dt>{name}</dt><dd className="font-bold capitalize text-xl">{value}</dd></div>)}
      </dl>
      <details><summary>Contact details</summary>
        {'contact_name' in item && item.contact_name + ' · '}{item.contact_number}
      </details>
    </article>)}
  </>
}

type Result = Operations[typeof routes[Page]]['response']
function Content({page}: {page: Page}) {
  const [state, update] = useState<{data?: Result, error?: string}>({})
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const signal = controller.signal
    get(routes[page], signal).then(data => {
      if (!signal.aborted) update({data})
    }).catch(error => {
      if (!signal.aborted) update({error: error.message})
    })
    return () => controller.abort()
  }, [page, attempt])
  const loading = !state.data && !state.error
  return <main className="wrap grid gap-5">
    <div className="flex justify-between items-center gap-2">
      <h1>{pages[page]}</h1>
      <button disabled={loading} onClick={() => { update({}); retry(attempt+1) }}><Icon name="refresh"/>{state.error ? 'Retry' : 'Refresh'}</button>
    </div>
    {loading && <p role="status">Loading {pages[page].toLowerCase()}…</p>}
    {state.error && <p className="panel text-red-800" role="alert">{state.error}</p>}
    {state.data && (Array.isArray(state.data) ? <Directory items={state.data}/> : <Overview data={state.data}/>)}
  </main>
}

export default function App() {
  const [page, navigate] = useState(current)
  const [health, report] = useState('Checking service…')
  useEffect(() => {
    const change = () => navigate(current())
    window.addEventListener('hashchange',change)
    const controller = new AbortController()
    get('health',controller.signal).then(data => report('API '+ data.contract_version+' · '+data.status))
      .catch(() => { if (!controller.signal.aborted) report('Health check failed') })
    return () => { window.removeEventListener('hashchange',change); controller.abort() }
  },[])
  return <>
    <header><div className="wrap flex items-center justify-between flex-wrap">
      <a href="#dashboard" className="brand flex items-center gap-2"><img src="/mark.svg" width="39" alt=""/>Blanket Run</a>
      <nav className="flex">{links.map(key => <a key={key} aria-current={page===key ? 'page' : undefined} href={'#'+key}><Icon name={key}/>{pages[key]}</a>)}</nav>
      <span className="mode">{mock ? 'Development mock' : 'API mode'}</span>
    </div></header>
    <Content page={page} key={page}/>
    <footer className="wrap text-xs">{mock ? 'Mock ' : ''}{health}{mock && ' · Directory samples are independent of dashboard totals.'}</footer>
  </>
}
