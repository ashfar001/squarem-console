import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { cx } from './cx'
import { Icon, type IconName } from './icons'

export type ToastTone = 'info' | 'ok' | 'danger'
interface ToastItem { id: number; message: string; tone: ToastTone }
export interface ToastApi {
  show: (message: string, tone?: ToastTone) => void
  success: (message: string) => void
  error: (message: string) => void
  info: (message: string) => void
}

const Ctx = createContext<ToastApi | null>(null)
const ICON: Record<ToastTone, IconName> = { info: 'info', ok: 'check', danger: 'alert' }

// Mounted once in main.tsx. Toasts auto-dismiss after 5 s; the stack is aria-live="polite".
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const seq = useRef(0)
  const dismiss = useCallback((id: number) => setItems((l) => l.filter((t) => t.id !== id)), [])
  const show = useCallback((message: string, tone: ToastTone = 'info') => {
    const id = ++seq.current
    setItems((l) => [...l, { id, message, tone }])
    window.setTimeout(() => dismiss(id), 5000)
  }, [dismiss])
  const api = useMemo<ToastApi>(() => ({
    show,
    success: (m) => show(m, 'ok'),
    error: (m) => show(m, 'danger'),
    info: (m) => show(m, 'info'),
  }), [show])
  return (
    <Ctx.Provider value={api}>
      {children}
      {createPortal(
        <div className="toast-host">
          <div className="toast-stack" aria-live="polite">
            {items.map((t) => (
              <div key={t.id} className={cx('toast', t.tone !== 'info' && `toast-${t.tone}`)}>
                <Icon name={ICON[t.tone]} />
                <span>{t.message}</span>
                <button type="button" className="icon-btn sm" aria-label="Dismiss" onClick={() => dismiss(t.id)}><Icon name="close" /></button>
              </div>
            ))}
          </div>
        </div>,
        document.body,
      )}
    </Ctx.Provider>
  )
}

export function useToast(): ToastApi {
  const c = useContext(Ctx)
  if (!c) throw new Error('useToast must be used inside <ToastProvider>')
  return c
}
