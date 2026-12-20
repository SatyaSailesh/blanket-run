import centres from '../../datasets/centres.json' with {type:'json'}
import shelters from '../../datasets/shelters.json' with {type:'json'}
import volunteers from '../../datasets/volunteers.json' with {type:'json'}
import donations from '../../datasets/donations.json' with {type:'json'}
import requests from '../../datasets/requests.json' with {type:'json'}
import deliveries from '../../datasets/deliveries.json' with {type:'json'}
import type {
  AllocationCandidate, AllocationPlan, Analytics, Application, Centre, Coordinate, Dashboard,
  Delivery, Donation, MapData, Operations, Priority, RequestCreate, Route, Shelter, ShelterRequest, Volunteer, VolunteerApply,
} from './blanket-run-contract/types'

export const demoRoles = ['admin', 'donor', 'centre', 'shelter', 'volunteer'] as const
export type DemoRole = typeof demoRoles[number]
export const practiceCode = '900009'
export type DemoActor = {role: DemoRole; entity: string}
type Op = keyof Operations
type PlanRecord = {plan: AllocationPlan; inputs: string[]; used: boolean}
type Ledger = MapData & {donations: Donation[]; requests: ShelterRequest[]}
type State = Ledger & {
  plans: PlanRecord[]; applications: {public: Application; input: VolunteerApply}[];
  received: number; opening: number; sequence: number; conflicts: number;
  donorIds: string[]; urgencies: Record<string, RequestCreate['urgency']>;
  replay: Record<string, {fingerprint: string; response: unknown}>;
}
const seed = {centres, shelters, volunteers, donations, requests, deliveries} as Ledger
const pre = (d: Delivery) => ['pending_acceptance','reserved','en_route_pickup'].includes(d.status)
const custody = (d: Delivery) => d.status === 'in_transit' || d.status === 'handover_pending'
const active = (d: Delivery) => pre(d) || custody(d)
const open = (r: ShelterRequest) => r.status === 'pending_allocation' || r.status === 'partially_allocated'
const sum = <T,>(rows: T[], value: (row: T) => number) => rows.reduce((n,row) => n + value(row), 0)
const eligible = (v: Volunteer) => v.status === 'available' && v.verification_status === 'approved' &&
  !v.active_delivery_id && v.capacity_blankets > 0 && v.vehicle_type !== 'none'
const iso = (ms: number) => new Date(ms).toISOString()
const clamp = (n: number) => Math.max(0, Math.min(100, n))

