import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

vi.mock("react-router-dom", () => ({
  Outlet: () => <div data-testid="outlet" />,
}))

vi.mock("@/components/UserMenu", () => ({
  UserMenu: () => <div data-testid="user-menu" />,
}))

import { AppLayout } from "@/components/AppLayout"

describe("AppLayout", () => {
  it("renders the account menu and routed outlet", () => {
    render(<AppLayout />)
    expect(screen.getByTestId("user-menu")).toBeInTheDocument()
    expect(screen.getByTestId("outlet")).toBeInTheDocument()
  })
})
