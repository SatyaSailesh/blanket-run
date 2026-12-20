import assert from 'node:assert/strict'
import test from 'node:test'
import { PublicDemo, practiceCode } from './src/publicDemo.ts'
import { createServer } from 'vite'

const actor=(role,entity='')=>({role,entity})
const admin=actor('admin'), donor=actor('donor'), centre=actor('centre','C001')
const clock=()=>Date.parse('2026-12-20T12:00:00Z')
const demo=()=>new PublicDemo(clock)
const put=(store,key,who,body,id,intent=crypto.randomUUID())=>store.write(key,who,body,id,intent)
const read=(store,key,who=admin,id)=>store.read(key,who,id)
const conflict=(run,status=409)=>assert.throws(run,{status})
function request(store, quantity=10) {
  const who=actor('shelter',store.suggested('shelter'))
  return put(store,'createRequest',who,{shelter_id:who.entity,requested_quantity:quantity,urgency:'high',reason:'Fictional cold spell'})
}
function plan(store, r=request(store)) { return put(store,'planAllocation',admin,{request_id:r.request_id}) }
function approve(store, p=plan(store)) { return put(store,'approveAllocation',admin,{plan_id:p.plan_id}) }
function pickup(store,d) {
  const volunteer=actor('volunteer',d.volunteer_id)
  put(store,'claimDelivery',volunteer,null,d.delivery_id)
  put(store,'startPickupJourney',volunteer,null,d.delivery_id)
  return put(store,'confirmPickup',actor('centre',d.centre_id),{quantity:d.quantity},d.delivery_id)
}
const conserved=store=>{
  const b=store.reconciliation()
  assert.equal(b.opening+b.accepted,b.physical+b.inTransit+b.delivered)
}

test('authoritative baseline, isolated instances, scoped role views and reset',()=>{
  const a=demo(), b=demo()
  const d=read(a,'dashboard')
  assert.deepEqual([d.centres,d.shelters,d.volunteers,d.available_blankets,d.delivered_blankets],[20,50,100,5000,1000])
  assert.equal(read(a,'listDonations').length,500)
  assert.equal(read(a,'listRequests').length,110)
  assert.equal(read(a,'listDeliveries').length,100)
  assert.equal(read(a,'listCentres',centre).length,1)
  assert.equal(read(a,'listShelters',actor('shelter','S001')).length,1)
  assert.equal(read(a,'listVolunteers',actor('volunteer','V001')).length,1)
  assert.deepEqual(read(a,'listDonations',donor),[])
  put(a,'createDonation',donor,{centre_id:'C001',donor_name:'Fictional donor',quantity:18})
  assert.equal(read(a,'listDonations').length,501)
  assert.equal(read(b,'listDonations').length,500)
  a.reset()
  assert.deepEqual(read(a,'dashboard'),d)
  assert.deepEqual(read(a,'listDonations',donor),[])
  conflict(()=>read(a,'getMap',donor),403)
  conserved(a)
})

test('donor to centre to shelter: one verification, two transactional moves and one receipt',()=>{
  const s=demo(), initial=read(s,'dashboard')
  const gift={centre_id:'C001',donor_name:'Fictional donor',quantity:20}
  const d=put(s,'createDonation',donor,gift,undefined,'gift-intent')
  assert.deepEqual(put(s,'createDonation',donor,gift,undefined,'gift-intent'),d)
  conflict(()=>put(s,'createDonation',donor,{...gift,quantity:21},undefined,'gift-intent'))
  conflict(()=>put(s,'verifyDonation',actor('centre','C002'),{accepted_quantity:10},d.donation_id),403)
  conflict(()=>put(s,'verifyDonation',centre,{accepted_quantity:21},d.donation_id),422)
  assert.deepEqual(read(s,'dashboard'),initial)
  const receipt=put(s,'verifyDonation',centre,{accepted_quantity:18},d.donation_id,'verify-intent')
  assert.equal(read(s,'listDonations',donor)[0].status,'verified')
  assert.deepEqual(put(s,'verifyDonation',centre,{accepted_quantity:18},d.donation_id,'verify-intent'),receipt)
  conflict(()=>put(s,'verifyDonation',centre,{accepted_quantity:18},d.donation_id))
  assert.equal(read(s,'dashboard').available_blankets,5018)
  const r=request(s)
  assert.equal(r.priority.urgency,100)
  const x=read(s,'listShelters',actor('shelter',r.shelter_id))[0]
  assert.equal(r.priority.vulnerability,100*(x.population.total-x.population.residents_8_59)/Math.max(1,x.population.total))
  const p=plan(s,r)
  assert.equal(p.candidates[0].route.source,'simulated')
  assert.equal(read(s,'dashboard').reserved_blankets,0)
  const stale=plan(s,r)
  const bundle=put(s,'approveAllocation',admin,{plan_id:p.plan_id},undefined,'approve-intent')
  const task=bundle.deliveries[0]
  assert.deepEqual(put(s,'approveAllocation',admin,{plan_id:p.plan_id},undefined,'approve-intent'),bundle)
  conflict(()=>approve(s,p))
  conflict(()=>approve(s,stale))
  assert.equal(read(s,'dashboard').available_blankets,5008)
  assert.equal(read(s,'dashboard').reserved_blankets,10)
  assert.equal(read(s,'listDeliveries',actor('volunteer',task.volunteer_id)).at(-1).delivery_id,task.delivery_id)
  pickup(s,task)
  conflict(()=>put(s,'confirmPickup',actor('centre',task.centre_id),{quantity:10},task.delivery_id))
  assert.equal(read(s,'dashboard').reserved_blankets,0)
  assert.equal(read(s,'dashboard').in_transit_blankets,10)
  const owner=actor('shelter',task.shelter_id)
  conflict(()=>put(s,'completeDelivery',owner,{received_quantity:10,confirmation_code:'wrong'},task.delivery_id))
  put(s,'completeDelivery',owner,{received_quantity:10,confirmation_code:practiceCode},task.delivery_id)
  conflict(()=>put(s,'completeDelivery',owner,{received_quantity:10,confirmation_code:practiceCode},task.delivery_id))
  assert.equal(read(s,'dashboard').delivered_blankets,1010)
  assert.equal(read(s,'listRequests',owner).at(-1).status,'fulfilled')
  assert.equal(read(s,'analytics').confirmed_deliveries,101)
  conserved(s)
})

