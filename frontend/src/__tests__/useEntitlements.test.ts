import { renderHook } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

let mockHas: ((p: { plan: string }) => boolean) | undefined
let mockAuthLoaded = true

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ has: mockHas, isLoaded: mockAuthLoaded }),
}))

interface StubItem {
  plan: { slug: string }
  status: string
  isFreeTrial: boolean
  periodEnd: Date | null
}

let mockSubscription: {
  subscriptionItems: StubItem[]
  eligibleForFreeTrial: boolean
} | null = null
let mockSubLoading = false

vi.mock("@clerk/clerk-react/experimental", () => ({
  useSubscription: () => ({ data: mockSubscription, isLoading: mockSubLoading }),
}))

import { useEntitlements } from "@/hooks/useEntitlements"

const DAY = 24 * 60 * 60 * 1000

function proItem(overrides: Partial<StubItem> = {}): StubItem {
  return {
    plan: { slug: "pro" },
    status: "active",
    isFreeTrial: false,
    periodEnd: null,
    ...overrides,
  }
}

beforeEach(() => {
  mockHas = () => false
  mockAuthLoaded = true
  mockSubscription = null
  mockSubLoading = false
  vi.useRealTimers()
})

afterEach(() => {
  vi.useRealTimers()
})

describe("useEntitlements", () => {
  it("reports a paying user as Pro but not trialing", () => {
    mockHas = ({ plan }) => plan === "pro"
    mockSubscription = { subscriptionItems: [proItem()], eligibleForFreeTrial: false }

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.isPro).toBe(true)
    expect(result.current.isTrialing).toBe(false)
    expect(result.current.canStartTrial).toBe(false)
  })

  it("reports a trialing user as Pro — the backend gate sees no difference", () => {
    mockHas = ({ plan }) => plan === "pro"
    mockSubscription = {
      subscriptionItems: [proItem({ isFreeTrial: true })],
      eligibleForFreeTrial: false,
    }

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.isPro).toBe(true)
    expect(result.current.isTrialing).toBe(true)
  })

  it("counts whole days left in the trial", () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date("2026-07-25T00:00:00Z"))
    mockHas = ({ plan }) => plan === "pro"
    mockSubscription = {
      subscriptionItems: [
        proItem({ isFreeTrial: true, periodEnd: new Date("2026-08-01T00:00:00Z") }),
      ],
      eligibleForFreeTrial: false,
    }

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.trialDaysRemaining).toBe(7)
  })

  it("floors an already-expired trial at zero rather than going negative", () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date("2026-07-25T00:00:00Z"))
    mockHas = ({ plan }) => plan === "pro"
    mockSubscription = {
      subscriptionItems: [
        proItem({ isFreeTrial: true, periodEnd: new Date(Date.now() - 3 * DAY) }),
      ],
      eligibleForFreeTrial: false,
    }

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.trialDaysRemaining).toBe(0)
  })

  it("offers the trial only to someone Clerk says is eligible", () => {
    mockSubscription = { subscriptionItems: [], eligibleForFreeTrial: true }

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.isPro).toBe(false)
    expect(result.current.canStartTrial).toBe(true)
  })

  it("never offers a trial to someone already on Pro", () => {
    mockHas = ({ plan }) => plan === "pro"
    mockSubscription = { subscriptionItems: [proItem()], eligibleForFreeTrial: true }

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.canStartTrial).toBe(false)
  })

  it("ignores a non-active pro item", () => {
    /** An ended subscription must not read as an active trial. */
    mockHas = () => false
    mockSubscription = {
      subscriptionItems: [proItem({ status: "ended", isFreeTrial: true })],
      eligibleForFreeTrial: false,
    }

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.isTrialing).toBe(false)
    expect(result.current.trialEndsAt).toBeNull()
  })

  it("ignores items for other plans", () => {
    mockHas = () => false
    mockSubscription = {
      subscriptionItems: [proItem({ plan: { slug: "free" }, isFreeTrial: true })],
      eligibleForFreeTrial: false,
    }

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.isTrialing).toBe(false)
  })

  it("is not loaded until both auth and the subscription have settled", () => {
    mockSubLoading = true
    expect(renderHook(() => useEntitlements()).result.current.isLoaded).toBe(false)

    mockSubLoading = false
    mockAuthLoaded = false
    expect(renderHook(() => useEntitlements()).result.current.isLoaded).toBe(false)

    mockAuthLoaded = true
    expect(renderHook(() => useEntitlements()).result.current.isLoaded).toBe(true)
  })

  it("is not Pro while auth is still loading", () => {
    /** Guessing Pro early would flash paid UI at a free user, and guessing
     * free would flash the paywall at a subscriber — callers gate on isLoaded. */
    mockAuthLoaded = false
    mockHas = ({ plan }) => plan === "pro"

    expect(renderHook(() => useEntitlements()).result.current.isPro).toBe(false)
  })

  it("survives a missing subscription (billing not configured)", () => {
    mockSubscription = null

    const { result } = renderHook(() => useEntitlements())

    expect(result.current.isPro).toBe(false)
    expect(result.current.isTrialing).toBe(false)
    expect(result.current.canStartTrial).toBe(false)
  })
})
