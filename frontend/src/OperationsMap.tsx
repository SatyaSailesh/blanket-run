import { useMemo, useState } from 'react'
import { publicDemo } from './demoSession'
import { get, mock } from './api'
import type { Coordinate, Delivery, MapData } from './blanket-run-contract/types'
import { mapMarkers } from './collections'
import { groupMapMarkers, projectMap, regionalPoints, routeSegments, validCoordinate } from './operationsData'
import { useMapMarkers, useResource } from './useResource'
import './OperationsViews.css'
import { WorkspaceSkeleton } from './WorkspaceVisuals'

const layers = {shelter:'Shelters', centre:'Collection centres', volunteer:'Volunteers', delivery:'Active deliveries'} as const
const initialLayers = {shelter:true, centre:true, volunteer:true, delivery:true}
const routeNames = {amazon_location:'Amazon Location', cached:'Cached', simulated:'Simulated'}
type Marker = ReturnType<typeof mapMarkers>[number]
type PositionMarker = Marker & {location:Coordinate}

function MarkerShape({kind}: {kind: Marker['kind'] | 'emergency' | 'completed'}) {
  switch (kind) {
    case 'shelter': return <path d="M-11 0 0-11 11 0V10H-11Z"/>
    case 'centre': return <rect x="-10" y="-9" width="20" height="18" rx="2"/>
    case 'volunteer': return <circle r="8"/>
    case 'delivery': return <path d="M0-11 11 0 0 11-11 0Z"/>
    case 'emergency': return <><path d="M0-12 12 10H-12Z"/><path className="map-symbol-detail" d="M0-5v7m0 2v2"/></>
    case 'completed': return <><path d="M0-11 11 0 0 11-11 0Z"/><path className="map-symbol-detail" d="m-5 0 3 3 6-7"/></>
  }
}

function markerKind(marker: Marker) {
  if (marker.kind === 'delivery' && marker.status === 'handover_pending') return 'emergency'
  if (marker.kind === 'delivery' && marker.status === 'delivered') return 'completed'
  return marker.kind
}

function locationLabel(location: unknown) {
  return validCoordinate(location) ? `${location.latitude}, ${location.longitude}` : 'Unavailable'
}