test('partial plans and stock shortage are explicit and expiry restores stock exactly once',()=>{
  const original=demo()
  const fixtures={centres:read(original,'listCentres'),shelters:read(original,'listShelters'),
    volunteers:read(original,'listVolunteers'),donations:read(original,'listDonations'),
    requests:read(original,'listRequests'),deliveries:read(original,'listDeliveries')}
  for(const c of fixtures.centres) {c.available_blankets=c.physical_stock=0}
  fixtures.centres[0].available_blankets=fixtures.centres[0].physical_stock=4
  const s=new PublicDemo(clock,fixtures), p=plan(s)
  assert.equal(p.unallocated_quantity,6)
  const {deliveries:[d]}=approve(s,p)
  assert.equal(read(s,'dashboard').reserved_blankets,4)
  const replacement=put(s,'planAllocation',admin,{request_id:d.request_id})
  assert.deepEqual(replacement.candidates,[])
  assert.equal(replacement.unallocated_quantity,6)
  conflict(()=>approve(s,replacement))
  s.advance(); s.advance()
  assert.equal(read(s,'getDelivery',admin,d.delivery_id).status,'expired')
  assert.equal(read(s,'dashboard').available_blankets,4)
  assert.equal(read(s,'dashboard').reserved_blankets,0)
  assert.equal(read(s,'listRequests').at(-1).remaining_quantity,10)
  conflict(()=>put(s,'claimDelivery',actor('volunteer',d.volunteer_id),null,d.delivery_id))
  conserved(s)
})

test('emergency handover retains physical custody and leaves the backup in charge',()=>{
  const s=demo(), {deliveries:[d]}=approve(s)
  pickup(s,d)
  put(s,'reportEmergency',actor('volunteer',d.volunteer_id),{reason:'vehicle_breakdown',position:d.position,note:''},d.delivery_id)
  const backup=read(s,'listVolunteers').find(v=>v.status==='available'&&v.capacity_blankets>=d.quantity&&v.verification_status==='approved')
  s.advance()
  assert.equal(read(s,'dashboard').in_transit_blankets,d.quantity)
  assert.equal(read(s,'getDelivery',admin,d.delivery_id).status,'handover_pending')
  const body={backup_volunteer_id:backup.volunteer_id,quantity:d.quantity,confirmation_code:practiceCode}
  const after=put(s,'confirmHandover',admin,body,d.delivery_id)
  assert.equal(after.volunteer_id,backup.volunteer_id)
  conflict(()=>put(s,'confirmHandover',admin,body,d.delivery_id))
  conflict(()=>read(s,'getDelivery',actor('volunteer',d.volunteer_id),d.delivery_id),403)
  assert.equal(read(s,'getDelivery',actor('volunteer',backup.volunteer_id),d.delivery_id).status,'in_transit')
  conserved(s)
})

test('public transport bypasses all credentials and HTTP; secure transport still blocks writes',async t=>{
  const saved=Object.getOwnPropertyDescriptor(globalThis,'location')
  Object.defineProperty(globalThis,'location',{value:{pathname:'/',search:'?mode=demo'},configurable:true})
  t.after(()=>saved?Object.defineProperty(globalThis,'location',saved):delete globalThis.location)
  const server=await createServer({configFile:false,envDir:false,server:{middlewareMode:true,hmr:false,watch:null},
    optimizeDeps:{noDiscovery:true},define:{'import.meta.env.VITE_READ_ONLY':'"true"','import.meta.env.VITE_USE_MOCKS':'"false"'}})
  t.after(()=>server.close())
  t.mock.method(globalThis,'fetch',()=>assert.fail('Demo attempted network access'))
  const api=await server.ssrLoadModule('/src/api.ts')
  const session=await server.ssrLoadModule('/src/demoSession.ts')
  assert.equal(session.publicDemo,true)
  const client=api.createClient(async()=>assert.fail('Demo requested a secure token'))
  const signal=new AbortController().signal
  assert.equal((await client.get('dashboard',signal)).available_blankets,5000)
  session.selectDemoActor(donor)
  const row=await client.post({key:'createDonation',body:{centre_id:'C001',donor_name:'Demo',quantity:3},idempotencyKey:'demo-only'})
  assert.equal(row.status,'pending')
  await assert.rejects(api.connectLocal('invalid'),/Local authentication only/)
})
