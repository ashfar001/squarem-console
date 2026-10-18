import { Children, cloneElement, isValidElement, useId, type ReactElement, type ReactNode } from 'react'
import { cx } from './cx'
import { Icon } from './icons'

export interface FieldProps {
  label: string // always visible
  hint?: ReactNode // shown below; replaced by error when set
  error?: ReactNode
  className?: string
  required?: boolean // visible "*" marker (aria-hidden) and native `required` on the control
  children: ReactNode // exactly one Input / Select / Textarea
}

// <label class="field">: label text + control + hint or error. Wires aria-describedby and aria-invalid.
export function Field({ label, hint, error, className, required, children }: FieldProps) {
  const id = useId()
  const msgId = hint || error ? `${id}-msg` : undefined
  const only = Children.count(children) === 1 && isValidElement(children) ? (children as ReactElement<Record<string, unknown>>) : null
  const control = only
    ? cloneElement(only, { 'aria-describedby': msgId, ...(error ? { invalid: true } : {}), ...(required ? { required: true } : {}) })
    : children
  return (
    <label className={cx('field', className)}>
      <span className="lbl">{label}{required ? <span className="req" aria-hidden="true"> *</span> : null}</span>
      {control}
      {error ? (
        <span className="err" id={msgId} role="alert"><Icon name="alert" size="xs" />{error}</span>
      ) : hint ? (
        <span className="hint" id={msgId}>{hint}</span>
      ) : null}
    </label>
  )
}
