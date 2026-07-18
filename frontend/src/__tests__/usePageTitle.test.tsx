import { renderHook } from "@testing-library/react"
import { afterEach, describe, expect, it } from "vitest"
import { usePageTitle } from "@/hooks/usePageTitle"

describe("usePageTitle", () => {
  afterEach(() => {
    document.title = ""
  })

  it("suffixes the page label with the app name", () => {
    renderHook(() => usePageTitle("Accounts"))
    expect(document.title).toBe("Accounts · Financier")
  })

  it("falls back to the bare app name when no label is given", () => {
    renderHook(() => usePageTitle(null))
    expect(document.title).toBe("Financier")
  })

  it("updates when the label changes", () => {
    const { rerender } = renderHook(({ title }) => usePageTitle(title), {
      initialProps: { title: "New conversation" as string | null },
    })
    expect(document.title).toBe("New conversation · Financier")
    rerender({ title: "Spending in June" })
    expect(document.title).toBe("Spending in June · Financier")
  })
})
