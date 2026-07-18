import { act, renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockGetToken = vi.fn().mockResolvedValue("test-token")
// Hoisted so the vi.mock factory (also hoisted) can reference it.
const { settings } = vi.hoisted(() => ({
  settings: { environment: "sandbox" as "sandbox" | "production" },
}))

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken }),
}))

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => ({ environment: settings.environment }),
}))

const mockFetch = vi.fn()
global.fetch = mockFetch

import { useApi } from "@/hooks/useApi"

describe("useApi", () => {
  beforeEach(() => {
    mockFetch.mockReset()
    mockGetToken.mockResolvedValue("test-token")
    settings.environment = "sandbox"
  })

  it("fetches data successfully", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ id: 1, name: "test" }),
    })

    const { result } = renderHook(() => useApi("/test"))

    await waitFor(() => {
      expect(result.current.data).toEqual({ id: 1, name: "test" })
    })
    expect(result.current.loading).toBe(false)
    expect(result.current.error).toBeNull()
  })

  it("does not fetch when path is null", () => {
    const { result } = renderHook(() => useApi(null))
    expect(result.current.data).toBeNull()
    expect(result.current.loading).toBe(false)
  })

  it("sets error on failure", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 500,
      text: () => Promise.resolve("Server Error"),
    })

    const { result } = renderHook(() => useApi("/test"))

    await waitFor(() => {
      expect(result.current.error).toBe("API error 500: Server Error")
    })
    expect(result.current.data).toBeNull()
  })

  it("sets error when not authenticated", async () => {
    mockGetToken.mockResolvedValue(null)

    const { result } = renderHook(() => useApi("/test"))

    await waitFor(() => {
      expect(result.current.error).toBe("Not authenticated")
    })
  })

  it("re-runs the request when refetch is called", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ ok: true }),
    })

    const { result } = renderHook(() => useApi("/test"))
    await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(1))

    await act(async () => {
      await result.current.refetch()
    })
    expect(mockFetch).toHaveBeenCalledTimes(2)
  })

  it("includes the active environment and refetches when it changes", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ ok: true }),
    })

    const { rerender } = renderHook(() => useApi("/test"))
    await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(1))

    settings.environment = "production"
    rerender()
    await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(2))

    const urls = mockFetch.mock.calls.map((c) => c[0] as string)
    expect(urls[0]).toContain("_env=sandbox")
    expect(urls[1]).toContain("_env=production")
  })
})
