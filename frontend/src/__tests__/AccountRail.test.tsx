import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import type { Account, Balance } from "@/types/banking"

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({
    user: {
      fullName: "Test User",
      imageUrl: "https://example.com/avatar.png",
      primaryEmailAddress: { emailAddress: "test@example.com" },
    },
  }),
  useClerk: () => ({ signOut: vi.fn() }),
}))

import { AccountRail } from "@/components/accounts/AccountRail"

const accounts: Account[] = [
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
    enrollment_id: "enr_1",
    institution: { id: "inst_1", name: "Chase" },
    name: "Rainy Day Savings",
    type: "depository",
    subtype: "savings",
    currency: "USD",
    last_four: "5678",
    status: "open",
  },
  {
    id: "acc_3",
    enrollment_id: "enr_2",
    institution: { id: "inst_2", name: "American Express" },
    name: "Platinum Card",
    type: "credit",
    subtype: "credit_card",
    currency: "USD",
    last_four: "2416",
    status: "open",
  },
  {
    // No subtype — should fall back to the type.
    id: "acc_4",
    enrollment_id: "enr_2",
    institution: { id: "inst_2", name: "American Express" },
    name: "Auto Financing",
    type: "loan",
    subtype: "",
    currency: "USD",
    last_four: "9001",
    status: "open",
  },
  {
    // Neither type nor subtype — should render without a type label.
    id: "acc_5",
    enrollment_id: "enr_2",
    institution: { id: "inst_2", name: "American Express" },
    name: "Mystery Account",
    type: "",
    subtype: "",
    currency: "USD",
    last_four: "0000",
    status: "open",
  },
]

function renderRail(props: Partial<Parameters<typeof AccountRail>[0]> = {}) {
  return render(
    <MemoryRouter>
      <AccountRail accounts={accounts} activeId={null} onSelect={() => {}} {...props} />
    </MemoryRouter>,
  )
}

describe("AccountRail", () => {
  it("renders each account name and last four", () => {
    renderRail()
    expect(screen.getByText("Everyday Checking")).toBeInTheDocument()
    expect(screen.getByText("Rainy Day Savings")).toBeInTheDocument()
    expect(screen.getByText(/1234/)).toBeInTheDocument()
    expect(screen.getByText(/5678/)).toBeInTheDocument()
  })

  it("groups accounts under one header per institution", () => {
    renderRail()
    // Chase appears once as a group header even though it has two accounts.
    expect(screen.getAllByText("Chase")).toHaveLength(1)
    expect(screen.getAllByText("American Express")).toHaveLength(1)
  })

  it("humanizes the account type (credit_card -> Credit card)", () => {
    renderRail()
    expect(screen.getByText(/Credit card/)).toBeInTheDocument()
    expect(screen.queryByText(/credit_card/)).not.toBeInTheDocument()
  })

  it("falls back to the type when subtype is missing, and tolerates neither", () => {
    renderRail()
    // acc_4 has no subtype, so the "loan" type is shown instead.
    expect(screen.getByText(/Loan/)).toBeInTheDocument()
    // acc_5 has neither and still renders.
    expect(screen.getByText("Mystery Account")).toBeInTheDocument()
  })

  it("shows balances: available for cash, amount owed for credit", () => {
    const balances: Record<string, Balance> = {
      acc_1: {
        account_id: "acc_1",
        available: "1200.50",
        ledger: "1250.00",
        updated_at: "2026-03-02T14:30:00Z",
      },
      // No available -> falls back to the ledger figure.
      acc_2: {
        account_id: "acc_2",
        available: null,
        ledger: "80.00",
        updated_at: "2026-03-02T14:30:00Z",
      },
      // Credit card -> shows the ledger (amount owed), not available credit.
      acc_3: {
        account_id: "acc_3",
        available: "9000.00",
        ledger: "2416.00",
        updated_at: "2026-03-02T14:30:00Z",
      },
      // Ledger missing too -> no figure rendered.
      acc_4: {
        account_id: "acc_4",
        available: null,
        ledger: null,
        updated_at: "2026-03-02T14:30:00Z",
      },
    }
    renderRail({ balances })
    expect(screen.getByText("$1,200.50")).toBeInTheDocument()
    expect(screen.getByText("$80.00")).toBeInTheDocument()
    expect(screen.getByText("$2,416.00")).toBeInTheDocument()
    expect(screen.queryByText("$9,000.00")).not.toBeInTheDocument()
  })

  it("calls onSelect when an account is clicked", async () => {
    const onSelect = vi.fn()
    renderRail({ onSelect })
    await userEvent.click(screen.getByText("Everyday Checking"))
    expect(onSelect).toHaveBeenCalledWith("acc_1")
  })

  it("marks the active account with aria-current", () => {
    renderRail({ activeId: "acc_1" })
    expect(screen.getByRole("button", { name: /Everyday Checking/ })).toHaveAttribute(
      "aria-current",
      "true",
    )
    expect(screen.getByRole("button", { name: /Rainy Day Savings/ })).not.toHaveAttribute(
      "aria-current",
    )
  })

  it("shows skeletons while loading, and no account rows", () => {
    renderRail({ accounts: [], loading: true })
    expect(screen.getByTestId("account-rail-loading")).toBeInTheDocument()
    expect(screen.queryByText("Everyday Checking")).not.toBeInTheDocument()
  })

  it("explains the empty rail and offers a way to connect a bank", () => {
    renderRail({ accounts: [] })
    expect(screen.getByText(/Your linked accounts will appear here/)).toBeInTheDocument()
    // The Button renders as an anchor but keeps role="button".
    expect(screen.getByRole("button", { name: "Connect a bank" })).toHaveAttribute(
      "href",
      "/settings/connections",
    )
  })

  it("carries the module switcher and account menu in both variants", () => {
    const { unmount } = renderRail()
    expect(screen.getByTestId("account-rail")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Chat" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Account menu" })).toBeInTheDocument()
    unmount()

    renderRail({ variant: "sheet" })
    expect(screen.getByTestId("account-rail-sheet")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Chat" })).toBeInTheDocument()
  })
})
