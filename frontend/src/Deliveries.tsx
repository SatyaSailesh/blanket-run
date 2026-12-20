import { useEffect, useMemo, useState } from 'react'
import { delivery, mock, readOnly, shelterDemo } from './api'
import type { AllocationCandidate, Delivery } from './blanket-run-contract/types'
import { useResource } from './useResource'
import { DeliveryControls } from './DeliveryControls'
import { beforePickup, type DeliveryAction } from './deliveryActions'
import { datasetCentreId, datasetVolunteerId } from './workspaceAccess'
import { projectMap, routeSegments } from './operationsData'
import { DeliveryTimeline, StatusPill } from './WorkspaceVisuals'

const routeLabels = {
  amazon_location: 'Amazon Location route',
  cached: 'Cached route',
  simulated: 'Simulated route',
} satisfies Record<Delivery['route']['source'], string>

export function Journey({item}: {item: AllocationCandidate | Delivery}) {
  const paths = useMemo(() => {
    const segments = routeSegments(item.route.geometry)
    const project = projectMap(segments.flat())
    return segments.map(segment => segment.map(point => project(point).join(',')).join(' '))
  }, [item.route.geometry])

  return <div className="border-t border-stone-200 py-3">
    <b>{item.quantity} blankets</b> · {item.centre_id} → {item.shelter_id} · Volunteer {item.volunteer_id}
    <p>{item.route.geometry.length > 1
      ? <>{routeLabels[item.route.source]} · {item.route.distance_km} km · {item.route.duration_minutes} min</>
      : 'Route details unavailable'}</p>
    {paths.length > 0 && <div className="relief-route-stage" data-source={item.route.source}>
      <svg viewBox="0 0 800 500" role="img" aria-label={routeLabels[item.route.source] + ' shape'}>
        {paths.map((points, index) => <polyline key={index} points={points} pathLength="1"/>)}
      </svg>
    </div>}
    {item.route.geometry.length > 1 && <details>
      <summary>Route waypoints</summary>
      <ol className="list-decimal pl-5 max-h-40 overflow-auto" tabIndex={0} aria-label="Backend route waypoints">
        {item.route.geometry.map((point, index) => <li key={index}>{point.latitude}, {point.longitude}</li>)}
      </ol>
    </details>}
  </div>
}

function Detail({record,role,refresh,inScope,onOutcome}: {
  record: Delivery; role:string; refresh:()=>void; inScope:boolean; onOutcome:(previous:Delivery,next:Delivery,action:DeliveryAction)=>void
}) {
  const [data, setData] = useState<Delivery>()
  const [error, setError] = useState('')
  const [revision, retry] = useState(0)
  const [loadedRevision, markLoaded] = useState(-1)
  useEffect(() => {
    const controller = new AbortController()
    delivery(record.delivery_id, controller.signal).then(result => {
      if (controller.signal.aborted) return
      setData(result)
      setError('')
      markLoaded(revision)
    }).catch(e => {
      if (controller.signal.aborted) return
      setError(e.message)
    })
    return () => controller.abort()
  }, [record.delivery_id, record.updated_at, revision, inScope])
  function reload() {
    retry(value => value + 1)
    refresh()
  }
  const readable = Boolean(inScope && !error)
  return <>
    {error && <p role="alert">{error} <button type="button" onClick={reload}>Retry details</button></p>}
    {!inScope && <p role="status">This delivery is no longer in your current list.</p>}
    {readable && (!data || revision !== loadedRevision) && <p role="status">Loading details…</p>}
    {readable && data && <>
      <DeliveryTimeline record={data}/>
      <Journey item={data}/>
      <p>Request {data.request_id} · Received {data.received_quantity} · {data.status.replaceAll('_',' ')}</p>
      <p>{data.tracking_mode === 'simulated' ? 'Simulated position' : 'Reported GPS position'} · {data.position.latitude}, {data.position.longitude}</p>
      {(data.status === 'in_transit' || data.status === 'handover_pending') &&
        <p>Current physical custodian · Volunteer {data.volunteer_id}{data.status === 'handover_pending' && ' · Handover awaiting confirmation'}</p>}
      {beforePickup.includes(data.status) && <p>Reservation expires {new Date(data.reservation_expires_at).toLocaleString()}</p>}
      <p>Updated {new Date(data.updated_at).toLocaleString()}</p>
    </>}
    {!mock && !readOnly && data && <DeliveryControls record={data} role={role}
      blocked={!readable || revision !== loadedRevision || Date.parse(record.updated_at) > Date.parse(data.updated_at)}
      onUpdate={(next, action) => {
        onOutcome(data, next, action)
        setData(next)
      }} refresh={reload}/>}
  </>
}

