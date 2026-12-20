import { useState } from 'react'
import { mock, post } from './api'
import type { CentreCreate, ShelterCreate } from './blanket-run-contract/types'
import { LocationFields, ManagementForm, StatusLabel } from './ManagementForm'
import { contactNumber, coordinates, countField, requiredText } from './managementFields'

function facilityFields(fields: FormData) {
  return {
    name: requiredText(fields, 'name', 'the facility name'),
    contact_name: requiredText(fields, 'contact_name', 'the coordinator name'),
    contact_number: contactNumber(fields),
    address: requiredText(fields, 'address', 'the address'),
    location: coordinates(fields),
  }
}

function FacilityContact({name}: {name: string}) {
  return <>
    <div className="management-grid">
      <label>{name} name<input name="name" required/></label>
      <label>Coordinator name<input name="contact_name" required/></label>
      <label>Contact number<input name="contact_number" type="tel" required/></label>
      <label>Address<input name="address" required/></label>
    </div>
    <LocationFields/>
  </>
}

export function CentreRegistration({refresh}: {refresh: () => void}) {
  return <details className="panel management-panel">
    <summary>Register a collection centre</summary>
    <ManagementForm blocked={mock} action="Register centre" again="Register another centre" onConflict={refresh}
      parse={(fields): CentreCreate => ({
        ...facilityFields(fields),
        initial_stock: countField(fields, 'initial_stock', 'the initial stock'),
      })}
      send={(body, idempotencyKey) => post({key:'createCentre', body, idempotencyKey})}
      receipt={centre => <>
        <p>{centre.name} · {centre.centre_id} <StatusLabel status={centre.status}/></p>
        <p>{centre.available_blankets} blankets available · {centre.reserved_blankets} reserved</p>
      </>}>
      <FacilityContact name="Collection centre"/>
      <label>Initial stock (blankets)<input name="initial_stock" type="number" min={0} step={1} required/></label>
    </ManagementForm>
  </details>
}

function population(fields: FormData): ShelterCreate['population'] {
  const bins = {
    children_0_7: countField(fields, 'children_0_7', 'the population ages 0–7'),
    residents_8_59: countField(fields, 'residents_8_59', 'the population ages 8–59'),
    elderly_60_69: countField(fields, 'elderly_60_69', 'the population ages 60–69'),
    elderly_70_79: countField(fields, 'elderly_70_79', 'the population ages 70–79'),
    elderly_80_89: countField(fields, 'elderly_80_89', 'the population ages 80–89'),
    elderly_90_plus: countField(fields, 'elderly_90_plus', 'the population ages 90+'),
  }
  const total = Object.values(bins).reduce((sum, value) => sum + value, 0)
  if (!Number.isSafeInteger(total)) throw new Error('The total population is too large to submit exactly.')
  return {...bins, total}
}

function PopulationFields() {
  const [total, setTotal] = useState<number>()
  const ages = [
    ['children_0_7', '0–7'], ['residents_8_59', '8–59'], ['elderly_60_69', '60–69'],
    ['elderly_70_79', '70–79'], ['elderly_80_89', '80–89'], ['elderly_90_plus', '90+'],
  ]
  return <fieldset className="management-grid" onInput={event => {
    const form = event.currentTarget.form
    if (!form) return
    try { setTotal(population(new FormData(form)).total) }
    catch { setTotal(undefined) }
  }}>
    <legend>Population by age</legend>
    {ages.map(([key, label]) => <label key={key}>Ages {label}
      <input name={key} type="number" min={0} step={1} required/>
    </label>)}
    <p>Total population <output>{total ?? '—'}</output></p>
  </fieldset>
}

export function ShelterRegistration({admin, hosted, refresh}: {admin: boolean; hosted: boolean; refresh: () => void}) {
  return <details className="panel management-panel">
    <summary>Register a shelter</summary>
    <p>{admin ? 'Shelters registered by an administrator start active.' : hosted ?
      'Administrators create active shelters. Shelter accounts submit for verification.' :
      'Your shelter will await verification after registration.'}</p>
    <ManagementForm blocked={mock} action="Register shelter" onConflict={refresh} again={admin ? 'Register another shelter' : undefined}
      parse={(fields): ShelterCreate => ({
        ...facilityFields(fields),
        population: population(fields),
        existing_blankets: countField(fields, 'existing_blankets', 'the existing blankets'),
        required_blankets: countField(fields, 'required_blankets', 'the required blankets'),
      })}
      send={(body, idempotencyKey) => post({key:'createShelter', body, idempotencyKey})}
      receipt={shelter => <>
        <p>{shelter.name} · {shelter.shelter_id} <StatusLabel status={shelter.status}/></p>
        {shelter.status === 'pending_verification' && <p>Blanket requests become available after verification.</p>}
      </>}>
      <FacilityContact name="Shelter"/>
      <PopulationFields/>
      <div className="management-grid">
        <label>Existing blankets<input name="existing_blankets" type="number" min={0} step={1} required/></label>
        <label>Required blankets<input name="required_blankets" type="number" min={0} step={1} required/></label>
      </div>
    </ManagementForm>
  </details>
}
