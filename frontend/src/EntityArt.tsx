import { illustrationSeed } from './collections'

const coats = ['#3d7474','#ad4b33','#c5882a','#395781','#8f5778','#468255']
const roofs = ['#9b4735','#275657','#34637a','#79424a','#aa7027','#55446d']

function ShelterScene({seed}: {seed:number}) {
  const roof = roofs[seed % roofs.length]
  const tall = seed & 8
  const top = tall ? 29 : 40
  const wall = ['#ffedc6','#ffc17a','#f6e3c6','#e8b79e'][(seed>>>5)%4]
  const porch = seed & 16
  const peak = 31 + ((seed>>>8)%22)
  const tree = seed & 256 ? 8 : 72
  const layout = (seed>>>11)%4
  const river = (seed>>>14)%3 === 0
  return <>
    <path d="M0 39Q15 34 38 46T80 35V80H0Z" fill="#427f74"/>
    <path d="M0 55Q17 42 41 55T80 51V80H0Z" fill={river ? '#c6b960' : '#86ae65'}/>
    {river && <path d="M0 54Q11 49 37 55T80 48V60L0 64Z" fill="#88c9d3"/>}
    <g transform={seed & 4 ? 'translate(80 0) scale(-1 1)' : undefined}>
      {layout===0 ? <>
        <path fill="#9d5345" d="M9 65V35H40V23H65V65Z"/>
        <path d="M7 35h34m-3-12h30M9 49h56" stroke={roof} strokeWidth="4"/>
        <path d="M14 42h21M45 31h18M45 41h18M14 57h14M50 57h12" stroke="#ffdf88" strokeWidth="6" strokeDasharray="5 3"/>
        <path d="M31 65V52H47V65Z" fill="#563733"/>
        <path d="M9 47h55M11 63h52" stroke={wall} strokeWidth="1.4"/>
        <path d="M37 21h30M11 33h23" stroke="#43684e" strokeWidth="4" strokeDasharray="6 2"/>
      </> : layout===1 ? <>
        <path d="M9 65V46H68V65Z" fill={wall}/>
        <path d="M4 47L16 35H58L73 47Z" fill={roof}/>
        <path d="M16 53H58" stroke="#7c4636" strokeWidth="8" strokeDasharray="6 3"/>
        <path d="M23 65V39L39 22L55 39V65Z" fill="#955a37"/>
        <path d="M23 43H55M23 49H55M23 55H55M23 61H55" stroke="#713932"/>
        <path d="M19 43L39 20L59 43" stroke={roof} strokeWidth="5" fill="none"/>
        <circle cx="39" cy="36" r="4" fill="#ffdc77"/>
        <path d="M33 65V47H45V65" fill="#412f2c" stroke={wall}/>
        <path d="M30 51H48" stroke="#fdc578" strokeWidth="3" strokeDasharray="3 12"/>
      </> : <>
        <rect x="15" y={top} width="48" height={65-top} fill={wall}/>
        <path d={`M15 ${top} L${peak} ${top-14} L63 ${top}Z`} fill={wall}/>
        {seed & 2 ? <rect x="52" y={top-14} width="6" height="13" fill="#70433b"/> : null}
        {seed & 1
          ? <path d={`M10 ${top+2} L${peak} ${top-18} L68 ${top+2}`} fill="none" stroke={roof} strokeWidth="5"/>
          : <path d={`M9 ${top+2} l10 -17 h40 l10 17Z`} fill={roof}/>}
        <path d={`M15 ${top+3}h48`} stroke="#70352e" strokeOpacity=".3" strokeWidth="3"/>
        <path d="M34 65V50a6 6 0 0 1 12 0v15Z" fill={roof}/>
        <circle cx="43" cy="55" r="1" fill="#ffe191"/>
        {(tall ? [33,49] : [49]).map(y =>
          <g key={y}>
            <path d={`M20 ${y}h9v9h-9Z M50 ${y}h9v9h-9Z`} fill="#ffde7c" stroke="#603f39" strokeWidth="2"/>
            <path d={`M24 ${y}v9m30 -9v9`} stroke="#70433b"/>
          </g>)}
        {porch ? <path d="M27 46l5-6h16l5 6Z" fill={roof}/> : null}
      </>}
    </g>
    <path d={river ? 'M0 75H80V80H0Z' : 'M0 80Q29 59 80 65V80Z'} fill="#86ad60"/>
    <path d="M34 65Q35 70 21 80H53L46 65Z" fill="#edca89"/>
    <path d={`M${tree} 64v-17`} stroke="#533f33" strokeWidth="4"/>
    {seed & 64
      ? <g transform={'translate('+tree+' 27)'} fill="#21584a">
          <path d="M0 -6L-8 14H-5L-12 30H12L5 14H8Z"/>
          <path d="M0 -6L-8 14H-5L-12 30L0 23Z" fill="#397663"/>
        </g>
      : <ellipse cx={tree} cy={46-(seed>>>18)%10} rx="9" ry="16" fill="#236352"/>}
    <path d="M0 80V65Q12 56 25 69L14 80M80 80V67Q70 56 52 72L67 80" fill="#458251"/>
    <path d="M2 68H14M9 73H22M64 67H80M57 74H76" stroke={seed & 32 ? '#fff2c3' : '#ffbe61'} strokeWidth="2" strokeDasharray="2 4"/>
  </>
}