export default function Deliveries({role, initialId = ''}: {role:string; initialId?:string}) {
  const {data: records, error, refresh, refreshing} = useResource('listDeliveries')
  const shelter = useResource('listShelters', shelterDemo.get, mock && role === 'shelter')
  const data = mock && role !== 'admin' ? records?.filter(record =>
    (role === 'volunteer' && record.volunteer_id === datasetVolunteerId) ||
    (role === 'centre' && record.centre_id === datasetCentreId) ||
    (role === 'shelter' && record.shelter_id === shelter.data?.[0]?.shelter_id)) : records
  const [query, search] = useState(initialId)
  const [status, filter] = useState('')
  const [openedRecord, open] = useState<Delivery>()
  const [openInitial, setOpenInitial] = useState(Boolean(initialId))
  const opened = openInitial ? data?.find(row => row.delivery_id === initialId) : openedRecord
  const [outcome, setOutcome] = useState('')
  const rows = data?.filter(d => (!status || d.status === status) &&
    [d.delivery_id,d.request_id,d.centre_id,d.shelter_id,d.volunteer_id].some(id =>
      id.toLowerCase().includes(query.trim().toLowerCase())))
    .sort((a,b) => Date.parse(b.updated_at)-Date.parse(a.updated_at))
  const selected = data?.find(row => row.delivery_id === opened?.delivery_id)
  const display = opened && !rows?.some(row => row.delivery_id === opened.delivery_id)
    ? [selected ?? opened, ...(rows ?? [])] : rows
  function report(previous: Delivery, next: Delivery, action: DeliveryAction) {
    const change = (action === 'cancelDelivery' || action === 'reportEmergency') && next.status === 'cancelled'
      ? ' · Reservation released' : next.volunteer_id !== previous.volunteer_id
        ? ` · Reassigned to ${next.volunteer_id}` : ''
    setOutcome(`${next.delivery_id} · ${next.status.replaceAll('_',' ')}${change}`)
  }
  return <main className="wrap directory grid gap-4">
    <div className="toolbar banner"><h1>Deliveries</h1><button disabled={refreshing} onClick={refresh}>Refresh</button></div>
    <div className="flex gap-3 flex-wrap items-center">
      <input type="search" aria-label="Search deliveries" placeholder="Search by any ID" value={query} onChange={e => search(e.target.value)}/>
      <select aria-label="Delivery status" value={status} onChange={e => filter(e.target.value)}>
        <option value="">All statuses</option>
        {Array.from(new Set([status,...(data ?? []).map(d => d.status)])).filter(Boolean).map(s =>
          <option key={s} value={s}>{s.replaceAll('_',' ')}</option>)}
      </select>
      {mock && <span className="mode">Historical demo · read-only. Connect the local API for delivery actions.</span>}
    </div>
    {mock && role === 'volunteer' && <p>Emergency reporting is available for eligible active assignments in a connected workspace. The dataset shows completed assignments.</p>}
    {mock && role === 'centre' && <p>Pickup confirmation is available when an assigned volunteer is en route to your collection centre in a connected workspace.</p>}
    {shelter.error && <p role="alert">{shelter.error} <button onClick={shelter.refresh}>Retry shelter</button></p>}
    {refreshing && <p role="status">Loading deliveries…</p>}
    {error && <p role="alert">{data && 'Showing last update. '}{error}</p>}
    {rows?.length === 0 && <p>No matching deliveries.</p>}
    {outcome && <p className="confirmation-slip" role="status">{outcome}</p>}
    {display?.map(d => <article className="panel delivery-record" data-status={d.status} key={d.delivery_id}>
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <b>{d.delivery_id}</b>
        {(selected?.delivery_id === d.delivery_id || opened?.delivery_id !== d.delivery_id) && <>
          <StatusPill status={d.status}/>
          <span>{d.centre_id} → {d.shelter_id} · Volunteer {d.volunteer_id} · {d.quantity} blankets</span>
        </>}
        <button aria-expanded={opened?.delivery_id===d.delivery_id} onClick={() => {
          setOpenInitial(false)
          open(opened?.delivery_id===d.delivery_id ? undefined : d)
        }}>
          {opened?.delivery_id===d.delivery_id?'Close':'Details'}
        </button>
      </div>
      {opened?.delivery_id===d.delivery_id && <Detail record={d} role={role} refresh={refresh} inScope={Boolean(selected) && !error} onOutcome={report}/>}
    </article>)}
  </main>
}