export class DemoFailure extends Error {
  readonly status: number
  constructor(status: number, message: string) { super(message); this.status=status }
}
function require(condition: unknown, message: string, status = 409): asserts condition {
  if (!condition) throw new DemoFailure(status, message)
}
function find<T>(items: T[], predicate: (item: T) => boolean, label: string): T {
  const item = items.find(predicate)
  require(item, label + ' not found in the demo.', 404)
  return item
}
function positive(value: number) {
  require(Number.isSafeInteger(value) && value > 0, 'Use a positive whole blanket quantity.', 422)
}
function point(value: Coordinate) {
  require(value && Number.isFinite(value.latitude) && Math.abs(value.latitude) <= 90 &&
    Number.isFinite(value.longitude) && Math.abs(value.longitude) <= 180, 'Invalid coordinates.', 422)
}
function score(s: Shelter, r: ShelterRequest, urgency: RequestCreate['urgency'], now: number): Priority {
  const simulated = s.weather.source !== 'unavailable'
  const weather = simulated ? clamp((15 - Math.min(s.weather.apparent_temperature_c, s.weather.forecast_min_c)) / 15 * 100) : 50
  const vulnerability = clamp((s.population.total - s.population.residents_8_59) / Math.max(1, s.population.total) * 100)
  const shortage = clamp((s.required_blankets - s.existing_blankets) / Math.max(1, s.required_blankets) * 100)
  const urgencyFactor = {low:25, medium:60, high:100}[urgency]
  const waiting = clamp(Math.floor((now - Date.parse(r.created_at)) / 60000) / (48 * 60) * 100)
  const factors = {weather, vulnerability, shortage, urgency:urgencyFactor, waiting}
  const weights = [25,25,25,15,10]
  const weighted = Number(Object.values(factors).reduce((total,n,i) => total + n * weights[i] / 100, 0).toFixed(4))
  return {...factors, score: weighted, level: weighted >= 80 ? 'high' : weighted >= 50 ? 'medium' : 'low',
    algorithm_version:'v1-demo', explanation: (simulated ? 'Simulated weather. ' : 'Neutral weather fallback. ') +
      Object.entries(factors).map(([k,n],i) => `${k} ${n.toFixed(2)} × ${weights[i]}%`).join(', ')}
}
function status(r: ShelterRequest) {
  r.remaining_quantity = r.requested_quantity - r.committed_quantity - r.delivered_quantity
  r.status = r.delivered_quantity === r.requested_quantity ? 'fulfilled' : r.remaining_quantity === 0 ? 'allocated' :
    r.committed_quantity + r.delivered_quantity > 0 ? 'partially_allocated' : 'pending_allocation'
}
const demand = (s: Shelter) => Math.max(0, s.required_blankets - s.existing_blankets - s.committed_blankets)
function route(points: Coordinate[], now: number): Route {
  const rad = (n: number) => n * Math.PI / 180
  const distance = points.slice(1).reduce((km,b,i) => {
    const a = points[i]
    const h = Math.sin(rad(b.latitude-a.latitude)/2)**2 +
      Math.cos(rad(a.latitude))*Math.cos(rad(b.latitude))*Math.sin(rad(b.longitude-a.longitude)/2)**2
    return km + 12742 * Math.asin(Math.min(1,Math.sqrt(h)))
  },0)
  return {geometry:points, distance_km:Number(distance.toFixed(2)), duration_minutes:Math.max(1, Math.ceil(distance*1.5)),
    source:'simulated', calculated_at:iso(now)}
}
function dashboard(s: Ledger): Dashboard {
  return {
    centres:s.centres.length, shelters:s.shelters.length, volunteers:s.volunteers.length,
    available_blankets:sum(s.centres,c=>c.available_blankets), reserved_blankets:sum(s.centres,c=>c.reserved_blankets),
    in_transit_blankets:sum(s.deliveries.filter(custody),d=>d.quantity),
    delivered_blankets:sum(s.deliveries,d=>d.received_quantity), active_deliveries:s.deliveries.filter(active).length,
    pending_requests:s.requests.filter(open).length, emergency_requests:s.deliveries.filter(d=>d.status==='handover_pending').length,
    unmet_demand:sum(s.shelters,x=>x.unallocated_demand), data_mode:'synthetic',
  }
}
function analytics(s: State): Analytics {
  const delivered = s.deliveries.filter(d=>d.status==='delivered')
  const percentage = (rows: ShelterRequest[]) => {
    const requested = sum(rows,r=>r.requested_quantity)
    return requested ? Number((100*sum(rows,r=>r.delivered_quantity)/requested).toFixed(2)) : 0
  }
  const valid = s.requests.filter(r=>r.status!=='cancelled')
  return {demand_fulfilment_percent:percentage(valid), critical_fulfilment_percent:percentage(valid.filter(r=>r.priority.level==='high')),
    blocked_conflicts:s.conflicts, confirmed_deliveries:delivered.length,
    total_distance_km:Number(sum(delivered,d=>d.route.distance_km).toFixed(3)), data_mode:'synthetic'}
}

