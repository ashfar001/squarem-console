import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { Button, Card, ErrorBanner, Field, Icon, Input } from '../ui'

export default function Login() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/" replace />

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await login(username, password)
      nav('/')
    } catch {
      setError('Invalid username or password')
      setBusy(false)
    }
  }
  return (
    <div className="auth-page">
      <Card as="form" className="auth-card" onSubmit={submit}>
        <div className="auth-brand">
          <Icon name="logo" size="lg" />
          <div>
            <h1>ConsultAgent</h1>
            <p className="muted">Manager sign in</p>
          </div>
        </div>
        <Field label="Username">
          <Input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" autoFocus />
        </Field>
        <Field label="Password">
          <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" invalid={!!error} />
        </Field>
        {error && <ErrorBanner message={error} />}
        <Button type="submit" variant="primary" block loading={busy}>Sign in</Button>
      </Card>
    </div>
  )
}
