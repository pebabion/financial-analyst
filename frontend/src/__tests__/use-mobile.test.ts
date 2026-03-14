import { act, renderHook } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

describe("useIsMobile", () => {
  let changeHandler: (() => void) | null = null

  beforeEach(() => {
    changeHandler = null
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: false,
      media: query,
      addEventListener: (_: string, handler: () => void) => {
        changeHandler = handler
      },
      removeEventListener: vi.fn(),
    }))
  })

  it("returns false for desktop width", async () => {
    vi.stubGlobal("innerWidth", 1024)
    const { useIsMobile } = await import("@/hooks/use-mobile")
    const { result } = renderHook(() => useIsMobile())
    expect(result.current).toBe(false)
  })

  it("returns true for mobile width", async () => {
    vi.stubGlobal("innerWidth", 500)
    const { useIsMobile } = await import("@/hooks/use-mobile")
    const { result } = renderHook(() => useIsMobile())
    expect(result.current).toBe(true)
  })

  it("responds to resize", async () => {
    vi.stubGlobal("innerWidth", 1024)
    const { useIsMobile } = await import("@/hooks/use-mobile")
    const { result } = renderHook(() => useIsMobile())
    expect(result.current).toBe(false)

    act(() => {
      vi.stubGlobal("innerWidth", 500)
      changeHandler?.()
    })
    expect(result.current).toBe(true)
  })
})