// One synchronous copy-and-commit ledger per document. It has no HTTP, auth,
// persistent storage, or dependency on the secure client.
export class PublicDemo {
  private state: State
  private readonly clock: () => number
  private readonly fixtures: Ledger
  private offset = 0
  private fleetLimit = false
  constructor(clock = Date.now, fixtures: Ledger = seed) {
    this.clock=clock
    this.fixtures=fixtures
    this.state=this.fresh()
  }
  private fresh(): State {
    const rows = structuredClone(this.fixtures)
    const d = dashboard(rows)
    return {...rows, plans:[], applications:[], received:0, opening:d.available_blankets+d.reserved_blankets+
      d.in_transit_blankets+d.delivered_blankets, sequence:0, conflicts:0, donorIds:[], urgencies:{}, replay:{}}
  }
  reset() { this.state=this.fresh(); this.offset=0; this.fleetLimit=false }
  setLimitedFleet(value: boolean) { this.fleetLimit=value }
  advance() { this.offset += 31 * 60000; this.expire() }
  private now() { return this.clock() + this.offset }
  private next(s: State, prefix: string) { return prefix + '-D' + (++s.sequence).toString().padStart(3,'0') }
  scopes(role: DemoRole) {
    const s=this.state
    if(role==='centre') return s.centres.map(c=>({id:c.centre_id,name:c.name}))
    if(role==='shelter') return s.shelters.map(x=>({id:x.shelter_id,name:x.name}))
    if(role==='volunteer') return s.volunteers.map(v=>({id:v.volunteer_id,name:v.name}))
    return []
  }
  suggested(role: DemoRole) {
    const s=this.state
    const latest=s.deliveries.findLast(active)
    if(role==='centre') return s.donations.findLast(d=>d.status==='pending')?.centre_id ?? latest?.centre_id ?? this.scopes(role)[0]?.id ?? ''
    if(role==='shelter') return s.requests.findLast(r=>r.request_id.startsWith('REQ-D'))?.shelter_id ??
      s.shelters.find(x=>x.status==='active' && x.unallocated_demand>sum(s.requests.filter(r=>r.shelter_id===x.shelter_id && r.status!=='cancelled'),r=>r.remaining_quantity))?.shelter_id ?? this.scopes(role)[0]?.id ?? ''
    if(role==='volunteer') return latest?.volunteer_id ?? s.volunteers.find(eligible)?.volunteer_id ?? this.scopes(role)[0]?.id ?? ''
    return ''
  }
  private allow(actor: DemoActor, roles: DemoRole[]) {
    require(roles.includes(actor.role), 'This action belongs to another demo role.', 403)
  }
  private deliveryScope(d: Delivery, actor: DemoActor) {
    return actor.role==='admin' || (actor.role==='centre' && d.centre_id===actor.entity) ||
      (actor.role==='shelter' && d.shelter_id===actor.entity) || (actor.role==='volunteer' && d.volunteer_id===actor.entity)
  }
  private recalc(s: State) {
    for(const r of s.requests) {
      const x=find(s.shelters,a=>a.shelter_id===r.shelter_id,'Shelter')
      if(open(r)) r.priority=score(x,r,s.urgencies[r.request_id] ??
        (r.priority.urgency===100?'high':r.priority.urgency===25?'low':'medium'),this.now())
    }
  }
  private expire() {
    if(!this.state.deliveries.some(d=>pre(d) && Date.parse(d.reservation_expires_at)<=this.now())) return
    const s=structuredClone(this.state)
    for(const d of s.deliveries.filter(d=>pre(d) && Date.parse(d.reservation_expires_at)<=this.now())) this.release(s,d,'expired')
    this.commit(s)
  }
  private commit(s: State) {
    const d=dashboard(s)
    const tasks=s.deliveries.filter(active)
    const assigned=new Map(tasks.map(task=>[task.volunteer_id, task.delivery_id]))
    require(assigned.size===tasks.length && s.volunteers.every(v=>(assigned.get(v.volunteer_id)??'')===v.active_delivery_id &&
      (v.status==='assigned')===assigned.has(v.volunteer_id)), 'Demo volunteer assignments failed to reconcile.')
    require(s.requests.every(r=>r.remaining_quantity>=0 && r.committed_quantity===sum(tasks.filter(task=>task.request_id===r.request_id),task=>task.quantity) &&
      r.requested_quantity===r.remaining_quantity+r.delivered_quantity+r.committed_quantity) &&
      s.shelters.every(x=>x.unallocated_demand===demand(x) && x.committed_blankets===sum(tasks.filter(task=>task.shelter_id===x.shelter_id),task=>task.quantity)),
      'Demo shelter commitments failed to reconcile.')
    require(s.centres.every(c=>c.physical_stock===c.available_blankets+c.reserved_blankets &&
      c.reserved_blankets===sum(tasks.filter(task=>task.centre_id===c.centre_id && pre(task)),task=>task.quantity) &&
      c.available_blankets>=0 && c.reserved_blankets>=0) &&
      d.available_blankets+d.reserved_blankets+d.in_transit_blankets+d.delivered_blankets===s.opening+s.received,
      'Demo ledger failed to reconcile.')
    this.state=s
  }
  reconciliation() {
    this.expire()
    const s=this.state, d=dashboard(s)
    return {opening:s.opening, accepted:s.received, physical:d.available_blankets+d.reserved_blankets,
      inTransit:d.in_transit_blankets, delivered:d.delivered_blankets, conflicts:s.conflicts}
  }
  read(key: Op, actor: DemoActor, id?: string): unknown {
    this.expire()
    const s=this.state
    this.recalc(s)
    switch(key) {
      case 'health': return {status:'ok',contract_version:'1.0.0'}
      case 'dashboard': return dashboard(s)
      case 'analytics': this.allow(actor,['admin']); return analytics(s)
      case 'listCentres': return structuredClone(actor.role==='centre'?s.centres.filter(c=>c.centre_id===actor.entity):s.centres)
      case 'listShelters': return structuredClone(actor.role==='shelter'?s.shelters.filter(x=>x.shelter_id===actor.entity):s.shelters)
      case 'listVolunteers': this.allow(actor,['admin','volunteer']); return structuredClone(actor.role==='admin'?s.volunteers:s.volunteers.filter(v=>v.volunteer_id===actor.entity))
      case 'listApplications': this.allow(actor,['admin']); return structuredClone(s.applications.map(a=>a.public))
      case 'listDonations': {
        this.allow(actor,['admin','centre','donor'])
        return structuredClone(s.donations.filter(d=>actor.role==='admin' || (actor.role==='centre'? d.centre_id===actor.entity : s.donorIds.includes(d.donation_id))))
      }
      case 'listRequests': this.allow(actor,['admin','shelter']); return structuredClone(s.requests.filter(r=>actor.role==='admin'||r.shelter_id===actor.entity))
      case 'listPriorities': {
        this.allow(actor,['admin','shelter'])
        const ranked=s.requests.filter(open).sort((a,b)=>b.priority.score-a.priority.score ||
          a.created_at.localeCompare(b.created_at)||a.request_id.localeCompare(b.request_id))
        const seen=new Set<string>()
        return structuredClone(ranked.flatMap(r=>{
          const x=s.shelters.find(y=>y.shelter_id===r.shelter_id && y.status==='active' && y.unallocated_demand>0)
          if(!x || seen.has(x.shelter_id) || (actor.role==='shelter' && actor.entity!==x.shelter_id))return []
          seen.add(x.shelter_id)
          return [{...x,priority:r.priority}]
        }))
      }
      case 'getMap':
        this.allow(actor,['admin'])
        return structuredClone({centres:s.centres,shelters:s.shelters,volunteers:s.volunteers,deliveries:s.deliveries.filter(active)})
      case 'listDeliveries':
        this.allow(actor,['admin','centre','shelter','volunteer']); return structuredClone(s.deliveries.filter(d=>this.deliveryScope(d,actor)))
      case 'getDelivery': {
        const d=find(s.deliveries,row=>row.delivery_id===id,'Delivery')
        require(this.deliveryScope(d,actor),'This delivery belongs to another demo role or entity.',403)
        return structuredClone(d)
      }
      default: throw new DemoFailure(404,'This demo read is unavailable.')
    }
  }
  write<K extends Op>(key: K, actor: DemoActor, body: Operations[K]['request'], id: string | undefined, intent: string): Operations[K]['response'] {
    this.expire()
    require(intent.trim(), 'Missing demo idempotency key.', 422)
    const scope=JSON.stringify([actor.role,actor.entity,key,intent])
    const fingerprint=JSON.stringify([id,body])
    const original=this.state.replay[scope]
    if(original) {
      require(original.fingerprint===fingerprint,'This action key was already used for different data.')
      return structuredClone(original.response) as Operations[K]['response']
    }
    const s=structuredClone(this.state)
    try {
      const response=this.apply(s,key,actor,body,id)
      s.replay[scope]={fingerprint,response:structuredClone(response)}
      this.commit(s)
      return structuredClone(response) as Operations[K]['response']
    } catch(error) {
      if(error instanceof DemoFailure && error.status===409) this.state.conflicts++
      throw error
    }
  }
  private assignmentInputs(c: Centre,v: Volunteer,x: Shelter) {
    return JSON.stringify([c.location,v.location,v.vehicle_type,v.capacity_blankets,x.location])
  }
  private preview(s: State,r: ShelterRequest): PlanRecord {
    const x=find(s.shelters,row=>row.shelter_id===r.shelter_id,'Shelter')
    require(open(r) && x.status==='active','An open request and active shelter are required.')
    const stock=new Map(s.centres.map(c=>[c.centre_id,c.available_blankets]))
    const used=new Set<string>()
    const candidates: AllocationCandidate[]=[]
    const inputs: string[]=[]
    let left=Math.min(x.unallocated_demand,r.remaining_quantity)
    while(left>0 && (!this.fleetLimit || candidates.length===0)) {
      const pairs=s.centres.filter(c=>c.status==='active' && (stock.get(c.centre_id)??0)>0).flatMap(c=>
        s.volunteers.filter(v=>eligible(v) && !used.has(v.volunteer_id)).map(v=>({
          c,v, quantity:Math.min(left,stock.get(c.centre_id)!,v.capacity_blankets),
          route:route([v.location,c.location,x.location],this.now()),
        })))
      pairs.sort((a,b)=>b.quantity-a.quantity || a.route.duration_minutes/a.quantity-b.route.duration_minutes/b.quantity ||
        a.c.centre_id.localeCompare(b.c.centre_id)||a.v.volunteer_id.localeCompare(b.v.volunteer_id))
      const best=pairs[0]
      if(!best) break
      const {c,v,quantity}=best
      candidates.push({centre_id:c.centre_id,volunteer_id:v.volunteer_id,shelter_id:x.shelter_id,quantity,route:best.route})
      inputs.push(this.assignmentInputs(c,v,x))
      used.add(v.volunteer_id); stock.set(c.centre_id,stock.get(c.centre_id)!-quantity); left-=quantity
    }
    return {used:false,inputs,plan:{plan_id:this.next(s,'PLAN'),request_id:r.request_id,candidates,
      unallocated_quantity:r.remaining_quantity-sum(candidates,c=>c.quantity),expires_at:iso(this.now()+5*60000)}}
  }
  private approve(s: State, record: PlanRecord) {
    const p=record.plan
    require(!record.used && Date.parse(p.expires_at)>this.now(),'Plan already approved or expired. Preview again.')
    require(p.candidates.length,'No stock or eligible volunteer is available.')
    const r=find(s.requests,row=>row.request_id===p.request_id,'Request')
    const x=find(s.shelters,row=>row.shelter_id===r.shelter_id,'Shelter')
    const total=sum(p.candidates,c=>c.quantity)
    require(open(r) && x.status==='active' && total<=r.remaining_quantity && total<=x.unallocated_demand,'Demand changed. Preview again.')
    const created=p.candidates.map((candidate,i): Delivery=>{
      const c=find(s.centres,row=>row.centre_id===candidate.centre_id,'Centre')
      const v=find(s.volunteers,row=>row.volunteer_id===candidate.volunteer_id,'Volunteer')
      require(c.status==='active' && c.available_blankets>=candidate.quantity && eligible(v) &&
        candidate.quantity<=v.capacity_blankets && record.inputs[i]===this.assignmentInputs(c,v,x),
        'Available stock, location or volunteer changed. Preview again.')
      c.available_blankets-=candidate.quantity; c.reserved_blankets+=candidate.quantity
      const d: Delivery={...candidate,delivery_id:this.next(s,'DEL'),request_id:r.request_id,received_quantity:0,
        status:'pending_acceptance',position:v.location,tracking_mode:'simulated',
        reservation_expires_at:iso(this.now()+30*60000),updated_at:iso(this.now())}
      v.status='assigned'; v.active_delivery_id=d.delivery_id
      return d
    })
    r.committed_quantity+=total; status(r)
    x.committed_blankets+=total; x.unallocated_demand=demand(x)
    s.deliveries.push(...created); record.used=true
    return {deliveries:created,unallocated_quantity:r.remaining_quantity}
  }
  private release(s: State,d: Delivery, state: 'cancelled'|'expired') {
    require(pre(d),'Collected goods cannot be returned by expiring a reservation.')
    const c=find(s.centres,a=>a.centre_id===d.centre_id,'Centre')
    const x=find(s.shelters,a=>a.shelter_id===d.shelter_id,'Shelter')
    const r=find(s.requests,a=>a.request_id===d.request_id,'Request')
    c.available_blankets+=d.quantity; c.reserved_blankets-=d.quantity
    r.committed_quantity-=d.quantity; status(r)
    x.committed_blankets-=d.quantity; x.unallocated_demand=demand(x)
    this.unassign(s,d)
    d.status=state; d.updated_at=iso(this.now())
  }
  private unassign(s: State,d: Delivery) {
    const v=find(s.volunteers,row=>row.volunteer_id===d.volunteer_id,'Volunteer')
    require(v.active_delivery_id===d.delivery_id,'The assigned volunteer no longer matches this demo task.')
    v.status='available'; v.active_delivery_id=''
  }
  private apply<K extends Op>(s: State,key: K,a: DemoActor,input: Operations[K]['request'],id?: string): unknown {
    const data=<P extends Op>()=>input as Operations[P]['request']
    const centre=(cid:string)=>find(s.centres,x=>x.centre_id===cid,'Centre')
    const shelter=(sid:string)=>find(s.shelters,x=>x.shelter_id===sid,'Shelter')
    const volunteer=(vid:string)=>find(s.volunteers,x=>x.volunteer_id===vid,'Volunteer')
    switch(key) {
      case 'createCentre': {
        this.allow(a,['admin'])
        const {initial_stock,...fields}=data<'createCentre'>()
        point(fields.location)
        require(initial_stock===0,'Register with zero stock, then fund the centre with a verified donation.',422)
        const row: Centre={...fields,centre_id:this.next(s,'C'),physical_stock:0,available_blankets:0,reserved_blankets:0,status:'active'}
        s.centres.push(row); return row
      }
      case 'createShelter': {
        this.allow(a,['admin','shelter'])
        const fields=data<'createShelter'>()
        point(fields.location)
        const {total,...groups}=fields.population
        require(Object.values(groups).every(n=>Number.isSafeInteger(n)&&n>=0) &&
          Object.values(groups).reduce((n,x)=>n+x,0)===total &&
          [fields.required_blankets,fields.existing_blankets].every(n=>Number.isSafeInteger(n)&&n>=0),'Invalid population or requirements.',422)
        const row: Shelter={...fields,shelter_id:this.next(s,'S'),committed_blankets:0,unallocated_demand:Math.max(0,fields.required_blankets-fields.existing_blankets),
          status:a.role==='admin'?'active':'pending_verification',weather:{temperature_c:0,apparent_temperature_c:0,forecast_min_c:0,observed_at:iso(this.now()),source:'unavailable',stale:false},
          priority:{score:0,level:'low',weather:0,vulnerability:0,shortage:0,urgency:0,waiting:0,explanation:'No assessed request.',algorithm_version:'unscored'}}
        s.shelters.push(row); return row
      }
      case 'applyVolunteer': {
        const fields=data<'applyVolunteer'>()
        point(fields.location)
        require(fields.vehicle_type==='none'?fields.capacity_blankets===0:Number.isSafeInteger(fields.capacity_blankets)&&fields.capacity_blankets>0,'Invalid vehicle capacity.',422)
        const application: Application={application_id:this.next(s,'APP'),status:'pending_verification'}
        // Only data needed to model an approved volunteer is retained.
        s.applications.push({public:application,input:{...fields,email:'',address:'',verification_document_id:'',license_document_id:''}})
        return application
      }
      case 'reviewApplication': {
        this.allow(a,['admin'])
        const app=find(s.applications,x=>x.public.application_id===id,'Application')
        require(app.public.status==='pending_verification','Application has already been reviewed.')
        const body=data<'reviewApplication'>()
        app.public.status=body.approved?'approved':'rejected'
        if(body.approved) {
          const {name,contact_number,location,vehicle_type,capacity_blankets,available}=app.input
          s.volunteers.push({volunteer_id:this.next(s,'V'),name,contact_number,location,vehicle_type,capacity_blankets,
            status:available&&capacity_blankets>0?'available':'unavailable',active_delivery_id:'',verification_status:'approved'})
        }
        return app.public
      }
      case 'updateAvailability': {
        this.allow(a,['admin','volunteer'])
        require(a.role==='admin'||a.entity===id,'This is another volunteer.',403)
        const v=volunteer(id??''), body=data<'updateAvailability'>()
        point(body.location)
        require(v.verification_status==='approved'&&!v.active_delivery_id && (!body.available||v.capacity_blankets>0),'Volunteer availability cannot be changed.')
        v.status=body.available?'available':'unavailable'; v.location=body.location
        return v
      }
      case 'createDonation': {
        this.allow(a,['admin','centre','donor'])
        const d=data<'createDonation'>(), c=centre(d.centre_id)
        require(a.role!=='centre'||a.entity===c.centre_id,'Choose your own demo centre.',403)
        require(c.status==='active','Select an active centre.')
        positive(d.quantity)
        require(d.donor_name.trim(),'Enter a fictional donor name.',422)
        const row: Donation={...d,donation_id:this.next(s,'DON'),created_at:iso(this.now()),status:'pending'}
        s.donations.push(row)
        if(a.role==='donor') s.donorIds.push(row.donation_id)
        return row
      }
      case 'verifyDonation': {
        this.allow(a,['admin','centre'])
        const d=find(s.donations,x=>x.donation_id===id,'Donation')
        require(a.role==='admin'||a.entity===d.centre_id,'This donation belongs to another centre.',403)
        require(d.status==='pending','This donation has already been verified or rejected.')
        const {accepted_quantity:q}=data<'verifyDonation'>()
        require(Number.isSafeInteger(q)&&q>=0&&q<=d.quantity,'Accepted quantity must be between zero and the donation quantity.',422)
        const c=centre(d.centre_id)
        require(c.status==='active','The centre is inactive.')
        d.status=q?'verified':'rejected'; c.available_blankets+=q;c.physical_stock+=q;s.received+=q
        return d
      }
      case 'createRequest': {
        this.allow(a,['admin','shelter'])
        const b=data<'createRequest'>(), x=shelter(b.shelter_id)
        require(a.role==='admin'||a.entity===x.shelter_id,'Choose your own demo shelter.',403)
        positive(b.requested_quantity)
        const uncovered=x.unallocated_demand-sum(s.requests.filter(r=>r.shelter_id===x.shelter_id&&open(r)),r=>r.remaining_quantity)
        require(x.status==='active'&&b.requested_quantity<=uncovered,'Open requests already cover that much shelter demand.')
        require(b.reason.trim()&&['low','medium','high'].includes(b.urgency),'Enter a reason and valid urgency.',422)
        const row: ShelterRequest={request_id:this.next(s,'REQ'),shelter_id:x.shelter_id,requested_quantity:b.requested_quantity,
          committed_quantity:0,delivered_quantity:0,remaining_quantity:b.requested_quantity,status:'pending_allocation',
          priority:x.priority,created_at:iso(this.now())}
        row.priority=score(x,row,b.urgency,this.now())
        s.urgencies[row.request_id]=b.urgency
        s.requests.push(row); return row
      }
      case 'planAllocation': {
        this.allow(a,['admin'])
        const candidate=this.preview(s,find(s.requests,r=>r.request_id===data<'planAllocation'>().request_id,'Request'))
        s.plans.push(candidate); return candidate.plan
      }
      case 'approveAllocation':
        this.allow(a,['admin'])
        return this.approve(s,find(s.plans,p=>p.plan.plan_id===data<'approveAllocation'>().plan_id,'Plan'))
    }
    // Delivery transitions operate on the same stock, request and assignment.
    const d=find(s.deliveries,row=>row.delivery_id===id,'Delivery')
    require(this.deliveryScope(d,a),'This task belongs to another demo role or entity.',403)
    const c=centre(d.centre_id), x=shelter(d.shelter_id)
    switch(key) {
      case 'claimDelivery':
        this.allow(a,['volunteer']); require(d.status==='pending_acceptance','This assignment is not awaiting acceptance.')
        d.status='reserved'; break
      case 'startPickupJourney':
        this.allow(a,['volunteer']); require(d.status==='reserved','Accept the assignment before starting pickup.')
        d.status='en_route_pickup'; break
      case 'confirmPickup':
        this.allow(a,['admin','centre'])
        require(d.status==='en_route_pickup'&&data<'confirmPickup'>().quantity===d.quantity&&c.reserved_blankets>=d.quantity,
          'Pickup requires an active pickup journey and the exact reserved quantity.')
        c.physical_stock-=d.quantity; c.reserved_blankets-=d.quantity
        d.status='in_transit';d.position=c.location; break
      case 'updateLocation': {
        this.allow(a,['volunteer']); require(d.status==='en_route_pickup'||d.status==='in_transit','Position updates require an active journey.')
        const b=data<'updateLocation'>();point(b.position)
        d.position=b.position;d.tracking_mode='simulated'; break
      }
      case 'completeDelivery': {
        this.allow(a,['admin','shelter'])
        const b=data<'completeDelivery'>()
        require(d.status==='in_transit'&&b.received_quantity===d.quantity&&b.confirmation_code===practiceCode,
          'Receipt needs an in-transit delivery, the exact quantity and the practice code.')
        const r=find(s.requests,row=>row.request_id===d.request_id,'Request')
        r.committed_quantity-=d.quantity;r.delivered_quantity+=d.quantity;status(r)
        x.committed_blankets-=d.quantity;x.existing_blankets+=d.quantity;x.unallocated_demand=demand(x)
        this.unassign(s,d);d.status='delivered';d.received_quantity=d.quantity;d.position=x.location;break
      }
      case 'cancelDelivery':
        this.allow(a,['admin','volunteer']);this.release(s,d,'cancelled');return d
      case 'reportEmergency': {
        this.allow(a,['admin','volunteer'])
        const b=data<'reportEmergency'>();point(b.position)
        if(pre(d)) {
          const backup=s.volunteers.find(v=>eligible(v)&&v.capacity_blankets>=d.quantity)
          if(!backup) {this.release(s,d,'cancelled');return d}
          this.unassign(s,d)
          backup.status='assigned';backup.active_delivery_id=d.delivery_id
          d.volunteer_id=backup.volunteer_id;d.status='pending_acceptance';d.position=backup.location
          d.route=route([backup.location,c.location,x.location],this.now())
        } else {
          require(d.status==='in_transit','Emergency requires a current assignment or in-transit goods.')
          d.status='handover_pending';d.position=b.position
        }
        break
      }
      case 'confirmHandover': {
        this.allow(a,['admin'])
        const b=data<'confirmHandover'>(), v=volunteer(b.backup_volunteer_id)
        require(d.status==='handover_pending'&&eligible(v)&&v.capacity_blankets>=d.quantity&&
          b.quantity===d.quantity&&b.confirmation_code===practiceCode,'Handover requires an available backup with capacity, exact quantity and the practice code.')
        this.unassign(s,d)
        v.status='assigned';v.active_delivery_id=d.delivery_id
        d.volunteer_id=v.volunteer_id;d.status='in_transit'
        d.route=route([d.position,x.location],this.now())
        break
      }
      default: throw new DemoFailure(404,'This demo action is unavailable.')
    }
    d.updated_at=iso(this.now())
    return d
  }
}
