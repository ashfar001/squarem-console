const KEY = 'consult_token'

export const getToken = () => localStorage.getItem(KEY)
export const setToken = (t: string | null) =>
  t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY)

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
    setToken(null)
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

export const hours = (secs: number) => (secs / 3600).toFixed(1)
// DRF returns plain arrays here (no pagination configured).
export const list = <T,>(path: string) => api<T[]>(path)
