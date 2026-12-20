import assert from 'node:assert/strict'
import test from 'node:test'
import { createServer } from 'vite'
import { readDemo } from './mock/fixtures.ts'
import { availableActions, deliveryMutation } from './src/deliveryActions.ts'

test('demo priorities use shelter scores and respect empty mode', async () => {
  const rows = await readDemo('listPriorities')
  assert.ok(rows.length)
  assert.ok(rows.every((s,i) => !i || rows[i-1].priority.score >= s.priority.score))
  assert.deepEqual(await readDemo('listPriorities',true),[])
})

test('delivery controls honor v1 roles, transitions and emergency payloads', () => {
  assert.deepEqual(availableActions('volunteer','pending_acceptance'),
    ['claimDelivery','reportEmergency','cancelDelivery'])
  assert.deepEqual(availableActions('volunteer','in_transit'),['updateLocation','reportEmergency'])
  assert.deepEqual(availableActions('centre','en_route_pickup'),['confirmPickup'])
  assert.deepEqual(availableActions('shelter','in_transit'),['completeDelivery'])
  assert.deepEqual(availableActions('admin','handover_pending'),['confirmHandover'])
  assert.deepEqual(availableActions('admin','delivered'),[])
  assert.deepEqual(availableActions('donor','reserved'),[])
  const fields = new FormData()
  for (const [name,value] of Object.entries({latitude:'28.6',longitude:'77.2',reason:'road_blockage',
    note:'Road closed',backup:'V002',quantity:'10',code:'test-code'})) fields.set(name,value)
  const payload = key => deliveryMutation(key,'D001','test-key',fields)
  assert.deepEqual(payload('reportEmergency'), {id:'D001',idempotencyKey:'test-key',key:'reportEmergency',
    body:{reason:'road_blockage',position:{latitude:28.6,longitude:77.2},note:'Road closed'}})
  assert.deepEqual(payload('confirmHandover').body,{backup_volunteer_id:'V002',quantity:10,confirmation_code:'test-code'})
  assert.deepEqual(payload('completeDelivery').body,{received_quantity:10,confirmation_code:'test-code'})
  assert.equal(payload('claimDelivery').body,null)
  assert.equal(payload('startPickupJourney').body,null)
  assert.deepEqual(payload('confirmPickup').body,{quantity:10})
  assert.deepEqual(payload('updateLocation').body,{position:{latitude:28.6,longitude:77.2},tracking_mode:'simulated'})
  assert.deepEqual(payload('cancelDelivery').body,{reason:'road_blockage'})
  assert.deepEqual(availableActions('admin','handover_pending'), ['confirmHandover'])
  assert.deepEqual(availableActions('shelter','in_transit'), ['completeDelivery'])
  assert.deepEqual(availableActions('volunteer','expired'), [])
})

test('authenticated allocation and delivery requests follow the contract', async t => {
  const base = 'http://localhost:8000/api/v1'
  const server = await createServer({configFile:false,envDir:false,
    server:{middlewareMode:true,hmr:false,watch:null},optimizeDeps:{noDiscovery:true},
    define:{'import.meta.env.VITE_API_BASE_URL':JSON.stringify(base),'import.meta.env.VITE_USE_MOCKS':'"false"'}})
  t.after(() => server.close())
  const api = await server.ssrLoadModule('/src/api.ts')
  const client = api.createClient(async () => 'test')
  let changes = 0
  t.after(api.onDataChange(() => changes++))
  const calls = []
  const replies = [[],{plan_id:'p'},409,{deliveries:[],unallocated_quantity:4},[],{delivery_id:'d/1'}]
  t.mock.method(globalThis,'fetch',async (url,{method,headers,body}) => {
    assert.equal(headers.get('Authorization'),'Bearer test')
    calls.push([method,url.slice(base.length),headers.get('Idempotency-Key'),body && JSON.parse(body)])
    const result = replies.shift()
    return result === 409 ? Response.json({message:'Conflict'},{status:409}) : Response.json(result)
  })
  const signal = new AbortController().signal
  await client.get('listPriorities',signal)
  const plan = await client.post({key:'planAllocation',body:{request_id:'r'},idempotencyKey:'preview'})
  assert.equal(changes,0)
  const approval = {key:'approveAllocation',body:{plan_id:plan.plan_id},idempotencyKey:'approve'}
  await assert.rejects(client.post(approval),{status:409})
  assert.equal(changes,0)
  assert.equal((await client.post(approval)).unallocated_quantity,4)
  assert.equal(changes,1)
  await client.get('listDeliveries',signal)
  await client.delivery('d/1',signal)
  assert.deepEqual(calls,[
    ['GET','/priorities',null,undefined],
    ['POST','/allocations','preview',{request_id:'r'}],
    ['POST','/allocations/approve','approve',{plan_id:'p'}],
    ['POST','/allocations/approve','approve',{plan_id:'p'}],
    ['GET','/deliveries',null,undefined],
    ['GET','/deliveries/d%2F1',null,undefined],
  ])
})

test('a 401 renews once and preserves mutation identity, while a 403 does not renew', async t => {
  const base = 'http://localhost:8000/api/v1'
  const server = await createServer({configFile:false,envDir:false,
    server:{middlewareMode:true,hmr:false,watch:null},optimizeDeps:{noDiscovery:true},
    define:{'import.meta.env.VITE_API_BASE_URL':JSON.stringify(base),'import.meta.env.VITE_USE_MOCKS':'"false"'}})
  t.after(() => server.close())
  const api = await server.ssrLoadModule('/src/api.ts')
  const rejected = []
  const client = api.createClient(async () => 'original', 'admin', async token => {
    rejected.push(token)
    return 'renewed'
  })
  const statuses = [401, 401, 403]
  const calls = []
  t.mock.method(globalThis,'fetch',async (url,{headers,body}) => {
    calls.push([url,headers.get('Authorization'),headers.get('Idempotency-Key'),body])
    return Response.json({message:'Denied'},{status:statuses.shift()})
  })
  const body = {centre_id:'C001', donor_name:'Demo', quantity:2}
  await assert.rejects(client.post({key:'createDonation',body,idempotencyKey:'same-intent'}),{status:401})
  await assert.rejects(client.get('dashboard',new AbortController().signal),{status:403})
  assert.deepEqual(rejected,['original'])
  assert.deepEqual(calls,[
    [base+'/donations','Bearer original','same-intent',JSON.stringify(body)],
    [base+'/donations','Bearer renewed','same-intent',JSON.stringify(body)],
    [base+'/dashboard','Bearer original',null,undefined],
  ])
})

test('read-only integration rejects every POST before requesting a token or contacting the API', async t => {
  const server = await createServer({configFile:false,envDir:false,
    server:{middlewareMode:true,hmr:false,watch:null},optimizeDeps:{noDiscovery:true},
    define:{'import.meta.env.VITE_USE_MOCKS':'"false"','import.meta.env.VITE_READ_ONLY':'"true"'}})
  t.after(() => server.close())
  const api = await server.ssrLoadModule('/src/api.ts')
  const {operations} = await server.ssrLoadModule('/src/blanket-run-contract/operations.ts')
  const client = api.createClient(async () => assert.fail('Access token requested for a blocked write'))
  t.mock.method(globalThis, 'fetch', () => assert.fail('Network called for a blocked write'))
  const writes = Object.entries(operations).filter(([, operation]) => operation.method === 'POST')
  assert.equal(writes.length, 18)
  for (const [key] of writes) {
    await assert.rejects(client.post({key, id:'synthetic', body:null, idempotencyKey:'read-only-test'}),
      /Writes are disabled/)
  }
})
