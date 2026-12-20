import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiFailure, get, mock, post, readOnly as integrationReadOnly, shelterDemo } from './api'
import type { RequestCreate, Shelter, ShelterRequest as RequestRecord } from './blanket-run-contract/types'
import { unrequestedDemand } from './requestDemand'
import { useResource } from './useResource'
import { ValueTrack } from './WorkspaceVisuals'

const statusLabels: Record<RequestRecord['status'], string> = {
  pending_allocation: 'Pending allocation', partially_allocated: 'Partially allocated',
  allocated: 'Allocated', fulfilled: 'Fulfilled', cancelled: 'Cancelled',
}

function RequestPriority({priority}: Pick<RequestRecord, 'priority'>) {
  if (priority.algorithm_version === 'unscored') return <p>Allocation priority · Not yet assessed</p>
  return <div>
    <p>Allocation priority · <strong className="capitalize">{priority.level}</strong> · Score {priority.score} / 100</p>
    <p>{priority.explanation}</p>
  </div>
}

function RequestHistory({records, shelter, visual}: {records: RequestRecord[]; shelter: Shelter; visual: boolean}) {
  const history = records.filter(row => row.shelter_id === shelter.shelter_id)
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || a.request_id.localeCompare(b.request_id))
  return <section className="grid gap-3 mt-5" aria-label="Request history">
    <h3>Request history</h3>
    {history.length === 0 && <p>No requests for this shelter yet.</p>}
    {history.map(row => <article key={row.request_id} className="grid gap-2 border-t border-current/20 pt-3">
      <h4>{row.request_id}</h4>
      <p><time dateTime={row.created_at}>{new Date(row.created_at).toLocaleString()}</time> · {statusLabels[row.status]}</p>
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div><dt>Requested</dt><dd>{row.requested_quantity}</dd></div>
        <div><dt>Committed</dt><dd>{row.committed_quantity}</dd></div>
        <div><dt>Delivered</dt><dd>{row.delivered_quantity}</dd></div>
        <div><dt>Remaining</dt><dd>{row.remaining_quantity}</dd></div>
      </dl>
      {visual && <div className="record-gauges">
        <p><span>Delivered vs requested</span><span>{row.delivered_quantity} / {row.requested_quantity}</span></p>
        <ValueTrack value={row.delivered_quantity} total={row.requested_quantity}/>
        <p><span>Committed vs requested</span><span>{row.committed_quantity} / {row.requested_quantity}</span></p>
        <ValueTrack value={row.committed_quantity} total={row.requested_quantity} tone="gold"/>
      </div>}
      <RequestPriority priority={row.priority}/>
    </article>)}
  </section>
}

function ShelterDetails({shelter}: {shelter: Shelter}) {
  const {population: p} = shelter
  return <details className="request-details">
    <summary>Shelter details · {p.total} residents</summary>
    <p>{shelter.address} · {shelter.location.latitude.toFixed(4)}, {shelter.location.longitude.toFixed(4)}</p>
    <p>Coordinator {shelter.contact_name} · {shelter.contact_number}</p>
    <dl>
      <div><dt>Usable blankets</dt><dd>{shelter.existing_blankets}</dd></div>
      <div><dt>Required blankets</dt><dd>{shelter.required_blankets}</dd></div>
      {Object.entries({
        'Ages 0–7': p.children_0_7, 'Ages 8–59': p.residents_8_59, 'Ages 60–69': p.elderly_60_69,
        'Ages 70–79': p.elderly_70_79, 'Ages 80–89': p.elderly_80_89, 'Ages 90+': p.elderly_90_plus,
      }).map(([age, total]) => <div key={age}><dt>{age}</dt><dd>{total}</dd></div>)}
    </dl>
  </details>
}

