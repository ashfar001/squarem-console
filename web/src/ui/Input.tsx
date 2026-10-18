import type { InputHTMLAttributes, TextareaHTMLAttributes } from 'react'
import { cx } from './cx'

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  invalid?: boolean
}
// Always pair with a visible label: wrap in <Field label="…">.
export function Input({ invalid, className, ...rest }: InputProps) {
  return <input className={cx('input', invalid && 'is-error', className)} aria-invalid={invalid || undefined} {...rest} />
}

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  invalid?: boolean
}
export function Textarea({ invalid, className, ...rest }: TextareaProps) {
  return <textarea className={cx('input', invalid && 'is-error', className)} aria-invalid={invalid || undefined} {...rest} />
}