function Facts({items}: {items: [string, string | number][]}) {
  return <dl className="map-facts">{items.map(([label,value]) =>
    <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
}

function MarkerDetails({marker, data, deliveries}: {marker: Marker; data:MapData; deliveries:Delivery[]}) {
  const shelter = marker.kind === 'shelter' ? data.shelters.find(row => row.shelter_id === marker.id) : undefined
  const centre = marker.kind === 'centre' ? data.centres.find(row => row.centre_id === marker.id) : undefined
  const volunteer = marker.kind === 'volunteer' ? data.volunteers.find(row => row.volunteer_id === marker.id) : undefined
  const delivery = marker.kind === 'delivery' ? deliveries.find(row => row.delivery_id === marker.id) : undefined
  return <>
    <h2>{'name' in marker && marker.name ? marker.name : marker.id}</h2>
    <p className="map-record-meta">{marker.id} · {marker.status.replaceAll('_',' ')}</p>
    <Facts items={[[delivery ? 'Reported position' : volunteer ? 'Reported location' : 'Coordinates', locationLabel(marker.location)]]}/>
    {shelter && <>
      <Facts items={[
        ['Population',shelter.population.total], ['Blankets required',shelter.required_blankets],
        ['Existing blankets',shelter.existing_blankets], ['Committed blankets',shelter.committed_blankets],
        ['Remaining demand',shelter.unallocated_demand],
        ['Priority',shelter.priority.algorithm_version === 'unscored' ? 'Not yet assessed' : `${shelter.priority.level} · ${shelter.priority.score} / 100`],
      ]}/>
      {shelter.priority.algorithm_version !== 'unscored' && <p>{shelter.priority.explanation}</p>}
    </>}
    {centre && <Facts items={[
      ['Physical stock',centre.physical_stock],['Available stock',centre.available_blankets],['Reserved stock',centre.reserved_blankets],
    ]}/>}
    {volunteer && <Facts items={[
      ['Vehicle',volunteer.vehicle_type],['Capacity (blankets)',volunteer.capacity_blankets],
      ['Verification',volunteer.verification_status.replaceAll('_',' ')],
    ]}/>}
    {delivery && <>
      <Facts items={[
        ['Request',delivery.request_id],['Collection centre',delivery.centre_id],['Destination shelter',delivery.shelter_id],
        ['Assigned volunteer',delivery.volunteer_id],['Blankets',delivery.quantity],['Received blankets',delivery.received_quantity],
        ['Tracking',delivery.tracking_mode === 'gps' ? 'GPS-reported position' : 'Simulated tracking'],
        ['Record updated',new Date(delivery.updated_at).toLocaleString()],
      ]}/>
      {routeSegments(delivery.route?.geometry).length > 0 ? <p>
        {delivery.status === 'delivered' ? 'Recorded route' : 'Planned route'} · {routeNames[delivery.route.source]}
        {' · '}{delivery.route.distance_km} km · {delivery.route.duration_minutes} min route estimate
      </p> : <p>Route geometry unavailable.</p>}
      <a className="action" href={'#deliveries?delivery=' + encodeURIComponent(delivery.delivery_id)}>Open delivery details</a>
    </>}
  </>
}

export default function OperationsMap() {
  const [interval, setInterval] = useState(15000)
  const map = useMapMarkers(interval)
  const [completed, showCompleted] = useState(false)
  const history = useResource('listDeliveries', get, completed, interval)
  const [enabledLayers, setLayers] = useState(initialLayers)
  const [priority, setPriority] = useState('')
  const [emergencies, setEmergencies] = useState(false)
  const [selectedKey, select] = useState('')
  const [nearbyKeys, setNearby] = useState<string[]>([])
  const [includeOutliers, showAll] = useState(false)
  const [camera, setCamera] = useState({zoom:1,x:0,y:0})
  const geometry = useMemo(() => {
    if (!map.data) return undefined
    const data = map.data
    const activeIds = new Set(data.deliveries.map(row => row.delivery_id))
    const completedRows = completed && !emergencies ?
      history.data?.filter(row => row.status === 'delivered' && !activeIds.has(row.delivery_id)) ?? [] : []
    const deliveries = [...data.deliveries, ...completedRows]
    const all = [...(map.markers ?? []), ...mapMarkers({centres:[],shelters:[],volunteers:[],deliveries:completedRows})]
    const priorities = new Map(data.shelters.map(s => [s.shelter_id, s.priority.algorithm_version === 'unscored' ? 'unscored' : s.priority.level]))
    const filtered = all.filter(marker => {
      if (marker.kind === 'delivery') return marker.status === 'delivered' ? completed :
        enabledLayers.delivery && (!emergencies || marker.status === 'handover_pending')
      return enabledLayers[marker.kind] && (marker.kind !== 'shelter' || !priority || priorities.get(marker.id) === priority)
    })
    const selected = filtered.find(marker => marker.key === selectedKey)
    const trip = selected?.kind === 'delivery' ? deliveries.find(row => row.delivery_id === selected.id) : undefined
    const endpoints = trip ? all.filter(marker =>
      (marker.kind === 'shelter' && marker.id === trip.shelter_id) || (marker.kind === 'centre' && marker.id === trip.centre_id)) : []
    const visibleKeys = new Set(filtered.filter(marker => marker.kind === 'delivery').map(marker => marker.id))
    const routes = deliveries.filter(row => visibleKeys.has(row.delivery_id))
      .map(row => ({row, segments:routeSegments(row.route?.geometry)}))
    const positioned = filtered.filter((marker): marker is PositionMarker => validCoordinate(marker.location))
    const markerPoints = positioned.map(marker => marker.location)
    const region = regionalPoints(markerPoints)
    const fitPoints = markerPoints.length
      ? includeOutliers ? markerPoints : region
      : routes.flatMap(route => route.segments.flat())
    return {filtered, positioned, routes, endpoints, selected, deliveries, priorities, fitPoints,
      outliers: markerPoints.length - region.length, project:projectMap(fitPoints)}
  }, [map.data, map.markers, completed, history.data, emergencies, enabledLayers, priority, selectedKey, includeOutliers])
  const refresh = () => {
    map.refresh()
    if (completed) history.refresh()
  }
  const pan = (x: number, y: number) => setCamera(current => ({...current,x:current.x+x/current.zoom,y:current.y+y/current.zoom}))
  const zoom = (factor: number) => setCamera(current => ({...current,zoom:Math.max(1,Math.min(8,current.zoom*factor))}))
  const fit = (all = false) => {
    showAll(all)
    setNearby([])
    setCamera({zoom:1,x:0,y:0})
  }
  const choose = (key: string) => {
    select(key)
    setNearby([])
    const marker = geometry?.positioned.find(item => item.key === key)
    if (marker && geometry) {
      const [x,y] = geometry.project(marker.location)
      setCamera(current => ({zoom: Math.max(2, current.zoom), x:x-400, y:y-250}))
    }
  }
  const groups = useMemo(() => {
    if (!geometry) return []
    const separate = (marker: PositionMarker) => marker.kind === 'delivery' || marker.key === selectedKey
    const groups = groupMapMarkers(geometry.positioned.filter(marker => !separate(marker)), geometry.project, camera.zoom)
    for (const marker of geometry.positioned.filter(separate)) {
      const [x,y] = geometry.project(marker.location)
      groups.push({x,y,members:[marker]})
    }
    return groups
  }, [geometry,camera.zoom,selectedKey])
  const nearby = geometry?.positioned.filter(marker => nearbyKeys.includes(marker.key)) ?? []
  const openGroup = (members: PositionMarker[], x: number, y: number) => {
    select('')
    setNearby(members.map(marker => marker.key))
    setCamera(current => ({zoom:Math.min(8, current.zoom*1.5),x:x-400,y:y-250}))
  }
  const label = (marker: Marker) => {
    const kind = marker.kind === 'delivery' ? 'Delivery' : layers[marker.kind]
    const level = marker.kind === 'shelter' ? geometry?.priorities.get(marker.id) : undefined
    const tracking = 'tracking_mode' in marker ? marker.tracking_mode === 'gps' ? 'GPS-reported' : 'simulated' : undefined
    return [kind, 'name' in marker && marker.name ? marker.name : marker.id, marker.status.replaceAll('_',' '),
      level === 'unscored' ? 'not yet assessed' : level && level + ' priority', tracking].filter(Boolean).join(' · ')
  }
  return <main className="wrap directory grid gap-4">
    <div className="toolbar banner">
      <div><h1>Operations Map</h1><p>{publicDemo ? 'Public Demo - Synthetic positions and routes' : mock ? 'Read-only dataset demonstration' : 'Connected API · Reported positions and stored routes'}</p></div>
      <button type="button" disabled={map.refreshing || (completed && history.refreshing)} onClick={refresh}>Refresh map</button>
    </div>
    <div className="map-refresh">
      {map.updatedAt && <p>Last successful map refresh <time dateTime={new Date(map.updatedAt).toISOString()}>{new Date(map.updatedAt).toLocaleTimeString()}</time></p>}
      {!mock && <label>Auto-refresh <select value={interval} onChange={event => setInterval(Number(event.target.value))}>
        <option value={15000}>15 seconds</option><option value={10000}>10 seconds</option>
        <option value={5000}>5 seconds</option><option value={0}>Paused</option>
      </select></label>}
    </div>
    {map.refreshing && <p role="status">{map.data ? 'Refreshing map…' : 'Loading map…'}</p>}
    {map.refreshing && !map.data && <WorkspaceSkeleton/>}
    {map.error && <p className="panel" role="alert">{map.data && 'Showing stale map data. '}{map.error}</p>}
    {completed && history.refreshing && <p role="status">Loading delivery history…</p>}
    {completed && history.error && <p role="alert">{history.data && 'Showing stale delivery history. '}{history.error}</p>}
    {map.data && geometry && <>
      <section className="panel map-filters" aria-label="Map filters">
        <fieldset>
          <legend>Map layers</legend>
          {Object.entries(layers).map(([kind,label]) => {
            const key = kind as keyof typeof layers
            return <label key={kind}><input type="checkbox" checked={enabledLayers[key]} onChange={event => {
              setLayers({...enabledLayers,[key]:event.target.checked}); fit()
            }}/>{label}</label>
          })}
          <label><input type="checkbox" checked={completed} onChange={event => {showCompleted(event.target.checked); fit()}}/>Completed deliveries</label>
          <label><input type="checkbox" checked={emergencies} onChange={event => {setEmergencies(event.target.checked); fit()}}/>Handover pending only</label>
        </fieldset>
        <label>Shelter priority <select value={priority} onChange={event => {setPriority(event.target.value); fit()}}>
          <option value="">All priorities</option><option value="high">High</option><option value="medium">Medium</option>
          <option value="low">Low</option><option value="unscored">Not yet assessed</option>
        </select></label>
      </section>
      <div className="operations-map-layout">
        <section className="panel grid gap-3 min-w-0" aria-labelledby="map-view-title">
          <h2 id="map-view-title">Network positions</h2>
          <p>Coordinate map · Stored route geometry · North is up</p>
          <div className="map-tools" role="group" aria-label="Map viewport">
            <button type="button" onClick={() => zoom(1.5)} disabled={camera.zoom >= 8 || !geometry.fitPoints.length}>Zoom in</button>
            <button type="button" onClick={() => zoom(1/1.5)} disabled={camera.zoom <= 1}>Zoom out</button>
            <button type="button" aria-label="Pan west" onClick={() => pan(-70,0)}>←</button>
            <button type="button" aria-label="Pan east" onClick={() => pan(70,0)}>→</button>
            <button type="button" aria-label="Pan north" onClick={() => pan(0,-60)}>↑</button>
            <button type="button" aria-label="Pan south" onClick={() => pan(0,60)}>↓</button>
            <button type="button" onClick={() => fit()}>Fit map</button>
            {!!geometry.outliers && <button type="button" onClick={() => fit(true)}>Fit all records</button>}
          </div>
          {!geometry.fitPoints.length ? <p role="status">{geometry.filtered.length ?
            'No valid coordinates for these records.' : 'No map records match these filters.'}</p> :
            <svg className="operations-coordinate-map" role="group" aria-label="Interactive coordinate map" viewBox="0 0 800 500">
              <g className="map-scene"
                style={{transform:`translate(${400-(400+camera.x)*camera.zoom}px, ${250-(250+camera.y)*camera.zoom}px) scale(${camera.zoom})`}}>
              {geometry.routes.map(({row,segments}) => segments.map((points,index) => <polyline
                key={row.delivery_id + ':' + index} data-route={row.delivery_id}
                className={`map-route ${row.status === 'delivered' ? 'map-route-completed' : ''} ${row.status === 'handover_pending' ? 'map-route-emergency' : ''} ${row.route.source === 'simulated' ? 'map-route-simulated' : ''} ${selectedKey === 'delivery:'+row.delivery_id ? 'map-route-selected' : ''}`}
                points={points.map(point => geometry.project(point).join(',')).join(' ')}><title>{row.delivery_id} · {row.status === 'delivered' ? 'Recorded' : 'Planned'} route · {routeNames[row.route.source]}</title></polyline>))}
              {groups.map(({x,y,members}) => {
                const [marker] = members
                if (members.length > 1) return <g key={marker.key}
                  transform={`translate(${x} ${y}) scale(${1/camera.zoom})`}
                  className="map-marker map-cluster" role="button" tabIndex={0}
                  aria-label={members.length + ' nearby records. Zoom and list records.'}
                  onClick={() => openGroup(members,x,y)} onKeyDown={event => {
                    if (event.key === 'Enter' || event.key === ' ') {event.preventDefault(); openGroup(members,x,y)}
                  }}>
                  <circle r="16"/><text textAnchor="middle" dominantBaseline="central">{members.length}</text>
                </g>
                const kind = markerKind(marker)
                return <g key={marker.key} transform={`translate(${x} ${y}) scale(${1/camera.zoom})`}
                  className={`map-marker map-${kind} map-priority-${geometry.priorities.get(marker.id) ?? 'none'}`}
                  role="button" tabIndex={0} aria-label={label(marker)} aria-pressed={selectedKey === marker.key}
                  onClick={() => choose(marker.key)} onKeyDown={event => {
                    if (event.key === 'Enter' || event.key === ' ') {event.preventDefault(); choose(marker.key)}
                  }}>
                  <title>{label(marker)}</title><circle className="map-hit" r="17"/><MarkerShape kind={kind}/>
                </g>
              })}
              {geometry.endpoints.filter(marker => validCoordinate(marker.location)).map(marker => {
                const [x,y] = geometry.project(marker.location)
                return <g key={marker.key} className="map-endpoint" transform={`translate(${x} ${y}) scale(${1/camera.zoom})`}>
                  <circle r="15"/><text x="19" y="-14">{marker.kind === 'centre' ? 'Origin' : 'Destination'} {marker.id}</text>
                </g>
              })}
              </g>
            </svg>}
          <p>{geometry.positioned.length} positioned records · {geometry.filtered.length - geometry.positioned.length} without valid coordinates</p>
          {!!geometry.outliers && !includeOutliers &&
            <p>{geometry.outliers} outside the regional fit. Use Fit all records to include them.</p>}
          {groups.some(group => group.members.length > 1) &&
            <p>Select a numbered marker to zoom and view its nearby records.</p>}
          <ul className="map-legend" aria-label="Map legend">
            {Object.entries({...layers,emergency:'Handover pending',completed:'Completed delivery'}).map(([kind,text]) =>
              <li key={kind}><svg aria-hidden="true" viewBox="-14 -14 28 28" className={`map-marker map-${kind}`}>
                <MarkerShape kind={kind as Parameters<typeof MarkerShape>[0]['kind']}/></svg>{text}</li>)}
            <li><span className="map-line-key"/>Planned geometry</li>
            <li><span className="map-line-key dashed"/>Simulated geometry</li>
            <li><span className="map-line-key dotted"/>Recorded completed route</li>
            {['high','medium','low','unscored'].map(level => <li key={level}>
              <svg aria-hidden="true" viewBox="-14 -14 28 28" className={`map-marker map-shelter map-priority-${level}`}><MarkerShape kind="shelter"/></svg>
              {level === 'unscored' ? 'Not yet assessed' : level[0].toUpperCase()+level.slice(1)+' priority'}
            </li>)}
          </ul>
        </section>
        <aside className="panel map-inspector" aria-label="Map record details">
          <label>Find a map record<select value={geometry.selected?.key ?? ''} onChange={event => choose(event.target.value)}>
            <option value="">Select a record</option>
            {geometry.filtered.map(marker => <option key={marker.key} value={marker.key}>{label(marker)}</option>)}
          </select></label>
          {!!nearby.length && <ul className="map-nearby" aria-label="Nearby map records">
            {nearby.map(marker => <li key={marker.key}><button type="button" onClick={() => choose(marker.key)}>{label(marker)}</button></li>)}
          </ul>}
          {geometry.selected ? <MarkerDetails key={geometry.selected.key} marker={geometry.selected} data={map.data} deliveries={geometry.deliveries}/> :
            <p>Select a marker or choose a record to see its details.</p>}
        </aside>
      </div>
    </>}
  </main>
}
