import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { TransactionList } from "@/components/TransactionList"
import type { Transaction } from "@/types/teller"

const transactions: Transaction[] = [
  {
    id: "txn_1",
    account_id: "acc_1",
    date: "2026-03-01",
    description: "Coffee Shop",
    amount: "-4.50",
    status: "posted",
    type: "card_payment",
    category: "food",
    details: {
      processing_status: "complete",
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
    type: "ach",
    category: "income",
    details: { processing_status: "complete", category: "income" },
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
    expect(screen.getByText("No transactions found.")).toBeInTheDocument()
  })

  it("shows empty state for null", () => {
    render(<TransactionList transactions={null} loading={false} />)
    expect(screen.getByText("No transactions found.")).toBeInTheDocument()
  })

  it("renders transaction rows", () => {
    render(<TransactionList transactions={transactions} loading={false} />)
    expect(screen.getByText("Coffee Shop")).toBeInTheDocument()
    expect(screen.getByText("Direct Deposit")).toBeInTheDocument()
    expect(screen.getByText("2026-03-01")).toBeInTheDocument()
  })

  it("shows category from details", () => {
    render(<TransactionList transactions={transactions} loading={false} />)
    expect(screen.getByText("food")).toBeInTheDocument()
    expect(screen.getByText("income")).toBeInTheDocument()
  })
})
