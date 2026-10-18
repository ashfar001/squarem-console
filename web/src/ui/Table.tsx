/*
 * Table — columns + rows API.
 *
 *   <Table
 *     caption="Workers on the board"        // required; visible unless captionHidden
 *     columns={[
 *       { key: 'name', header: 'Worker', cell: (r) => <span className="strong">{r.worker_name}</span> },
 *       { key: 'active', header: 'Active today', num: true, cell: (r) => fmtHm(r.today_active_secs) },
 *     ]}
 *     rows={data}                            // undefined or loading => skeleton rows
 *     rowKey={(r) => r.worker_id}
 *     loading={!data}
 *     empty={{ icon: 'live', title: 'Nobody is working right now', description: '…' }}
 *     footerRow={{ cells: ['Total', null, '27:28'] }}   // optional highlighted total row
 *   />
 *
 * `num: true` right-aligns the column with tabular numerals. `cell` omitted => String(row[key]).
 * The header is sticky inside the scrolling card. Use `actions: true` on a column for a right-aligned buttons cell.
 *
 * Expandable rows: pass `expand={{ render: (row) => <nested content> }}`. Every `cell` then gets a third
 * argument `x` with `x.expanded` and `x.toggleProps` — spread `toggleProps` on a native <button> (it sets
 * aria-expanded, aria-controls and onClick; Enter / Space work natively). The open row gets class `open`
 * and is followed by `<tr class="sub">` spanning all columns. Several rows may be open at once.
 */
import { Fragment, useId, useState, type ReactNode } from 'react'
import { cx } from './cx'
import { EmptyState } from './EmptyState'
import type { IconName } from './icons'

export interface Column<T> {
  key: string
  header: ReactNode
  num?: boolean
  actions?: boolean
  mono?: boolean
  className?: string
  cell?: (row: T, index: number, x: RowExpansion) => ReactNode
}
export interface RowExpansion {
  expanded: boolean
  toggle: () => void
  toggleProps: { 'aria-expanded': boolean; 'aria-controls': string; onClick: () => void }
}
export interface TableProps<T> {
  caption: string
  captionHidden?: boolean
  columns: Column<T>[]
  rows: T[] | null | undefined
  rowKey: (row: T, index: number) => string | number
  loading?: boolean
  skeletonRows?: number
  empty?: { icon?: IconName; title: string; description?: ReactNode; action?: ReactNode }
  footerRow?: { cells: ReactNode[] }
  rowClassName?: (row: T) => string | undefined
  bare?: boolean // no outer border (inside a Card)
  nested?: boolean // table inside an expanded row
  expand?: { render: (row: T) => ReactNode }
  onRowClick?: (row: T) => void // pointer shortcut only: keep a real link/button in a cell for keyboard users
}

const SKEL = ['70%', '40%', '50%', '45%', '55%', '60%']

export function Table<T>({ caption, captionHidden, columns, rows, rowKey, loading, skeletonRows = 3, empty, footerRow, rowClassName, bare, nested, expand, onRowClick }: TableProps<T>) {
  const isLoading = loading || !rows
  const isEmpty = !isLoading && rows!.length === 0
  const uid = useId()
  const [openKeys, setOpenKeys] = useState<ReadonlySet<string | number>>(() => new Set())
  const toggleKey = (k: string | number) => setOpenKeys((prev) => {
    const next = new Set(prev)
    if (next.has(k)) next.delete(k)
    else next.add(k)
    return next
  })
  return (
    <div className={cx('tbl-card', bare && 'bare', nested && 'nested')}>
      <table className="t" aria-busy={isLoading || undefined}>
        <caption className={captionHidden ? 'sr' : undefined}>{caption}</caption>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" className={cx(c.num && 'num', c.actions && 'actions')}>{c.header}</th>
            ))}
          </tr>
        </thead>
        {!isEmpty ? (
          <tbody>
            {isLoading
              ? Array.from({ length: skeletonRows }, (_, i) => (
                  <tr key={i}>
                    {columns.map((c, j) => (
                      <td key={c.key}><span className="skel" style={{ width: SKEL[(i + j) % SKEL.length] }} aria-hidden="true" /></td>
                    ))}
                  </tr>
                ))
              : rows!.map((row, i) => {
                  const k = rowKey(row, i)
                  const expanded = !!expand && openKeys.has(k)
                  const subId = `${uid}-sub-${k}`
                  const toggle = () => toggleKey(k)
                  const x: RowExpansion = { expanded, toggle, toggleProps: { 'aria-expanded': expanded, 'aria-controls': subId, onClick: toggle } }
                  return (
                    <Fragment key={k}>
                      <tr
                        className={cx(rowClassName?.(row), expanded && 'open', onRowClick && 'clickable')}
                        onClick={onRowClick ? (e) => { if (!(e.target as HTMLElement).closest('a,button,input,select,textarea,label')) onRowClick(row) } : undefined}
                      >
                        {columns.map((c) => (
                          <td key={c.key} className={cx(c.num && 'num', c.actions && 'actions', c.mono && 'mono-cell', c.className)}>
                            {c.cell ? c.cell(row, i, x) : String((row as Record<string, unknown>)[c.key] ?? '')}
                          </td>
                        ))}
                      </tr>
                      {expanded ? (
                        <tr className="sub" id={subId}>
                          <td colSpan={columns.length}>{expand!.render(row)}</td>
                        </tr>
                      ) : null}
                    </Fragment>
                  )
                })}
            {!isLoading && footerRow ? (
              <tr className="total">{footerRow.cells.map((c, i) => <td key={i} className={cx(columns[i]?.num && 'num')}>{c}</td>)}</tr>
            ) : null}
          </tbody>
        ) : null}
      </table>
      {isEmpty ? (
        <EmptyState icon={empty?.icon} title={empty?.title ?? 'Nothing to show'} action={empty?.action}>{empty?.description}</EmptyState>
      ) : null}
    </div>
  )
}
