import { render, screen } from "@testing-library/react"
import type { ReactNode } from "react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockHas = vi.fn()
const mockUseSubscription = vi.fn()

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ has: mockHas, isLoaded: true }),
}))

vi.mock("@clerk/clerk-react/experimental", () => ({
  useSubscription: () => mockUseSubscription(),
  CheckoutButton: ({ children }: { children: ReactNode }) => (
    <div data-testid="checkout">{children}</div>
  ),
  SubscriptionDetailsButton: ({ children }: { children: ReactNode }) => (
    <div data-testid="subscription-details">{children}</div>
  ),
}))

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => ({ setEnvironment: vi.fn() }),
}))

import { SubscriptionPage } from "@/pages/SubscriptionPage"

describe("SubscriptionPage", () => {
  beforeEach(() => {
    mockHas.mockReset()
    mockUseSubscription.mockReset()
  })

  it("shows loading state", () => {
    mockHas.mockReturnValue(false)
    mockUseSubscription.mockReturnValue({
      data: null,
      isLoading: true,
      error: null,
      revalidate: vi.fn(),
    })
    render(<SubscriptionPage />)
    expect(screen.getByText("Loading...")).toBeInTheDocument()
  })

  it("shows error state with retry", () => {
    mockHas.mockReturnValue(false)
    mockUseSubscription.mockReturnValue({
      data: null,
      isLoading: false,
      error: new Error("boom"),
      revalidate: vi.fn(),
    })
    render(<SubscriptionPage />)
    expect(screen.getByText("Failed to load subscription")).toBeInTheDocument()
    expect(screen.getByText("boom")).toBeInTheDocument()
    expect(screen.getByText("Try again")).toBeInTheDocument()
  })

  it("free user sees the upgrade path", () => {
    mockHas.mockReturnValue(false)
    mockUseSubscription.mockReturnValue({
      data: null,
      isLoading: false,
      error: null,
      revalidate: vi.fn(),
    })
    render(<SubscriptionPage />)
    expect(screen.getByText("Free")).toBeInTheDocument()
    expect(screen.getByText("Upgrade to Pro")).toBeInTheDocument()
    expect(screen.getByTestId("checkout")).toBeInTheDocument()
  })

  it("pro user sees plan details and next payment", () => {
    mockHas.mockReturnValue(true)
    mockUseSubscription.mockReturnValue({
      data: {
        status: "active",
        activeAt: new Date("2026-01-01"),
        nextPayment: { amount: { amountFormatted: "$9.00" }, date: new Date("2026-07-01") },
        pastDueAt: null,
      },
      isLoading: false,
      error: null,
      revalidate: vi.fn(),
    })
    render(<SubscriptionPage />)
    expect(screen.getByText("Active")).toBeInTheDocument()
    expect(screen.getByText("$9.00")).toBeInTheDocument()
    expect(screen.getByText("Manage subscription")).toBeInTheDocument()
  })

  it("pro user past due shows a warning", () => {
    mockHas.mockReturnValue(true)
    mockUseSubscription.mockReturnValue({
      data: {
        status: "past_due",
        activeAt: new Date("2026-01-01"),
        nextPayment: null,
        pastDueAt: new Date("2026-06-01"),
      },
      isLoading: false,
      error: null,
      revalidate: vi.fn(),
    })
    render(<SubscriptionPage />)
    expect(screen.getByText(/past due/i)).toBeInTheDocument()
  })
})
