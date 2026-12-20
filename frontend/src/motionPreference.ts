import { createContext, useState, useSyncExternalStore } from 'react'

export const ReducedMotion = createContext(false)
const preference = 'blanket-run.reduce-motion'
const media = window.matchMedia('(prefers-reduced-motion: reduce)')

function subscribe(update: () => void) {
  media.addEventListener('change', update)
  return () => media.removeEventListener('change', update)
}

export function useMotionPreference() {
  const system = useSyncExternalStore(subscribe, () => media.matches)
  const [manual, setManual] = useState(() => {
    try { return localStorage.getItem(preference) === 'true' }
    catch { return false }
  })

  function toggle() {
    setManual(!manual)
    try { localStorage.setItem(preference, String(!manual)) }
    catch { /* Private browsing can restrict storage. Keep the in-memory setting. */ }
  }

  return { reduced: system || manual, system, toggle }
}
