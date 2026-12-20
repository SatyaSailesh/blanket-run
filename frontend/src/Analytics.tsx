import { get, mock } from './api'
import { deliveryCounts, donationCounts, snapshotCounts } from './operationsData'
import { useResource } from './useResource'
import { Counter } from './Motion'
import { ValueTrack, WorkspaceSkeleton } from './WorkspaceVisuals'
import './OperationsViews.css'

const whole = new Intl.NumberFormat('en-IN')
const percent = new Intl.NumberFormat('en-IN',{maximumFractionDigits:2})

const priorityColours = ['#a44d35','#997037','#487451','#536b86']

function PriorityRing({rows}: {rows:{label:string; value:number}[]}) {
  const total = rows.reduce((sum,row) => sum + row.value,0)
  return <svg className="priority-ring" viewBox="0 0 142 142" aria-hidden="true">
    <circle cx="71" cy="71" r="54" fill="none" stroke="#dbe5dd" strokeWidth="12"/>
    {total > 0 && rows.map(({label,value},index) => {
      const before = rows.slice(0,index).reduce((sum,row) => sum + row.value,0)
      return <path key={label} d="M71 17a54 54 0 1 1 0 108a54 54 0 1 1 0-108"
        pathLength="100" fill="none" strokeWidth="12" stroke={priorityColours[index]}
        strokeDasharray={`${value/total*100} 100`} strokeDashoffset={-before/total*100}/>
    })}
    <text x="71" y="72" dominantBaseline="middle" textAnchor="middle">{whole.format(total)}</text>
  </svg>
}

function Bars({title, rows, note, ring}: {
  title:string; rows:{label:string; value:number}[]; note?:string; ring?:boolean
}) {
  const max = Math.max(0,...rows.map(row => row.value))
  return <section className="panel analytics-card">
    <h2>{title}</h2>
    {note && <p>{note}</p>}
    {!max && <p>No records in these categories.</p>}
    <div className={ring ? 'analytics-ring-layout' : undefined}>
      {ring && <PriorityRing rows={rows}/>}
      <ul className="analytics-bars">{rows.map(({label,value},index) => <li key={label} tabIndex={0}>
        <span>{ring && <i className="priority-marker" style={{background:priorityColours[index]}} aria-hidden="true"/>}{label}</span>
        <strong>{whole.format(value)}</strong>
        <ValueTrack value={value} total={max} tone={index % 3 === 1 ? 'gold' : index % 3 === 2 ? 'blue' : 'pine'}/>
        <span className="chart-tip" aria-hidden="true">{label} · {whole.format(value)}</span>
      </li>)}</ul>
    </div>
  </section>
}

function Metrics({title, values}: {title:string; values:[string,string | number][]}) {
  return <section className="panel analytics-card">
    <h2>{title}</h2>
    <dl className="analytics-metrics">{values.map(([label,value]) => <div key={label}>
      <dt>{label}</dt><dd>{typeof value === 'number' ? <Counter value={value}/> : value}</dd>
    </div>)}</dl>
  </section>
}

export default function Analytics() {
  const summary = useResource('analytics', get, !mock)
  const dashboard = useResource('dashboard')
  const map = useResource('getMap')
  const donations = useResource('listDonations')
  const deliveries = useResource('listDeliveries')
  const sections = [
    {label:'Fulfilment analytics', ...summary}, {label:'Network totals', ...dashboard},
    {label:'Shelter and volunteer snapshot', ...map}, {label:'Donations', ...donations}, {label:'Deliveries', ...deliveries},
  ]
  const refreshing = sections.some(section => section.refreshing)
  const snapshot = map.data && snapshotCounts(map.data)
  const gifts = donations.data && donationCounts(donations.data)
  const overview = dashboard.data
  const data = summary.data
  function refresh() { for (const section of sections) if (!mock || section.label !== 'Fulfilment analytics') section.refresh() }
  return <main className="wrap directory grid gap-4">
    <div className="toolbar banner">
      <div><h1>Analytics</h1><p>{mock ? 'Read-only dataset demonstration' : 'Connected API · Network snapshot and fulfilment'}</p></div>
      <button type="button" disabled={refreshing} onClick={refresh}>Refresh analytics</button>
    </div>
    {refreshing && <p role="status">Loading analytics data…</p>}
    {refreshing && !overview && <WorkspaceSkeleton/>}
    {sections.filter(section => section.error).map(section => <p role="alert" className="panel" key={section.label}>
      {section.label} · {section.data && 'Showing stale data. '}{section.error}
    </p>)}
    <div className="analytics-layout">
      {overview && <Metrics title="Network overview" values={[
        ['Shelters',overview.shelters],['Collection centres',overview.centres],['Volunteers',overview.volunteers],
        ['Pending requests',overview.pending_requests],['Active deliveries',overview.active_deliveries],
        ['Awaiting handover',overview.emergency_requests],['Unmet demand (blankets)',overview.unmet_demand],
      ]}/>}
      {(snapshot || gifts) && <Metrics title="Volunteers and donations" values={[
        ...(snapshot ? [['Available volunteers',snapshot.availableVolunteers] as [string,number]] : []),
        ...(gifts ? [['Registered donations',gifts.registered],['Verified donations',gifts.verified]] as [string,number][] : []),
      ]}/>}
      {overview && <Bars title="Blanket counts"
        note="Available and reserved are current centre stock. Delivered is the recorded receipt total."
        rows={[
          {label:'Available',value:overview.available_blankets},{label:'Reserved',value:overview.reserved_blankets},
          {label:'In transit',value:overview.in_transit_blankets},{label:'Delivered',value:overview.delivered_blankets},
        ]}/>}
      {snapshot && <Bars title="Shelter priority" ring
        note="One backend-reported priority per shelter in the map response."
        rows={Object.entries(snapshot.priorities).map(([key,value]) => ({label:key === 'unscored' ? 'Not yet assessed' : key,value}))}/>}
      {deliveries.data && <Bars title="Delivery status" note="Counts from the complete authorized delivery list, including completed records."
        rows={deliveryCounts(deliveries.data)}/>}
      {data && <Metrics title="Allocation and fulfilment" values={[
        ['Demand fulfilment',percent.format(data.demand_fulfilment_percent)+'%'],
        ['Critical demand fulfilment',percent.format(data.critical_fulfilment_percent)+'%'],
        ['Blocked conflicts',data.blocked_conflicts],['Confirmed deliveries',data.confirmed_deliveries],
        ['Confirmed route distance (km)',new Intl.NumberFormat('en-IN',{maximumFractionDigits:3}).format(data.total_distance_km)],
      ]}/>}
      {data && <section className="panel analytics-card">
        <h2>Fulfilment progress</h2>
        <p>Demand fulfilled <strong>{percent.format(data.demand_fulfilment_percent)}%</strong></p>
        <ValueTrack value={data.demand_fulfilment_percent} total={100}/>
        <p>Critical demand fulfilled <strong>{percent.format(data.critical_fulfilment_percent)}%</strong></p>
        <ValueTrack value={data.critical_fulfilment_percent} total={100} tone="gold"/>
      </section>}
      {mock && <section className="panel analytics-card">
        <h2>Allocation and fulfilment</h2>
        <p>Connect the API to view backend fulfilment rates, blocked conflicts, and confirmed-delivery metrics.</p>
      </section>}
    </div>
    {(overview || data) && <p>Data provenance · {overview?.data_mode ?? data?.data_mode}
      {overview && data && overview.data_mode !== data.data_mode && ` dashboard · ${data.data_mode} fulfilment`}
    </p>}
  </main>
}
