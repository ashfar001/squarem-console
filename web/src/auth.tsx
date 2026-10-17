import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, clearSession, getToken, logout as apiLogout, setExpiresAt, setToken, type User } from './api'

interface AuthCtx { user: User | null; loading: boolean; login: (u: string, p: string) => Promise<void>; logout: () => Promise<void> }
const Ctx = createContext<AuthCtx>(null!)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(!!getToken())

  useEffect(() => {
    if (!getToken()) return
    api<User>('/auth/me').then(setUser).catch(() => clearSession()).finally(() => setLoading(false))
  }, [])

  const login = async (username: string, password: string) => {
    const r = await api<{ token: string; expires_at: string; user: User }>('/auth/login', { method: 'POST', json: { username, password } })
    setToken(r.token)
    setExpiresAt(r.expires_at)
    setUser(r.user)
  }
  const logout = async () => { await apiLogout(); setUser(null) }
  return <Ctx.Provider value={{ user, loading, login, logout }}>{children}</Ctx.Provider>
}
