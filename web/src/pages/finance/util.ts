import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api'

export const pad = (n: number) => String(n).padStart(2, '0')
export const isoDate = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const todayISO = () => isoDate(new Date())
export const monthStartISO = () => { const d = new Date(); return isoDate(new Date(d.getFullYear(), d.getMonth(), 1)) }
export const daysAgoISO = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return isoDate(d) }
export const addDaysISO = (iso: string, n: number) => { const [y, m, d] = iso.split('-').map(Number); return isoDate(new Date(y, m - 1, d + n)) }

const parse = (iso: string) => { const [y, m, d] = iso.split('-').map(Number); return Date.UTC(y, m - 1, d) }
// null when the range is valid (both dates set, from <= to, at most 366 days inclusive)
export function rangeError(from: string, to: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(from) || !/^\d{4}-\d{2}-\d{2}$/.test(to)) return 'Choose both dates.'
  if (to < from) return 'To must be on or after From.'
  if ((parse(to) - parse(from)) / 86400000 + 1 > 366) return 'The range can be at most 366 days.'
  return null
}

export const fmtDate = (iso: string) => {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}
export const monthLabel = (ym: string) => {
  const [y, m] = ym.split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleDateString('en-IN', { month: 'short', year: '2-digit' })
}
export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
export const pct = (v: number | null | undefined) => (v == null ? '—' : `${v.toFixed(1)} %`)

// GET helper with loading / error / reload. A null path means "do not fetch".
export function useData<T>(path: string | null) {
  const [state, setState] = useState<{ data: T | null; error: string; loading: boolean }>({ data: null, error: '', loading: !!path })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!path) return
    let alive = true
    setState((s) => ({ ...s, loading: true, error: '' }))
    api<T>(path)
      .then((data) => { if (alive) setState({ data, error: '', loading: false }) })
      .catch((e: Error) => { if (alive) setState({ data: null, error: e.message, loading: false }) })
    return () => { alive = false }
  }, [path, tick])
  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { ...state, reload }
}

export const query = (params: Record<string, string>) => {
  const q = Object.entries(params).filter(([, v]) => v !== '').map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&')
  return q ? `?${q}` : ''
}
