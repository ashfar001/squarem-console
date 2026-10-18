import type { ReactNode } from 'react'
import { Button } from './Button'
import { Modal } from './Modal'

export interface ConfirmDialogProps {
  open: boolean
  title: string
  message: ReactNode
  confirmLabel?: string // default "Confirm"
  cancelLabel?: string // default "Cancel"
  danger?: boolean // red confirm button
  busy?: boolean // spinner on the confirm button
  onConfirm: () => void
  onCancel: () => void
}
// Cancel receives focus first, so Enter never confirms a destructive action by accident.
export function ConfirmDialog({ open, title, message, confirmLabel = 'Confirm', cancelLabel = 'Cancel', danger, busy, onConfirm, onCancel }: ConfirmDialogProps) {
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title={title}
      size="sm"
      initialFocus="[data-autofocus]"
      footer={
        <>
          <Button data-autofocus onClick={onCancel}>{cancelLabel}</Button>
          <Button variant={danger ? 'danger' : 'primary'} loading={busy} onClick={onConfirm}>{confirmLabel}</Button>
        </>
      }
    >
      <p>{message}</p>
    </Modal>
  )
}
