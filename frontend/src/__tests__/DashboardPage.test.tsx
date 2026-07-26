import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { mockEntitlements, resetEntitlements, setFree } from "./entitlementsStub"

const mockGetToken = vi.fn().mockResolvedValue("test-token")

vi.mock("@/hooks/useEntitlements", () => ({
  useEntitlements: () => mockEntitlements,
}))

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
  {
    id: "acc_2",
    enrollment_id: "enr_2",
    institution: { id: "inst_2", name: "American Express" },
    name: "Platinum Card",
    type: "credit",
    subtype: "credit_card",
    currency: "USD",
    last_four: "2416",
    status: "open",
  },
]

const mockBalances = [
  {
    account_id: "acc_1",
    available: "1200.50",
    ledger: "1250.00",
    updated_at: "2026-03-02T14:30:00Z",
  },
  {
    account_id: "acc_2",
    available: "9000.00",
    ledger: "2416.00",
    updated_at: "2026-03-02T14:30:00Z",
  },
]

const mockTransactions = [
  {
    id: "txn_1",
    account_id: "acc_1",
    date: "2026-03-01",
    description: "Coffee Shop",
    amount: "-4.50",
    status: "posted",
    type: "card_payment",
    category: "food",
    details: { processing_status: "complete", category: "food" },
  },
]

function jsonRes(data: unknown) {
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data) })
}

function renderPage() {
  return render(
    <MemoryRouter>
      <DashboardPage />
    </MemoryRouter>,
  )
}

describe("DashboardPage", () => {
  beforeEach(() => {
    resetEntitlements()
    mockFetch.mockReset()
  })

  it("shows skeletons while loading accounts", () => {
    mockFetch.mockReturnValue(new Promise(() => {}))
    const { container } = renderPage()
    expect(container.querySelectorAll('[data-slot="skeleton"]').length).toBeGreaterThan(0)
    expect(screen.queryByText(/loading/i)).not.toBeInTheDocument()
  })

  it("renders grouped accounts, cash/card summary, and auto-selects the first account", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/transactions")) return jsonRes(mockTransactions)
      if (url.includes("/banking/balances")) return jsonRes(mockBalances)
      if (url.includes("/banking/accounts")) return jsonRes(mockAccounts)
      return jsonRes([])
    })

    renderPage()

    await waitFor(() => {
      expect(screen.getByText("Everyday Checking")).toBeInTheDocument()
    })

    // Institution group headers.
    expect(screen.getByText("Chase")).toBeInTheDocument()
    expect(screen.getByText("American Express")).toBeInTheDocument()

    // Honest cash/card split in the summary tiles.
    expect(screen.getByText("Cash")).toBeInTheDocument()
    expect(screen.getByText("Card balances")).toBeInTheDocument()

    // First account is auto-selected, so its transactions load without a click.
    await waitFor(() => {
      expect(screen.getByText("Coffee Shop")).toBeInTheDocument()
    })
    expect(screen.getByText(/Available/)).toBeInTheDocument()
    expect(screen.getByText(/Updated/)).toHaveTextContent("3/2/2026")
  })

  it("shows an empty state with a connect link when there are no accounts", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/banking/balances")) return jsonRes([])
      if (url.includes("/banking/accounts")) return jsonRes([])
      return jsonRes([])
    })

    renderPage()

    await waitFor(() => {
      expect(screen.getByText(/No accounts yet/)).toBeInTheDocument()
    })
    const connect = screen.getByRole("button", { name: /Connect a bank/ })
    expect(connect).toHaveAttribute("href", "/settings/connections")
  })

  it("shows a recoverable error state that refetches on retry", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/banking/accounts") && !url.includes("/transactions")) {
        return Promise.resolve({
          ok: false,
          status: 500,
          text: () => Promise.resolve("Internal Server Error"),
        })
      }
      return jsonRes([])
    })

    renderPage()

    await waitFor(() => {
      expect(screen.getByText("Couldn't load accounts")).toBeInTheDocument()
    })

    const accountCalls = () =>
      mockFetch.mock.calls.filter(
        (c) =>
          String(c[0]).includes("/banking/accounts") && !String(c[0]).includes("/transactions"),
      ).length
    const before = accountCalls()
    await userEvent.click(screen.getByRole("button", { name: /try again/i }))
    await waitFor(() => expect(accountCalls()).toBeGreaterThan(before))
  })
})

describe("frozen-data notice", () => {
  const seedAccounts = () =>
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/transactions")) return jsonRes(mockTransactions)
      if (url.includes("/banking/balances")) return jsonRes(mockBalances)
      if (url.includes("/banking/accounts")) return jsonRes(mockAccounts)
      return jsonRes([])
    })

  beforeEach(() => {
    resetEntitlements()
    mockFetch.mockReset()
  })

  it("warns a free user that their balances stopped updating", async () => {
    setFree()
    seedAccounts()
    renderPage()

    expect(
      await screen.findByText(/stopped updating when your Pro access ended/i),
    ).toBeInTheDocument()
  })

  it("stays quiet for a Pro user", async () => {
    seedAccounts()
    renderPage()

    await screen.findByText("Everyday Checking")
    expect(screen.queryByText(/stopped updating/i)).not.toBeInTheDocument()
  })

  it("does not nag a free user who has no accounts to be stale", async () => {
    setFree()
    mockFetch.mockImplementation(() => jsonRes([]))
    renderPage()

    await waitFor(() => expect(screen.getByText(/No accounts yet/i)).toBeInTheDocument())
    expect(screen.queryByText(/stopped updating/i)).not.toBeInTheDocument()
  })
})
