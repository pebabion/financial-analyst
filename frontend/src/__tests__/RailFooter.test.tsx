import { cleanup, render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"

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

import { RailFooter } from "@/components/RailFooter"

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <RailFooter />
    </MemoryRouter>,
  )
}

describe("RailFooter", () => {
  it("links to both modules and the account menu", () => {
    renderAt("/chat")
    expect(screen.getByRole("link", { name: "Chat" })).toHaveAttribute("href", "/chat")
    expect(screen.getByRole("link", { name: "Accounts" })).toHaveAttribute("href", "/accounts")
    expect(screen.getByRole("button", { name: "Account menu" })).toBeInTheDocument()
  })

  it("marks the current module as active", () => {
    renderAt("/accounts")
    expect(screen.getByRole("link", { name: "Accounts" })).toHaveAttribute("aria-current", "page")
    expect(screen.getByRole("link", { name: "Chat" })).not.toHaveAttribute("aria-current")

    cleanup()
    renderAt("/chat")
    expect(screen.getByRole("link", { name: "Chat" })).toHaveAttribute("aria-current", "page")
    expect(screen.getByRole("link", { name: "Accounts" })).not.toHaveAttribute("aria-current")
  })

  it("keeps each module's active state to itself", () => {
    // Chat stays inactive on the other module even with query state present.
    renderAt("/accounts?account=acc_1")
    expect(screen.getByRole("link", { name: "Chat" })).not.toHaveAttribute("aria-current")

    cleanup()
    // And an open conversation still marks Chat, not Accounts.
    renderAt("/chat?thread=abc")
    expect(screen.getByRole("link", { name: "Chat" })).toHaveAttribute("aria-current", "page")
    expect(screen.getByRole("link", { name: "Accounts" })).not.toHaveAttribute("aria-current")
  })
})
