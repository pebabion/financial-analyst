import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

const mockSignOut = vi.fn()
vi.mock("@clerk/clerk-react", () => ({
  useClerk: () => ({ signOut: mockSignOut }),
}))

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => ({ environment: "sandbox", loading: false }),
}))

vi.mock("react-router-dom", () => ({
  NavLink: ({
    children,
    to,
    className,
  }: {
    children: React.ReactNode
    to: string
    className?: (state: { isActive: boolean }) => string
  }) => (
    <a
      href={to}
      // Exercise both active and inactive class branches.
      className={
        typeof className === "function"
          ? `${className({ isActive: true })} ${className({ isActive: false })}`
          : undefined
      }
    >
      {children}
    </a>
  ),
  Link: ({
    children,
    to,
    ...props
  }: { children: React.ReactNode; to: string } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={to} {...props}>
      {children}
    </a>
  ),
  Outlet: () => <div data-testid="outlet" />,
}))

import { SettingsLayout } from "@/components/SettingsLayout"

describe("SettingsLayout", () => {
  it("renders the heading and routed outlet", () => {
    render(<SettingsLayout />)
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument()
    expect(
      screen.getByRole("link", { name: "Demo environment — manage environment" }),
    ).toHaveAttribute("href", "/settings/environment")
    expect(screen.getByTestId("outlet")).toBeInTheDocument()
  })

  it("links back to the chat", () => {
    render(<SettingsLayout />)
    expect(screen.getByRole("link", { name: "Back to chat" })).toHaveAttribute("href", "/")
  })

  it("renders a tab for each settings sub-route", () => {
    render(<SettingsLayout />)
    const tabs: [string, string][] = [
      ["Accounts", "/settings/accounts"],
      ["Connections", "/settings/connections"],
      ["Environment", "/settings/environment"],
      ["Appearance", "/settings/appearance"],
      ["Subscription", "/settings/subscription"],
      ["Sync & worker", "/settings/worker"],
    ]
    for (const [label, href] of tabs) {
      const link = screen.getByRole("link", { name: label })
      expect(link).toHaveAttribute("href", href)
    }
  })

  it("signs out from the nav", async () => {
    render(<SettingsLayout />)
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }))
    expect(mockSignOut).toHaveBeenCalled()
  })
})
