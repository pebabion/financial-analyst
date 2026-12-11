import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import { AccountList, portfolioTotals } from "@/components/accounts/AccountList"
import { SidebarProvider } from "@/components/ui/sidebar"
import type { Account, Balance } from "@/types/banking"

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

function renderRail(props: Partial<Parameters<typeof AccountList>[0]> = {}) {
  return render(
    <MemoryRouter>
      <SidebarProvider>
        <AccountList accounts={accounts} activeId={null} onSelect={() => {}} {...props} />
      </SidebarProvider>
    </MemoryRouter>,
  )
}

describe("AccountList", () => {
  it("renders each account name and last four", () => {
    renderRail()
    expect(screen.getByText("Everyday Checking")).toBeInTheDocument()
    expect(screen.getByText("Rainy Day Savings")).toBeInTheDocument()
    // Type and identifier share the second line, so a long name truncating
    // never takes the last four with it.
    expect(screen.getByText("Checking ···· 1234")).toBeInTheDocument()
    expect(screen.getByText("Savings ···· 5678")).toBeInTheDocument()
  })

  it("still shows the identifier when an account has no type at all", () => {
    renderRail()
    expect(screen.getByText("···· 0000")).toBeInTheDocument()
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
    const row = (name: RegExp) => within(screen.getByRole("button", { name }))
    expect(row(/Everyday Checking/).getByText("$1,200.50")).toBeInTheDocument()
    expect(row(/Rainy Day Savings/).getByText("$80.00")).toBeInTheDocument()
    expect(row(/Platinum Card/).getByText("$2,416.00")).toBeInTheDocument()
    expect(screen.queryByText("$9,000.00")).not.toBeInTheDocument()
  })

  it("sums the list into a net worth, with debt as a magnitude", () => {
    const balances: Record<string, Balance> = {
      acc_1: { account_id: "acc_1", available: "1000.00", ledger: "1100.00", updated_at: "" },
      acc_3: { account_id: "acc_3", available: null, ledger: "-250.00", updated_at: "" },
    }
    renderRail({ balances })
    const summary = within(screen.getByRole("region", { name: "All accounts" }))
    expect(summary.getByText("Net worth")).toBeInTheDocument()
    expect(summary.getByText("$750.00")).toBeInTheDocument()
    // Owed is "$250.00", not "-$250.00" — the label already says it is a debt.
    expect(summary.getByText("$250.00")).toBeInTheDocument()
  })

  it("holds the summary back until balances have loaded", () => {
    renderRail({ balances: {} })
    expect(screen.queryByRole("region", { name: "All accounts" })).not.toBeInTheDocument()
  })
})

describe("portfolioTotals", () => {
  const account = (id: string, type: string): Account => ({ ...accounts[0], id, type })
  const balance = (id: string, available: string | null, ledger: string | null): Balance => ({
    account_id: id,
    available,
    ledger,
    updated_at: "",
  })

  it("keeps investments out of cash and nets all three", () => {
    const totals = portfolioTotals(
      [account("c", "cash"), account("i", "investment"), account("d", "credit")],
      {
        c: balance("c", "100.00", "120.00"),
        i: balance("i", null, "5000.00"),
        d: balance("d", null, "-40.00"),
      },
    )
    expect(totals).toMatchObject({ cash: 100, invested: 5000, owed: 40, net: 5060 })
    expect(totals).toMatchObject({ cashCount: 1, investedCount: 1, owedCount: 1 })
  })

  it("counts an account with no balance without inventing a figure", () => {
    const totals = portfolioTotals([account("c", "cash"), account("i", "investment")], {})
    expect(totals).toMatchObject({ cash: 0, cashCount: 1, invested: 0, investedCount: 1, net: 0 })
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
    expect(screen.getByTestId("account-list-loading")).toBeInTheDocument()
    expect(screen.queryByText("Everyday Checking")).not.toBeInTheDocument()
  })

  it("explains the empty rail and offers a way to connect a bank", () => {
    renderRail({ accounts: [] })
    expect(screen.getByText(/Your linked accounts will appear here/)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Connect a bank" })).toHaveAttribute(
      "href",
      "/settings/connections",
    )
  })

  it("labels institutions as text, not as a logo tile", () => {
    // Bundled marks are monochrome single-path glyphs masked with currentColor;
    // at rail size they collapse into an unreadable solid block.
    const { container } = renderRail()
    expect(screen.getAllByText("Chase")).toHaveLength(1)
    expect(container.querySelector("[data-logo-src]")).toBeNull()
  })

  it("leaves the module switcher and account menu to the shell", () => {
    // One rail, owned by AppShell: a section renders its list and one action.
    renderRail()
    expect(screen.getByTestId("account-list")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "Chat" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Account menu" })).not.toBeInTheDocument()
  })
})
