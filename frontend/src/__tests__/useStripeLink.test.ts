import { act, renderHook } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: async () => "test-token" }),
}))

const mockCollect = vi.fn()
vi.mock("@stripe/stripe-js", () => ({
  loadStripe: async () => ({ collectFinancialConnectionsAccounts: mockCollect }),
}))

const mockApiFetch = vi.fn()
vi.mock("@/lib/api", () => ({
  apiFetch: (...args: unknown[]) => mockApiFetch(...args),
}))

vi.stubEnv("VITE_STRIPE_PUBLISHABLE_KEY", "pk_test_x")

import { useStripeLink } from "@/hooks/useStripeLink"

describe("useStripeLink", () => {
  beforeEach(() => {
    mockCollect.mockReset()
    mockApiFetch.mockReset()
    mockApiFetch.mockResolvedValue({ id: "fcsess_1", client_secret: "fcsess_1_secret" })
  })

  it("mints a session, collects accounts, and completes the link", async () => {
    const onSuccess = vi.fn()
    mockCollect.mockResolvedValue({
      financialConnectionsSession: { accounts: [{ id: "fca_1" }] },
    })
    const { result } = renderHook(() => useStripeLink(onSuccess))

    await act(async () => {
      await result.current.open()
    })

    expect(mockApiFetch).toHaveBeenCalledWith(
      "/stripe/link-session",
      "test-token",
      expect.objectContaining({ method: "POST" }),
    )
    expect(mockCollect).toHaveBeenCalledWith({ clientSecret: "fcsess_1_secret" })
    expect(mockApiFetch).toHaveBeenCalledWith(
      "/stripe/link-session/complete",
      "test-token",
      expect.objectContaining({ body: JSON.stringify({ session_id: "fcsess_1" }) }),
    )
    expect(onSuccess).toHaveBeenCalled()
    expect(result.current.linking).toBe(false)
  })

  it("targets the existing app connection when reconnecting", async () => {
    mockCollect.mockResolvedValue({
      financialConnectionsSession: { accounts: [{ id: "fca_replacement" }] },
    })
    const { result } = renderHook(() => useStripeLink())

    await act(async () => {
      await result.current.open("enr_existing")
    })

    expect(mockApiFetch).toHaveBeenCalledWith("/stripe/link-session", "test-token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enrollment_id: "enr_existing" }),
    })
  })

  it("no-ops without calling the API when the publishable key is missing", async () => {
    vi.stubEnv("VITE_STRIPE_PUBLISHABLE_KEY", "")
    const { result } = renderHook(() => useStripeLink())
    await act(async () => {
      await result.current.open()
    })
    expect(mockApiFetch).not.toHaveBeenCalled()
    vi.stubEnv("VITE_STRIPE_PUBLISHABLE_KEY", "pk_test_x")
  })

  it("does not complete when the user closes the modal without linking", async () => {
    const onSuccess = vi.fn()
    mockCollect.mockResolvedValue({ financialConnectionsSession: { accounts: [] } })
    const { result } = renderHook(() => useStripeLink(onSuccess))

    await act(async () => {
      await result.current.open()
    })

    const completeCalls = mockApiFetch.mock.calls.filter(
      (c) => c[0] === "/stripe/link-session/complete",
    )
    expect(completeCalls).toHaveLength(0)
    expect(onSuccess).not.toHaveBeenCalled()
  })

  it("surfaces Stripe modal errors without completing", async () => {
    mockCollect.mockResolvedValue({ error: { message: "link failed" } })
    const onSuccess = vi.fn()
    const { result } = renderHook(() => useStripeLink(onSuccess))

    await act(async () => {
      await result.current.open()
    })

    expect(onSuccess).not.toHaveBeenCalled()
    expect(result.current.linking).toBe(false)
  })
})
