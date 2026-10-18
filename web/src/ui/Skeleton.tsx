import { cx } from './cx'

export interface SkeletonProps {
  width?: string // CSS width, default 100%
  height?: 'sm' | 'lg' | 'block' // 12 px / 20 px / 80 px
  lines?: number // render several lines of varied width
  className?: string
}
const widths = ['90%', '75%', '82%', '60%']
export function Skeleton({ width = '100%', height = 'sm', lines = 1, className }: SkeletonProps) {
  const cls = cx('skel', height === 'lg' && 'h20', height === 'block' && 'block-skel', className)
  if (lines <= 1) return <span className={cls} style={{ width }} aria-hidden="true" />
  return (
    <span className="stack" aria-hidden="true">
      {Array.from({ length: lines }, (_, i) => <span key={i} className={cls} style={{ width: widths[i % widths.length] }} />)}
    </span>
  )
}
