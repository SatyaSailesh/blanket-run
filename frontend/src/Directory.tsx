import { useEffect, useMemo, useRef, useState } from 'react'
import { indexDirectory, matchDirectory, recordId, recordWindow, type DirectoryItem } from './collections'
import { Icon } from './Icon'
import { EntityArt } from './EntityArt'
import { Counter } from './Motion'
import { StatusPill, ValueTrack } from './WorkspaceVisuals'

const pageSize = 12

function facts(item: DirectoryItem) {
  if ('centre_id' in item) return {
    Physical: item.physical_stock, Available: item.available_blankets, Reserved: item.reserved_blankets
  }
  if ('shelter_id' in item) return {
    Residents: item.population.total, Existing: item.existing_blankets, Required: item.required_blankets,
    Committed: item.committed_blankets, Unallocated: item.unallocated_demand
  }
  return {
    Vehicle: item.vehicle_type, 'Blanket capacity': item.capacity_blankets,
    Verification: item.verification_status.replaceAll('_',' '),
    'Active delivery': item.active_delivery_id || 'None',
  }
}

function RecordCard({item, featured, donationHistory}: {item:DirectoryItem; featured: boolean; donationHistory:boolean}) {
  const id = recordId(item)
  const [expanded, setExpanded] = useState(false)
  const shelter = 'shelter_id' in item ? item : undefined
  const priority = shelter?.priority.algorithm_version === 'unscored' ? undefined : shelter?.priority
  return <article className="panel" data-priority={priority?.level}>
    {featured && <div className="profile-art" aria-hidden="true">
      <EntityArt id={id} kind={'shelter_id' in item ? 'shelter' : 'volunteer'}/>
    </div>}
    <div className="profile-record">
    <div className="record-title">
      <span className="record-icon" aria-hidden="true">
        <Icon name={'centre_id' in item ? 'centres' : 'shelter_id' in item ? 'shelters' : 'volunteers'}/>
      </span>
      <div className="min-w-0">
        <h2>{item.name}</h2>
        <p>{id}{'address' in item && ' · '+item.address}</p>
      </div>
      <StatusPill status={item.status}/>
    </div>
    <dl className="flex flex-wrap gap-x-6 gap-y-3 my-5">
      {Object.entries(facts(item)).map(([name,value]) => <div key={name}>
        <dt>{name}</dt><dd className="font-bold capitalize text-xl">{featured && typeof value === 'number' ?
          <Counter value={value}/> : value.toLocaleString('en-IN')}</dd>
      </div>)}
    </dl>
    {'centre_id' in item && <div className="record-gauges">
      <p><span>Available stock</span><span>{item.available_blankets} / {item.physical_stock}</span></p>
      <ValueTrack value={item.available_blankets} total={item.physical_stock}/>
      <p><span>Reserved stock</span><span>{item.reserved_blankets} / {item.physical_stock}</span></p>
      <ValueTrack value={item.reserved_blankets} total={item.physical_stock} tone="gold"/>
    </div>}
    {'volunteer_id' in item && <p className="volunteer-capacity">
      <Icon name={item.vehicle_type === 'none' ? 'volunteers' : 'truck'}/>
      <span>Transport capacity <strong>{item.capacity_blankets.toLocaleString('en-IN')} blankets</strong></span>
    </p>}
    {shelter && <div className="record-gauges">
      <p><span>Usable blankets vs requirement</span><span>{shelter.existing_blankets} / {shelter.required_blankets}</span></p>
      <ValueTrack value={shelter.existing_blankets} total={shelter.required_blankets}/>
      <p><span>Committed blankets vs requirement</span><span>{shelter.committed_blankets} / {shelter.required_blankets}</span></p>
      <ValueTrack value={shelter.committed_blankets} total={shelter.required_blankets} tone="gold"/>
      {priority ? <details>
        <summary>{priority.level} priority · {priority.score} / 100</summary>
        <ValueTrack value={priority.score} total={100} tone="blue"/>
        <p>{priority.explanation}</p>
      </details> : <p>Priority · Not yet assessed</p>}
    </div>}
    {shelter && <details className="profile-population">
      <summary>Population by age</summary>
      <dl>
        {([
          ['0–7', shelter.population.children_0_7], ['8–59', shelter.population.residents_8_59],
          ['60–69', shelter.population.elderly_60_69], ['70–79', shelter.population.elderly_70_79],
          ['80–89', shelter.population.elderly_80_89], ['90+', shelter.population.elderly_90_plus],
        ] as const).map(([age, value]) => <div key={age}><dt>{age}</dt><dd>{value.toLocaleString('en-IN')}
          <ValueTrack value={value} total={shelter.population.total} tone="blue"/></dd></div>)}
      </dl>
    </details>}
    <details onToggle={event => setExpanded(event.currentTarget.open)}>
      <summary>Contact details</summary>
      {expanded && <>
        <p>{'contact_name' in item && item.contact_name + ' · '}{item.contact_number}</p>
        <p>Coordinates · {item.location.latitude}, {item.location.longitude}</p>
      </>}
    </details>
    {donationHistory && 'centre_id' in item && <p className="mt-3">
      <a className="underline" href={'#donations?centre=' + encodeURIComponent(id)}>View donation history</a>
    </p>}
    </div>
  </article>
}

type Cursor = {page:number, selected?:string}

