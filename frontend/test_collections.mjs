// Node 24+ can run these against the TypeScript source without a browser.
import test from 'node:test'
import assert from 'node:assert/strict'
import { indexDirectory, matchDirectory, recordWindow, recordId, illustrationSeed, mapMarkers } from './src/collections.ts'
import { dashboardFor, readDemo } from './mock/fixtures.ts'

const sample = (await readDemo('listVolunteers'))[0]
// Transient collection stress cases only. The mock server never imports tests.
function volunteers(length) {
  return Array.from({length}, (_,i) => ({
    ...sample, volunteer_id:'team/'+i, name:'Test volunteer '+i,
    status:i%2 ? 'unavailable' : 'available'
  }))
}

for (const count of [0, 1, 3, 100, 150, 250, 10001]) {
  test('directory with '+count+' volunteers', () => {
    const records = volunteers(count)
    const index = indexDirectory(records)
    const all = matchDirectory(index,'','')
    assert.equal(all.length, count)
    assert.equal(index.counts.get('available') ?? 0, Math.ceil(count/2))
    assert.equal(matchDirectory(index,'available','').length, Math.ceil(count/2))
    assert.equal(matchDirectory(index,'','unavailable').length, Math.floor(count/2))
    const last = recordWindow(all,12,Number.MAX_SAFE_INTEGER)
    assert.equal(last.pages, Math.ceil(count/12))
    assert.ok(last.visible.length <= 12)
    assert.equal(last.visible.at(-1), records.at(-1))
    if (count) {
      assert.equal(matchDirectory(index,'TEST VOLUNTEER '+(count-1),'')[0],records.at(-1))
    }
  })
}

test('selection follows identity through insertion, reorder, rename, edit and deletion', () => {
  const [a,b,c,d] = volunteers(4)
  const changed = {...c, name:'Updated', status:'assigned'}
  const reordered = [d,changed,b,a]
  const current = recordWindow(reordered,1,2,recordId(c))
  assert.equal(current.page,1)
  assert.equal(current.visible[0],changed)
  assert.equal(recordWindow([a],1,current.page,recordId(c)).visible[0],a)
  assert.deepEqual(recordWindow([],1,5,recordId(c)).visible,[])
  assert.equal(illustrationSeed(recordId(changed)), illustrationSeed(recordId(c)))
})

test('shelters with duplicate names still have independent IDs and artwork', async () => {
  const sample = (await readDemo('listShelters'))[0]
  const records = Array.from({length:250}, (_,i) => ({...sample, shelter_id:'shelter::'+i}))
  const ids = records.map(recordId)
  assert.equal(new Set(ids.map(illustrationSeed)).size, records.length)
  const changed = {...records[249], address:'New district', name:'Revised'}
  assert.equal(recordWindow([changed,...records.slice(0,-1)],1,249,ids[249]).visible[0],changed)
  assert.deepEqual(matchDirectory(indexDirectory([changed]),'new district','active'),[changed])
})

test('donation, request and delivery windows use record IDs, never repeated foreign keys', async () => {
  for (const key of ['listDonations','listRequests','listDeliveries']) {
    const rows = await readDemo(key)
    assert.equal(new Set(rows.map(recordId)).size, rows.length)
    if (rows.length) assert.equal(recordWindow(rows,1,0,recordId(rows.at(-1))).visible[0],rows.at(-1))
  }
})

test('map snapshots retain distinct marker keys and replace moved and deleted records', async () => {
  const map = await readDemo('getMap')
  const shared = 'shared-id'
  map.centres[0].centre_id = shared
  map.shelters[0].shelter_id = shared
  map.volunteers[0].volunteer_id = shared
  const initial = mapMarkers(map)
  assert.equal(new Set(initial.map(m => m.key)).size,initial.length)
  assert.ok(initial.every(m => !('contact_number' in m)))
  map.volunteers.shift()
  map.centres[0].location = {latitude:0,longitude:0}
  const next = mapMarkers(map)
  assert.ok(!next.some(m => m.key==='volunteer:'+shared))
  assert.deepEqual(next.find(m => m.key==='centre:'+shared).location,map.centres[0].location)
  assert.deepEqual(mapMarkers({centres:[],shelters:[],volunteers:[],deliveries:[]}),[])
})

test('all shared positions, IDs and tracking provenance survive projection', async () => {
  const data = await readDemo('getMap')
  const markers = new Map(mapMarkers(data).map(m => [m.key,m]))
  for (const kind of ['centre','shelter','volunteer','delivery']) {
    const records = data[kind==='delivery' ? 'deliveries' : kind+'s']
    for (const row of records) {
      const marker = markers.get(kind+':'+recordId(row))
      assert.deepEqual(marker.location, row.position ?? row.location)
      assert.equal(marker.status,row.status)
      assert.equal(marker.tracking_mode,row.tracking_mode)
      assert.ok(!('contact_number' in marker || 'contact_name' in marker || 'route' in marker))
    }
  }
})

test('dashboard follows record removals, handovers, reservations and partial requests', async () => {
  const map = await readDemo('getMap')
  const data = {...map, deliveries:await readDemo('listDeliveries')}
  const requests = await readDemo('listRequests')
  const initial = dashboardFor(data,requests,'synthetic')
  assert.deepEqual(initial,await readDemo('dashboard'))
  data.volunteers.pop()
  const trip = data.deliveries.find(d=>d.status==='delivered')
  const received = trip.received_quantity
  trip.status='handover_pending'
  trip.received_quantity=0
  const req = requests.find(r=>r.request_id===trip.request_id)
  req.status='partially_allocated'
  const centre = data.centres.find(c=>c.centre_id===trip.centre_id)
  centre.available_blankets--
  centre.reserved_blankets++
  assert.deepEqual(dashboardFor(data,requests,'synthetic'),{
    ...initial, volunteers:initial.volunteers-1, pending_requests:initial.pending_requests+1,
    available_blankets:initial.available_blankets-1, reserved_blankets:initial.reserved_blankets+1,
    active_deliveries:initial.active_deliveries+1, emergency_requests:initial.emergency_requests+1,
    delivered_blankets:initial.delivered_blankets-received, in_transit_blankets:initial.in_transit_blankets+trip.quantity,
  })
  assert.deepEqual(await readDemo('dashboard'),initial)
})
