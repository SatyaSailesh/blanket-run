import assert from 'node:assert/strict'
import test from 'node:test'
import { readDemo } from './mock/fixtures.ts'
import { deliveryCounts, donationCounts, projectMap, routeSegments, snapshotCounts, validCoordinate } from './src/operationsData.ts'

test('coordinates are bounded and bad points never connect disjoint route segments', () => {
  const a = {latitude:28, longitude:76}
  const b = {latitude:29, longitude:77}
  for (const value of [null, {}, {latitude:91, longitude:0}, {latitude:0, longitude:Infinity}, {latitude:'28',longitude:76}]) {
    assert.equal(validCoordinate(value),false)
  }
  assert.ok(validCoordinate({latitude:90, longitude:-180}))
  assert.deepEqual(routeSegments([a,b,null,b,a,{latitude:0,longitude:181},a]),[[a,b],[b,a]])
  assert.deepEqual(routeSegments(undefined),[])
  const project = projectMap([a,b])
  const [ax,ay] = project(a)
  const [bx,by] = project(b)
  assert.ok(ax < bx && ay > by && ax >= 0 && bx <= 800 && ay <= 500 && by >= 0)
  assert.deepEqual(projectMap([a])(a),[400,250])
})

test('dataset chart counts use complete snapshots and keep unscored separate', async () => {
  const [map, deliveries, donations] = await Promise.all([
    readDemo('getMap'), readDemo('listDeliveries'), readDemo('listDonations'),
  ])
  const snapshot = snapshotCounts(map)
  assert.equal(Object.values(snapshot.priorities).reduce((sum,value) => sum+value,0),map.shelters.length)
  assert.equal(snapshot.priorities.unscored,map.shelters.filter(row => row.priority.algorithm_version === 'unscored').length)
  assert.equal(snapshot.availableVolunteers,map.volunteers.filter(row => row.status === 'available').length)
  assert.equal(deliveryCounts(deliveries).reduce((sum,row) => sum+row.value,0),deliveries.length)
  assert.equal(deliveryCounts(deliveries).find(row => row.label === 'delivered').value,deliveries.filter(row => row.status === 'delivered').length)
  assert.deepEqual(donationCounts(donations),{registered:donations.length,verified:donations.filter(row=>row.status==='verified').length})
  assert.deepEqual(snapshotCounts(await readDemo('getMap',true)),{
    priorities:{high:0,medium:0,low:0,unscored:0}, availableVolunteers:0,
  })
  assert.ok(deliveryCounts([]).every(row=>row.value===0))
  assert.deepEqual(donationCounts([]),{registered:0,verified:0})
})
