import { beforeEach, describe, expect, it, vi } from "vitest"

const mockFetch = vi.fn()
global.fetch = mockFetch

import { apiFetch } from "@/lib/api"

describe("apiFetch", () => {
  beforeEach(() => {
    mockFetch.mockReset()
  })

  it("adds authorization header", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ data: "test" }),
    })

    await apiFetch("/test", "my-token")

    expect(mockFetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/test",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer my-token" }),
      }),
    )
  })

  it("returns parsed json", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ id: 1 }),
    })

    const result = await apiFetch("/test", "token")
    expect(result).toEqual({ id: 1 })
  })

  it("returns undefined for 204 no content", async () => {
    mockFetch.mockResolvedValueOnce({ ok: true, status: 204 })

    const result = await apiFetch("/test", "token")
    expect(result).toBeUndefined()
  })

  it("throws on error response", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 500,
      text: () => Promise.resolve("Internal Server Error"),
    })

    await expect(apiFetch("/test", "token")).rejects.toThrow("API error 500")
  })

  it("passes custom init options", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({}),
    })

    await apiFetch("/test", "token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: '{"key":"value"}',
    })

    expect(mockFetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/test",
      expect.objectContaining({
        method: "POST",
        body: '{"key":"value"}',
      }),
    )
  })
})
