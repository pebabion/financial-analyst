const currencyFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
})

export function formatCurrency(value: string | number) {
  return currencyFormatter.format(Number(value))
}

export function formatDate(iso: string | null) {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString()
}

const dayMonthFormatter = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" })
const dayMonthYearFormatter = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
})

/**
 * Compact date for dense ledgers: "Jul 23", with the year appended only when
 * it isn't the current one. Raw ISO in a transaction table is machine output —
 * every row repeats a four-digit year nobody is reading.
 */
export function formatLedgerDate(iso: string | null, now: Date = new Date()) {
  if (!iso) return "—"
  // Date-only strings ("2026-07-23") parse as UTC midnight, which lands on the
  // previous day west of Greenwich. Read the parts directly instead.
  const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  const d = parts
    ? new Date(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3]))
    : new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.getFullYear() === now.getFullYear()
    ? dayMonthFormatter.format(d)
    : dayMonthYearFormatter.format(d)
}

export function formatDateTime(iso: string | null) {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString()
}
