import { useEffect, useState } from 'react'
import { notifyDataChange, onDataChange } from './api'
import { demoStore } from './demoSession'
import type { DemoActor, DemoRole, PublicDemo } from './publicDemo'
import type { Centre, Delivery, Donation } from './blanket-run-contract/types'
import './DemoConsole.css'

const labels: Record<DemoRole,string> = {
  admin:'Administrator', donor:'Donor', centre:'Collection centre', shelter:'Shelter', volunteer:'Volunteer',
}
const steps: Record<DemoRole,{text:string; href:string; action:string}> = {
  donor:{text:'Register a fictional donation, then switch to its collection centre to verify receipt.',href:'#donations',action:'Open donations'},
  centre:{text:'Verify a pending donation or confirm that a volunteer picked up the reserved quantity.',href:'#donations',action:'Open centre donations'},
  shelter:{text:'Submit unmet demand, then confirm receipt after a delivery is picked up.',href:'#requests',action:'Open shelter requests'},
  volunteer:{text:'Accept your assignment, start pickup and report simulated progress or an emergency.',href:'#deliveries',action:'Open assignments'},
  admin:{text:'Review priorities, preview feasible trips and approve reservations. Switch roles to continue the same delivery.',href:'#allocations',action:'Open allocation'},
}

export function DemoConsole({actor,onActor}: {actor: DemoActor; onActor: (actor:DemoActor,defaultPage?:boolean)=>void}) {
  const [store,setStore]=useState<PublicDemo>()
  const [notice,setNotice]=useState('')
  const [error,setError]=useState('')
  const [revision,refresh]=useState(0)
  const [limited,limit]=useState(false)
  useEffect(()=>{
    let mounted=true
    void demoStore().then(value=>{if(mounted)setStore(value)})
      .catch(()=>{if(mounted)setError('The local demo fixtures could not be loaded. Reload to retry.')})
    const off=onDataChange(()=>refresh(n=>n+1))
    return ()=>{mounted=false;off()}
  },[])
  function choose(role: DemoRole) {
    if(!store)return
    onActor({role,entity:store.suggested(role)})
    setNotice('Viewing the '+labels[role].toLowerCase()+' role in the same demo session.')
  }
  const scoped=store?.scopes(actor.role) ?? []
  const balance=store?.reconciliation()
  const centre=actor.role==='centre' ? (store?.read('listCentres',actor) as Centre[]|undefined)?.[0] : undefined
  const centreDelivered=centre && (store?.read('listDeliveries',actor) as Delivery[]).reduce((n,d)=>n+d.received_quantity,0)
  const donor=actor.role==='donor'?store?.read('listDonations',actor) as Donation[]|undefined:undefined
  const step=steps[actor.role]
  return <section className="wrap panel demo-console" aria-label="Public Demo controls">
    <div className="demo-console-top">
      <div>
        <h2>Public Demo</h2>
        <p>Synthetic records and simulated routes. Changes stay in this tab. Use fictional details only.</p>
      </div>
      <div className="demo-console-inputs">
        <label>Demo role <select value={actor.role} disabled={!store} onChange={event=>choose(event.target.value as DemoRole)}>
          {Object.entries(labels).map(([role,label])=><option value={role} key={role}>{label}</option>)}
        </select></label>
        {!!scoped.length && <label>Demo entity <select value={actor.entity}
          onChange={event=>onActor({...actor,entity:event.target.value},false)}>
          {scoped.map(entity=><option key={entity.id} value={entity.id}>{entity.id} · {entity.name}</option>)}
        </select></label>}
      </div>
    </div>
    {error && <p role="alert">{error}</p>}
    {!store && !error && <p role="status">Loading synthetic demo fixtures…</p>}
    <p>{step.text} <a href={step.href}>{step.action}</a></p>
    {centre && <p>{centre.available_blankets} available · {centre.reserved_blankets} reserved · {centreDelivered} distributed</p>}
    {donor && <p>{donor.length} demo donations · {donor.filter(d=>d.status==='verified').length} verified.
      {' '}Verified blankets join shared stock; individual donation-to-delivery attribution is unavailable in v1.</p>}
    {balance && actor.role==='admin' && <details>
      <summary>Inventory reconciliation and demo exercises</summary>
      <p data-demo-reconciliation>
        {balance.opening} baseline + {balance.accepted} newly verified = {balance.physical} at centres +
        {' '}{balance.inTransit} in transit + {balance.delivered} delivered.
        {' '}{balance.conflicts} blocked conflicts.
      </p>
      <div className="demo-console-inputs">
        <label className="demo-checkbox"><input type="checkbox" checked={limited} onChange={event=>{
          const value=event.target.checked
          store?.setLimitedFleet(value);limit(value);notifyDataChange()
        }}/> Limit previews to one trip for partial fulfilment</label>
        <button type="button" onClick={()=>{
          store?.advance();notifyDataChange()
          setNotice('Demo clock advanced 31 minutes. Overdue pre-pickup holds released; collected blankets stayed in custody.')
        }}>Advance demo clock by 31 minutes</button>
      </div>
    </details>}
    <div className="demo-console-inputs">
      <button type="button" disabled={!store} onClick={()=>{
        if(!store || !window.confirm('Reset this tab’s synthetic demo to its starting records?'))return
        store.reset();limit(false);onActor({role:'admin',entity:''});notifyDataChange()
        setNotice('Demo reset to its original fixtures.')
      }}>Reset Demo</button>
      <span role="status" key={revision}>{notice}</span>
    </div>
  </section>
}
