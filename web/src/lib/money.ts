// Money helpers. All amounts are integer paise (1 rupee = 100 paise); never floats.
const rupeeFmt = new Intl.NumberFormat('en-IN')

export interface FormatOpts {
  symbol?: boolean // prefix ₹ (default true)
  decimals?: boolean // always show .00 (default true)
}

function toBig(paise: number | string): bigint {
  if (typeof paise === 'number') {
    if (!Number.isFinite(paise)) throw new RangeError('paise must be finite')
    return BigInt(Math.trunc(paise))
  }
  const t = paise.trim()
  if (!/^-?\d+$/.test(t)) throw new RangeError('paise must be an integer string')
  return BigInt(t)
}

// 12345600 -> "₹1,23,456.00". Rupee / paise split uses integer (BigInt) math.
export function formatPaise(paise: number | string, opts: FormatOpts = {}): string {
  const { symbol = true, decimals = true } = opts
  const v = toBig(paise)
  const neg = v < 0n
  const abs = neg ? -v : v
  const rupees = abs / 100n
  const ps = Number(abs % 100n)
  const r = rupeeFmt.format(rupees)
  const frac = decimals || ps !== 0 ? `.${String(ps).padStart(2, '0')}` : ''
  return `${neg ? '-' : ''}${symbol ? '₹' : ''}${r}${frac}`
}

// "1,234.5" / "₹ 1234" -> integer paise. null when empty, negative, non-numeric or > 2 decimals.
export function parseRupees(text: string): number | null {
  const t = text.replace(/[₹\s,]/g, '')
  const m = /^(\d*)(?:\.(\d{1,2}))?$/.exec(t)
  if (!m || (m[1] === '' && m[2] === undefined)) return null
  const n = Number(m[1] || '0') * 100 + Number((m[2] ?? '').padEnd(2, '0') || '0')
  return Number.isSafeInteger(n) ? n : null
}

export function sumPaise(values: Array<number | string | null | undefined>): number {
  let s = 0n
  for (const v of values) if (v != null && v !== '') s += toBig(v)
  return Number(s)
}

// Compact en-IN rupees for chart axes and labels only (12500000 paise -> "₹1.25L"). Display-only: the
// rupee part comes from integer math; Intl only abbreviates it. Exact amounts always use formatPaise.
const compactFmt = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', notation: 'compact', maximumFractionDigits: 2 })
export function formatPaiseCompact(paise: number | string): string {
  const v = toBig(typeof paise === 'number' ? Math.round(paise) : paise)
  return compactFmt.format(Number(v / 100n))
}
