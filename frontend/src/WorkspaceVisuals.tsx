import type { AllocationCandidate, Delivery } from './blanket-run-contract/types'
import { Icon } from './Icon'
import { Counter } from './Motion'

export function WorkspaceSkeleton() {
  return <div className="workspace-skeleton" aria-hidden="true"><i/><i/><i/></div>
}

export function ValueTrack({value,total,tone = 'pine'}: {value:number; total:number; tone?:'pine'|'gold'|'blue'}) {
  const share = total > 0 ? Math.max(0, Math.min(1, value / total)) : 0
  return <span className="value-track" data-tone={tone} aria-hidden="true">
    <span style={{transform:`scaleX(${share})`}}/>
  </span>
}

export function StatusPill({status}: {status:string}) {
  return <span className="badge status-pill" data-status={status}>{status.replaceAll('_',' ')}</span>
}

export function AllocationFlow({rows, remaining, approved}: {
  rows:(AllocationCandidate | Delivery)[]; remaining:number; approved:boolean
}) {
  if (!rows.length) return null
  return <figure className="allocation-flow" data-approved={approved}>
    <figcaption>
      <span>{approved ? 'Committed allocation' : 'Proposed allocation'}</span>
      <strong><Counter value={remaining}/> unallocated</strong>
    </figcaption>
    <ol>
      {rows.map(row => <li key={'delivery_id' in row ? row.delivery_id : row.volunteer_id}>
        <div className="flow-node">
          <Icon name="centres"/><small>Collection centre</small><b>{row.centre_id}</b>
        </div>
        <svg className="flow-connector" viewBox="0 0 70 20" aria-hidden="true">
          <path pathLength="1" d="M2 10H64m-7-5 7 5-7 5"/>
        </svg>
        <div className="flow-node">
          <Icon name="truck"/><small>Volunteer {row.volunteer_id}</small><b><Counter value={row.quantity}/> blankets</b>
        </div>
        <svg className="flow-connector flow-connector-last" viewBox="0 0 70 20" aria-hidden="true">
          <path pathLength="1" d="M2 10H64m-7-5 7 5-7 5"/>
        </svg>
        <div className="flow-node">
          <Icon name="shelters"/><small>Destination shelter</small><b>{row.shelter_id}</b>
        </div>
      </li>)}
    </ol>
  </figure>
}

const stages = [
  ['pending_acceptance','Awaiting acceptance','pending'],
  ['reserved','Reserved','centres'],
  ['en_route_pickup','Pickup journey','arrow'],
  ['in_transit','In transit','truck'],
  ['delivered','Received','heart'],
] as const

export function DeliveryTimeline({record}: {record:Delivery}) {
  const current = stages.findIndex(([status]) => status === record.status)
  const handover = record.status === 'handover_pending'
  return <section className="delivery-timeline" aria-label="Delivery lifecycle">
    <ol>
      {stages.map(([state,label,icon],index) => <li key={state}
        data-stage={current === index ? 'current' : current > index || (handover && index < 3) ? 'passed' : undefined}
        aria-current={current === index ? 'step' : undefined}>
        <span className="timeline-node"><Icon name={icon}/></span>
        <span>{label}</span>
      </li>)}
    </ol>
    {handover && <div className="custody-banner">
      <span className="custody-icon"><Icon name="emergency"/></span>
      <div><strong>Handover pending</strong><p>Volunteer {record.volunteer_id} retains custody of {record.quantity} blankets.</p></div>
    </div>}
    {(record.status === 'cancelled' || record.status === 'expired') &&
      <p className="timeline-ended">Delivery <StatusPill status={record.status}/></p>}
  </section>
}
