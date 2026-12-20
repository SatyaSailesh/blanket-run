import type { Error as ApiError } from './blanket-run-contract/types'
import type { Read } from './api'

// Optional local QA scenarios. Fail once per operation so Retry exercises recovery.
const attempted = new Set<Read>()
type Scenario = {empty?: boolean, failure?: {status:number, error:ApiError}}
export async function demoScenario(key: Read, signal: AbortSignal): Promise<Scenario> {
  if (key==='health') return {}
  const name = new URLSearchParams(location.search).get('scenario')
  if (name==='empty') return {empty:true}
  if (name==='slow') {
    await new Promise<void>(resolve => {
      const timer = setTimeout(resolve,1500)
      signal.addEventListener('abort', () => { clearTimeout(timer); resolve() }, {once:true})
    })
  }
  if ((name==='conflict' || name==='error') && !attempted.has(key)) {
    attempted.add(key)
    const status = name==='conflict' ? 409 : 503
    return {failure:{status, error:{
      code:'demo_'+name, message:'Simulated failure. Retry to recover.', request_id:'demo-'+key
    }}}
  }
  return {}
}
