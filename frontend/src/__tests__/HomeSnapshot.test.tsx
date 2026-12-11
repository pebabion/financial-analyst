import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it } from "vitest"
import { HomeSnapshot } from "@/components/chat/HomeSnapshot"
import type { Account, Balance } from "@/types/banking"

const account = (id: string, type: string): Account => ({
  id,
  enrollment_id: "enr_1",
  institution: { id: "inst_1", name: "Chase" },
  name: id,
  type,
  subtype: "",
  currency: "USD",
  last_four: "0000",
  status: "open",
})

const balance = (id: string, available: string | null, ledger: string | null): Balance => ({
  account_id: id,
  available,
  ledger,
  updated_at: "2026-03-02T14:30:00Z",
})

function renderSnapshot(accounts: Account[], balances: Balance[]) {
  return render(
    <MemoryRouter>
      <HomeSnapshot accounts={accounts} balances={balances} />
    </MemoryRouter>,
  )
}

describe("HomeSnapshot", () => {
  it("shows net worth and the buckets that exist, linking to Accounts", () => {
    renderSnapshot(
      [account("c", "cash"), account("d", "credit")],
      [balance("c", "1000.00", "1000.00"), balance("d", null, "-250.00")],
    )
    expect(screen.getByRole("link")).toHaveAttribute("href", "/accounts")
    expect(screen.getByText("Net worth").nextElementSibling).toHaveTextContent("$750.00")
    expect(screen.getByText("Cash").nextElementSibling).toHaveTextContent("$1,000.00")
    // Debt as a magnitude; no investments linked, so no such figure.
    expect(screen.getByText("Owed").nextElementSibling).toHaveTextContent("$250.00")
    expect(screen.queryByText("Investments")).not.toBeInTheDocument()
  })

  it("marks a negative net worth", () => {
    renderSnapshot([account("d", "credit")], [balance("d", null, "-250.00")])
    expect(screen.getByText("-$250.00")).toHaveClass("text-negative")
  })

  it("renders nothing until some account has a balance", () => {
    const { container } = renderSnapshot([account("c", "cash")], [balance("other", "5.00", null)])
    expect(container).toBeEmptyDOMElement()
  })
})
