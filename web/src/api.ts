const KEY = 'consult_token'

export const getToken = () => localStorage.getItem(KEY)
export const setToken = (t: string | null) =>
  t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY)
const EXP = 'consult_token_expires'
export const getExpiresAt = () => localStorage.getItem(EXP)
export const setExpiresAt = (t: string | null) =>
  t ? localStorage.setItem(EXP, t) : localStorage.removeItem(EXP)
export const clearSession = () => { setToken(null); setExpiresAt(null) }

export async function logout() {
  try { await api('/auth/logout', { method: 'POST' }) } catch { /* token may already be gone */ }
  clearSession()
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Token ${token}`
  if (init.json !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { ...headers, ...init.headers },
    body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
  })
  if (res.status === 401 && token) {
    clearSession()
    window.location.href = '/login'
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new ApiError(res.status, body.detail ?? JSON.stringify(body))
  }
  return res.status === 204 ? (undefined as T) : res.json()
}

export type Role = 'admin' | 'manager' | 'worker'
export interface User { id: number; username: string; name: string; role: Role; employee_id: string | null; is_active: boolean }
export interface Task { id: number; project: number; title: string; status: string; allocated_hours: number }
export interface Assignment { id: number; project: number; worker: number; worker_name: string; allocated_hours: number }
export interface Project {
  id: number; code: string; name: string; client: string; total_hours: number
  overrun_mode: 'allow' | 'block'; active: boolean; used_seconds: number
  tasks: Task[]; assignments: Assignment[]
}
export interface Device { id: number; device_id: string; pc_name: string; status: string; registered_at: string; last_seen_at: string | null }
export interface Session {
  id: string; worker_name: string; project_code: string; task_title: string
  started_at: string; ended_at: string | null; unclean: boolean; active_secs: number; idle_secs: number
}
export interface Report { id: number; worker_name: string; date: string; summary: string; notes: string; tasks: { task_id: string; status: string; note: string }[] }
export interface Dashboard { workers: number; projects: number; pending_devices: number; open_sessions: number; total_active_secs: number }

export interface LiveRow {
  worker_id: number; worker_name: string; project_code: string; task_title: string
  started_at: string; last_heartbeat_at: string | null; state: 'active' | 'idle' | 'offline'
  today_active_secs: number; today_overtime_secs: number; on_break: boolean
}
export interface HoursRow {
  key: string; label: string; active_secs: number; idle_secs: number
  overtime_secs: number; break_secs: number; apps: Record<string, number>
}
export interface AlertItem { kind: string; at: string; worker_name: string; project_code: string; detail: string }

export async function downloadFile(path: string, filename: string) {
  const token = getToken()
  const res = await fetch(`/api${path}`, { headers: token ? { Authorization: `Token ${token}` } : {} })
  if (res.status === 401) { clearSession(); window.location.href = '/login' }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new ApiError(res.status, body.detail ?? 'Download failed')
  }
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url; a.download = filename
  document.body.appendChild(a); a.click(); a.remove()
  URL.revokeObjectURL(url)
}

export function relTime(iso: string | null) {
  if (!iso) return '—'
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

export const hours = (secs: number) => (secs / 3600).toFixed(1)
// DRF returns plain arrays here (no pagination configured).
export const list = <T,>(path: string) => api<T[]>(path)
