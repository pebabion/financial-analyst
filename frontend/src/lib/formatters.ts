const currencyFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
})

export function formatCurrency(value: string | number) {
  return currencyFormatter.format(Number(value))
}

/** Calendar date for prose and lists: "Aug 13, 2026" — never a locale numeric date. */
export function formatDate(iso: string | null) {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return dayMonthYearFormatter.format(d)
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

const timeFormatter = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit" })

/**
 * How long ago something happened, in the words a person would use: "just now",
 * "12 min ago", "3 hr ago", "yesterday at 4:10 PM", then a plain date. A balance
 * stamped "12/11/2026, 7:53:12 AM" makes the reader do the subtraction; the
 * question they have is only "is this fresh?".
 */
export function formatRelativeTime(iso: string | null, now: Date = new Date()) {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const minutes = Math.floor((now.getTime() - d.getTime()) / 60_000)
  if (minutes < 1) return "just now"
  if (minutes < 60) return `${minutes} min ago`
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} hr ago`
  if (minutes < 48 * 60) return `yesterday at ${timeFormatter.format(d)}`
  return formatLedgerDate(iso, now)
}
