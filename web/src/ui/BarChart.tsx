import { useId } from 'react'

export interface BarSeries { name: string; tone: 'accent' | 'warn' | 'muted' }
export interface BarDatum { label: string; values: number[] } // values[i] belongs to series[i]
export interface BarChartProps {
  series: BarSeries[]
  data: BarDatum[]
  unit: string // e.g. "h"; shown in titles and the legend
  decimals?: number // value label precision, default 1
  title?: string // accessible name of the chart
  height?: number // viewBox height, default 240
  formatValue?: (v: number) => string // axis ticks, value labels and titles (default v.toFixed(decimals)); e.g. compact rupees
}

const SW = { accent: 'sw-a', warn: 'sw-o', muted: 'sw-m' }
const BAR = { accent: 'b-a', warn: 'b-o', muted: 'b-m' }
const W = 900, R = 8, TOP = 14, BOT = 34

function niceMax(v: number) {
  if (v <= 0) return 1
  const p = Math.pow(10, Math.floor(Math.log10(v)))
  for (const m of [1, 2, 2.5, 5, 10]) if (v <= m * p) return m * p
  return 10 * p
}

// Grouped bars on one shared scale. Inline SVG, no dependencies. Series colour: accent = --accent (ink), muted = --chart-2 (grey), warn = --chart-warn.
export function BarChart({ series, data, unit, decimals = 1, title = 'Bar chart', height = 240, formatValue }: BarChartProps) {
  const id = useId()
  const L = formatValue ? 64 : 40 // wider gutter for formatted (e.g. ₹12.5L) tick labels
  const max = niceMax(Math.max(0, ...data.flatMap((d) => d.values)))
  // Round tick steps: 2·10^n splits into 4 (0.5 steps), every other nice max into 5 (0.2 / 0.5 / 1 / 2 steps).
  const mant = max / Math.pow(10, Math.floor(Math.log10(max)))
  const ticks = Math.abs(mant - 2) < 1e-9 ? 4 : 5
  const H = height, plotH = H - TOP - BOT
  const y = (v: number) => TOP + plotH - (v / max) * plotH
  const groupW = (W - L - R) / Math.max(1, data.length)
  const barW = Math.min(34, (groupW * 0.8) / Math.max(1, series.length))
  const showVals = data.length * series.length <= 30
  const fmt = formatValue ?? ((v: number) => v.toFixed(decimals))
  const tick = formatValue ?? ((v: number) => String(+v.toFixed(2)))
  return (
    <div>
      <div className="legend">
        {series.map((s) => (
          <span key={s.name}><i className={`sw ${SW[s.tone]}`} />{s.name}</span>
        ))}
        {unit ? <span className="muted">{unit}</span> : null}
      </div>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={id}>
        <title id={id}>{title}</title>
        {Array.from({ length: ticks + 1 }, (_, i) => {
          const v = (max / ticks) * i
          const yy = y(v)
          return (
            <g key={i}>
              <line className="grid" x1={L} x2={W - R} y1={yy} y2={yy} />
              <text className="axis" x={L - 8} y={yy + 4} textAnchor="end">{tick(v)}</text>
            </g>
          )
        })}
        {data.map((d, gi) => {
          const gx = L + gi * groupW + groupW / 2
          const x0 = gx - (barW * series.length) / 2
          return (
            <g key={d.label + gi}>
              {series.map((s, si) => {
                const v = d.values[si] ?? 0
                const bx = x0 + si * barW
                const by = y(v)
                return (
                  <g key={s.name}>
                    <rect className={BAR[s.tone]} x={bx} y={by} width={barW - 2} height={Math.max(0, TOP + plotH - by)} rx={2}>
                      <title>{`${d.label}: ${fmt(v)}${unit ? ` ${unit}` : ''} ${s.name.toLowerCase()}`}</title>
                    </rect>
                    {showVals ? <text className="val" x={bx + (barW - 2) / 2} y={by - 5} textAnchor="middle">{fmt(v)}</text> : null}
                  </g>
                )
              })}
              <text className="axis" x={gx} y={H - 12} textAnchor="middle">{d.label}</text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
