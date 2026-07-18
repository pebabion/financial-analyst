import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockNavigate = vi.fn()
const mockSignOut = vi.fn()

const fullUser = {
  fullName: "Test User",
  imageUrl: "https://example.com/avatar.png",
  primaryEmailAddress: { emailAddress: "test@example.com" },
}
let mockUser: Record<string, unknown> | null = fullUser

vi.mock("@clerk/clerk-react", () => ({
  useUser: () => ({ user: mockUser }),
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
  DropdownMenuRadioGroup: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  DropdownMenuRadioItem: ({ children }: { children: React.ReactNode }) => (
    <button type="button">{children}</button>
  ),
  DropdownMenuSeparator: () => <hr />,
  DropdownMenuSub: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  DropdownMenuSubContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  DropdownMenuSubTrigger: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  DropdownMenuTrigger: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}))

vi.mock("@/components/ui/badge", () => ({
  Badge: ({ children }: { children: React.ReactNode }) => <span>{children}</span>,
}))

import userEvent from "@testing-library/user-event"
import { UserMenu } from "@/components/UserMenu"

describe("UserMenu", () => {
  beforeEach(() => {
    mockUser = fullUser
    mockNavigate.mockReset()
    mockSignOut.mockReset()
  })

  it("shows the user identity and environment", () => {
    render(<UserMenu />)
    expect(screen.getByText("Test User")).toBeInTheDocument()
    expect(screen.getByText("test@example.com")).toBeInTheDocument()
    expect(screen.getByText("Demo")).toBeInTheDocument()
  })

  it("renders a full-width identity row in the rail variant", () => {
    render(<UserMenu variant="rail" />)
    // Name/email appear in both the trigger row and the dropdown content.
    expect(screen.getAllByText("Test User").length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText("test@example.com").length).toBeGreaterThanOrEqual(2)
  })

  it("falls back gracefully when user details are missing", () => {
    mockUser = null
    render(<UserMenu />)
    // Name falls back to "User"; missing email renders nothing extra.
    expect(screen.getByText("User")).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "User" })).toBeInTheDocument()
  })

  it("navigates to Settings and Subscription", async () => {
    render(<UserMenu />)
    await userEvent.click(screen.getByRole("button", { name: "Settings" }))
    expect(mockNavigate).toHaveBeenCalledWith("/settings")
    await userEvent.click(screen.getByRole("button", { name: "Subscription" }))
    expect(mockNavigate).toHaveBeenCalledWith("/settings/subscription")
  })

  it("signs out", async () => {
    render(<UserMenu />)
    await userEvent.click(screen.getByRole("button", { name: "Log out" }))
    expect(mockSignOut).toHaveBeenCalled()
  })
})
