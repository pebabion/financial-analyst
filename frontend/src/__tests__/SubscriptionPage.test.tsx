import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockHas = vi.fn()
const mockUseSubscription = vi.fn()
const mockSetEnvironment = vi.fn()

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ has: mockHas, isLoaded: true }),
}))

vi.mock("@clerk/clerk-react/experimental", () => ({
  useSubscription: () => mockUseSubscription(),
  // Wire the completion/cancel callbacks to a click so the handlers are exercised.
  CheckoutButton: ({
    children,
    onSubscriptionComplete,
  }: {
    children: ReactNode
    onSubscriptionComplete?: () => void
  }) => (
    <button type="button" data-testid="checkout" onClick={onSubscriptionComplete}>
      {children}
    </button>
  ),
  SubscriptionDetailsButton: ({
    children,
    onSubscriptionCancel,
  }: {
    children: ReactNode
    onSubscriptionCancel?: () => void
  }) => (
    <button type="button" data-testid="subscription-details" onClick={onSubscriptionCancel}>
      {children}
    </button>
  ),
}))

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => ({ setEnvironment: mockSetEnvironment }),
}))

import { SubscriptionPage } from "@/pages/SubscriptionPage"

describe("SubscriptionPage", () => {
  beforeEach(() => {
    mockHas.mockReset()
    mockUseSubscription.mockReset()
    mockSetEnvironment.mockReset()
  })

  it("shows loading state", () => {
    mockHas.mockReturnValue(false)
    mockUseSubscription.mockReturnValue({
      data: null,
      isLoading: true,
      error: null,
      revalidate: vi.fn(),
    })
    const { container } = render(<SubscriptionPage />)
    expect(container.querySelectorAll('[data-slot="skeleton"]').length).toBeGreaterThan(0)
    expect(screen.queryByText(/loading/i)).not.toBeInTheDocument()
  })

  it("shows error state with retry", async () => {
    mockHas.mockReturnValue(false)
    const revalidate = vi.fn()
    mockUseSubscription.mockReturnValue({
      data: null,
      isLoading: false,
      error: new Error("boom"),
      revalidate,
    })
    render(<SubscriptionPage />)
    expect(screen.getByText("Failed to load subscription")).toBeInTheDocument()
    expect(screen.getByText("boom")).toBeInTheDocument()
    await userEvent.click(screen.getByText("Try again"))
    expect(revalidate).toHaveBeenCalled()
  })

  it("free user sees the upgrade path", async () => {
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
    // Completing checkout flips the workspace to the live environment.
    await userEvent.click(screen.getByTestId("checkout"))
    expect(mockSetEnvironment).toHaveBeenCalledWith("production")
  })

  it("pro user sees plan details and next payment", async () => {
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
    // Cancelling drops the workspace back to demo data.
    await userEvent.click(screen.getByTestId("subscription-details"))
    expect(mockSetEnvironment).toHaveBeenCalledWith("sandbox")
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
