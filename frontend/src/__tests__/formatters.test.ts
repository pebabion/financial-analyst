import { describe, expect, it } from "vitest"
import { formatCurrency, formatDate, formatLedgerDate, formatRelativeTime } from "@/lib/formatters"

describe("formatCurrency", () => {
  it("formats positive amounts", () => {
    expect(formatCurrency(1234.56)).toMatch(/1,234\.56/)
  })

  it("formats negative amounts", () => {
    expect(formatCurrency(-50)).toMatch(/50\.00/)
  })

  it("handles null/undefined", () => {
    expect(formatCurrency(null as unknown as number)).toBeDefined()
  })
})

describe("formatDate", () => {
  it("spells the month out instead of a numeric locale date", () => {
    expect(formatDate("2026-03-14T12:00:00Z")).toBe("Mar 14, 2026")
  })

  it("returns dash for null and passes through unparseable input", () => {
    expect(formatDate(null)).toBe("—")
    expect(formatDate("not a date")).toBe("not a date")
  })
})

describe("formatRelativeTime", () => {
  const now = new Date("2026-07-28T12:00:00Z")
  const ago = (minutes: number) => new Date(now.getTime() - minutes * 60_000).toISOString()

  it("counts minutes, then hours", () => {
    expect(formatRelativeTime(ago(0), now)).toBe("just now")
    expect(formatRelativeTime(ago(12), now)).toBe("12 min ago")
    expect(formatRelativeTime(ago(185), now)).toBe("3 hr ago")
  })

  it("names yesterday with its time, then falls back to a date", () => {
    expect(formatRelativeTime(ago(30 * 60), now)).toMatch(/^yesterday at \d{1,2}:\d{2}/)
    expect(formatRelativeTime("2026-07-01T12:00:00Z", now)).toBe("Jul 1")
  })

  it("returns dash for null and passes through unparseable input", () => {
    expect(formatRelativeTime(null)).toBe("—")
    expect(formatRelativeTime("not a date")).toBe("not a date")
  })
})

describe("formatLedgerDate", () => {
  const now = new Date(2026, 6, 28) // 2026-07-28

  it("drops the year for the current year", () => {
    expect(formatLedgerDate("2026-03-01", now)).toBe("Mar 1")
  })

  it("keeps the year for any other year", () => {
    expect(formatLedgerDate("2025-12-31", now)).toBe("Dec 31, 2025")
  })

  it("reads a date-only string as a local date, not UTC midnight", () => {
    // "2026-03-01" parsed by `new Date` is UTC midnight, which is Feb 28 in
    // every timezone west of Greenwich — a whole day off in the ledger.
    expect(formatLedgerDate("2026-03-01", now)).toBe("Mar 1")
  })

  it("still formats a full timestamp", () => {
    expect(formatLedgerDate("2026-03-01T18:00:00Z", now)).toMatch(/Mar 1|Mar 2/)
  })

  it("returns dash for null and passes through unparseable input", () => {
    expect(formatLedgerDate(null)).toBe("—")
    expect(formatLedgerDate("not a date")).toBe("not a date")
  })
})
