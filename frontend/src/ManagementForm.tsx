import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ApiFailure } from './api'
import type { Coordinate } from './blanket-run-contract/types'
import { StatusPill } from './WorkspaceVisuals'

export function LocationFields({location}: {location?: Coordinate}) {
  return <fieldset className="management-grid">
    <legend>Location</legend>
    <label>Latitude<input name="latitude" type="number" min={-90} max={90} step="any"
      defaultValue={location?.latitude} required/></label>
    <label>Longitude<input name="longitude" type="number" min={-180} max={180} step="any"
      defaultValue={location?.longitude} required/></label>
  </fieldset>
}

export function StatusLabel({status}: {status: string}) {
  return <StatusPill status={status}/>
}

export function ManagementForm<T, R>({children, action, parse, send, receipt, blocked, onConflict, again}: {
  children: ReactNode
  action: string
  parse: (fields: FormData) => T
  send: (input: T, idempotencyKey: string) => Promise<R>
  receipt: (result: R) => ReactNode
  blocked?: boolean
  onConflict?: () => void
  again?: string
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<R>()
  const [retry, setRetry] = useState(false)
  const pending = useRef<{input: T; key: string} | undefined>(undefined)
  const sending = useRef(false)

  async function run(intent: NonNullable<typeof pending.current>) {
    if (sending.current) return
    sending.current = true
    pending.current = intent
    setBusy(true)
    setError('')
    try {
      setResult(await send(intent.input, intent.key))
      pending.current = undefined
      setRetry(false)
    } catch (cause) {
      const status = cause instanceof ApiFailure ? cause.status : undefined
      const uncertain = status === undefined || status === 429 || status >= 500
      setRetry(uncertain)
      if (!uncertain) pending.current = undefined
      setError(uncertain ? 'Confirmation is unavailable. Retry to recover the outcome of the same submission.' :
        cause instanceof Error ? cause.message : 'Unable to save this submission.')
      if (status === 409 || status === 403 || status === 404) onConflict?.()
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (blocked || sending.current || retry || result !== undefined) return
    try {
      const input = parse(new FormData(event.currentTarget))
      void run({input, key: crypto.randomUUID()})
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Check the values before submitting.')
    }
  }

  if (result !== undefined) return <div className="grid gap-3 justify-items-start">
    <div className="confirmation-slip" role="status">{receipt(result)}</div>
    {again && <button type="button" onClick={() => setResult(undefined)}>{again}</button>}
  </div>

  return <form className="management-form" onSubmit={submit} onInvalid={event => {
    const input = event.target
    if (!(input instanceof HTMLInputElement || input instanceof HTMLSelectElement || input instanceof HTMLTextAreaElement)) return
    const name = input.labels?.[0]?.firstChild?.textContent?.trim()
    setError(name ? name + ': ' + input.validationMessage : input.validationMessage)
  }}>
    {error && <p role="alert">{error}</p>}
    {busy && <p className="action-progress" role="status">Saving…</p>}
    <fieldset disabled={busy || retry} aria-label={action}>
      {children}
      {!retry && <button className="approve" type="submit" disabled={blocked}>{action}</button>}
    </fieldset>
    {retry && <button type="button" disabled={busy} onClick={() => {
      if (pending.current) void run(pending.current)
    }}>Retry submission</button>}
  </form>
}
