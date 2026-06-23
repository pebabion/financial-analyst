import { render, screen } from "@testing-library/react"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

vi.mock("react-router-dom", () => ({
  Outlet: () => <div data-testid="outlet" />,
}))

vi.mock("@/components/AppSidebar", () => ({
  AppSidebar: () => <div data-testid="sidebar" />,
}))

vi.mock("@/components/ui/sidebar", () => ({
  SidebarProvider: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  SidebarInset: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  SidebarTrigger: () => <button type="button">trigger</button>,
}))

import { AppLayout } from "@/components/AppLayout"

describe("AppLayout", () => {
  it("renders the sidebar and routed outlet", () => {
    render(<AppLayout />)
    expect(screen.getByTestId("sidebar")).toBeInTheDocument()
    expect(screen.getByTestId("outlet")).toBeInTheDocument()
  })
})
