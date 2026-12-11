import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { mockEntitlements, resetEntitlements, setFree } from "./entitlementsStub"
import { ShellHarness } from "./shellHarness"

const mockGetToken = vi.fn().mockResolvedValue("test-token")

vi.mock("@/hooks/useEntitlements", () => ({
  useEntitlements: () => mockEntitlements,
}))

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken }),
  // The rail footer carries the account menu.
  useUser: () => ({
    user: {
      fullName: "Test User",
      imageUrl: "https://example.com/avatar.png",
      primaryEmailAddress: { emailAddress: "test@example.com" },
    },
  }),
  useClerk: () => ({ signOut: vi.fn() }),
}))

const mockFetch = vi.fn()
global.fetch = mockFetch

import { AccountsPage } from "@/pages/AccountsPage"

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

const mockCardTransactions = [
  {
    id: "txn_2",
    account_id: "acc_2",
    date: "2026-03-02",
    description: "Airline Ticket",
    amount: "-320.00",
    status: "posted",
    type: "card_payment",
    category: "travel",
    details: { processing_status: "complete", category: "travel" },
  },
]

function jsonRes(data: unknown) {
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data) })
}

function seedAccounts() {
  mockFetch.mockImplementation((url: string) => {
    if (url.includes("/acc_2/transactions")) return jsonRes(mockCardTransactions)
    if (url.includes("/transactions")) return jsonRes(mockTransactions)
    if (url.includes("/banking/balances")) return jsonRes(mockBalances)
    if (url.includes("/banking/accounts")) return jsonRes(mockAccounts)
    return jsonRes([])
  })
}

function renderPage(path = "/accounts") {
  return render(
    <ShellHarness initialEntries={[path]}>
      <AccountsPage />
    </ShellHarness>,
  )
}

/** The open account's name, as shown by the main pane (not the rail). */
function openAccountHeading() {
  return screen.getByRole("heading", { level: 1 })
}

/** The rail section the page portals into the shell. */
function rail() {
  return screen.getByTestId("rail-slot")
}

describe("AccountsPage", () => {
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

  it("renders the account rail, portfolio summary, and opens the first account", async () => {
    seedAccounts()
    renderPage()

    await waitFor(() => {
      expect(within(rail()).getByText("Everyday Checking")).toBeInTheDocument()
    })

    // Institution group headers live in the rail.
    expect(within(rail()).getByText("Chase")).toBeInTheDocument()
    expect(within(rail()).getByText("American Express")).toBeInTheDocument()
    expect(within(rail()).getByRole("button", { name: /Everyday Checking/ })).toHaveAttribute(
      "aria-current",
      "true",
    )

    // The totals belong to the list, so they sit with it in the rail: cash
    // held, debt owed as a positive magnitude, and the net of the two.
    const summary = within(within(rail()).getByRole("region", { name: "All accounts" }))
    expect(summary.getByText("Net worth")).toBeInTheDocument()
    expect(summary.getByText("Cash")).toBeInTheDocument()
    // Debt is shown as a magnitude, not "-$2,416.00".
    expect(summary.getByText("Owed").parentElement).toHaveTextContent("$2,416.00")
    expect(summary.getByText("-$1,215.50")).toHaveClass("text-negative")

    // The first account is open by default, so transactions load without a click.
    await waitFor(() => {
      expect(screen.getByText("Coffee Shop")).toBeInTheDocument()
    })
    expect(openAccountHeading()).toHaveTextContent("Everyday Checking")
    // The open account leads with its own figures, in plain words.
    expect(screen.getByText("Available").nextElementSibling).toHaveTextContent("$1,200.50")
    expect(screen.getByText("Current balance").nextElementSibling).toHaveTextContent("$1,250.00")
    expect(screen.getByText(/^Updated/)).toHaveTextContent("Mar 2")
  })

  it("keeps the account identifier legible instead of truncating it away", async () => {
    seedAccounts()
    renderPage()

    await waitFor(() => {
      expect(within(rail()).getByText("Everyday Checking")).toBeInTheDocument()
    })
    // Type and last four sit on their own line, so a long account name can
    // truncate without taking the only distinguishing detail with it.
    expect(within(rail()).getByText("Checking ···· 1234")).toBeInTheDocument()
    expect(within(rail()).getByText("Credit card ···· 2416")).toBeInTheDocument()
  })

  it("opens the account named in the URL", async () => {
    seedAccounts()
    renderPage("/accounts?account=acc_2")

    await waitFor(() => expect(openAccountHeading()).toHaveTextContent("Platinum Card"))
    expect(await screen.findByText("Airline Ticket")).toBeInTheDocument()
  })

  it("leads a card with what is owed, as a magnitude", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/transactions")) return jsonRes(mockCardTransactions)
      if (url.includes("/banking/balances")) {
        return jsonRes([{ ...mockBalances[1], available: null, ledger: "-2416.00" }])
      }
      if (url.includes("/banking/accounts")) return jsonRes(mockAccounts)
      return jsonRes([])
    })
    renderPage("/accounts?account=acc_2")

    const label = await screen.findByText("Balance owed")
    expect(label.nextElementSibling).toHaveTextContent("$2,416.00")
    expect(label.nextElementSibling).not.toHaveTextContent("-")
    // A card has no "available" figure worth showing when the bank sends none.
    expect(screen.queryByText("Available credit")).not.toBeInTheDocument()
  })

  it("falls back to the first account when the URL names an unknown one", async () => {
    seedAccounts()
    renderPage("/accounts?account=acc_gone")

    await waitFor(() => expect(openAccountHeading()).toHaveTextContent("Everyday Checking"))
  })

  it("switches accounts from the rail", async () => {
    seedAccounts()
    renderPage()

    await waitFor(() => {
      expect(within(rail()).getByRole("button", { name: /Platinum Card/ })).toBeInTheDocument()
    })
    await userEvent.click(within(rail()).getByRole("button", { name: /Platinum Card/ }))

    await waitFor(() => expect(openAccountHeading()).toHaveTextContent("Platinum Card"))
    expect(await screen.findByText("Airline Ticket")).toBeInTheDocument()
  })

  it("shows an empty state with a connect link when there are no accounts", async () => {
    mockFetch.mockImplementation(() => jsonRes([]))
    renderPage()

    await waitFor(() => {
      expect(screen.getByText(/No accounts yet/)).toBeInTheDocument()
    })
    // Both routes out of an empty module: the rail's "+" and the empty state.
    expect(within(rail()).getByRole("link", { name: "Connect a bank" })).toHaveAttribute(
      "href",
      "/settings/connections",
    )
    expect(screen.getByRole("button", { name: "Connect a bank" })).toHaveAttribute(
      "href",
      "/settings/connections",
    )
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

    await screen.findByText("Coffee Shop")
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