function VolunteerAvatar({seed}: {seed:number}) {
  const coat = coats[seed % coats.length]
  const scarf = ['#ffc451','#ed8259','#fff0c2','#6fc5b6'][(seed>>>6)%4]
  const tilt = (seed>>>15)%15-7
  return <>
    <path d="M8 82Q10 55 40 55T72 82" fill={coat}/>
    <g transform={`rotate(${tilt} 40 39)`}>
      <path d="M19 47Q14 15 40 15T61 47Q61 60 40 60T19 47" fill="#293941"/>
      <rect x="22" y="24" width="36" height="35" rx="17" fill="#ffe0b2"/>
      <path d="M21 40Q26 37 31 30Q45 40 59 36V22H21Z" fill="#293941"/>
      <path d="M33 42v2m14-2v2" stroke="#273339" strokeWidth="3.5" strokeLinecap="round"/>
      <path d="M36 50q4 4 8 0" stroke="#a05438" fill="none" strokeWidth="2" strokeLinecap="round"/>
      {seed & 32 ? <path d="M27 41q6-3 11 0v3a5.5 5 0 0 1-11 0Zm15 0q6-3 11 0v3a5.5 5 0 0 1-11 0ZM38 42h4" fill="none" stroke="#324a4a" strokeWidth="1.5"/> : null}
      <path d="M19 28Q19 9 40 9T61 28" fill={coat}/>
      {seed & 4 ? <circle cx="40" cy="10" r="6" fill={scarf}/> : null}
      <rect x="17" y="23" width="46" height="9" rx="4" fill={coat}/>
      <path d="M20 28h40" stroke={scarf} strokeWidth="3" strokeDasharray={seed & 8 ? '3 2' : undefined}/>
    </g>
    <path d="M24 60Q40 67 56 60M48 64L55 81" fill="none" stroke={scarf} strokeWidth="9" strokeLinecap="round"/>
  </>
}

export function EntityArt({kind,id}: {kind:'shelter'|'volunteer',id:string}) {
  const seed = illustrationSeed(kind + ':' + id)
  return <svg viewBox="0 0 80 80" className={'entity-art '+kind} role="img"
    aria-label={kind==='shelter' ? 'Illustrative shelter' : 'Illustrative volunteer avatar'}>
    <rect width="80" height="80" fill={`hsl(${165+seed%55} 55% 85%)`}/>
    <circle cx={14+(seed>>>12)%52} cy={12+(seed>>>20)%12} r="9" fill="#fff4b1"/>
    <path d={`M0 49L${14+seed%20} 18L48 49L64 26L80 46V80H0Z`} fill="#72a6a0"/>
    {kind==='shelter' ? <ShelterScene seed={seed}/> : <VolunteerAvatar seed={seed}/>}
  </svg>
}
