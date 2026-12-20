import { useEffect, useState } from 'react'
import { ApiFailure, mock, post, shelterDemo } from './api'
import { useRef } from 'react'
import type { AllocationPlan, AllocationResult } from './blanket-run-contract/types'
import { Journey } from './Deliveries'
import { useResource } from './useResource'
import { AllocationFlow, ValueTrack } from './WorkspaceVisuals'
import { publicDemo } from './demoSession'

type Intent = {request: string, key: string, plan?: AllocationPlan}

export default function Allocation({admin}: {admin: boolean}) {
  const shelters = useResource('listPriorities')
  const requests = useResource('listRequests', mock && !admin ? shelterDemo.get : undefined)
  const demoCentres = useResource('listCentres', undefined, publicDemo && admin)
  const demoVolunteers = useResource('listVolunteers', undefined, publicDemo && admin)
  const [selected, select] = useState('')
  const [plan, preview] = useState<AllocationPlan>()
  const [result, show] = useState<AllocationResult>()
  const [retry, remember] = useState<Intent>()
  const [busy, loading] = useState(false)
  const sending = useRef(false)
  const [error, report] = useState('')
  const [now, tick] = useState(Date.now)
  useEffect(() => {
    if (!plan) return
    const timer = window.setInterval(() => tick(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [plan])
  const expired = plan && !(Date.parse(plan.expires_at) > now)
  const refresh = () => { shelters.refresh(); requests.refresh() }
  const ranked = mock && !admin
    ? shelters.data?.filter(row => requests.data?.some(request => request.shelter_id === row.shelter_id))
    : shelters.data
  const shelter = ranked?.find(s => s.shelter_id === selected) ?? ranked?.[0]
  const pending = requests.data?.filter(r => r.remaining_quantity > 0 &&
    ['pending_allocation','partially_allocated'].includes(r.status) &&
    ranked?.some(row => row.shelter_id === r.shelter_id))
  const stale = Boolean(shelters.error || requests.error)
  function clear() {
    preview(undefined)
    show(undefined)
    remember(undefined)
    report('')
  }
  async function run(intent: Intent) {
    if (sending.current) return
    sending.current = true
    loading(true)
    clear()
    try {
      if (intent.plan) {
        show(await post({key:'approveAllocation',body:{plan_id:intent.plan.plan_id},idempotencyKey:intent.key}))
      } else {
        const response = await post({key:'planAllocation',body:{request_id:intent.request},idempotencyKey:intent.key})
        tick(Date.now)
        preview(response)
      }
    } catch (e) {
      const message = e instanceof Error ? e.message : 'Request failed.'
      if (e instanceof ApiFailure && e.status === 409) {
        refresh()
        if (intent.plan && message.includes('Retry with the original key')) {
          remember(intent)
          report(message)
        } else {
          report(message + ' Review updated demand and preview again.')
        }
      } else {
        if (!(e instanceof ApiFailure) || e.status >= 500 || e.status === 429) remember(intent)
        report(message)
      }
    } finally {
      sending.current = false
      loading(false)
    }
  }
  return <main className="wrap directory grid gap-5">
    <div className="toolbar banner"><h1>Allocation centre</h1>
      <button disabled={busy || shelters.refreshing || requests.refreshing} onClick={refresh}>Refresh</button>
    </div>
    <div className="flex gap-3 flex-wrap items-center">
      {mock && <span className="mode">Simulated routing</span>}
      {publicDemo && <span className="mode">Simulated weather and routes</span>}
      {ranked && <b>{ranked.length} eligible shelters · {ranked.filter(s => s.priority.level==='high').length} high priority</b>}
      {pending && <span>{pending.length} eligible requests</span>}
      {mock && <span>Read-only demo · Connect the local API to preview and approve.</span>}
      {mock && <span>Seed scores may be unscored. The backend calculates priorities when connected.</span>}
    </div>
    {(shelters.refreshing || requests.refreshing) && <p role="status">Loading allocation data…</p>}
    {stale && <p role="alert">Refresh before planning. {shelters.error} {requests.error}</p>}
    {ranked?.length === 0 && <p>No shelter priorities available.</p>}
    {shelter && <div className="allocation-grid">
      <section className="panel">
        <h2>Shelter priorities</h2>
        <div className="priority-list">
          {ranked?.map(s => <button key={s.shelter_id} disabled={busy || !!retry}
            aria-pressed={s===shelter} onClick={() => {select(s.shelter_id); clear()}}>
            <span>{s.name}<small className="block">{s.shelter_id} · {s.unallocated_demand} needed</small></span>
            <span className="badge">{s.priority.algorithm_version === 'unscored' ? 'Not yet assessed' :
              `${s.priority.level} ${s.priority.score}`}</span>
          </button>)}
        </div>
      </section>
      <div className="grid gap-4 content-start min-w-0">
        <section className="panel grid gap-3">
          <h2>{shelter.name}</h2>
          <p>{shelter.priority.algorithm_version === 'unscored' ? 'Not yet assessed' : shelter.priority.explanation}</p>
          {shelter.priority.algorithm_version !== 'unscored' && (['weather','vulnerability','shortage','urgency','waiting'] as const).map(f =>
            <div key={f} className="flex items-center gap-2 capitalize">
              <span className="w-24">{f}</span>
              <div className="flex-1 min-w-0"><ValueTrack total={100} value={shelter.priority[f]} tone="blue"/></div>
              {shelter.priority[f].toFixed(1)}
            </div>)}
          <small>{shelter.priority.algorithm_version} · Weather {shelter.weather.source}
            {(shelter.weather.stale || shelter.weather.source==='unavailable') && ' · Review weather before approval'}
          </small>
        </section>
        <section className="panel grid gap-3" aria-live="polite">
          <h2>Open requests</h2>
          {pending && !pending.some(r => r.shelter_id===shelter.shelter_id) && <p>No open requests.</p>}
          {pending?.filter(r => r.shelter_id===shelter.shelter_id).map(r =>
            <div key={r.request_id} className="flex flex-wrap items-center justify-between gap-2">
              <div><b>{r.request_id}</b> · {r.remaining_quantity} outstanding
                {r.priority.algorithm_version === 'unscored' ? <p>Not yet assessed</p> :
                  <details><summary>{r.priority.level} priority · Score {r.priority.score} / 100</summary>
                    <p>{r.priority.explanation}</p>
                  </details>}
              </div>
              {admin && <button disabled={mock || busy || stale || !!retry} onClick={() => {
                select(shelter.shelter_id)
                void run({request:r.request_id,key:crypto.randomUUID()})
              }}>Preview allocation</button>}
            </div>)}
          {admin && <p>Preview leaves inventory unchanged. Approval reserves blankets and creates delivery tasks.</p>}
        </section>
      </div>
    </div>}
    {(busy || error || retry || plan || result) && <section className="panel grid gap-3">
          {busy && <p className="action-progress" role="status">Processing…</p>}
          {error && <p role="alert">{error}</p>}
          {retry && <div>
            {retry.plan && <p>Approval outcome unknown for {retry.plan.plan_id}. Retry with the same key or check deliveries.</p>}
            <button disabled={busy} onClick={() => { void run(retry) }}>Retry {retry.plan?'approval':'preview'}</button>
            {!retry.plan && <button onClick={clear}>Dismiss</button>}
          </div>}
          {plan && <>
            <h2>Preview · {plan.request_id}</h2>
            <p>{plan.candidates.length} proposed trips · {plan.unallocated_quantity} unallocated</p>
            <AllocationFlow rows={plan.candidates} remaining={plan.unallocated_quantity} approved={false}/>
            {!plan.candidates.length && <p>No feasible trip was returned. Review stock and volunteer availability before previewing again.</p>}
            {publicDemo && <p>Each trip serves the largest feasible quantity first. Ties favour
              lower simulated journey time per blanket, then stable centre and volunteer IDs.</p>}
            {plan.candidates.map(c => <div key={c.volunteer_id}>
              <Journey item={c}/>
              {publicDemo && <p>{demoCentres.data?.find(row=>row.centre_id===c.centre_id)?.available_blankets ?? '—'} available at the centre ·
                {' '}{demoVolunteers.data?.find(row=>row.volunteer_id===c.volunteer_id)?.capacity_blankets ?? '—'} blanket capacity · Approved volunteer</p>}
            </div>)}
            <p>{expired?'Plan expired. Preview again.':'Expires '+new Date(plan.expires_at).toLocaleString()}</p>
            <button className="approve" disabled={busy || expired || stale || !plan.candidates.length}
              onClick={() => { void run({request:plan.request_id,plan,key:crypto.randomUUID()}) }}>Approve and reserve</button>
          </>}
          {result && <>
            <h2 className="confirmation-slip" role="status">{result.deliveries.length} tasks created</h2>
            <p>{result.unallocated_quantity} blankets still unallocated</p>
            <AllocationFlow rows={result.deliveries} remaining={result.unallocated_quantity} approved/>
            {result.deliveries.map(d => <div key={d.delivery_id}>
              <b>{d.delivery_id}</b> · {d.status.replaceAll('_',' ')} · Request {d.request_id}<Journey item={d}/>
            </div>)}
            <a className="action" href="#deliveries">View deliveries</a>
          </>}
    </section>}
  </main>
}
