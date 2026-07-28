import { describe, expect, it } from "vitest"
import { formatCurrency, formatDate, formatDateTime, formatLedgerDate } from "@/lib/formatters"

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
  it("formats ISO date string", () => {
    const result = formatDate("2026-03-14T12:00:00Z")
    expect(result).toBeTruthy()
    expect(typeof result).toBe("string")
  })

  it("returns dash for null", () => {
    expect(formatDate(null as unknown as string)).toBe("—")
  })
})

describe("formatDateTime", () => {
  it("formats ISO datetime string", () => {
    const result = formatDateTime("2026-03-14T12:30:00Z")
    expect(result).toBeTruthy()
    expect(typeof result).toBe("string")
  })

  it("returns dash for null", () => {
    expect(formatDateTime(null as unknown as string)).toBe("—")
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
