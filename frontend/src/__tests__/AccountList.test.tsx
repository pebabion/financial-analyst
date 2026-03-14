import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import { AccountList } from "@/components/AccountList"
import type { Account } from "@/types/teller"

const accounts: Account[] = [
  {
    id: "acc_1",
    enrollment_id: "enr_1",
    institution: { id: "inst_1", name: "Chase" },
    name: "Checking",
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
    name: "Savings",
    type: "depository",
    subtype: "savings",
    currency: "USD",
    last_four: "5678",
    status: "open",
  },
]

describe("AccountList", () => {
  it("renders all accounts", () => {
    render(<AccountList accounts={accounts} selectedId={null} onSelect={() => {}} />)
    expect(screen.getByText(/Checking/)).toBeInTheDocument()
    expect(screen.getByText(/Savings/)).toBeInTheDocument()
    expect(screen.getByText(/1234/)).toBeInTheDocument()
    expect(screen.getByText(/5678/)).toBeInTheDocument()
  })

  it("shows institution name", () => {
    render(<AccountList accounts={accounts} selectedId={null} onSelect={() => {}} />)
    expect(screen.getAllByText("Chase")).toHaveLength(2)
  })

  it("calls onSelect when account is clicked", async () => {
    const user = userEvent.setup()
    const onSelect = vi.fn()
    render(<AccountList accounts={accounts} selectedId={null} onSelect={onSelect} />)
    await user.click(screen.getByText(/Checking/))
    expect(onSelect).toHaveBeenCalledWith("acc_1")
  })

  it("highlights selected account", () => {
    const { container } = render(
      <AccountList accounts={accounts} selectedId="acc_1" onSelect={() => {}} />,
    )
    const cards = container.querySelectorAll("[class*='cursor-pointer']")
    expect(cards[0].className).toContain("border-primary")
  })

  it("shows account type and subtype", () => {
    render(<AccountList accounts={accounts} selectedId={null} onSelect={() => {}} />)
    expect(screen.getByText(/depository.*checking/i)).toBeInTheDocument()
  })
})
