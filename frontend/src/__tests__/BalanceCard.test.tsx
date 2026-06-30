import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { BalanceCard } from "@/components/BalanceCard"

describe("BalanceCard", () => {
  it("shows a skeleton while loading", () => {
    const { container } = render(<BalanceCard balance={null} loading={true} />)
    expect(container.querySelectorAll('[data-slot="skeleton"]').length).toBeGreaterThan(0)
    expect(screen.queryByText(/loading/i)).not.toBeInTheDocument()
  })

  it("returns null when no balance and not loading", () => {
    const { container } = render(<BalanceCard balance={null} loading={false} />)
    expect(container.innerHTML).toBe("")
  })

  it("renders balance values", () => {
    render(
      <BalanceCard
        balance={{ account_id: "acc_1", available: "1234.56", ledger: "2000.00" }}
        loading={false}
      />,
    )
    expect(screen.getByText("Balances")).toBeInTheDocument()
    expect(screen.getByText("Available")).toBeInTheDocument()
    expect(screen.getByText("Ledger")).toBeInTheDocument()
  })
})
