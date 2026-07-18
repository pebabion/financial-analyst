import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

vi.mock("react-router-dom", () => ({
  Outlet: () => <div data-testid="outlet" />,
}))

import { AppLayout } from "@/components/AppLayout"

describe("AppLayout", () => {
  it("renders the routed outlet with no floating account menu", () => {
    render(<AppLayout />)
    expect(screen.getByTestId("outlet")).toBeInTheDocument()
    // The account menu now lives in each surface's own nav, not a corner avatar.
    expect(screen.queryByLabelText("Account menu")).not.toBeInTheDocument()
  })
})
