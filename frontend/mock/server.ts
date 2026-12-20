import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import type { Connect, Plugin } from 'vite'
import type { Error as ApiError } from '../src/blanket-run-contract/types.ts'
import { operations } from '../src/blanket-run-contract/operations.ts'
import { reads } from '../src/reads.ts'
import { readDemo } from './fixtures.ts'
import { DemoRequestError, shelterRequests } from './shelterRequests.ts'

const marker = 'blanket-run-local-demo'
const localAddresses = new Set(['::1', '127.0.0.1', '::ffff:127.0.0.1'])

function localDemo(root: string): Connect.NextHandleFunction {
  const requests = shelterRequests(root)
  return async (req, res, next) => {
    const write = operations.createRequest
    const detailPrefix = operations.getDelivery.path.replace('{id}', '')
    const detail = req.method === 'GET' && req.url?.startsWith(detailPrefix)
      ? req.url.slice(detailPrefix.length) : undefined
    const key = req.method === write.method && req.url === write.path
      ? 'createRequest' : detail && !/[/?]/.test(detail) ? 'getDelivery'
        : reads.find(k => req.method === operations[k].method && req.url === operations[k].path)
    if (!key) return next()
    res.setHeader('Cache-Control', 'no-store')
    res.setHeader('Content-Type', 'application/json')
    function fail(status: number, message: string) {
      const body: ApiError = {code:'demo_'+status, message, request_id:'demo-'+key}
      res.statusCode = status
      res.end(JSON.stringify(body))
    }

    // A synthetic role selector is
    // never accepted as a real identity. No remote, cross-site or direct reads.
    const scenario = req.headers['x-blanket-run-demo']
    const local = localAddresses.has(req.socket.remoteAddress ?? '') &&
      /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(req.headers.host ?? '')
    const sameOrigin = req.headers['sec-fetch-site'] === 'same-origin'
    const admin = sameOrigin && (scenario === 'admin' || scenario === 'admin-empty')
    const shelter = sameOrigin && (scenario === 'shelter' || scenario === 'shelter-empty')
    if (!local) return fail(403, 'The synthetic preview is restricted to the local app.')
    try {
      if (key === 'createRequest') {
        if (!shelter || scenario !== 'shelter') return fail(403, 'Use the scoped shelter demo to submit a request.')
        res.end(JSON.stringify(await requests.submit(req)))
      } else if (key === 'getDelivery') {
        if (!admin) return fail(403, 'Delivery detail is outside this demo account.')
        let id: string
        try { id = decodeURIComponent(detail!) } catch { return fail(422, 'Invalid delivery ID.') }
        const delivery = (await readDemo('listDeliveries', scenario === 'admin-empty', root))
          .find(row => row.delivery_id === id)
        if (!delivery) return fail(404, 'Delivery not found.')
        res.end(JSON.stringify(delivery))
      } else if (shelter && (key === 'listShelters' || key === 'listRequests')) {
        res.end(JSON.stringify(await requests.read(key, scenario === 'shelter-empty')))
      } else if (admin || key === 'health') {
        res.end(JSON.stringify(await readDemo(key, scenario === 'admin-empty', root)))
      } else {
        fail(403, 'This operation is outside the selected demo account.')
      }
    } catch (error) {
      if (error instanceof DemoRequestError) fail(error.status, error.message)
      else fail(503, 'Shared fixtures unavailable. Check the repository datasets directory and run test_demo.py.')
    }
  }
}

// Only the demo build carries this marker. A normal production preview
// cannot serve fixtures, even when an API request fails.
export function sharedFixtures(enabled: boolean): Plugin {
  return {
    name: 'blanket-run-local-fixtures',
    transformIndexHtml() {
      return enabled ? [{tag:'meta', attrs:{name:marker, content:'synthetic-admin'}}] : []
    },
    configureServer(server) {
      if (enabled) server.middlewares.use(localDemo(server.config.root))
    },
    async configurePreviewServer(server) {
      if (!enabled) return
      const {root, build} = server.config
      const html = await readFile(resolve(root, build.outDir, 'index.html'), 'utf8')
      if (html.includes('name="' + marker + '"')) server.middlewares.use(localDemo(root))
    },
  }
}
