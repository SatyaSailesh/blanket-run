import { useEffect, useRef, useState } from 'react'
import { ApiFailure, post, type Mutation } from './api'
import type { Delivery } from './blanket-run-contract/types'
import { availableActions, beforePickup, deliveryActions, deliveryMutation, emergencyReasons, type DeliveryAction } from './deliveryActions'

export function DeliveryControls({record,role,onUpdate,refresh,blocked}: {
  record:Delivery; role:string; onUpdate:(next:Delivery, action:DeliveryAction)=>void; refresh:()=>void; blocked:boolean
}) {
  const [chosen, choose] = useState<DeliveryAction>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState<Mutation<DeliveryAction>>()
  const sending = useRef(false)
  const [now, setNow] = useState(Date.now)
  const before = beforePickup.includes(record.status)
  useEffect(() => {
    if (!before) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [before])
  const expired = before && Date.parse(record.reservation_expires_at) <= now
  const options = blocked || expired ? [] : availableActions(role, record.status)
  const action = chosen && options.includes(chosen) ? chosen : undefined
  const position = action === 'reportEmergency' || action === 'updateLocation'
  const quantity = action === 'confirmPickup' || action === 'confirmHandover' || action === 'completeDelivery'
  const code = action === 'confirmHandover' || action === 'completeDelivery'

  async function submit(mutation: Mutation<DeliveryAction>) {
    if (sending.current) return
    sending.current = true
    setBusy(true)
    setError('')
    try {
      const next = await post<DeliveryAction>(mutation)
      choose(undefined)
      setAttempt(undefined)
      onUpdate(next, mutation.key)
    } catch (failure) {
      const status = failure instanceof ApiFailure ? failure.status : undefined
      const uncertain = status === undefined || status >= 500 || status === 429
      setAttempt(uncertain ? mutation : undefined)
      setError(uncertain ? 'Confirmation is unavailable. Retry this action to recover its outcome.' :
        failure instanceof Error ? failure.message : 'The action could not be completed.')
      if (status === 409 || status === 403 || status === 404) refresh()
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  return <div className="grid gap-2 mt-3">
    {!blocked && expired && <p role="status">Reservation deadline passed. Refresh for the backend’s latest status.</p>}
    {error && <p role="alert">{error}</p>}
    {busy && <p className="action-progress" role="status">Submitting delivery action…</p>}
    {attempt ? <button type="button" className="justify-self-start" disabled={busy}
      onClick={() => void submit(attempt)}>Retry delivery action</button> :
      options.length > 0 && <>
        <label className="grid gap-1 justify-items-start">Delivery action
          <select value={action ?? ''} disabled={busy} onChange={e => {
            choose(e.target.value as DeliveryAction || undefined)
            setError('')
          }}>
            <option value="">Choose an action</option>
            {options.map(key => <option key={key} value={key}>{deliveryActions[key].label}</option>)}
          </select>
        </label>
        {action && <form className="donation-fields" key={action} onSubmit={event => {
          event.preventDefault()
          if (before && Date.parse(record.reservation_expires_at) <= Date.now()) {
            setNow(Date.now())
            return
          }
          const fields = new FormData(event.currentTarget)
          if (action === 'cancelDelivery' && !String(fields.get('reason') ?? '').trim()) {
            setError('Enter a reason for cancellation.')
            return
          }
          void submit(deliveryMutation(action,record.delivery_id,crypto.randomUUID(),fields))
        }}>
          {position && <>
            <label>Latitude<input name="latitude" type="number" min={-90} max={90} step="any" required/></label>
            <label>Longitude<input name="longitude" type="number" min={-180} max={180} step="any" required/></label>
          </>}
          {action === 'reportEmergency' && <>
            <label>Emergency reason<select name="reason" required>
              {emergencyReasons.map(reason => <option key={reason} value={reason}>{reason.replaceAll('_',' ')}</option>)}
            </select></label>
            <label>Note (may be blank)<input name="note"/></label>
          </>}
          {action === 'cancelDelivery' && <label>Reason<input name="reason" required/></label>}
          {action === 'confirmHandover' && <label>Backup volunteer ID<input name="backup" maxLength={80} required/></label>}
          {quantity && <label>{action === 'confirmPickup' ? 'Pickup quantity' : action === 'confirmHandover' ?
            'Handover quantity' : 'Received quantity'}<input name="quantity" type="number"
            min={record.quantity} max={record.quantity} step={1} defaultValue={record.quantity} required/></label>}
          {code && <label>Externally supplied confirmation code<input name="code" type="password" autoComplete="off" required/></label>}
          <button type="submit" disabled={busy}>{deliveryActions[action].label}</button>
        </form>}
      </>}
  </div>
}
