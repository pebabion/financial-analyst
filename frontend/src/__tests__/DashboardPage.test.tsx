import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockGetToken = vi.fn().mockResolvedValue("test-token")

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken }),
}))

const mockFetch = vi.fn()
global.fetch = mockFetch

import { DashboardPage } from "@/pages/DashboardPage"

const mockAccounts = [
  {
    id: "acc_1",
    enrollment_id: "enr_1",
    institution: { id: "inst_1", name: "Chase" },
    name: "Everyday Checking",
    type: "depository",
    subtype: "checking",
    currency: "USD",
    last_four: "1234",
    status: "open",
  },
]

describe("DashboardPage", () => {
  beforeEach(() => {
    mockFetch.mockReset()
  })

  it("shows skeletons while loading accounts", () => {
    mockFetch.mockReturnValue(new Promise(() => {}))
    const { container } = render(<DashboardPage />)
    expect(container.querySelectorAll('[data-slot="skeleton"]').length).toBeGreaterThan(0)
    expect(screen.queryByText(/loading/i)).not.toBeInTheDocument()
  })

  it("shows select prompt when no account selected", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve(mockAccounts),
    })

    render(<DashboardPage />)

    await waitFor(() => {
      expect(screen.getByText(/Everyday Checking/)).toBeInTheDocument()
    })
    expect(screen.getByText("Select an account to view details")).toBeInTheDocument()
  })

  it("fetches balance and transactions when account selected", async () => {
    const user = userEvent.setup()

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve(mockAccounts),
    })

    render(<DashboardPage />)

    await waitFor(() => {
      expect(screen.getByText(/Everyday Checking/)).toBeInTheDocument()
    })

    // Mock balance + transactions fetches
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ account_id: "acc_1", available: "500.00", ledger: "600.00" }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve([]),
      })

    await user.click(screen.getByText(/Everyday Checking/))

    await waitFor(() => {
      expect(screen.getByText("Balances")).toBeInTheDocument()
    })
  })

  it("shows error state", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 500,
      text: () => Promise.resolve("Internal Server Error"),
    })

    render(<DashboardPage />)

    await waitFor(() => {
      expect(screen.getByText(/Error:/)).toBeInTheDocument()
    })
  })
})
