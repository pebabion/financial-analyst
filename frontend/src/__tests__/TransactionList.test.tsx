import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { TransactionList } from "@/components/TransactionList"
import type { Transaction } from "@/types/banking"

const transactions: Transaction[] = [
  {
    id: "txn_1",
    account_id: "acc_1",
    date: "2026-03-01",
    description: "Coffee Shop",
    amount: "-4.50",
    status: "posted",
    category: "food",
    details: {
      category: "food",
      counterparty: { name: "Starbucks", type: "merchant" },
    },
  },
  {
    id: "txn_2",
    account_id: "acc_1",
    date: "2026-03-02",
    description: "Direct Deposit",
    amount: "2000.00",
    status: "posted",
    category: "income",
    details: { category: "income" },
  },
]

describe("TransactionList", () => {
  it("shows a skeleton while loading", () => {
    const { container } = render(<TransactionList transactions={null} loading={true} />)
    expect(container.querySelectorAll('[data-slot="skeleton"]').length).toBeGreaterThan(0)
    expect(screen.queryByText(/loading/i)).not.toBeInTheDocument()
  })

  it("shows empty state", () => {
    render(<TransactionList transactions={[]} loading={false} />)
    expect(screen.getByText("No transactions yet for this account.")).toBeInTheDocument()
  })

  it("shows empty state for null", () => {
    render(<TransactionList transactions={null} loading={false} />)
    expect(screen.getByText("No transactions yet for this account.")).toBeInTheDocument()
  })

  it("renders transaction rows with compact dates", () => {
    render(<TransactionList transactions={transactions} loading={false} />)
    expect(screen.getByText("Coffee Shop")).toBeInTheDocument()
    expect(screen.getByText("Direct Deposit")).toBeInTheDocument()
    // Same-year dates drop the year; the raw ISO string is never shown.
    expect(screen.getByText("Mar 1")).toBeInTheDocument()
    expect(screen.queryByText("2026-03-01")).not.toBeInTheDocument()
  })

  it("signs credits and leaves debits in plain ink", () => {
    render(<TransactionList transactions={transactions} loading={false} />)
    const credit = screen.getByText("+$2,000.00")
    expect(credit).toBeInTheDocument()
    expect(credit.className).toContain("text-positive")
    const debit = screen.getByText("-$4.50")
    expect(debit.className).not.toContain("text-negative")
  })

  it("shows category from details", () => {
    render(<TransactionList transactions={transactions} loading={false} />)
    expect(screen.getByText("food")).toBeInTheDocument()
    expect(screen.getByText("income")).toBeInTheDocument()
  })

  it("shows the counterparty when it differs from the description", () => {
    render(<TransactionList transactions={transactions} loading={false} />)
    expect(screen.getByText("Starbucks")).toBeInTheDocument()
  })

  it("says nothing about status when every row is posted", () => {
    render(<TransactionList transactions={transactions} loading={false} />)
    // "Posted" on every row spends width to say nothing.
    expect(screen.queryByText("Posted")).not.toBeInTheDocument()
    expect(screen.queryByRole("columnheader", { name: "Status" })).not.toBeInTheDocument()
  })

  it("flags a pending row beside its description, without a status column", () => {
    const withPending: Transaction[] = [
      { ...transactions[0], id: "txn_3", status: "pending" },
      transactions[1],
    ]
    render(<TransactionList transactions={withPending} loading={false} />)
    expect(screen.queryByRole("columnheader", { name: "Status" })).not.toBeInTheDocument()
    const row = screen.getByText("Coffee Shop").closest("tr") as HTMLElement
    expect(within(row).getByText("Pending")).toBeInTheDocument()
  })

  it("drops the category column when no row has one", () => {
    const uncategorized: Transaction[] = transactions.map((t) => ({
      ...t,
      category: null,
      details: null,
    }))
    render(<TransactionList transactions={uncategorized} loading={false} />)
    expect(screen.queryByRole("columnheader", { name: "Category" })).not.toBeInTheDocument()
  })
})