export function LocalTokenForm({connect, className}: {connect: (value: string) => void; className?: string}) {
  const [invalid, setInvalid] = useState(false)
  return <form className={className} onSubmit={event => {
    event.preventDefault()
    try { connect(String(new FormData(event.currentTarget).get('token')).trim()) }
    catch { setInvalid(true) }
  }}>
    <label className="grid gap-2">Development JWT
      <input required type="password" name="token" autoComplete="off"/>
    </label>
    {invalid && <p role="alert">Check the token and its role.</p>}
    <button type="submit">Connect</button>
  </form>
}

export function ShelterRequestForm({onConfirmed, onBusy, showOperationsLinks, scope = 'shelter', inWorkspace = false}: {
  onConfirmed?: () => void; onBusy?: (busy: boolean) => void; showOperationsLinks?: boolean
  scope?: 'shelter' | 'admin' | 'hosted'; inWorkspace?: boolean
}) {
  const demoShelter = mock && scope === 'shelter'
  const readOnly = integrationReadOnly || (mock && !demoShelter)
  const read = demoShelter ? shelterDemo.get : get
  const shelters = useResource('listShelters', read)
  const requests = useResource('listRequests', read)
  const [selected, setSelected] = useState('')
  const chooseShelter = scope !== 'shelter'
  const shelter = chooseShelter ? shelters.data?.find(row => row.shelter_id === selected) :
    shelters.data?.length === 1 ? shelters.data[0] : undefined
  const max = shelter && requests.data ? unrequestedDemand(shelter, requests.data) : 0
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [receipt, setReceipt] = useState<RequestRecord>()
  const [retry, setRetry] = useState(false)
  const submission = useRef<{body: RequestCreate; idempotencyKey: string} | undefined>(undefined)
  const sending = useRef(false)
  const resultHeading = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    if (receipt) resultHeading.current?.focus()
  }, [receipt])

  function refresh() {
    shelters.refresh()
    requests.refresh()
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (sending.current) return
    let intent = submission.current
    if (!retry || !intent) {
      if (readOnly || !shelter || shelter.status !== 'active' || shelters.error || requests.error ||
        shelters.refreshing || requests.refreshing) return
      const values = new FormData(event.currentTarget)
      const requested_quantity = Number(values.get('quantity'))
      const reason = String(values.get('reason') ?? '').trim()
      const urgency = values.get('urgency')
      if (!Number.isSafeInteger(requested_quantity) || requested_quantity < 1 || requested_quantity > max || !reason) {
        setError('Enter a valid quantity and a reason for the request.')
        return
      }
      if (urgency !== 'low' && urgency !== 'medium' && urgency !== 'high') {
        setError('Select a reported urgency.')
        return
      }
      const body: RequestCreate = {
        shelter_id: shelter.shelter_id, requested_quantity, reason, urgency,
      }
      if (!intent || JSON.stringify(intent.body) !== JSON.stringify(body)) {
        intent = {body, idempotencyKey: crypto.randomUUID()}
      }
    }
    submission.current = intent
    sending.current = true
    setBusy(true)
    onBusy?.(true)
    setError('')
    try {
      const send = demoShelter ? shelterDemo.post : post
      const result = await send({key:'createRequest', ...intent})
      if (!result.request_id || result.shelter_id !== intent.body.shelter_id ||
        result.requested_quantity !== intent.body.requested_quantity || !Object.hasOwn(statusLabels, result.status)) {
        throw new Error('Unexpected request confirmation.')
      }
      setReceipt(result)
      setRetry(false)
      submission.current = undefined
      onConfirmed?.()
    } catch (failure) {
      const status = failure instanceof ApiFailure ? failure.status : undefined
      const uncertain = status === undefined || status === 429 || status >= 500
      setRetry(uncertain)
      if (!uncertain) submission.current = undefined
      if (status === 409 || status === 401 || status === 403) refresh()
      setError(uncertain
        ? 'Confirmation is unavailable. Retry this submission to recover its outcome.'
        : failure instanceof Error ? failure.message : 'The request could not be submitted.')
    } finally {
      sending.current = false
      setBusy(false)
      onBusy?.(false)
    }
  }

  const confirmation = receipt && <div className={inWorkspace ? 'confirmation-slip grid gap-2' : 'request-receipt'}>
    <h3 tabIndex={-1} ref={resultHeading}>{mock ? 'Demo request received' : 'Request received'}</h3>
    <p>{receipt.requested_quantity} {receipt.requested_quantity === 1 ? 'blanket' : 'blankets'} · {statusLabels[receipt.status]}</p>
    <p>Reference <strong>{receipt.request_id}</strong></p>
    <RequestPriority priority={receipt.priority}/>
    {mock && <p>This practice request belongs to the fictional shelter and resets when the preview server restarts.</p>}
    {showOperationsLinks && !mock && <div className="request-links"><a href="#deliveries">View deliveries</a></div>}
  </div>

  const readError = shelters.error || requests.error
  const loading = shelters.refreshing || requests.refreshing
  const canSubmit = !readOnly && !receipt && shelter?.status === 'active' && max > 0 && !readError
  const history = requests.data && receipt && !requests.data.some(row => row.request_id === receipt.request_id)
    ? [...requests.data, receipt] : requests.data
  return <>
    {demoShelter && <p className="request-mode">Local shelter demo · fictional records</p>}
    {readOnly && <p>Request history is read-only.</p>}
    {loading && <p role="status">Loading shelter information…</p>}
    {readError && <p role="alert">{readError} <button type="button" onClick={refresh}>Retry reads</button></p>}
    {!loading && !readError && !shelters.data?.length && <p>No shelters are available for this account.</p>}
    {chooseShelter && !readError && !!shelters.data?.length && <div className="request-fields">
      <label>Shelter<select value={selected} disabled={busy || retry || (!inWorkspace && Boolean(receipt))} onChange={event => {
        setSelected(event.target.value)
        setReceipt(undefined)
        setError('')
        submission.current = undefined
      }}>
        <option value="">Select a shelter</option>
        {shelters.data.map(row => <option key={row.shelter_id} value={row.shelter_id}>
          {row.name} · {row.shelter_id}
        </option>)}
      </select></label>
    </div>}
    {shelter && !readError && <>
      <h3>{shelter.name}</h3>
      {!inWorkspace && <ShelterDetails shelter={shelter}/>}
      {!receipt && !readOnly && (shelter.status !== 'active' ? <p>This shelter must be active to request blankets.</p> :
        requests.data && <p>{max === 0 ? 'Existing requests cover the outstanding demand.' :
          <><strong>{max}</strong> blankets still needed without an open request.</>}</p>)}
    </>}
    {!readError && confirmation}
    {receipt && inWorkspace && !readError && shelter?.status === 'active' && max > 0 &&
      <button type="button" onClick={() => setReceipt(undefined)}>Start another request</button>}
    {!receipt && !readOnly && <form className="request-fields" key={shelter?.shelter_id} onSubmit={submit}>
      {error && <p role="alert">{error}</p>}
      <fieldset hidden={!canSubmit && !retry} disabled={busy || retry || !canSubmit}>
        <div className="request-field-row">
          <label>Blankets requested<input name="quantity" type="number" min={1} max={max} step={1} required/></label>
          <label>Reported urgency<select name="urgency" defaultValue="medium" required aria-describedby="reported-urgency-help">
            <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option>
          </select></label>
        </div>
        <p id="reported-urgency-help">The backend calculates final allocation priority using reported urgency and other factors.</p>
        <label>Reason<textarea name="reason" rows={3} required/></label>
      </fieldset>
      {(retry || canSubmit) &&
        <button className={inWorkspace ? undefined : 'winter-button'} type="submit" disabled={busy || (!retry && loading)}>
          {busy ? 'Submitting…' : retry ? 'Retry submission' : mock ? 'Submit demo request' : 'Submit request'}
        </button>}
    </form>}
    {shelter && history && !readError && <RequestHistory records={history} shelter={shelter} visual={inWorkspace}/>}
  </>
}
