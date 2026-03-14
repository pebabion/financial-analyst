import { describe, expect, it } from "vitest"
import { formatCurrency, formatDate, formatDateTime } from "@/lib/formatters"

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
