const paths = {
  dashboard: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  location: 'M12 22s7-6.5 7-13a7 7 0 0 0-14 0c0 6.5 7 13 7 13zM12 12a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
  chart: 'M3 3v18h18M7 17v-5m5 5V7m5 10v-7',
  sidebar: 'M3 5h18v14H3zM9 5v14m-2-9-2 2 2 2',
  centres: 'M2 21V8l10-5 10 5v13H2m4 0V10h12v11M6 14h12M6 18h12',
  shelters: 'M2 11 12 3l10 8M5 9v12h14V9M10 21v-7h4v7',
  volunteers: 'M15 21v-2a6 5 0 0 0-12 0v2M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M17 4q6 3 0 7m1 4q4 1 3 6',
  play: 'M7 4l13 8-13 8z',
  pause: 'M7 5v14M17 5v14',
  refresh: 'M21 10A9 9 0 1 0 20 17M21 4v6h-6',
  truck: 'M3 17H1V5h13v12H8m6-9h5l4 6v3h-2m-7 0h2M8 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0m13 0a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
  pending: 'M9 5H5v16h14V5h-4M9 3h6v4H9zM9 12h6m-6 4h4',
  emergency: 'M2 20 12 3l10 17zM12 10v4m0 3v.1',
  heart: 'M12 21 3 12C-3 4 8 0 12 7c4-7 15-3 9 5z',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
}
export function Icon({name}: {name: keyof typeof paths}) {
  return <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>
}
