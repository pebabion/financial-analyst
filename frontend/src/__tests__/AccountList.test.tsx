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

describe("AccountList", () => {
  it("renders each account name and last four", () => {
    render(<AccountList accounts={accounts} selectedId={null} onSelect={() => {}} />)
    expect(screen.getByText("Everyday Checking")).toBeInTheDocument()
    expect(screen.getByText("Rainy Day Savings")).toBeInTheDocument()
    expect(screen.getByText(/1234/)).toBeInTheDocument()
    expect(screen.getByText(/5678/)).toBeInTheDocument()
  })

  it("shows the institution for each account", () => {
    render(<AccountList accounts={accounts} selectedId={null} onSelect={() => {}} />)
    expect(screen.getAllByText(/Chase/)).toHaveLength(2)
  })

  it("humanizes the account type (credit_card -> Credit card)", () => {
    render(<AccountList accounts={accounts} selectedId={null} onSelect={() => {}} />)
    expect(screen.getByText(/Credit card/)).toBeInTheDocument()
    expect(screen.queryByText(/credit_card/)).not.toBeInTheDocument()
  })

  it("falls back to the type when subtype is missing, and tolerates neither", () => {
    render(<AccountList accounts={accounts} selectedId={null} onSelect={() => {}} />)
    // acc_4 has no subtype, so the "loan" type is shown instead.
    expect(screen.getByText(/Loan/)).toBeInTheDocument()
    // acc_5 has neither and still renders.
    expect(screen.getByText("Mystery Account")).toBeInTheDocument()
  })

  it("calls onSelect when an account is clicked", async () => {
    const user = userEvent.setup()
    const onSelect = vi.fn()
    render(<AccountList accounts={accounts} selectedId={null} onSelect={onSelect} />)
    await user.click(screen.getByText("Everyday Checking"))
    expect(onSelect).toHaveBeenCalledWith("acc_1")
  })

  it("highlights the selected account", () => {
    render(<AccountList accounts={accounts} selectedId="acc_1" onSelect={() => {}} />)
    const buttons = screen.getAllByRole("button")
    expect(buttons[0].className).toContain("border-primary")
    expect(buttons[1].className).not.toContain("border-primary")
  })
})
