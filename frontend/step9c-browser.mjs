// Local browser smoke. No Cognito login, network recording, or live writes.
import {spawn} from 'node:child_process'
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises'
import {resolve} from 'node:path'
import {setTimeout as sleep} from 'node:timers/promises'

const origin='http://localhost:5173'
const evidence=resolve('.step9c-evidence.local')
const profiles=resolve('node_modules/.cache/blanket-run-chrome')
await mkdir(evidence,{recursive:true})
await mkdir(profiles,{recursive:true})
const profile=await mkdtemp(resolve(profiles,'public-'))
const chrome=spawn(process.env.STEP9A_CHROME??'C:/Program Files/Google/Chrome/Application/chrome.exe',[
  '--headless','--disable-gpu','--no-first-run','--disable-extensions','--disable-background-networking',
  '--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank',
],{stdio:'ignore'})
const results=[]
let socket
const assert=(condition,label)=>{if(!condition)throw Error(label)}
async function wait(fn,label,timeout=12000){
  const deadline=Date.now()+timeout
  while(Date.now()<deadline){
    const result=await fn()
    if(result) return result
    await sleep(100)
  }
  throw Error(label)
}
try{
  const port=await wait(async()=>Number((await readFile(resolve(profile,'DevToolsActivePort'),'utf8').catch(()=>'' )).split('\n')[0]),'Chrome failed to start')
  const page=(await fetch('http://127.0.0.1:'+port+'/json/list').then(r=>r.json())).find(t=>t.type==='page')
  socket=new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((ok,fail)=>{socket.addEventListener('open',ok,{once:true});socket.addEventListener('error',fail,{once:true})})
  let id=0
  let acceptReset=false
  let resetPrompts=0
  let pausedFixture
  let hostedAuthorization
  socket.addEventListener('message',event=>{
    const message=JSON.parse(event.data)
    if(message.method==='Fetch.requestPaused'){
      const {requestId,request}=message.params
      const url=new URL(request.url)
      if(url.pathname==='/oauth2/authorize'){
        const params=url.searchParams
        hostedAuthorization=request.method==='GET' && url.protocol==='https:' &&
          params.get('response_type')==='code' && params.get('code_challenge_method')==='S256' &&
          Boolean(params.get('code_challenge') && params.get('state') && params.get('nonce')) &&
          params.get('redirect_uri')===origin+'/auth/callback' &&
          params.get('scope')?.split(' ').includes('blanket-run/access')
        void send('Fetch.failRequest',{requestId,errorReason:'Aborted'}).catch(()=>{})
      } else pausedFixture=requestId
      return
    }
    if(message.method!=='Page.javascriptDialogOpening')return
    if(message.params.type==='confirm')resetPrompts++
    void send('Page.handleJavaScriptDialog',{accept:acceptReset}).catch(()=>{})
  })
  function send(method,params={}){
    return new Promise((ok,fail)=>{
      const n=++id
      const listener=event=>{
        const m=JSON.parse(event.data)
        if(m.id!==n)return
        socket.removeEventListener('message',listener)
        if(m.error)fail(Error(method+' failed'))
        else ok(m.result)
      }
      socket.addEventListener('message',listener)
      socket.send(JSON.stringify({id:n,method,params}))
      setTimeout(()=>{socket.removeEventListener('message',listener);fail(Error(method+' timed out'))},12000).unref()
    })
  }
  async function evaluate(expression){
    const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true}).catch(()=>null)
    return r?.exceptionDetails ? undefined : r?.result?.value
  }
  const inDocument=async()=>{
    await evaluate(`if(!window.__demoAudit){
      const original=window.fetch.bind(window)
      const counts={external:0,api:0,errors:0}
      window.fetch=(input,options)=>{
        const url=new URL(typeof input==='string'||input instanceof URL ? input : input.url,location.href)
        if(url.origin!==location.origin||url.pathname.startsWith('/api/v1')){
          if(url.origin!==location.origin)counts.external++;else counts.api++
          throw Error('Unexpected API or external call during public demo')
        }
        return original(input,options)
      }
      window.addEventListener('unhandledrejection',()=>counts.errors++)
      window.addEventListener('error',()=>counts.errors++)
      const report=console.error.bind(console)
      console.error=(...args)=>{counts.errors++;report(...args)}
      window.__demoAudit=counts
    }`)
  }
  const screenshot=async(name)=>{
    await sleep(700)
    const result=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false})
    await writeFile(resolve(evidence,name+'.png'),Buffer.from(result.data,'base64'))
  }
  const desktop=()=>send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false})
  const waitText=(text)=>wait(()=>evaluate(`document.body.innerText.includes(${JSON.stringify(text)})`),'Missing visible text: '+text)
  const click=async(text,root='document')=>wait(()=>evaluate(`(()=>{
    const node=Array.from((${root}).querySelectorAll('button,a')).find(n=>!n.disabled&&n.getClientRects().length&&n.textContent.trim().includes(${JSON.stringify(text)}))
    if(!node)return false
    node.click();return true
  })()`),'Unavailable action: '+text)
  const set=async(selector,value)=>wait(()=>evaluate(`(()=>{
    const node=document.querySelector(${JSON.stringify(selector)})
    if(!node)return false
    if(node instanceof HTMLSelectElement&&!Array.from(node.options).some(o=>o.value===${JSON.stringify(value)}))return false
    const proto=node instanceof HTMLSelectElement ? HTMLSelectElement.prototype : node instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
    Object.getOwnPropertyDescriptor(proto,'value').set.call(node,${JSON.stringify(value)})
    node.dispatchEvent(new Event('input',{bubbles:true}));node.dispatchEvent(new Event('change',{bubbles:true}));return true
  })()`),'Input unavailable: '+selector)
  async function role(value){
    await set('.demo-console-inputs select',value)
    await wait(()=>evaluate(`location.hash==='#dashboard' &&
      document.querySelector('.demo-console-inputs select')?.value===${JSON.stringify(value)} &&
      document.querySelector('[data-workspace-page]')?.dataset.workspacePage==='dashboard'`),
    'Demo role dashboard did not settle: '+value)
  }
  const nav=async(path)=>{
    const changed=await evaluate(`document.querySelector('nav a[href="#${path}"]')?.click(),true`)
    assert(changed,'Navigation failed: '+path)
    await wait(()=>evaluate(`document.querySelector('[data-workspace-page]')?.dataset.workspacePage===${JSON.stringify(path)}`),'Route failed: '+path)
  }
  await desktop()
  await send('Page.enable')
  await send('Page.navigate',{url:origin+'/'})
  await waitText('Explore Demo')
  if(process.env.STEP9C_FOCUSED!=='1')await screenshot('landing')
  // Hold only the local module so loading is observable without slowing navigation.
  await send('Fetch.enable',{patterns:[{urlPattern:origin+'/src/publicDemo.ts*',requestStage:'Request'}]})
  await click('Explore Demo')
  await wait(()=>evaluate("new URLSearchParams(location.search).get('mode')==='demo'&&!!document.querySelector('.demo-console')"),'Public entry failed')
  await inDocument()
  await waitText('Loading synthetic demo fixtures')
  await wait(()=>pausedFixture,'The demo fixture module was not intercepted')
  await send('Fetch.continueRequest',{requestId:pausedFixture})
  await send('Fetch.disable')
  await waitText('5,000')
  assert(await evaluate("!document.querySelector('input[type=password]') && !document.body.innerText.includes('Continue to hosted sign-in')"),'Authentication gate in public demo')
  // Keyboard access to the native role selector.
  await evaluate("document.querySelector('.demo-console-inputs select').focus()")
  await send('Input.dispatchKeyEvent',{type:'keyDown',key:'ArrowDown',code:'ArrowDown',windowsVirtualKeyCode:40})
  await send('Input.dispatchKeyEvent',{type:'keyUp',key:'ArrowDown',code:'ArrowDown',windowsVirtualKeyCode:40})
  await wait(()=>evaluate("document.querySelector('.demo-console-inputs select').value==='donor'"),'Keyboard role selection failed')
  if(process.env.STEP9C_FOCUSED==='1'){
    assert(await evaluate("!!document.querySelector('nav a[href=\"#volunteers\"]')"),'Donor cannot reach the volunteer application')
    await nav('volunteers')
    await evaluate("[...document.querySelectorAll('summary')].find(n=>n.textContent==='Apply to volunteer').parentElement.open=true")
    for(const [name,value] of Object.entries({
      name:'Synthetic Delhi Volunteer',contact_number:'DEMO-90100',email:'delhi-volunteer@example.test',
      address:'Synthetic Delhi address',latitude:'28.6512',longitude:'77.2151',vehicle_type:'car',
      capacity_blankets:'25',available:'true',verification_document_id:'INVALID',license_document_id:'DEMO-DRIVE-90100',
    })) await set('[name='+name+']',value)
    await click('Submit application')
    await waitText('Use fictional DEMO- document references')
    await set('[name=verification_document_id]','DEMO-VERIFY-90100')
    await set('[name=latitude]','95')
    await click('Submit application')
    await wait(()=>evaluate("document.querySelector('.management-form [role=alert]')?.textContent.includes('Latitude:')"),'Invalid latitude was not explained')
    await set('[name=latitude]','28.6512')
    await click('Submit application')
    const application=await wait(()=>evaluate("document.querySelector('.confirmation-slip strong')?.textContent"),'Application receipt missing')
    assert(/^APP-D\d+$/.test(application),'Application ID missing or invalid')
    await role('admin')
    await nav('volunteers')
    await evaluate("[...document.querySelectorAll('summary')].find(n=>n.textContent==='Volunteer application queue').parentElement.open=true")
    await set('[name=application_id]',application)
    await set('[name=decision]','approve')
    await set('[name=reason]','Synthetic submission approved during integration smoke')
    await click('Save review')
    await wait(()=>evaluate("[...document.querySelectorAll('.confirmation-slip')].some(node=>node.textContent.includes('"+application+"')&&/approved/i.test(node.textContent))"),'Approval did not return the submitted application ID')
    await nav('map')
    await waitText('171 positioned records')
    const baseline=await evaluate("document.querySelectorAll('.operations-coordinate-map .map-marker').length")
    assert(baseline>10 && baseline<171,'Regional markers did not separate into nearby groups')
    await evaluate("document.querySelector('.map-cluster').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
    await wait(()=>evaluate("!!document.querySelector('[aria-label=\"Nearby map records\"] button')"),'Cluster record picker did not open')
    await evaluate("document.querySelector('[aria-label=\"Nearby map records\"] button').click()")
    await wait(()=>evaluate("document.querySelector('.map-inspector .map-facts dd')?.textContent.includes(',')"),'Selected map record did not show coordinates')
    await click('Fit map')
    await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true})
    await wait(()=>evaluate("innerWidth===390&&document.documentElement.scrollWidth<=document.documentElement.clientWidth"),'Mobile map overflow')
    const audit=await evaluate('window.__demoAudit')
    assert(audit&&audit.external===0&&audit.api===0&&audit.errors===0,'Public demo emitted unexpected requests or browser errors')
    results.push({volunteerApplication:true,applicationId:application,adminApproval:true,validation:true,positioned:171,mapSymbols:baseline,mobile:true,...audit})
    console.log(JSON.stringify(results))
  }else{
  await nav('donations')
  await waitText('No matching donations.')
  await screenshot('donor-empty')
  await set('select[name=centre]','C001');await set('input[name=donor]','Fictional demo donor')
  await set('input[name=quantity]','20')
  await click('Register donation')
  await waitText('Awaiting physical receipt verification')
  await screenshot('donor')
  await role('centre')
  await nav('donations')
  await click('Verify receipt')
  await set('input[name=accepted]','20')
  await click('Confirm receipt')
  await waitText('20 accepted in this verification')
  await screenshot('centre')
  await role('shelter')
  const shelter=await evaluate("document.querySelectorAll('.demo-console-inputs select')[1].value")
  await nav('requests')
  await set('input[name=quantity]','10');await set('textarea[name=reason]','Fictional winter drill')
  await click('Submit request')
  await waitText('Request received')
  const request=await evaluate("document.querySelector('.confirmation-slip strong')?.textContent")
  assert(/^REQ-D\d+$/.test(request),'New request reference not visible')
  await screenshot('shelter')
  await role('admin')
  await nav('allocations')
  await click(shelter,"document.querySelector('.priority-list') || document")
  await wait(()=>evaluate(`!![...document.querySelectorAll('b')].find(n=>n.textContent===${JSON.stringify(request)})`),'Request not visible in allocation')
  await click('Preview allocation',`[...document.querySelectorAll('b')].find(n=>n.textContent===${JSON.stringify(request)}).parentElement.parentElement`)
  await waitText('proposed trips')
  await click('Approve and reserve')
  await waitText('tasks created')
  const delivery=await evaluate("[...document.querySelectorAll('b')].find(n=>/^DEL-D\\d+$/.test(n.textContent))?.textContent")
  assert(/^DEL-D\d+$/.test(delivery),'No new delivery reference')
  await screenshot('admin')
  async function detail(who){
    await role(who)
    await nav('deliveries')
    await evaluate(`location.hash='deliveries?delivery='+${JSON.stringify(delivery)}`)
    await wait(()=>evaluate("Boolean(document.querySelector('.delivery-record select'))"),'Missing delivery action for '+who)
  }
  const action=async(key,button)=>{
    await set('.delivery-record select',key)
    await click(button)
  }
  await detail('volunteer')
  await action('claimDelivery','Accept assignment')
  await action('startPickupJourney','Start pickup journey')
  await waitText('en route pickup')
  await screenshot('volunteer')
  await detail('centre')
  await action('confirmPickup','Confirm pickup')
  await waitText('in transit')
  await detail('shelter')
  await set('.delivery-record select','completeDelivery')
  await set('input[name=code]','incorrect-practice-code')
  await click('Confirm receipt')
  await waitText('Receipt needs an in-transit delivery, the exact quantity and the practice code.')
  await set('input[name=code]','900009')
  await click('Confirm receipt')
  await waitText('Received 10')
  await role('admin')
  await nav('dashboard')
  await waitText('5,010')
  const numbers=await wait(()=>evaluate(`(()=>{
    const hero=document.querySelector('.workspace-hero-stat [aria-hidden=true]')
    const rows=Array.from(document.querySelectorAll('main p,main span')).map(n=>n.textContent)
    return hero?.textContent==='5,010' && rows.some(text=>text==='1,010')
  })()`),'Final dashboard inventory was not reflected')
  results.push({workflow:'donation through confirmed receipt',available:5010,delivered:1010,
    invalidReceiptRejected:true,pass:Boolean(numbers)})
  await nav('map');await waitText('Operations Map')
  await nav('analytics');await waitText('Analytics')
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true})
  await nav('dashboard')
  await wait(()=>evaluate('innerWidth===390&&document.documentElement.scrollWidth<=document.documentElement.clientWidth'),'Mobile viewport overflow')
  await screenshot('admin-mobile')
  async function reset(accept) {
    acceptReset=accept
    const before=resetPrompts
    await evaluate("setTimeout(()=>[...document.querySelectorAll('button')].find(n=>n.textContent.trim()==='Reset Demo').click(),0),true")
    await wait(()=>resetPrompts>before,'Explicit reset confirmation did not open')
    await sleep(400)
  }
  await reset(false)
  await waitText('5,010')
  await reset(true)
  await waitText('Demo reset to its original fixtures.')
  await wait(()=>evaluate("document.querySelector('.workspace-hero-stat [aria-hidden=true]')?.textContent==='5,000'"),'Reset did not restore baseline')
  const status=await evaluate('window.__demoAudit')
  assert(status&&status.external===0&&status.api===0&&status.errors===0,'Public demo emitted unexpected network or browser errors')
  results.push({publicEntry:true,loadingState:true,keyboardRole:true,mobileWidth:390,adminMap:true,analytics:true,resetCancelledAndConfirmed:true,...status})
  await send('Page.navigate',{url:origin+'/?mode=secure#dashboard'})
  await waitText('Continue to Cognito')
  assert(await evaluate("!document.querySelector('.demo-console')"),'Demo role controls leaked into Secure Operations')
  await send('Fetch.enable',{patterns:[{urlPattern:'https://*/oauth2/authorize*'}]})
  await click('Continue to Cognito')
  await wait(()=>hostedAuthorization!==undefined,'Hosted sign-in did not start')
  assert(hostedAuthorization,'Hosted sign-in did not use the configured PKCE flow')
  results.push({secureSignedOutGate:true,hostedPkceS256:true})
  console.log(JSON.stringify(results))
  }
}catch(err){
  results.push({failed:err.message})
  console.error(err.message)
  process.exitCode=1
}finally{
  await writeFile(resolve(evidence,'browser-report.json'),JSON.stringify(results,null,2)+'\n')
  socket?.close();chrome.kill()
}
