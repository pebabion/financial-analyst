import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

let mockPathname = "/settings"

vi.mock("react-router-dom", () => ({
  Outlet: () => <div data-testid="outlet" />,
  useLocation: () => ({ pathname: mockPathname }),
}))

vi.mock("@/components/UserMenu", () => ({
  UserMenu: () => <div data-testid="user-menu" />,
}))

import { AppLayout } from "@/components/AppLayout"

describe("AppLayout", () => {
  it("shows the floating account menu on pages without a sidebar", () => {
    mockPathname = "/settings/accounts"
    render(<AppLayout />)
    expect(screen.getByTestId("user-menu")).toBeInTheDocument()
    expect(screen.getByTestId("outlet")).toBeInTheDocument()
  })

  it("hides the floating menu on the chat page (it lives in the rail there)", () => {
    mockPathname = "/"
    render(<AppLayout />)
    expect(screen.queryByTestId("user-menu")).not.toBeInTheDocument()
    expect(screen.getByTestId("outlet")).toBeInTheDocument()
  })
})
