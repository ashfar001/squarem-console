// h:mm for tables (F6); decimals only in charts.
export const hm = (secs: number) => {
  const m = Math.round(secs / 60)
  return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`
}
export const dec = (secs: number) => Math.round((secs / 3600) * 100) / 100
