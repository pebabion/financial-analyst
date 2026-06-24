import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

const mockNavigate = vi.fn()
const mockSignOut = vi.fn()

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({
    user: {
      fullName: "Test User",
      imageUrl: "https://example.com/avatar.png",
      primaryEmailAddress: { emailAddress: "test@example.com" },
    },
  }),
  useClerk: () => ({ signOut: mockSignOut }),
}))

vi.mock("react-router-dom", () => ({
  useNavigate: () => mockNavigate,
}))

vi.mock("@/contexts/SettingsContext", () => ({
  useSettings: () => ({ environment: "sandbox" }),
}))

vi.mock("@/components/ui/dropdown-menu", () => ({
  DropdownMenu: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  DropdownMenuContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  DropdownMenuGroup: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  DropdownMenuItem: ({
    children,
    onClick,
  }: {
    children: React.ReactNode
    onClick?: () => void
  }) => (
    <button type="button" onClick={onClick}>
      {children}
    </button>
  ),
  DropdownMenuLabel: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  DropdownMenuSeparator: () => <hr />,
  DropdownMenuTrigger: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}))

vi.mock("@/components/ui/badge", () => ({
  Badge: ({ children }: { children: React.ReactNode }) => <span>{children}</span>,
}))

import userEvent from "@testing-library/user-event"
import { UserMenu } from "@/components/UserMenu"

describe("UserMenu", () => {
  it("shows the user identity and environment", () => {
    render(<UserMenu />)
    expect(screen.getByText("Test User")).toBeInTheDocument()
    expect(screen.getByText("test@example.com")).toBeInTheDocument()
    expect(screen.getByText("Demo")).toBeInTheDocument()
  })

  it("navigates to Settings and Subscription", async () => {
    render(<UserMenu />)
    await userEvent.click(screen.getByRole("button", { name: "Settings" }))
    expect(mockNavigate).toHaveBeenCalledWith("/settings")
    await userEvent.click(screen.getByRole("button", { name: "Subscription" }))
    expect(mockNavigate).toHaveBeenCalledWith("/subscription")
  })

  it("signs out", async () => {
    render(<UserMenu />)
    await userEvent.click(screen.getByRole("button", { name: "Log out" }))
    expect(mockSignOut).toHaveBeenCalled()
  })
})
