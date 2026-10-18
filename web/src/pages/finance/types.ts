// Finance API shapes (plan 04/02 and 04/03). Amounts are integer paise.
export interface Totals {
  budget_paise: number
  labour_paise: number
  expenses_paise: number
  cost_paise: number
  invoiced_paise: number
  received_paise: number
  outstanding_paise: number
  overdue_paise: number
  profit_paise: number
  margin_pct: number | null
  budget_used_pct: number | null
  labour_incomplete: boolean
}
export interface ProjectRow extends Totals { id: number; code: string; name: string; client: string }
export interface Summary { from: string; to: string; totals: Totals; projects: ProjectRow[] }

export interface MonthRow { month: string; labour_paise: number; expenses_paise: number; invoiced_paise: number; received_paise: number }
export interface ProjectFinanceData extends ProjectRow {
  from: string
  to: string
  by_month: MonthRow[]
  expenses_by_category: { category: string; amount_paise: number }[]
  // admin only; absent for managers
  labour_by_worker?: { worker_id: number; name: string; hours_secs: number; overtime_secs: number; labour_paise: number }[]
  missing_rate_workers?: { id: number; name: string }[]
}

export const CATEGORIES = ['travel', 'software', 'printing', 'subcontractor', 'equipment', 'fees', 'other'] as const
export const METHODS = ['bank', 'cash', 'upi', 'cheque', 'other'] as const
export const METHOD_LABEL: Record<string, string> = { bank: 'Bank transfer', cash: 'Cash', upi: 'UPI', cheque: 'Cheque', other: 'Other' }

export interface Expense {
  id: number; project: number; project_code: string; date: string; category: string; amount_paise: number
  vendor: string; description: string; has_receipt: boolean; receipt_url: string | null; receipt_name: string | null
  created_by_name: string | null; created_at: string
}
export interface PaymentRow { id: number; date: string; amount_paise: number; method: string; reference: string }
export type InvoiceStatus = 'draft' | 'sent' | 'partial' | 'overdue' | 'paid' | 'void'
export interface Invoice {
  id: number; number: string; project: number; project_code: string; issue_date: string; due_date: string
  amount_paise: number; status: 'draft' | 'sent' | 'void'; status_effective: InvoiceStatus
  received_paise: number; outstanding_paise: number; notes: string; payments: PaymentRow[]
}
export interface WorkerRate { id: number; worker: number; worker_name: string; hourly_paise: number; overtime_multiplier_pct: number; overtime_hourly_paise: number; effective_from: string }
export interface Person { id: number; name: string; role: string; employee_id: string | null; is_active: boolean }
