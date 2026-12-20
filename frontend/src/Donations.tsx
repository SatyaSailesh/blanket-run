import { useRef, useState, type FormEvent } from 'react'
import { ApiFailure, localEntityId, mock, post, readOnly } from './api'
import type { Donation, DonationCreate, DonationVerify } from './blanket-run-contract/types'
import { useResource } from './useResource'
import { datasetCentreId } from './workspaceAccess'
import { StatusPill } from './WorkspaceVisuals'
import { publicDemo } from './demoSession'

type Intent = {key: 'createDonation'; body: DonationCreate; idempotencyKey: string} |
  {key: 'verifyDonation'; id: string; body: DonationVerify; idempotencyKey: string}

export default function Donations({role, centreFilter = ''}: {role: string; centreFilter?: string}) {
  const {data, error, refresh, refreshing} = useResource('listDonations')
  const [query, search] = useState('')
  const [page, move] = useState(0)
  const [selected, select] = useState('')
  const [receipt, setReceipt] = useState<{record: Donation; accepted?: number}>()
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const [retry, setRetry] = useState(false)
  const pending = useRef<Intent | undefined>(undefined)
  const sending = useRef(false)
  const mayVerify = !mock && !readOnly && (role === 'admin' || role === 'centre')
  const scopedCentre = role === 'centre' ? (mock ? datasetCentreId : localEntityId()) : ''
  const centres = useResource('listCentres', undefined, mayVerify || publicDemo || (mock && role === 'centre'))
  const rows = data?.filter(row => (!mock || role === 'admin' ||
    (role === 'centre' && row.centre_id === scopedCentre) ||
    (role === 'donor' && row.donor_name === data[0]?.donor_name)) &&
    (!centreFilter || row.centre_id === centreFilter) && [row.donation_id, row.centre_id, row.status].some(
    value => value.toLowerCase().includes(query.trim().toLowerCase()),
  )).sort((first, second) => Date.parse(second.created_at) - Date.parse(first.created_at))
  const pages = Math.max(1, Math.ceil((rows?.length ?? 0) / 25))
  const current = Math.min(page, pages - 1)

  async function run(input: Intent) {
    if (mock || sending.current) return
    const intent = input
    pending.current = intent
    sending.current = true
    setFailure('')
    setReceipt(undefined)
    setBusy(true)
    try {
      const result = intent.key === 'verifyDonation'
        ? await post<'verifyDonation'>(intent)
        : await post<'createDonation'>(intent)
      setReceipt({record:result, accepted:intent.key === 'verifyDonation' ? intent.body.accepted_quantity : undefined})
      select('')
      setRetry(false)
      pending.current = undefined
    } catch (cause) {
      const status = cause instanceof ApiFailure ? cause.status : undefined
      const uncertain = status === undefined || status === 429 || status >= 500
      if (!uncertain) pending.current = undefined
      setRetry(uncertain)
      setFailure(uncertain ? 'Confirmation is unavailable. Retry this submission to recover its outcome.' :
        cause instanceof Error ? cause.message : 'Donation could not be saved.')
      if (status === 409 || status === 403) refresh()
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const centre_id = scopedCentre || String(fields.get('centre') ?? '').trim()
    const donor_name = String(fields.get('donor') ?? '').trim()
    const quantity = Number(fields.get('quantity'))
    if (!centre_id || !donor_name || !Number.isSafeInteger(quantity) || quantity < 1) {
      setFailure('Enter a centre ID, donor name and positive whole quantity.')
      return
    }
    void run({key:'createDonation', body:{centre_id, donor_name, quantity}, idempotencyKey:crypto.randomUUID()})
  }

  return <main className="wrap directory grid gap-5">
    <div className="toolbar banner">
      <h1>Donations</h1>
      <button onClick={refresh} disabled={refreshing}>{error ? 'Retry' : 'Refresh'}</button>
    </div>
    {centreFilter && <p>Collection centre {centreFilter} · <a className="underline" href="#donations">All accessible donations</a></p>}
    {mock && <p className="mode justify-self-start">{role === 'donor' ? 'Fictional donor history' :
      role === 'centre' ? 'Fictional centre history. Physical receipt verification opens for pending donations in a connected workspace.' :
      'Dataset donation history'}</p>}
    {error && <p role="alert">{data && 'Showing the last successful update. '}{error}</p>}
    {failure && <p role="alert">{failure}</p>}
    {busy && <p className="action-progress" role="status">Submitting…</p>}
    {receipt && <p className="confirmation-slip" data-status={receipt.record.status} role="status">Donation {receipt.record.donation_id} · {receipt.record.status} · {receipt.record.quantity} registered
      {receipt.accepted === undefined ? ' · Awaiting physical receipt verification.' :
        ` · ${receipt.accepted} accepted in this verification.`}</p>}
    {centres.error && <p role="alert">{centres.error} <button onClick={centres.refresh}>Retry inventory</button></p>}
    {centres.data?.filter(centre => centre.centre_id === (scopedCentre || centreFilter || query.trim())).map(centre =>
      <p className="panel" key={centre.centre_id}>{centre.name} · {centre.physical_stock} physical · {centre.available_blankets} available · {centre.reserved_blankets} reserved</p>)}
    {retry && <button className="justify-self-start" disabled={busy} onClick={() => {
      if (pending.current) void run(pending.current)
    }}>Retry submission</button>}
    {!readOnly && !retry && <form className="panel grid gap-3" key={receipt?.record.donation_id ?? 'entry'} onSubmit={register}>
      <h2>Register a donation</h2>
      <div className="donation-fields">
        <label>Collection centre ID{publicDemo && !scopedCentre ?
          <select name="centre" required defaultValue={centreFilter}><option value="">Select a centre</option>
            {centres.data?.filter(c=>c.status==='active').map(c=><option key={c.centre_id} value={c.centre_id}>{c.centre_id} · {c.name}</option>)}
          </select> :
          <input name="centre" required maxLength={80} readOnly={Boolean(scopedCentre)} defaultValue={scopedCentre || centreFilter}/>}</label>
        <label>Donor name<input name="donor" required/></label>
        <label>Blankets to register<input name="quantity" type="number" min={1} step={1} required/></label>
      </div>
      <button className="justify-self-start" disabled={mock || busy || (role === 'centre' && !scopedCentre)}>Register donation</button>
    </form>}
    <div className="filters">
      <input type="search" aria-label="Search donations" placeholder="Search by donation ID, centre ID or status"
        value={query} onChange={event => {search(event.target.value); move(0)}}/>
    </div>
    {refreshing && !data && <p role="status">Loading donations…</p>}
    {rows?.length === 0 && <p role="status">No matching donations.</p>}
    <div className="grid gap-3">
      {rows?.slice(current * 25, (current + 1) * 25).map(row => <article key={row.donation_id} className="panel flex flex-wrap items-center gap-4">
        <div className="mr-auto">
          <h2 className="text-xl">{row.donor_name}</h2>
          <p>{row.donation_id} · {row.centre_id} · {row.quantity} blankets registered</p>
          <p><time dateTime={row.created_at}>{new Date(row.created_at).toLocaleString()}</time></p>
          {row.status === 'verified' && <p>Accepted quantity is not included in donation history.</p>}
        </div>
        <StatusPill status={row.status}/>
        {!mock && mayVerify && row.status === 'pending' && !retry && (selected === row.donation_id ?
          <form className="donation-fields" onSubmit={event => {
            event.preventDefault()
            const accepted_quantity = Number(new FormData(event.currentTarget).get('accepted'))
            if (!Number.isSafeInteger(accepted_quantity) || accepted_quantity < 0 || accepted_quantity > row.quantity) return
            void run({key:'verifyDonation', id:row.donation_id, body:{accepted_quantity}, idempotencyKey:crypto.randomUUID()})
          }}>
            <label>Accepted blankets<input type="number" name="accepted" min={0} max={row.quantity} required/></label>
            <p>Enter 0 to reject the receipt.</p>
            <button disabled={busy}>Confirm receipt</button>
            <button type="button" disabled={busy} onClick={() => select('')}>Close</button>
          </form> : <button disabled={busy} onClick={() => select(row.donation_id)}>Verify receipt</button>)}
      </article>)}
    </div>
    {pages > 1 && <div className="paging">
      <span>Page {current + 1} of {pages}</span>
      <button disabled={current === 0} onClick={() => move(current - 1)}>Previous</button>
      <button disabled={current + 1 === pages} onClick={() => move(current + 1)}>Next</button>
    </div>}
  </main>
}
