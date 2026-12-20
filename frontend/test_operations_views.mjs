import assert from 'node:assert/strict'
import test from 'node:test'
import { readDemo } from './mock/fixtures.ts'
import { deliveryCounts, donationCounts, groupMapMarkers, projectMap, regionalPoints, routeSegments, snapshotCounts, validCoordinate } from './src/operationsData.ts'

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

test('regional fit keeps the Delhi network readable in the presence of an isolated valid point', async () => {
  const {centres,shelters,volunteers} = await readDemo('getMap')
  const positions = [...centres,...shelters,...volunteers].map(row => row.location)
  const distant = {latitude:19.076,longitude:72.878}
  const points = [...positions,distant]
  assert.equal(positions.length,170)
  assert.deepEqual(regionalPoints(points),positions)
  const regional = projectMap(regionalPoints(points))
  const full = projectMap(points)
  const span = project => Math.max(...positions.map(point => project(point)[1])) -
    Math.min(...positions.map(point => project(point)[1]))
  assert.ok(span(regional) > span(full) * 10)
  assert.ok(regional(distant)[1] > 500)
  assert.ok(full(distant)[1] <= 500)
})

test('nearby and identical coordinates account for every record and separate when zoomed', () => {
  const at = (id,x,y) => ({id,location:{latitude:y,longitude:x}})
  const markers = [at('a',0,0),at('b',3,3),at('c',0,0),at('d',80,0),at('e',10,0)]
  const project = ({longitude,latitude}) => [longitude,latitude]
  assert.deepEqual(groupMapMarkers(markers,project,1).map(group => group.members.map(m => m.id)),[['a','b','c','e'],['d']])
  assert.deepEqual(groupMapMarkers(markers,project,8).map(group => group.members.map(m => m.id)),[['a','b','c'],['d'],['e']])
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
