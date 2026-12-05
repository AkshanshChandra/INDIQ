import { useCallback, useEffect, useState } from 'react'

export function useLocalStorage<T>(key: string, initial: T): [T, (v: T | ((p: T) => T)) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key)
      return raw ? (JSON.parse(raw) as T) : initial
    } catch {
      return initial
    }
  })
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === key && e.newValue) setValue(JSON.parse(e.newValue))
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [key])
  const set = useCallback((v: T | ((p: T) => T)) => {
    setValue((prev) => {
      const next = typeof v === 'function' ? (v as (p: T) => T)(prev) : v
      try { localStorage.setItem(key, JSON.stringify(next)) } catch { /* ignore */ }
      return next
    })
  }, [key])
  return [value, set]
}

export interface RecentRegion { id: string; name: string; level: string; at: number }

export function useRecentRegions() {
  const [recent, setRecent] = useLocalStorage<RecentRegion[]>('cp-recent-regions', [])
  const push = useCallback((r: Omit<RecentRegion, 'at'>) => {
    setRecent((prev) => [{ ...r, at: Date.now() }, ...prev.filter((x) => x.id !== r.id)].slice(0, 8))
  }, [setRecent])
  const clear = useCallback(() => setRecent([]), [setRecent])
  return { recent, push, clear }
}
