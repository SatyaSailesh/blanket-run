import { useState, type ReactNode } from 'react'
import type { Dashboard } from './blanket-run-contract/types'
import { Icon } from './Icon'
import { Counter, Reveal } from './Motion'
import { InventoryPhoto } from './Viewer'
import { NetworkScene } from './NetworkScene'

export function Overview({admin,data:d, refresh, refreshing, warning}: {admin:boolean,data:Dashboard, refresh:()=>void, refreshing:boolean, warning:ReactNode}) {
  const physical = d.available_blankets + d.reserved_blankets
  const [percent, setPercent] = useState(false)
  function stockLabel(quantity:number) {
    if (!percent || !physical) return quantity.toLocaleString('en-IN')
    return (quantity / physical).toLocaleString('en-IN', {style:'percent',maximumFractionDigits:1})
  }
  const metrics = [
    ['centres','Collection centres',d.centres,'centres'],
    ['shelters','Shelters',d.shelters,'shelters'],
    ['volunteers','Volunteers',d.volunteers,'volunteers'],
  ] as const
  const activity = [
    ['pending','Pending requests',d.pending_requests],
    ['shelters','Unmet demand (blankets)',d.unmet_demand],
    ['truck','Active deliveries',d.active_deliveries],
    ['heart','Blankets delivered',d.delivered_blankets],
    ['emergency','Emergency requests',d.emergency_requests],
  ] as const
  const inventoryStages = [
    ['Available',d.available_blankets], ['Reserved',d.reserved_blankets],
    ['In transit',d.in_transit_blankets], ['Delivered',d.delivered_blankets],
  ] as const

  return <>
    <section className="wrap workspace-hero" data-network={admin}>
      <div className="workspace-hero-copy">
        <h1>Dashboard</h1>
        <p>Blanket inventory and relief activity across the network.</p>
        <div className="workspace-hero-stat">
          <strong><Counter value={d.available_blankets}/></strong>
          <span>Blankets available</span>
        </div>
        <a href="#blanket-inventory" className="action" onClick={event => {
          event.preventDefault()
          document.getElementById('blanket-inventory')?.focus()
        }}>View inventory <Icon name="arrow"/></a>
      </div>
      {admin && <NetworkScene centres={d.centres} shelters={d.shelters} deliveries={d.active_deliveries}/>}
    </section>
    <div className="wrap dashboard">
      <div className="toolbar">
        <h2>Network overview</h2>
        <button disabled={refreshing} onClick={refresh}><Icon name="refresh"/> {warning ? 'Retry' : 'Refresh'}</button>
      </div>
      {warning}
      <div className="metrics workspace-metrics">
        {metrics.map(([icon,label,value,key]) => <a key={label} href={admin?'#'+key:undefined} className={'metric '+icon}>
          <span className="symbol"><Icon name={icon}/></span>
          <div><b><Counter value={value}/></b><p>{label}</p></div>
          {admin && <Icon name="arrow"/>}
        </a>)}
      </div>
      <Reveal>
        <div className="report grid lg:grid-cols-[1.35fr_1fr] gap-5">
          <section id="blanket-inventory" className="panel" tabIndex={-1} aria-labelledby="inventory-heading">
            <div className="inventory-header">
              <h2 id="inventory-heading">Blanket inventory</h2>
              {physical>0 && <button aria-pressed={percent} onClick={() => setPercent(!percent)}>
                Stock share %
              </button>}
            </div>
            <div className="inventory">
              <div>
                <p>Physical stock (available + reserved)</p><b className="text-3xl"><Counter value={physical}/></b>
                <div className="bar" aria-hidden="true">
                  <span style={{flex:d.available_blankets}}/><span style={{flex:d.reserved_blankets}}/>
                </div>
                <p className="row"><i/>Available <b>{stockLabel(d.available_blankets)}</b></p>
                <p className="row"><i className="gold"/>Reserved <b>{stockLabel(d.reserved_blankets)}</b></p>
                <p className="row">Unmet shelter demand <b>{d.unmet_demand.toLocaleString('en-IN')}</b></p>
              </div>
              <InventoryPhoto/>
            </div>
            <dl className="inventory-stages" aria-label="Blanket distribution stages">
              {inventoryStages.map(([label,value]) => <div className="inventory-stage" key={label}>
                <dt>{label}</dt><dd><Counter value={value}/></dd>
              </div>)}
            </dl>
            <p className="inventory-impact">
              {d.data_mode === 'synthetic' ? 'In this scenario, ' : ''}
              {d.data_mode === 'synthetic' ? 'shelters' : 'Shelters'} have received {d.delivered_blankets.toLocaleString('en-IN')} blankets.
              {' '}{d.available_blankets.toLocaleString('en-IN')} are available for future allocation.
            </p>
          </section>
          <section className="panel">
            <h2>Relief activity</h2>
            {activity.map(([icon,label,value]) => <p className={'row activity '+icon} key={label}>
              <Icon name={icon}/>{label}<b><Counter value={value}/></b>
            </p>)}
          </section>
        </div>
      </Reveal>
      <p className="text-xs capitalize">{d.data_mode} data</p>
    </div>
  </>
}