function Filmstrip({items, page, go}: {items:DirectoryItem[], page:number, go:(next:number)=>void}) {
  // Bound the thumbnail work, even for a very large authorized result set.
  const size = 5
  const start = Math.max(0,Math.min(items.length-size,page-Math.floor(size/2)))
  const strip = useRef<HTMLDivElement>(null)
  const moveFocus = useRef(false)
  useEffect(() => {
    if (moveFocus.current) strip.current?.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus()
    moveFocus.current = false
  }, [page])
  return <div className="filmstrip" role="group" aria-label="Nearby records" ref={strip}
    onKeyDown={event => {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
      event.stopPropagation()
      event.preventDefault()
      const next = page + (event.key === 'ArrowLeft' ? -1 : 1)
      if (next < 0 || next >= items.length) return
      moveFocus.current = true
      go(next)
    }}>
    {items.slice(start,start+size).map((item, offset) => {
      const id = recordId(item)
      const index = start + offset
      return <button key={id} aria-pressed={page===index} aria-label={item.name+' · '+id}
        title={item.name+' · '+id} onClick={() => go(index)}>
        <span className="filmstrip-art" aria-hidden="true"><EntityArt id={id} kind={'shelter_id' in item ? 'shelter' : 'volunteer'}/></span>
        <span>{item.name}</span>
      </button>
    })}
  </div>
}

function Results({items, carousel, toggle, donationHistory}: {
  items:DirectoryItem[]; carousel:boolean; toggle?:()=>void; donationHistory:boolean
}) {
  const [cursor, move] = useState<Cursor>({page:0})
  const size = carousel ? 1 : pageSize
  const {page,pages,visible,start} = recordWindow(items,size,cursor.page,cursor.selected)
  const selected = carousel ? recordId(visible[0]) : undefined
  // Keep the same record across reorderings, or the nearest remaining one after deletion.
  if (cursor.page !== page || cursor.selected !== selected) move({page,selected})

  function go(next:number) {
    if (!Number.isInteger(next) || next < 0 || next >= pages) return
    move({page:next, selected:carousel ? recordId(items[next]) : undefined})
  }

  const unit = carousel ? 'Record' : 'Page'
  return <section className="results" aria-label="Directory records"
    aria-roledescription={carousel ? 'carousel' : undefined}
    onKeyDown={event => {
      if (!carousel || event.target instanceof HTMLInputElement) return
      if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault()
        go(page + (event.key === 'ArrowLeft' ? -1 : 1))
      }
    }}>
    <div className="paging">
      <span role="status">{carousel ? 'Record '+(start+1) : (start+1)+'–'+(start+visible.length)} of {items.length}</span>
      {toggle && <button onClick={() => {
        move({page:carousel ? Math.floor(start/pageSize) : start})
        toggle()
      }}>{carousel ? 'Show list' : 'Show filmstrip'}</button>}
      {pages>1 && <div className="page-controls">
        <button disabled={page===0} onClick={() => go(page-1)} aria-label={'Previous '+unit.toLowerCase()}>←</button>
        <form key={page} onSubmit={event => {
          event.preventDefault()
          go(Number(new FormData(event.currentTarget).get('page'))-1)
        }}>
          <label>{unit} <input type="number" name="page" defaultValue={page+1} required min={1} max={pages}
            onBlur={event => {if (event.target.validity.valid) go(event.target.valueAsNumber-1); else event.target.value=String(page+1)}}/> of {pages}</label>
        </form>
        <button disabled={page===pages-1} onClick={() => go(page+1)} aria-label={'Next '+unit.toLowerCase()}>→</button>
      </div>}
    </div>
    {carousel && pages>1 && <Filmstrip items={items} page={page} go={go}/>}
    <div className={carousel ? 'records carousel' : 'records grid gap-4 lg:grid-cols-2'}>
      {visible.map(item => <RecordCard item={item} featured={carousel} donationHistory={donationHistory} key={recordId(item)}/>)}
    </div>
  </section>
}

export function Directory({items,kind,donationHistory = false}: {
  items:DirectoryItem[]; kind:'centres'|'shelters'|'volunteers'; donationHistory?:boolean
}) {
  const [query, search] = useState('')
  const [status, setStatus] = useState('')
  const [carousel, setCarousel] = useState(false)
  const index = useMemo(() => indexDirectory(items), [items])
  const filtered = useMemo(() => matchDirectory(index,query,status), [index,query,status])
  const statuses = [...index.counts.keys()]
  if (status && !index.counts.has(status)) statuses.push(status)
  if (!items.length) return <p role="status">No records available.</p>
  return <>
    {kind==='volunteers' && <div className="flex flex-wrap gap-x-6 gap-y-2">
      <span><b>{items.length}</b> registered</span>
      {(['available','assigned','unavailable'] as const).map(s =>
        <span key={s}><b>{index.counts.get(s) ?? 0}</b> {s}</span>)}
    </div>}
    <div className="filters">
      <input type="search" aria-label="Search directory" placeholder="Search by name, ID or status"
        value={query} onChange={e => search(e.target.value)}/>
      <select aria-label="Filter by status" value={status} onChange={e => setStatus(e.target.value)}>
        <option value="">All statuses ({items.length})</option>
        {statuses.map(s => <option key={s} value={s}>{s.replaceAll('_',' ')} ({index.counts.get(s) ?? 0})</option>)}
      </select>
      {(query || status) && <button onClick={() => {search(''); setStatus('')}}>Clear search</button>}
    </div>
    {filtered.length
      ? <Results key={JSON.stringify([query,status])} items={filtered} carousel={carousel} donationHistory={donationHistory}
          toggle={kind==='centres' ? undefined : () => setCarousel(!carousel)}/>
      : <p role="status">No matches.</p>}
  </>
}
