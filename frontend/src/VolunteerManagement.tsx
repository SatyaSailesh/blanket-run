import { useState } from 'react'
import { mock, post } from './api'
import type { Approval, Availability, Volunteer, VolunteerApply } from './blanket-run-contract/types'
import { LocationFields, ManagementForm, StatusLabel } from './ManagementForm'
import { contactNumber, coordinates, countField, requiredText, textField } from './managementFields'
import { useResource } from './useResource'

const vehicles = ['none', 'bike', 'car', 'van', 'truck'] as const
const documentReference = /^DEMO-[A-Za-z0-9_-]+$/

function availabilityValue(fields: FormData) {
  const value = textField(fields, 'available')
  if (value === 'true') return true
  if (value === 'false') return false
  throw new Error('Choose an availability status.')
}

function AvailabilityChoice({available, disabled}: {available?: boolean; disabled?: boolean}) {
  return <label>Availability<select name="available" required disabled={disabled}
    defaultValue={available === undefined ? '' : String(available)}>
    <option value="">Select availability</option>
    <option value="true">Available</option>
    <option value="false">Unavailable</option>
  </select></label>
}

function parseApplication(fields: FormData): VolunteerApply {
  const vehicle_type = vehicles.find(value => value === textField(fields, 'vehicle_type'))
  if (!vehicle_type) throw new Error('Choose a vehicle type.')
  const capacity_blankets = countField(fields, 'capacity_blankets', 'the blanket capacity')
  const available = availabilityValue(fields)
  if (vehicle_type === 'none' ? capacity_blankets !== 0 || available : capacity_blankets < 1) {
    throw new Error('A vehicle requires positive blanket capacity. With no vehicle, use zero capacity and Unavailable.')
  }
  const email = textField(fields, 'email')
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/u.test(email)) throw new Error('Enter a valid email address.')
  const verification_document_id = textField(fields, 'verification_document_id')
  const license_document_id = textField(fields, 'license_document_id')
  if (!documentReference.test(verification_document_id) ||
      ((vehicle_type !== 'none' || license_document_id) && !documentReference.test(license_document_id))) {
    throw new Error('Use fictional DEMO- document references. A licence reference is required when using a vehicle.')
  }
  return {
    name: requiredText(fields, 'name', 'your name'),
    contact_number: contactNumber(fields),
    email,
    address: requiredText(fields, 'address', 'your address'),
    location: coordinates(fields),
    vehicle_type, capacity_blankets, available, verification_document_id, license_document_id,
  }
}

function TransportFields() {
  const [vehicle, setVehicle] = useState('')
  const noVehicle = vehicle === 'none'
  return <>
    <fieldset className="management-grid">
      <legend>Transport</legend>
      <label>Vehicle type<select name="vehicle_type" value={vehicle} required onChange={event => setVehicle(event.target.value)}>
        <option value="">Select vehicle type</option>
        {vehicles.map(value => <option key={value} value={value}>{value[0].toUpperCase() + value.slice(1)}</option>)}
      </select></label>
      <label>Capacity (blankets)<input key={String(noVehicle)} name="capacity_blankets" type="number"
        required readOnly={noVehicle} defaultValue={noVehicle ? 0 : undefined} min={noVehicle ? 0 : 1} step={1}/></label>
      <AvailabilityChoice key={String(noVehicle)} disabled={noVehicle} available={noVehicle ? false : undefined}/>
      {noVehicle && <input type="hidden" name="available" value="false"/>}
    </fieldset>
    <fieldset className="management-grid" aria-describedby="document-reference-help">
      <legend>Development document references</legend>
      <p id="document-reference-help" className="management-wide">Use fictional references beginning with DEMO-, followed by letters, numbers, underscores or hyphens. The API does not accept uploads or verify documents.</p>
      <label>Verification document reference<input name="verification_document_id" required autoComplete="off"
        aria-describedby="document-reference-help"/></label>
      <label>Licence document reference{noVehicle && ' (optional without a vehicle)'}
        <input name="license_document_id" required={!noVehicle} autoComplete="off" aria-describedby="document-reference-help"/>
      </label>
    </fieldset>
  </>
}

export function VolunteerApplication() {
  return <details className="panel management-panel">
    <summary>Apply to volunteer</summary>
    <p>Use synthetic contact details for the pilot. An administrator reviews your application.
      Keep the application ID to ask your coordinator for the decision and next steps.</p>
    <ManagementForm blocked={mock} action="Submit application" parse={parseApplication}
      send={(body, idempotencyKey) => post({key:'applyVolunteer', body, idempotencyKey})}
      receipt={application => <p>Application <strong>{application.application_id}</strong> <StatusLabel status={application.status}/></p>}>
      <div className="management-grid">
        <label>Full name<input name="name" autoComplete="name" required/></label>
        <label>Contact number<input name="contact_number" type="tel" autoComplete="tel" required/></label>
        <label>Email<input name="email" inputMode="email" autoComplete="email" required/></label>
        <label>Address<input name="address" required/></label>
      </div>
      <LocationFields/>
      <TransportFields/>
    </ManagementForm>
  </details>
}

