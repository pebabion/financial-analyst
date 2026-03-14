import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

vi.mock("@clerk/clerk-react", () => ({
  UserButton: () => <div data-testid="user-button" />,
  useUser: () => ({
    user: { fullName: "Test User", primaryEmailAddress: { emailAddress: "test@example.com" } },
  }),
}))

vi.mock("react-router-dom", () => ({
  Link: ({ children, to, ...props }: { children: React.ReactNode; to: string }) => (
    <a href={to} {...props}>
      {children}
    </a>
  ),
  useLocation: () => ({ pathname: "/" }),
}))

vi.mock("@/components/ui/sidebar", () => ({
  Sidebar: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="sidebar">{children}</div>
  ),
  SidebarContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  SidebarFooter: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  SidebarGroup: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  SidebarGroupContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  SidebarGroupLabel: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  SidebarHeader: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  SidebarMenu: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  SidebarMenuButton: ({
    children,
    render,
    ...props
  }: {
    children: React.ReactNode
    render?: React.ReactElement
  }) => <div {...props}>{children}</div>,
  SidebarMenuItem: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  SidebarRail: () => null,
}))

import { AppSidebar } from "@/components/AppSidebar"

describe("AppSidebar", () => {
  it("renders navigation items", () => {
    render(<AppSidebar />)
    expect(screen.getByText("Accounts")).toBeInTheDocument()
    expect(screen.getByText("Connections")).toBeInTheDocument()
    expect(screen.getByText("Worker")).toBeInTheDocument()
  })

  it("renders user info", () => {
    render(<AppSidebar />)
    expect(screen.getByText("Test User")).toBeInTheDocument()
    expect(screen.getByText("test@example.com")).toBeInTheDocument()
  })

  it("renders app title", () => {
    render(<AppSidebar />)
    expect(screen.getByText("Finance")).toBeInTheDocument()
  })
})
