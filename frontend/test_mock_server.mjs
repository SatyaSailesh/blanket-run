import test from 'node:test'
import assert from 'node:assert/strict'
import { Readable } from 'node:stream'
import { sharedFixtures } from './mock/server.ts'
import { operations } from './src/blanket-run-contract/operations.ts'
import { unrequestedDemand } from './src/requestDemand.ts'

function mockServer(enabled, root = process.cwd()) {
  let handle
  sharedFixtures(enabled).configureServer({
    config: {root}, middlewares: {use(fn) { handle = fn }},
  })
  return handle
}

async function request(handle, url, headers = {}, remoteAddress = '127.0.0.1', body) {
  const req = Object.assign(Readable.from(body === undefined ? [] : [JSON.stringify(body)]), {
    method: body === undefined ? 'GET' : 'POST',
    url, headers:{host:'localhost:5173', ...headers}, socket:{remoteAddress},
  })
  const res = {
    statusCode:200,
    setHeader() {},
    end(body) { this.data = JSON.parse(body) },
  }
  await handle(req,res,() => { res.forwarded = true })
  return res
}

const admin = {'sec-fetch-site':'same-origin', 'x-blanket-run-demo':'admin'}
const volunteers = operations.listVolunteers.path
const handle = mockServer(true)

test('no mock middleware in API mode', async () => {
  assert.equal(mockServer(false), undefined)
  const plugin = sharedFixtures(false)
  assert.deepEqual(plugin.transformIndexHtml(), [])
  await plugin.configurePreviewServer({middlewares:{use:assert.fail}})
})

test('local health needs no role, admin records require the local demo context', async () => {
  const health = await request(handle,operations.health.path)
  assert.equal(health.data.status,'ok')
  for (const [headers, address] of [
    [{ }], [{'sec-fetch-site':'same-origin'}], [{...admin, 'x-blanket-run-demo':'shelter'}],
    [{...admin, 'sec-fetch-site':'cross-site'}], [{...admin, host:'other.example'}],
    [admin,'192.0.2.10'],
  ]) {
    const res = await request(handle,volunteers,headers,address)
    assert.equal(res.statusCode,403)
    assert.deepEqual(Object.keys(res.data).sort(),['code','message','request_id'])
  }
  const allowed = await request(handle,volunteers,admin)
  assert.equal(allowed.statusCode,200)
  assert.ok(Array.isArray(allowed.data))
})

test('offline files and unregistered paths have no handlers', async () => {
  for (const path of ['/api/v1/needs','/api/v1/emergencies','/datasets/volunteers.json']) {
    const res = await request(handle,path,admin)
    assert.equal(res.forwarded,true)
    assert.equal(res.data,undefined)
  }
})

test('demo delivery detail uses the same scoped seed as delivery history', async () => {
  const list = await request(handle, operations.listDeliveries.path,admin)
  const [row] = list.data
  const path = operations.getDelivery.path.replace('{id}', encodeURIComponent(row.delivery_id))
  assert.equal((await request(handle,path)).statusCode,403)
  assert.deepEqual((await request(handle,path,admin)).data,row)
  assert.equal((await request(handle,path,{...admin,'x-blanket-run-demo':'admin-empty'})).statusCode,404)
})

test('an unavailable export produces a visible failure without fallback', async () => {
  const missing = mockServer(true, process.cwd()+'/unavailable/mock')
  const res = await request(missing,volunteers,admin)
  assert.equal(res.statusCode,503)
  assert.equal(res.data.code,'demo_503')
})

test('scoped shelter demo enforces ownership, idempotency and remaining demand', async () => {
  const server = mockServer(true)
  const scoped = {...admin, 'x-blanket-run-demo':'shelter'}
  const shelters = operations.listShelters.path
  const requests = operations.listRequests.path
  const [shelter] = (await request(server, shelters, scoped)).data
  const before = (await request(server, requests, scoped)).data
  const original = (await request(server, requests, admin)).data
  const available = unrequestedDemand(shelter, before)
  const missingUrgency = { shelter_id: shelter.shelter_id, requested_quantity: available, reason: 'Cold weather' }
  const body = { ...missingUrgency, urgency: 'high' }
  const send = (payload, key = 'first', headers = scoped, address = '127.0.0.1') =>
    request(server, requests, {...headers, 'content-type':'application/json', 'idempotency-key':key}, address, payload)
  assert.ok(available > 0)
  assert.equal((await request(server, shelters, scoped)).data.length, 1)
  assert.deepEqual((await request(server, shelters, {...scoped, 'x-blanket-run-demo':'shelter-empty'})).data, [])
  assert.ok(before.every(row => row.shelter_id === shelter.shelter_id))
  assert.equal((await send(missingUrgency)).statusCode, 422)
  assert.equal((await send({...body, urgency:'urgent'})).statusCode, 422)
  assert.equal((await send({...body, requested_quantity:0})).statusCode, 422)
  assert.equal((await send({...body, requested_quantity:1.5})).statusCode, 422)
  assert.equal((await send(body, 'first', {
    ...scoped, 'x-blanket-run-demo':'donor',
  })).statusCode, 403)
  assert.equal((await send(body, '', scoped)).statusCode, 400)
  assert.equal((await send(body, 'first', admin)).statusCode, 403)
  assert.equal((await send(body, 'first', {...scoped, 'sec-fetch-site':'cross-site'})).statusCode, 403)
  assert.equal((await send(body, 'first', scoped, '192.0.2.10')).statusCode, 403)
  assert.equal((await send({...body, shelter_id:'another-shelter'})).statusCode, 403)
  assert.equal((await send({...body, extra:true})).statusCode, 422)
  assert.equal((await send({...body, reason:'  '})).statusCode, 422)
  assert.equal((await send({...body, reason:'z'.repeat(9000)})).statusCode, 422)
  const competing = await Promise.all([send(body), send(body, 'competing')])
  assert.deepEqual(competing.map(result => result.statusCode).sort(), [200, 409])
  const winner = competing.findIndex(result => result.statusCode === 200)
  const key = winner === 0 ? 'first' : 'competing'
  const record = competing[winner].data
  assert.equal(record.status, 'pending_allocation')
  assert.equal(record.committed_quantity, 0)
  assert.equal(record.requested_quantity, available)
  assert.equal(record.delivered_quantity, 0)
  assert.equal(record.remaining_quantity, available)
  assert.equal(record.priority.algorithm_version, 'unscored')
  assert.deepEqual((await send(body, key)).data, record)
  assert.equal((await send({...body, reason:'Changed'}, key)).statusCode, 409)
  assert.deepEqual((await request(server, requests, scoped)).data, [...before, record])
  assert.deepEqual((await request(server, requests, admin)).data, original)
})