export function VolunteerAvailability({volunteers, admin, entityId, refresh}: {
  volunteers?: Volunteer[]; admin: boolean; entityId: string; refresh?: () => void
}) {
  const [selected, select] = useState('')
  const volunteer = volunteers?.find(row => row.volunteer_id === selected)
  const assigned = volunteer && (volunteer.status === 'assigned' || Boolean(volunteer.active_delivery_id))
  const needsApproval = volunteer && volunteer.verification_status !== 'approved'
  const blocked = admin && (!volunteer || Boolean(assigned || needsApproval))
  return <details className="panel management-panel">
    <summary>Update volunteer availability</summary>
    <ManagementForm action="Save availability" blocked={mock || blocked} onConflict={refresh} again="Make another update"
      parse={fields => {
        const id = admin ? volunteer?.volunteer_id : entityId || requiredText(fields, 'volunteer_id', 'your volunteer ID').trim()
        if (!id) throw new Error('Choose a volunteer.')
        const available = availabilityValue(fields)
        if (available && volunteer?.capacity_blankets === 0) throw new Error('This volunteer has no blanket capacity.')
        const body: Availability = {available, location: coordinates(fields)}
        return {id, body}
      }}
      send={({id, body}, idempotencyKey) => post({key:'updateAvailability', id, body, idempotencyKey})}
      receipt={result => <>
        <p>{result.volunteer_id} <StatusLabel status={result.status}/></p>
        <p>Saved location {result.location.latitude}, {result.location.longitude}</p>
      </>}>
      {admin ? <label>Volunteer<select name="volunteer" value={selected} required onChange={event => select(event.target.value)}>
        <option value="">Select a volunteer</option>
        {volunteers?.map(row => <option key={row.volunteer_id} value={row.volunteer_id}>{row.name} · {row.volunteer_id}</option>)}
      </select></label> : entityId ? <p>Volunteer {entityId}</p> :
        <label>Your volunteer ID<input name="volunteer_id" required aria-describedby="availability-owner"/>
          <small id="availability-owner">Use the ID assigned to your approved volunteer account.</small></label>}
      {assigned && <p role="status">Availability is locked during an active delivery assignment.</p>}
      {needsApproval && <p role="status">Volunteer approval is required before updating availability.</p>}
      <LocationFields key={'location-' + (volunteer?.volunteer_id ?? '')} location={volunteer?.location}/>
      <AvailabilityChoice key={'availability-' + (volunteer?.volunteer_id ?? '')}
        available={volunteer && volunteer.status === 'available'}/>
    </ManagementForm>
  </details>
}

export function ApplicationQueue({allowReview = true}: {allowReview?: boolean}) {
  const {data, error, refreshing, refresh} = useResource('listApplications')
  const pending = data?.filter(row => row.status === 'pending_verification')
  return <details className="panel management-panel">
    <summary>Volunteer application queue</summary>
    <div className="toolbar">
      <button type="button" disabled={refreshing} onClick={refresh}>{error ? 'Retry queue' : 'Refresh queue'}</button>
    </div>
    {refreshing && <p role="status">Loading applications…</p>}
    {error && <p role="alert">{error}</p>}
    {data?.length === 0 && <p>No volunteer applications yet.</p>}
    {!!data?.length && <ul className="grid gap-2">
      {data.map(row => <li key={row.application_id} className="flex flex-wrap items-center gap-2">
        <strong>{row.application_id}</strong> <StatusLabel status={row.status}/>
      </li>)}
    </ul>}
    {allowReview && <ManagementForm action="Save review" blocked={refreshing || Boolean(error) || !pending?.length}
      onConflict={refresh} again="Review another application"
      parse={fields => {
        const id = requiredText(fields, 'application_id', 'an application')
        if (!pending?.some(row => row.application_id === id)) throw new Error('This application is no longer pending review.')
        const decision = textField(fields, 'decision')
        if (decision !== 'approve' && decision !== 'reject') throw new Error('Choose a review decision.')
        const body: Approval = {approved: decision === 'approve', reason: requiredText(fields, 'reason', 'a review reason')}
        return {id, body}
      }}
      send={({id, body}, idempotencyKey) => post({key:'reviewApplication', id, body, idempotencyKey})}
      receipt={result => <p>Application <strong>{result.application_id}</strong> <StatusLabel status={result.status}/></p>}>
      <div className="management-grid">
        <label>Pending application<select name="application_id" required>
          <option value="">Select an application</option>
          {pending?.map(row => <option key={row.application_id}>{row.application_id}</option>)}
        </select></label>
        <label>Decision<select name="decision" defaultValue="" required>
          <option value="">Select decision</option><option value="approve">Approve</option><option value="reject">Reject</option>
        </select></label>
      </div>
      <label>Review reason<textarea name="reason" rows={3} required/></label>
    </ManagementForm>}
  </details>
}
