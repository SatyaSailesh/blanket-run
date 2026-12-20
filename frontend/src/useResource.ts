import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiFailure, get, mock, onDataChange, type Read } from './api'
import { mapMarkers } from './collections'
import type { Operations } from './blanket-run-contract/types'

type State<K extends Read> = {
  key: K
  data?: Operations[K]['response']
  error?: string
  refreshing: boolean
  updatedAt?: number
}

export function useResource<K extends Read>(key: K, read: typeof get = get, enabled = true, interval = 15000) {
  const [state, setState] = useState<State<K>>({key, refreshing:true})
  const reload = useRef<() => void>(() => {})

  useEffect(() => {
    if (!enabled) return
    let active: AbortController | undefined
    let timer: number | undefined
    let delay = interval

    async function load() {
      window.clearTimeout(timer)
      active?.abort()
      active = new AbortController()
      const {signal} = active
      setState(previous => previous.key === key ? {...previous, refreshing:true} : {key, refreshing:true})
      let retry = true
      try {
        const data = await read(key, signal)
        if (signal.aborted) return
        delay = interval
        setState({key, data, refreshing:false, updatedAt:Date.now()})
      } catch (error) {
        if (signal.aborted) return
        retry = !(error instanceof ApiFailure) || error.status >= 500 || error.status === 429
        delay = Math.min(delay * 2, 120000)
        const message = error instanceof Error ? error.message : 'Could not load records.'
        setState(previous => ({
          key, error:message, refreshing:false,
          // Never retain records after a permission failure.
          data: retry && previous.key === key ? previous.data : undefined,
          updatedAt: retry && previous.key === key ? previous.updatedAt : undefined,
        }))
      }
      if (!mock && interval > 0 && retry && !document.hidden) timer = window.setTimeout(load, delay)
    }

    reload.current = load
    const resume = () => {
      window.clearTimeout(timer)
      if (!document.hidden && interval > 0) void load()
    }
    const unsubscribe = onDataChange(load)
    if (!mock) document.addEventListener('visibilitychange', resume)
    void load()
    return () => {
      unsubscribe()
      active?.abort()
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', resume)
    }
  }, [key, read, enabled, interval])

  return {
    ...(enabled && state.key === key ? state : {key, refreshing:enabled, data:undefined, error:undefined, updatedAt:undefined}),
    refresh: () => reload.current()
  }
}

// The /map response is admin-only. Never merge in contacts or substitute public lists.
export function useMapMarkers(interval: number) {
  const {data, ...state} = useResource('getMap', get, true, interval)
  const markers = useMemo(() => data && mapMarkers(data), [data])
  return {...state, data, markers}
}
